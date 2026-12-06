#!/usr/bin/env node
// 核对 GLB 和交互清单是否一致，并统计预算。
//
// 用法：node check_glb.mjs scene.glb scene.manifest.json [--report reports/check_glb.json] [--lightmaps public/lightmaps/lightmaps.json]
//
// 检查项：
//   missing      清单物体在 GLB 里找不到同名节点
//   no_ix        节点没有 extras.ix（导出时没开 export_extras，或没跑 apply_manifest）
//   ix_mismatch  extras.ix 的交互类型和清单不一致（清单改过但没重新写进 Blender）
//   collider     box/capsule/convex 碰撞体缺少 <id>_col 节点
//   budget       三角面、贴图显存估计、draw call 估计超预算
//   lightmap     lightmaps.json 里的网格不在 GLB 里，或者没有第二套 UV（TEXCOORD_1）
// 退出码：0 通过，1 有错误，2 参数或文件有问题。

import fs from 'node:fs';
import path from 'node:path';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import draco3d from 'draco3dgltf';
import { MeshoptDecoder } from 'meshoptimizer';

const args = process.argv.slice(2);
const reportIdx = args.indexOf('--report');
const reportPath = reportIdx >= 0 ? args[reportIdx + 1] : null;
const lmIdx = args.indexOf('--lightmaps');
const lightmapsPath = lmIdx >= 0 ? args[lmIdx + 1] : null;
const [glbPath, manifestPath] = args.filter(
  (a, i) => !a.startsWith('--') && !(reportIdx >= 0 && i === reportIdx + 1) && !(lmIdx >= 0 && i === lmIdx + 1),
);
if (!glbPath || !manifestPath) {
  console.log('用法：node check_glb.mjs scene.glb scene.manifest.json [--report out.json]');
  process.exit(2);
}

const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
await MeshoptDecoder.ready;
const io = new NodeIO()
  .registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({
    'draco3d.decoder': await draco3d.createDecoderModule(),
    'meshopt.decoder': MeshoptDecoder,
  });
const doc = await io.read(glbPath);
const root = doc.getRoot();

const items = [];
const error = (kind, object, message) => items.push({ level: 'error', kind, object, message });
const warn = (kind, object, message) => items.push({ level: 'warning', kind, object, message });

const nodes = new Map();
for (const node of root.listNodes()) {
  const name = node.getName();
  if (!name) continue; // 没名字的辅助节点（比如压缩后拆出来的）不参与按名查找
  if (nodes.has(name)) warn('duplicate_name', name, '有重名节点，网页里按名字找物体会出错');
  else nodes.set(name, node);
}

for (const obj of manifest.objects) {
  const node = nodes.get(obj.id);
  if (!node) {
    error('missing', obj.id, 'GLB 里没有这个节点');
    continue;
  }
  const raw = node.getExtras()?.ix;
  if (!raw) {
    error('no_ix', obj.id, '节点没有 extras.ix');
  } else {
    let ix;
    try {
      ix = typeof raw === 'string' ? JSON.parse(raw) : raw;
    } catch {
      error('no_ix', obj.id, 'extras.ix 不是合法 JSON');
    }
    if (ix && JSON.stringify(ix.interaction) !== JSON.stringify(obj.interaction)) {
      error('ix_mismatch', obj.id, `GLB 里的交互和清单不一致，重新跑 apply_manifest 再导出`);
    }
  }
  if (['box', 'capsule', 'convex'].includes(obj.collider.type) && !nodes.has(`${obj.id}_col`)) {
    error('collider', obj.id, `缺少碰撞体节点 ${obj.id}_col`);
  }
}

