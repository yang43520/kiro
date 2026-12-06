// 真实感：后期管线、光照探针、光照贴图、体积光、浮尘和热气。
// 全部用 three.js r187 自带的 WebGPU/TSL 模块（examples/webgpu_postprocessing_ssgi、_ao、_sss、_ssr、
// _bloom_emissive、_traa，webgpu_lightprobes，webgpu_volume_lighting_traa，webgpu_particles_soft），
// 浏览器没有 WebGPU 时 WebGPURenderer 自动退回 WebGL 2，同一套代码。
import * as THREE from 'three/webgpu';
import {
  pass, mrt, output, normalView, velocity, metalness, roughness, emissive, diffuseColor,
  vec2, vec3, vec4, float, uniform, sample, packNormalToRGB, unpackRGBToNormal, screenUV,
  screenCoordinate, interleavedGradientNoise, context, lights, range, time, sin, mix, uv, color, fract,
} from 'three/tsl';
import { ao } from 'three/addons/tsl/display/GTAONode.js';
import { ssgi } from 'three/addons/tsl/display/SSGINode.js';
import { ssr } from 'three/addons/tsl/display/SSRNode.js';
import { sss } from 'three/addons/tsl/display/SSSNode.js';
import { traa } from 'three/addons/tsl/display/TRAANode.js';
import { bloom } from 'three/addons/tsl/display/BloomNode.js';
import { smaa } from 'three/addons/tsl/display/SMAANode.js';
import { softParticles } from 'three/addons/tsl/utils/SoftParticles.js';
import { LightProbeGrid } from 'three/addons/lighting/LightProbeGrid.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';

// GLTFLoader 给的是 MeshStandardMaterial/MeshPhysicalMaterial。换成对应的节点材质，
// 后面才能按物体设置 lightsNode（光照贴图的静物不再吃光照探针，避免算两遍）。
export function convertMaterials(renderer, root) {
  const cache = new Map();
  const conv = (m) => {
    if (!cache.has(m)) cache.set(m, renderer.library.fromMaterial(m) || m);
    return cache.get(m);
  };
  root.traverse((n) => {
    if (n.isMesh) n.material = Array.isArray(n.material) ? n.material.map(conv) : conv(n.material);
  });
}

export function findSun(root, name) {
  let sun = name ? root.getObjectByName(name) : null;
  if (sun && !sun.isDirectionalLight) sun = sun.children.find((c) => c.isDirectionalLight) || null;
  if (!sun) root.traverse((n) => { if (!sun && n.isDirectionalLight) sun = n; });
  return sun;
}

// 太阳阴影：正交阴影相机罩住整个场景，软一点
export function setupShadows(root, sun, cfg) {
  root.traverse((n) => {
    if (n.isMesh) { n.castShadow = true; n.receiveShadow = true; }
    if (n.isSpotLight || n.isPointLight) { n.castShadow = cfg.localLightShadows; n.shadow.mapSize.setScalar(1024); n.shadow.bias = -0.0005; }
  });
  if (!sun) return;
  sun.castShadow = true;
  sun.shadow.mapSize.setScalar(cfg.sunShadowMapSize);
  sun.shadow.bias = -0.0003;
  sun.shadow.normalBias = 0.02;
  sun.shadow.radius = cfg.sunShadowSoftness;
  const box = new THREE.Box3().setFromObject(root);
  const size = box.getSize(new THREE.Vector3()).length();
  const cam = sun.shadow.camera;
  cam.left = cam.bottom = -size / 2;
  cam.right = cam.top = size / 2;
  cam.near = 0.1;
  cam.far = size * 3;
  // 让阴影相机对准场景中心
  const center = box.getCenter(new THREE.Vector3());
  const dir = new THREE.Vector3();
  sun.getWorldDirection(dir);
  if (sun.target.parent == null) sun.parent.add(sun.target);
  sun.target.position.copy(sun.parent.worldToLocal(center.clone()));
  cam.updateProjectionMatrix();
}

