#!/usr/bin/env node
// 用无头浏览器验收页面：总览截图、逐项触发交互并截图、记录报错和帧率。
// 页面要用 assets/web-template（提供 window.__scene）。
//
// 用法：node verify_page.mjs <页面地址> scene.manifest.json <输出目录> [--width 1920 --height 1080] [--headed] [--quality low|high|ultra]
// --quality 会在地址后面加 ?quality=，覆盖 scene.config.json 里的画质档位。没有显卡的机器上用 low，
// 否则后期全开时软件渲染只有一两帧每秒，逐个物体验收要很久。
// 输出：<输出目录>/overview.png、<id>_<n>.png、verify.json
// 退出码：0 通过，1 有错误，2 参数或页面打不开。

import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const argv = process.argv.slice(2);
const flag = (name, def) => {
  const i = argv.indexOf(name);
  return i >= 0 ? argv[i + 1] : def;
};
const positional = argv.filter((a, i) => !a.startsWith('--') && !['--width', '--height', '--quality'].includes(argv[i - 1]));
const [baseUrl, manifestPath, outDir] = positional;
const quality = flag('--quality', null);
const url = quality ? `${baseUrl}${baseUrl.includes('?') ? '&' : '?'}quality=${quality}` : baseUrl;
if (!baseUrl || !manifestPath || !outDir) {
  console.log('用法：node verify_page.mjs <页面地址> scene.manifest.json <输出目录> [--width 1920 --height 1080] [--headed]');
  process.exit(2);
}
const width = Number(flag('--width', 1920));
const height = Number(flag('--height', 1080));
const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
fs.mkdirSync(outDir, { recursive: true });

const items = [];
const error = (kind, object, message) => items.push({ level: 'error', kind, object, message });
const warn = (kind, object, message) => items.push({ level: 'warning', kind, object, message });

// 优先用真显卡；没有显卡的机器上 Chromium 会退回软件渲染，帧率只能参考
const browser = await chromium.launch({
  headless: !argv.includes('--headed'),
  args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=default'],
});
const page = await browser.newPage({ viewport: { width, height } });
const consoleErrors = [];
page.on('console', (m) => m.type() === 'error' && consoleErrors.push(m.text()));
page.on('pageerror', (e) => consoleErrors.push(String(e)));

try {
  await page.goto(url, { waitUntil: 'load', timeout: 60_000 });
  await page.waitForFunction(() => window.__scene?.ready || window.__scene?.errors?.length, null, { timeout: 120_000 });
} catch (e) {
  console.log(`页面打不开或没加载完：${e.message}`);
  await page.screenshot({ path: path.join(outDir, 'load_failed.png') }).catch(() => {});
  await browser.close();
  process.exit(2);
}

const info = await page.evaluate(() => ({
  ready: window.__scene.ready,
  ids: window.__scene.ids,
  unowned: window.__scene.unowned,
  errors: window.__scene.errors,
  warnings: window.__scene.warnings || [],
  realism: window.__scene.realism || null,
  renderer: (() => {
    const gl = document.createElement('canvas').getContext('webgl2');
    const ext = gl && gl.getExtension('WEBGL_debug_renderer_info');
    return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'unknown';
  })(),
}));
if (!info.ready) error('load', null, `场景没加载完：${info.errors.join('；')}`);

const dynamicIds = manifest.objects.filter((o) => ['pickup', 'push'].includes(o.interaction.type)).map((o) => o.id);
const readStates = (list) => page.evaluate((l) => l.map((id) => window.__scene.state?.(id)).filter(Boolean), list);
const atLoad = info.ready ? await readStates(dynamicIds) : [];

await page.waitForTimeout(1500);
await page.screenshot({ path: path.join(outDir, 'overview.png') });

// 帧率：静置 3 秒
await page.waitForTimeout(3000);
const idle = await page.evaluate(() => window.__scene.stats?.());

