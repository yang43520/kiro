import * as THREE from 'three/webgpu';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

import { config, deepMerge } from './config.js';
import { Registry } from './registry.js';
import { Physics } from './physics.js';
import { Interactions, wait } from './interactions.js';
import {
  convertMaterials, findSun, setupShadows, createPipeline, applyLightmaps, Probes,
  createSunVolume, createDust, createEmitter,
} from './realism.js';

// 调试和自动验收接口，verify_page.mjs 通过它驱动页面
const api = (window.__scene = { ready: false, errors: [], warnings: [], unowned: [], ids: [] });
window.addEventListener('error', (e) => api.errors.push(String(e.message)));
window.addEventListener('unhandledrejection', (e) => api.errors.push(String(e.reason)));
const warn = (m) => { api.warnings.push(m); console.warn(m); };

async function loadOverrides() {
  try {
    const res = await fetch(config.overrides);
    if (res.ok) deepMerge(config, await res.json());
  } catch {
    // 没有覆盖文件就用默认值
  }
}

async function setupEnvironment(renderer, scene) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  if (config.hdri) {
    const hdr = await new HDRLoader().loadAsync(config.hdri);
    hdr.mapping = THREE.EquirectangularReflectionMapping;
    scene.environment = hdr;
    if (config.showEnvironmentAsBackground) scene.background = hdr;
  } else {
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  }
  scene.environmentIntensity = config.environmentIntensity;
}

async function loadModel(renderer) {
  const draco = new DRACOLoader().setDecoderPath(config.dracoPath);
  const ktx2 = new KTX2Loader().setTranscoderPath(config.basisPath).detectSupport(renderer);
  const loader = new GLTFLoader().setDRACOLoader(draco).setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder);
  return loader.loadAsync(config.model);
}

function setupCamera(gltf, camera, controls) {
  const cam = gltf.cameras.find((c) => c.name === 'cam_main' || c.parent?.name === 'cam_main');
  if (cam) {
    cam.updateWorldMatrix(true, false);
    cam.getWorldPosition(camera.position);
    const dir = new THREE.Vector3();
    cam.getWorldDirection(dir);
    controls.target.copy(camera.position).addScaledVector(dir, 1.5);
    if (cam.isPerspectiveCamera) camera.fov = cam.fov;
  } else {
    camera.position.fromArray(config.camera.position);
    controls.target.fromArray(config.camera.target);
  }
  camera.updateProjectionMatrix();
  controls.update();
}

function autoProbeVolume(root, cfg) {
  const box = new THREE.Box3().setFromObject(root);
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  return {
    ...cfg,
    size: cfg.size || size.toArray(),
    center: cfg.center || center.toArray(),
    probes: cfg.probes || size.toArray().map((s) => Math.min(8, Math.max(2, Math.ceil(s / 0.6)))),
  };
}

let fpsFrames = 0;
let fpsStart = performance.now();
let fps = 0;