// 后期管线。quality：
//   ultra  SSGI（屏幕空间全局光照加 AO）+ SSR（光滑表面的反射）+ 太阳接触阴影 + 自发光辉光 + TRAA
//   high   GTAO（只压暗环境光那一项）+ 太阳接触阴影 + 自发光辉光 + TRAA
//   low    不做后期，只用渲染器自带的抗锯齿（手机）
export function createPipeline(renderer, scene, camera, sun, cfg) {
  const pipeline = new THREE.RenderPipeline(renderer);
  const quality = cfg.quality;
  const info = { quality, effects: [] };
  if (quality === 'low') {
    pipeline.outputNode = pass(scene, camera);
    return { pipeline, info, depthNode: null };
  }

  // 预渲染：只画不透明物体，拿深度、法线、速度、金属度和粗糙度
  const prePass = pass(scene, camera);
  prePass.name = 'Pre-Pass';
  prePass.transparent = false;
  prePass.setMRT(mrt({ output: packNormalToRGB(normalView), velocity, metalrough: vec2(metalness, roughness) }));
  prePass.getTexture('output').type = THREE.UnsignedByteType;
  prePass.getTexture('metalrough').type = THREE.UnsignedByteType;
  const depth = prePass.getTextureNode('depth');
  const vel = prePass.getTextureNode('velocity');
  const metalRough = prePass.getTextureNode('metalrough');
  const normal = sample((u) => unpackRGBToNormal(prePass.getTextureNode('output').sample(u)));

  const scenePass = pass(scene, camera);
  const sceneMrt = { output, emissive };
  if (quality === 'ultra') sceneMrt.diffuseColor = diffuseColor;
  scenePass.setMRT(mrt(sceneMrt));
  if (quality === 'ultra') scenePass.getTexture('diffuseColor').type = THREE.UnsignedByteType;

  // 渲染场景时的上下文：AO 只压暗间接光，接触阴影只乘到太阳的阴影上
  const ctx = {};
  if (quality === 'high' && cfg.ao.enabled) {
    const aoPass = ao(depth, normal, camera);
    aoPass.radius.value = cfg.ao.radius;
    aoPass.thickness.value = cfg.ao.thickness;
    aoPass.samples.value = cfg.ao.samples;
    aoPass.useTemporalFiltering = true;
    const aoNode = aoPass.getTextureNode().sample(screenUV).r;
    ctx.getAO = (inputNode, { material }) => {
      if (material.transparent === true) return inputNode;
      return inputNode !== null ? inputNode.mul(aoNode) : aoNode;
    };
    info.effects.push('GTAO');
  }
  if (sun && cfg.contactShadows.enabled) {
    const sssPass = sss(depth, camera, sun);
    sssPass.maxDistance.value = cfg.contactShadows.maxDistance;
    sssPass.thickness.value = cfg.contactShadows.thickness;
    sssPass.useTemporalFiltering = true;
    const sssNode = sssPass.getTextureNode().sample(screenUV).r;
    ctx.getShadow = ({ light, shadowColorNode }) => (light === sun ? shadowColorNode.mul(sssNode) : shadowColorNode);
    info.effects.push('contact-shadows');
  }
  if (Object.keys(ctx).length) scenePass.contextNode = context(null, ctx);

  const color = scenePass.getTextureNode('output');
  let composite = color;

  if (quality === 'ultra' && cfg.ssgi.enabled) {
    const giPass = ssgi(color, depth, normal, camera);
    giPass.sliceCount.value = cfg.ssgi.sliceCount;
    giPass.stepCount.value = cfg.ssgi.stepCount;
    giPass.radius.value = cfg.ssgi.radius;
    giPass.giIntensity.value = cfg.ssgi.giIntensity;
    const aoN = giPass.getAONode();
    const giN = giPass.getGINode();
    composite = vec4(color.rgb.mul(aoN).add(scenePass.getTextureNode('diffuseColor').rgb.mul(giN.rgb)), color.a);
    info.effects.push('SSGI');
  }
  if (quality === 'ultra' && cfg.ssr.enabled) {
    const ssrPass = ssr(color, depth, normal, { metalnessNode: metalRough.r, roughnessNode: metalRough.g });
    ssrPass.maxDistance.value = cfg.ssr.maxDistance;
    ssrPass.thickness.value = cfg.ssr.thickness;
    ssrPass.quality.value = cfg.ssr.quality;
    composite = vec4(composite.rgb.add(ssrPass.rgb.mul(cfg.ssr.intensity)), 1);
    info.effects.push('SSR');
  }
  if (cfg.bloom.enabled) {
    // 只让自发光的东西（灯管、灯泡、电视屏幕）出辉光，阈值以上才发光
    const bloomPass = bloom(scenePass.getTextureNode('emissive'), cfg.bloom.strength, cfg.bloom.radius, cfg.bloom.threshold);
    composite = vec4(composite.rgb.add(bloomPass.rgb), 1);
    info.effects.push('emissive-bloom');
  }
  pipeline.outputNode = cfg.traa ? traa(composite, depth, vel, camera) : smaa(composite);
  info.effects.push(cfg.traa ? 'TRAA' : 'SMAA');
  return { pipeline, info, depthNode: depth };
}