// 静置时会动的物体不能自己往下掉（穿过支撑面、碰撞体没贴住）
if (info.ready) {
  const afterIdle = await readStates(dynamicIds);
  for (const s of afterIdle) {
    const s0 = atLoad.find((x) => x.id === s.id);
    if (s0 && s.worldPosition[1] < s0.worldPosition[1] - 0.02) {
      error('physics', s.id, `静置 4 秒往下掉了 ${(s0.worldPosition[1] - s.worldPosition[1]).toFixed(3)} 米，检查碰撞体和支撑面`);
    }
  }
}

const ids = new Set(info.ids || []);
for (const name of info.unowned || []) error('unowned', name, '可见网格不属于任何清单物体');
for (const e of info.errors || []) error('page', null, e);
for (const w of info.warnings || []) warn('page', null, w);

const results = [];
if (info.ready) {
  for (const obj of manifest.objects) {
    if (!ids.has(obj.id)) {
      error('missing', obj.id, '页面里没有这个物体（GLB 里没有，或没带 userData.ix）');
      continue;
    }
    const before = await page.evaluate((id) => window.__scene.state(id), obj.id);
    await page.evaluate((id) => window.__scene.focus(id), obj.id);
    await page.waitForTimeout(300);
    const shots = [];
    const shot = async (n) => {
      const file = `${obj.id}_${n}.png`;
      await page.screenshot({ path: path.join(outDir, file) });
      shots.push(file);
    };
    await shot(0);

    // toggle 走一遍所有状态回到开头；hinge/slide 打开再关上；其他做一次
    const t = obj.interaction.type;
    const rounds = t === 'toggle' ? obj.interaction.states.length : ['hinge', 'slide'].includes(t) ? 2 : 1;
    const states = [];
    for (let i = 0; i < rounds; i++) {
      const errsBefore = consoleErrors.length;
      try {
        states.push(await page.evaluate((id) => window.__scene.interact(id), obj.id));
      } catch (e) {
        error('interact', obj.id, `触发交互时出错：${e.message}`);
        break;
      }
      await page.waitForTimeout(200);
      await shot(i + 1);
      if (consoleErrors.length > errsBefore) error('interact', obj.id, `交互后控制台报错：${consoleErrors.slice(errsBefore).join('；')}`);
    }

    // 有 spin/oscillate 的开关：每个状态都核对真的在转（或真的停了）
    const motionEffects = t === 'toggle' ? obj.interaction.effects.filter((e) => ['spin', 'oscillate'].includes(e.property)) : [];
    if (motionEffects.length) {
      const maxRamp = Math.max(...motionEffects.map((e) => e.ramp_s ?? 1));
      for (let i = 0; i < obj.interaction.states.length; i++) {
        const cur = await page.evaluate((id) => window.__scene.state(id), obj.id);
        const idx = obj.interaction.states.indexOf(cur.state);
        // 等加速或减速走完（慢机器上一帧最多推进 0.1 秒，所以按状态等，不按固定时间等）
        try {
          await page.waitForFunction(
            (id) => Object.values(window.__scene.state(id).motions || {}).every((m) => m && m.settled),
            obj.id, { timeout: Math.max(15000, maxRamp * 20000) },
          );
        } catch {
          error('motion', obj.id, `状态 ${cur.state} 下转动一直没稳定下来`);
        }
        const a = await page.evaluate((id) => window.__scene.state(id), obj.id);
        await page.waitForTimeout(400);
        const b = await page.evaluate((id) => window.__scene.state(id), obj.id);
        for (const e of motionEffects) {
          const want = e.values[idx];
          const ma = a.motions?.[e.target];
          const mb = b.motions?.[e.target];
          if (!ma || !mb) {
            error('motion', obj.id, `${e.target} 没有运动数据，目标不在 GLB 里或名字不对`);
            continue;
          }
          const key = e.property === 'spin' ? 'spinAngle' : 'oscAngle';
          // 很慢的转动（挂钟分针、时针）0.4 秒挪不到半度，改成看转速对不对
          const slow = e.property === 'spin' && want > 0 && want * 360 * 0.4 < 0.5;
          const moved = slow ? Math.abs(mb.spinSpeed - want) < want * 0.05 + 1e-6 : Math.abs(mb[key] - ma[key]) > 0.5;
          if (want > 0 && !moved) error('motion', obj.id, `状态 ${cur.state} 下 ${e.target} 应该在${e.property === 'spin' ? '转' : '摆'}，但没动`);
          if (want === 0 && moved) error('motion', obj.id, `状态 ${cur.state} 下 ${e.target} 应该停住，但还在动`);
        }
        if (i === 1) await shot(`motion_${cur.state}`);
        try {
          await page.evaluate((id) => window.__scene.interact(id), obj.id);
        } catch (e) {
          error('motion', obj.id, `切换档位时出错：${e.message}`);
          break;
        }
      }
    }

    // 拿起和推动以后物体不能掉出场景或穿到地下
    if (['pickup', 'push'].includes(t)) {
      const last = states.at(-1);
      if (last && before && last.worldPosition[1] < before.worldPosition[1] - 0.05) {
        error('physics', obj.id, `放下后比原来低了 ${(before.worldPosition[1] - last.worldPosition[1]).toFixed(3)} 米，可能穿过了支撑面`);
      }
    }
    if (['hinge', 'slide'].includes(t)) {
      const back = states.at(-1);
      if (back && before && Math.abs(back.value - before.value) > 1e-3) warn('state', obj.id, '打开再关上后没有回到原位');
    }
    results.push({ id: obj.id, type: t, before, states, screenshots: shots });
  }
}

