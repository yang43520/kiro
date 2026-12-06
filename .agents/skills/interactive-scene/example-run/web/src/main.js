import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

import { config } from './config.js';
import { Registry } from './registry.js';
import { Physics } from './physics.js';
import { Interactions, wait } from './interactions.js';

// 调试和自动验收接口，verify_page.mjs 通过它驱动页面
const api = (window.__scene = { ready: false, errors: [], unowned: [], ids: [] });
window.addEventListener('error', (e) => api.errors.push(String(e.message)));
window.addEventListener('unhandledrejection', (e) => api.errors.push(String(e.reason)));

const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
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

async function setupEnvironment() {
  const pmrem = new THREE.PMREMGenerator(renderer);
  let envTexture;
  if (config.hdri) {
    const hdr = await new HDRLoader().loadAsync(config.hdri);
    hdr.mapping = THREE.EquirectangularReflectionMapping;
    envTexture = pmrem.fromEquirectangular(hdr).texture;
    if (config.showEnvironmentAsBackground) scene.background = hdr;
  } else {
    envTexture = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  }
  scene.environment = envTexture;
  scene.environmentIntensity = config.environmentIntensity;
}

async function loadModel() {
  const draco = new DRACOLoader().setDecoderPath(config.dracoPath);
  const ktx2 = new KTX2Loader().setTranscoderPath(config.basisPath).detectSupport(renderer);
  const loader = new GLTFLoader().setDRACOLoader(draco).setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder);
  return loader.loadAsync(config.model);
}

function setupCamera(gltf) {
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

async function applyLightmaps(registry) {
  const loader = new THREE.TextureLoader();
  for (const [id, url] of Object.entries(config.lightmaps)) {
    const entry = registry.entries.get(id);
    if (!entry) {
      api.errors.push(`光照贴图对应的物体 ${id} 不存在`);
      continue;
    }
    const tex = await loader.loadAsync(url);
    tex.channel = 1; // 第二套 UV
    tex.flipY = false;
    tex.colorSpace = THREE.LinearSRGBColorSpace;
    entry.object.traverse((n) => {
      if (!n.isMesh) return;
      for (const m of [].concat(n.material)) {
        m.lightMap = tex;
        m.lightMapIntensity = config.lightmapIntensity;
        m.needsUpdate = true;
      }
    });
  }
}

function setupLights(root) {
  root.traverse((n) => {
    if (n.isDirectionalLight || n.isSpotLight) {
      n.castShadow = true;
      n.shadow.mapSize.set(2048, 2048);
      n.shadow.bias = -0.0002;
      n.shadow.normalBias = 0.02;
    }
  });
}

let fpsFrames = 0;
let fpsStart = performance.now();
let fps = 0;

async function main() {
  await setupEnvironment();
  const gltf = await loadModel();
  scene.add(gltf.scene);
  setupLights(gltf.scene);
  setupCamera(gltf);

  const registry = new Registry(gltf.scene);
  await applyLightmaps(registry);
  let physics = null;
  try {
    physics = await Physics.create(registry);
  } catch (e) {
    api.errors.push(`物理初始化失败：${e.message}`);
  }
  const interactions = new Interactions({ camera, dom: renderer.domElement, registry, physics, config });

  Object.assign(api, {
    ids: [...registry.entries.keys()],
    unowned: registry.unowned,
    // 物理刚体一览，排查东西掉下去、飞出去时用
    bodies() {
      if (!physics) return [];
      return [...physics.bodies.values()].map(({ body, entry, dynamic }) => ({
        id: entry.id,
        dynamic,
        colliders: body.numColliders(),
        translation: Object.values(body.translation()).map((n) => Number(n.toFixed(3))),
      }));
    },
    errors: api.errors.concat(registry.errors),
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
        drawCalls: renderer.info.render.calls,
        triangles: renderer.info.render.triangles,
        textures: renderer.info.memory.textures,
        geometries: renderer.info.memory.geometries,
      };
    },
    // 截图前把镜头对准某个物体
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
  });

  document.getElementById('loading').remove();
  const timer = new THREE.Timer();
  timer.connect(document);
  renderer.setAnimationLoop((timestamp) => {
    timer.update(timestamp);
    const dt = Math.min(timer.getDelta(), 0.1);
    interactions.update(dt);
    physics?.step(dt);
    controls.update();
    renderer.render(scene, camera);

    fpsFrames += 1;
    const now = performance.now();
    if (now - fpsStart >= 1000) {
      fps = Math.round((fpsFrames * 1000) / (now - fpsStart));
      fpsFrames = 0;
      fpsStart = now;
    }
  });
  api.ready = true;
}

window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});

main().catch((e) => {
  api.errors.push(String(e?.stack || e));
  document.getElementById('loading').textContent = `加载失败：${e.message}`;
});