// 光照贴图：Blender 里 bake_lightmaps.py 烘的 HDR，按网格名对上，用第二套 UV。
// 贴图里存的是天光和反弹光的辐照度（已经乘过 π），太阳直射由实时方向光负责。
export async function applyLightmaps(root, cfg, warn) {
  const baked = new Set();
  if (!cfg.manifest) return baked;
  let list;
  try {
    list = await (await fetch(cfg.manifest)).json();
  } catch {
    warn(`光照贴图清单 ${cfg.manifest} 读不到，跳过光照贴图`);
    return baked;
  }
  const base = cfg.manifest.replace(/[^/]*$/, '');
  const loader = new HDRLoader();
  for (const [name, file] of Object.entries(list.maps || {})) {
    const node = root.getObjectByName(name);
    if (!node) { warn(`光照贴图对应的网格 ${name} 不在 GLB 里`); continue; }
    const tex = await loader.loadAsync(base + file);
    tex.channel = 1;
    tex.flipY = false;
    tex.colorSpace = THREE.LinearSRGBColorSpace;
    // 有子物体的节点压缩后网格在一个子节点上；跳过碰撞体、清单物体和自己有贴图的子网格
    const meshes = node.isMesh
      ? [node]
      : node.children.filter((c) => c.isMesh && !c.name.endsWith('_col') && !c.userData?.ix && (c.name === name || !list.maps[c.name]));
    for (const mesh of meshes) {
      if (!mesh.geometry.attributes.uv1) { warn(`${name} 没有第二套 UV，光照贴图贴不上（压缩时别删 TEXCOORD_1）`); continue; }
      // 每个网格一份材质，光照贴图不能共用
      mesh.material = [].concat(mesh.material).map((m) => {
        const c = m.clone();
        c.lightMap = tex;
        c.lightMapIntensity = cfg.intensity;
        c.envMapIntensity = cfg.envIntensityOnBaked;
        return c;
      });
      if (mesh.material.length === 1) mesh.material = mesh.material[0];
      baked.add(mesh);
    }
  }
  return baked;
}

// 光照探针网格：照亮会动的东西（抽屉、拿起的杯子、推走的凳子），让它们和烘焙过的静物亮度对得上
export class Probes {
  constructor(renderer, scene, cfg, bakedMeshes) {
    this.renderer = renderer;
    this.scene = scene;
    this.cfg = cfg;
    this.baked = bakedMeshes;
    this.grid = null;
    this.pending = null;
  }

  bake() {
    const { size, center, probes, cubemapSize, bounces } = this.cfg;
    if (this.grid) { this.scene.remove(this.grid); this.grid.dispose(); }
    const grid = new LightProbeGrid(size[0], size[1], size[2], probes[0], probes[1], probes[2]);
    grid.position.fromArray(center);
    grid.bake(this.renderer, this.scene, { cubemapSize, near: 0.02, far: Math.max(...size) * 2, bounces });
    this.scene.add(grid);
    this.grid = grid;
    // 光照贴图的静物不吃探针：给它们一个不含探针的灯光列表
    const others = [];
    this.scene.traverse((n) => { if (n.isLight && !n.isLightProbeGrid && n !== grid) others.push(n); });
    const lightsNode = lights(others);
    for (const mesh of this.baked) for (const m of [].concat(mesh.material)) { m.lightsNode = lightsNode; m.needsUpdate = true; }
  }

  // 开关灯以后重新烘（合并 0.3 秒内的多次开关）
  rebakeSoon() {
    if (!this.cfg.rebakeOnLightToggle) return;
    clearTimeout(this.pending);
    this.pending = setTimeout(() => this.bake(), 300);
  }
}