const busy = info.ready ? await page.evaluate(() => window.__scene.stats?.()) : null;
if (info.ready) {
  info.realism = await page.evaluate(() => window.__scene.realism);
  for (const w of await page.evaluate(() => window.__scene.warnings || [])) if (!info.warnings.includes(w)) warn('page', null, w);
  await page.evaluate(() => window.__scene.focus && null);
  await page.screenshot({ path: path.join(outDir, 'overview_final.png') });
}
const targetFps = manifest.scene?.target?.fps ?? 60;
const gpuNote = /swiftshader|llvmpipe|software/i.test(info.renderer) ? '（软件渲染，帧率不代表真显卡）' : '';
if (idle && idle.fps < targetFps * 0.9) warn('fps', null, `静置帧率 ${idle.fps}，目标 ${targetFps}${gpuNote}`);
if (gpuNote && !quality) warn('fps', null, '这台机器是软件渲染，下次加 --quality low 跑交互验收，画面效果另外用 --quality high 截总览图看');

await browser.close();

const report = {
  url,
  renderer: info.renderer,
  realism: info.realism,
  viewport: `${width}x${height}`,
  idle_stats: idle,
  after_stats: busy,
  console_errors: consoleErrors,
  errors: items.filter((i) => i.level === 'error').length,
  warnings: items.filter((i) => i.level === 'warning').length,
  items,
  objects: results,
};
fs.writeFileSync(path.join(outDir, 'verify.json'), JSON.stringify(report, null, 2));

for (const i of items) console.log(`${i.level === 'error' ? '错误' : '警告'}[${i.kind}] ${i.object ?? '-'}: ${i.message}`);
console.log(
  `${report.errors ? '未通过' : '通过'}：${report.errors} 个错误，${report.warnings} 个警告；` +
    `测了 ${results.length}/${manifest.objects.length} 个物体；渲染器 ${info.renderer}；静置帧率 ${idle?.fps ?? '-'}${gpuNote}`,
);
console.log(
  `真实感：${info.realism?.backend ?? '-'} 后端，${info.realism?.quality ?? '-'} 档，效果 ${(info.realism?.effects || []).join('、') || '无'}，` +
    `光照贴图 ${info.realism?.lightmappedMeshes ?? 0} 个网格，光照探针${info.realism?.probes ? '已烘' : '没有'}`,
);
console.log(`截图和报告在 ${path.resolve(outDir)}`);
process.exit(report.errors ? 1 : 0);
