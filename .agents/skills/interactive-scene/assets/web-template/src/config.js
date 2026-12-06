// 默认设置。每个项目不改这个文件，在 public/scene.config.json 里写要覆盖的字段（深度合并）。
export const config = {
  model: './public/scene.glb',
  manifest: './public/scene.manifest.json', // 只用来核对，运行时以 GLB 里的 userData.ix 为准
  overrides: './public/scene.config.json',

  // 环境光：有 HDRI 就用（.hdr），没有就用内置的 RoomEnvironment（只适合测试）
  hdri: null,
  environmentIntensity: 1.0,
  showEnvironmentAsBackground: false,

  // 色调映射和 Blender 统一用 AgX；曝光对着 Blender 参考图调
  exposure: 1.0,
  maxPixelRatio: 1.5, // 后期按像素算，台式机 1.5 够清楚

  // 相机：GLB 里有名为 cam_main 的相机就用它的位置，否则用下面的
  camera: {
    fov: 40,
    position: [1.6, 1.4, 1.8],
    target: [0, 0.8, 0],
    minDistance: 0.4,
    maxDistance: 4.0,
    maxPolarAngle: Math.PI * 0.49,
  },

  // 物理：重力是 three.js 坐标（Y 朝上）。地球 [0, -9.81, 0]，月球 [0, -1.62, 0]，火星 [0, -3.71, 0]
  physics: { gravity: [0, -9.81, 0] },

  // 交互
  animSeconds: 0.6,
  holdLift: 0.08,
  pushImpulse: 1.5,

  realism: {
    // ultra：SSGI + SSR + 接触阴影 + 辉光 + TRAA（台式机独显）
    // high：GTAO + 接触阴影 + 辉光 + TRAA（默认）
    // low：不做后期（手机）
    quality: 'high',
    sunName: null, // 太阳的 Blender 物体名；不写就用场景里第一盏方向光
    sunShadowMapSize: 4096,
    sunShadowSoftness: 3,
    localLightShadows: false, // 台灯、日光灯这些点光要不要投影，开了更真但更慢
    ao: { enabled: true, radius: 0.25, thickness: 1, samples: 16 },
    contactShadows: { enabled: true, maxDistance: 0.1, thickness: 0.01 },
    ssgi: { enabled: true, sliceCount: 2, stepCount: 8, radius: 4, giIntensity: 6 },
    ssr: { enabled: true, maxDistance: 2, thickness: 0.02, quality: 0.5, intensity: 1 },
    bloom: { enabled: true, strength: 0.6, radius: 0.4, threshold: 0.8 },
    traa: true,

    // 光照贴图：scripts/blender/bake_lightmaps.py 生成的 lightmaps.json
    lightmaps: { manifest: null, intensity: 1, envIntensityOnBaked: 0.4 },

    // 光照探针网格：给会动的物体补间接光。size、center、probes 不写就按场景包围盒自动算
    probes: { enabled: true, size: null, center: null, probes: null, cubemapSize: 32, bounces: 1, rebakeOnLightToggle: true },

    // 体积光（太阳光柱）：center、size 是光柱经过的一个盒子（three.js 坐标，Y 朝上，米）
    sunVolume: { enabled: false, center: [0, 1, 0], size: [1, 1, 1], density: 0.08, steps: 16 },

    // 浮尘：一般和光柱用同一个盒子
    dust: { enabled: false, center: [0, 1, 0], size: [1, 1, 1], count: 400, sizeRange: [0.0015, 0.004], speed: 0.01, drift: 0.03, opacity: 0.6, color: [1, 0.85, 0.6] },

    // 热气、烟：挂在物体上，offset 是物体局部坐标（Y 朝上）
    emitters: [
      // { attach: 'enamel_mug', offset: [0, 0.09, 0], count: 24, height: 0.15, spread: 0.015, sizeRange: [0.02, 0.07], speed: 0.25, opacity: 0.12, softDistance: 0.05, color: [1, 1, 1] },
    ],
  },

  // 解码器（压缩过的 GLB 需要）
  dracoPath: 'https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/libs/draco/gltf/',
  basisPath: 'https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/libs/basis/',
};

export function deepMerge(target, source) {
  for (const [k, v] of Object.entries(source || {})) {
    if (v && typeof v === 'object' && !Array.isArray(v) && target[k] && typeof target[k] === 'object' && !Array.isArray(target[k])) {
      deepMerge(target[k], v);
    } else {
      target[k] = v;
    }
  }
  return target;
}