// 体积光：太阳光柱。一个盒子罩住光柱经过的空间，VolumeNodeMaterial 按灯光和阴影做散射
export function createSunVolume(scene, cfg, depthNode) {
  const mat = new THREE.VolumeNodeMaterial();
  mat.steps = cfg.steps;
  mat.transparent = true;
  mat.blending = THREE.AdditiveBlending;
  const jitter = uniform(0);
  mat.offsetNode = fract(interleavedGradientNoise(screenCoordinate).add(jitter));
  const density = uniform(cfg.density);
  mat.scatteringNode = () => density;
  if (depthNode) mat.depthNode = depthNode.sample(screenUV);
  const box = new THREE.Mesh(new THREE.BoxGeometry(...cfg.size), mat);
  box.position.fromArray(cfg.center);
  box.receiveShadow = true;
  box.castShadow = false;
  box.renderOrder = 10;
  box.name = '__sun_volume';
  scene.add(box);
  return { mesh: box, update: () => { jitter.value = (jitter.value + 0.618034) % 1; } };
}

// 浮尘：光柱盒子里慢慢往上飘的小颗粒，边缘淡出
export function createDust(scene, cfg) {
  const min = new THREE.Vector3(...cfg.center).sub(new THREE.Vector3(...cfg.size).multiplyScalar(0.5));
  const size = new THREE.Vector3(...cfg.size);
  const base = range(min, min.clone().add(size));
  const phase = range(0, 100);
  const t = time.mul(cfg.speed);
  const y = base.y.sub(min.y).add(t).mod(size.y).add(min.y);
  const x = base.x.add(sin(time.mul(0.4).add(phase)).mul(cfg.drift));
  const z = base.z.add(sin(time.mul(0.3).add(phase.mul(1.7))).mul(cfg.drift));
  const pos = vec3(x, y, z);
  const rel = pos.sub(vec3(...cfg.center)).div(vec3(size.x, size.y, size.z).mul(0.5)).abs();
  const edge = float(1).sub(rel.x.max(rel.y).max(rel.z).smoothstep(0.7, 1));
  const disc = float(1).sub(uv().sub(0.5).length().mul(2).smoothstep(0.2, 1));
  const twinkle = sin(time.mul(1.3).add(phase.mul(3))).mul(0.3).add(0.7);
  const mat = new THREE.SpriteNodeMaterial();
  mat.positionNode = pos;
  mat.scaleNode = range(cfg.sizeRange[0], cfg.sizeRange[1]);
  mat.colorNode = color(new THREE.Color(...cfg.color));
  mat.opacityNode = disc.mul(edge).mul(twinkle).mul(cfg.opacity);
  mat.transparent = true;
  mat.depthWrite = false;
  mat.blending = THREE.AdditiveBlending;
  const sprite = new THREE.Sprite(mat);
  sprite.count = cfg.count;
  sprite.frustumCulled = false;
  sprite.name = '__dust';
  scene.add(sprite);
  return sprite;
}

// 热气、烟：挂在某个物体上的软粒子（杯子拿起来，热气跟着走）
export function createEmitter(root, cfg, warn) {
  const parent = root.getObjectByName(cfg.attach);
  if (!parent) { warn(`粒子要挂的物体 ${cfg.attach} 不在 GLB 里`); return null; }
  const lifeRange = range(0.4, 1);
  const life = time.mul(cfg.speed).add(range(0, 10)).mul(lifeRange).mod(1);
  const swirl = range(0, 6.28);
  const spread = float(cfg.spread).mul(life.add(0.2));
  const pos = vec3(
    sin(swirl.add(time.mul(0.7))).mul(spread),
    life.mul(cfg.height),
    sin(swirl.mul(1.3).add(time.mul(0.5))).mul(spread),
  ).add(vec3(...cfg.offset));
  const fade = life.smoothstep(0, 0.2).mul(float(1).sub(life.smoothstep(0.6, 1)));
  const disc = float(1).sub(uv().sub(0.5).length().mul(2).smoothstep(0, 1));
  const mat = new THREE.SpriteNodeMaterial();
  mat.positionNode = pos;
  mat.scaleNode = mix(float(cfg.sizeRange[0]), float(cfg.sizeRange[1]), life);
  mat.colorNode = color(new THREE.Color(...cfg.color));
  const baseOpacity = disc.mul(fade).mul(cfg.opacity);
  mat.opacityNode = softParticles({ opacity: baseOpacity, distance: cfg.softDistance, contrast: 2 });
  mat.transparent = true;
  mat.depthWrite = false;
  const sprite = new THREE.Sprite(mat);
  sprite.count = cfg.count;
  sprite.frustumCulled = false;
  sprite.name = `__emitter_${cfg.attach}`;
  parent.add(sprite);
  return sprite;
}