async function main() {
  await loadOverrides();
  const rc = config.realism;
  // 地址后面加 ?quality=low|high|ultra 可以临时换画质档位（验收脚本用）
  const q = new URLSearchParams(location.search).get('quality');
  if (['low', 'high', 'ultra'].includes(q)) rc.quality = q;

  const renderer = new THREE.WebGPURenderer({ antialias: rc.quality === 'low', powerPreference: 'high-performance' });
  await renderer.init();
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, config.maxPixelRatio));
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.toneMapping = THREE.AgXToneMapping; // 和 Blender 的 AgX 统一
  renderer.toneMappingExposure = config.exposure;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  document.body.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(config.camera.fov, window.innerWidth / window.innerHeight, 0.01, 200);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.minDistance = config.camera.minDistance;
  controls.maxDistance = config.camera.maxDistance;
  controls.maxPolarAngle = config.camera.maxPolarAngle;

  await setupEnvironment(renderer, scene);
  const gltf = await loadModel(renderer);
  convertMaterials(renderer, gltf.scene); // 要在 Registry 复制开关材质之前
  scene.add(gltf.scene);
  setupCamera(gltf, camera, controls);
  // 环境循环动画（窗帘轻摆、树叶、晾的衣服）：Blender 里做成形态键或骨骼动画，导出成 glTF 动画，这里全部循环播放。
  // 只能放在不在清单里的子网格上，清单物体的动作归交互管。
  const mixer = gltf.animations.length ? new THREE.AnimationMixer(gltf.scene) : null;
  for (const clip of gltf.animations) mixer.clipAction(clip).setLoop(THREE.LoopRepeat, Infinity).play();
  const sun = findSun(gltf.scene, rc.sunName);
  if (!sun) warn('场景里没有方向光（太阳），接触阴影和体积光不会生效');
  setupShadows(gltf.scene, sun, rc);

  const bakedMeshes = await applyLightmaps(gltf.scene, rc.lightmaps, warn);
  const registry = new Registry(gltf.scene);
  let physics = null;
  try {
    physics = await Physics.create(registry, config.physics.gravity);
  } catch (e) {
    api.errors.push(`物理初始化失败：${e.message}`);
  }
  const interactions = new Interactions({ camera, dom: renderer.domElement, registry, physics, config });

  const { pipeline, info, depthNode } = createPipeline(renderer, scene, camera, sun, rc);
  const volume = rc.sunVolume.enabled && rc.quality !== 'low' ? createSunVolume(scene, rc.sunVolume, depthNode) : null;
  if (volume) info.effects.push('sun-volume');
  if (rc.dust.enabled) { createDust(scene, rc.dust); info.effects.push('dust'); }
  for (const em of rc.emitters || []) if (createEmitter(gltf.scene, em, warn)) info.effects.push(`emitter:${em.attach}`);

  let probes = null;
  if (rc.probes.enabled) {
    probes = new Probes(renderer, scene, autoProbeVolume(gltf.scene, rc.probes), bakedMeshes);
    registry.onLightToggle = () => probes.rebakeSoon();
  }

  Object.assign(api, {
    ids: [...registry.entries.keys()],
    unowned: registry.unowned,
    errors: api.errors.concat(registry.errors),
    realism: {
      ...info,
      backend: renderer.backend?.isWebGPUBackend ? 'WebGPU' : 'WebGL2',
      lightmappedMeshes: bakedMeshes.size,
      ambientClips: gltf.animations.map((c) => c.name),
      probes: false,
    },
    bodies() {
      if (!physics) return [];
      return [...physics.bodies.values()].map(({ body, entry, dynamic }) => ({
        id: entry.id,
        dynamic,
        colliders: body.numColliders(),
        translation: Object.values(body.translation()).map((n) => Number(n.toFixed(3))),
      }));
    },
    // 对某个物体做一次标准动作；pickup 会拿起、平移 10 厘米、放下
    async interact(id) {
      const entry = registry.entries.get(id);
      if (!entry) throw new Error(`没有物体 ${id}`);
      await interactions.interact(entry);
      if (entry.type === 'pickup' && entry.held) {
        const p = new THREE.Vector3();
        entry.object.getWorldPosition(p);
        physics.moveHeld(id, p.add(new THREE.Vector3(0.1, interactions.config.holdLift, 0)));
        await wait(400);
        await interactions.release(entry);
      }
      return registry.snapshot(entry);
    },
    state(id) {
      const entry = registry.entries.get(id);
      return entry ? registry.snapshot(entry) : null;
    },
    stats() {
      return {
        fps,
        drawCalls: renderer.info.render.drawCalls,
        triangles: renderer.info.render.triangles,
        textures: renderer.info.memory.textures,
        geometries: renderer.info.memory.geometries,
      };
    },
    focus(id, distance = 0.8) {
      const entry = registry.entries.get(id);
      if (!entry) return false;
      const box = new THREE.Box3().setFromObject(entry.object);
      const c = box.getCenter(new THREE.Vector3());
      const dir = camera.position.clone().sub(controls.target).normalize();
      controls.target.copy(c);
      camera.position.copy(c).addScaledVector(dir, Math.max(distance, box.getSize(new THREE.Vector3()).length() * 1.5));
      controls.update();
      return true;
    },
    bakeProbes() {
      probes?.bake();
      api.realism.probes = Boolean(probes);
    },
  });

  document.getElementById('loading').remove();
  const timer = new THREE.Timer();
  timer.connect(document);
  let frame = 0;
  renderer.setAnimationLoop((timestamp) => {
    timer.update(timestamp);
    const dt = Math.min(timer.getDelta(), 0.1);
    interactions.update(dt);
    mixer?.update(dt);
    physics?.step(dt);
    controls.update();
    volume?.update();
    pipeline.render();
    // 第二帧再烘探针：这时阴影贴图和光照贴图都已经就位
    if (++frame === 2 && probes) {
      try {
        api.bakeProbes();
      } catch (e) {
        warn(`光照探针烘焙失败，会动的物体只用环境光：${e.message}`);
      }
    }
    fpsFrames += 1;
    const now = performance.now();
    if (now - fpsStart >= 1000) {
      fps = Math.round((fpsFrames * 1000) / (now - fpsStart));
      fpsFrames = 0;
      fpsStart = now;
    }
  });

  window.addEventListener('resize', () => {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  });
  api.ready = true;
}

main().catch((e) => {
  api.errors.push(String(e?.stack || e));
  const el = document.getElementById('loading');
  if (el) el.textContent = `加载失败：${e.message}`;
});