if (lightmapsPath) {
  const lm = JSON.parse(fs.readFileSync(lightmapsPath, 'utf8'));
  for (const name of Object.keys(lm.maps || {})) {
    const node = nodes.get(name);
    // 压缩时量化会把有子物体的节点的网格挪到一个没名字的子节点上
    const meshes = node ? [node.getMesh(), ...node.listChildren().filter((c) => !c.getName()).map((c) => c.getMesh())].filter(Boolean) : [];
    if (!meshes.length) {
      error('lightmap', name, '光照贴图对应的网格不在 GLB 里');
      continue;
    }
    if (!meshes.every((m) => m.listPrimitives().every((p) => p.getAttribute('TEXCOORD_1')))) {
      error('lightmap', name, '没有第二套 UV（TEXCOORD_1）：烘焙后要 --save 存回 .blend 再导出，压缩时加 --prune-attributes false');
    }
    if (!fs.existsSync(path.join(path.dirname(lightmapsPath), lm.maps[name]))) error('lightmap', name, `贴图文件 ${lm.maps[name]} 不存在`);
  }
}

// 预算：只算可见网格（不算 _col）。实例化的网格按节点数重复计算。
let triangles = 0;
let drawCalls = 0;
for (const node of root.listNodes()) {
  const mesh = node.getMesh();
  if (!mesh || node.getName().endsWith('_col')) continue;
  for (const prim of mesh.listPrimitives()) {
    if (prim.getMode() !== 4) continue; // 只统计 TRIANGLES
    const count = prim.getIndices() ? prim.getIndices().getCount() : prim.getAttribute('POSITION').getCount();
    triangles += count / 3;
    drawCalls += 1;
  }
}

let textureBytes = 0;
const textures = [];
for (const tex of root.listTextures()) {
  const size = tex.getSize();
  if (!size) continue;
  const [w, h] = size;
  // 按未压缩 RGBA8 加 mipmap 估计显存；KTX2 实际会小很多
  const bytes = w * h * 4 * 1.33;
  textureBytes += bytes;
  textures.push({ name: tex.getName() || tex.getURI(), width: w, height: h, mime: tex.getMimeType() });
  if (w > 4096 || h > 4096) warn('texture_size', tex.getName(), `贴图 ${w}×${h} 超过 4096`);
}
const textureMb = textureBytes / (1024 * 1024);

const budget = manifest.budget;
if (triangles > budget.triangles) error('budget', null, `三角面 ${triangles} 超过预算 ${budget.triangles}`);
if (textureMb > budget.texture_mb) error('budget', null, `贴图显存估计 ${textureMb.toFixed(0)} MB 超过预算 ${budget.texture_mb} MB`);
if (drawCalls > budget.draw_calls) warn('budget', null, `draw call 估计 ${drawCalls} 超过预算 ${budget.draw_calls}，考虑合并不动的远景`);

const fileMb = fs.statSync(glbPath).size / (1024 * 1024);
const result = {
  glb: path.resolve(glbPath),
  file_mb: Number(fileMb.toFixed(2)),
  triangles,
  draw_calls: drawCalls,
  texture_mb_estimate: Number(textureMb.toFixed(1)),
  textures,
  errors: items.filter((i) => i.level === 'error').length,
  warnings: items.filter((i) => i.level === 'warning').length,
  items,
};
if (reportPath) {
  fs.mkdirSync(path.dirname(path.resolve(reportPath)), { recursive: true });
  fs.writeFileSync(reportPath, JSON.stringify(result, null, 2));
}

for (const i of items) console.log(`${i.level === 'error' ? '错误' : '警告'}[${i.kind}] ${i.object ?? '-'}: ${i.message}`);
console.log(
  `${result.errors ? '未通过' : '通过'}：${result.errors} 个错误，${result.warnings} 个警告；` +
    `文件 ${result.file_mb} MB，三角面 ${triangles}/${budget.triangles}，` +
    `draw call 约 ${drawCalls}/${budget.draw_calls}，贴图显存约 ${result.texture_mb_estimate}/${budget.texture_mb} MB`,
);
process.exit(result.errors ? 1 : 0);
