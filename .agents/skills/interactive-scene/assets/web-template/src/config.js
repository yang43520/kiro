// 每个项目只改这个文件。
export const config = {
  model: './public/scene.glb',
  manifest: './public/scene.manifest.json', // 只用来核对，运行时以 GLB 里的 userData.ix 为准

  // 环境光：有 HDRI 就用（.hdr），没有就用内置的 RoomEnvironment
  hdri: null,
  environmentIntensity: 1.0,
  showEnvironmentAsBackground: false,

  // 色调映射和 Blender 统一用 AgX；曝光对着 Blender 参考图调
  exposure: 1.0,

  // 烘焙的光照贴图：{ 物体 id: 贴图路径 }，用第二套 UV（uv1）
  lightmaps: {},
  lightmapIntensity: 1.0,

  // 相机：GLB 里有名为 cam_main 的相机就用它的位置，否则用下面的
  camera: {
    fov: 40,
    position: [1.6, 1.4, 1.8],
    target: [0, 0.8, 0],
    minDistance: 0.4,
    maxDistance: 4.0,
    maxPolarAngle: Math.PI * 0.49, // 不让相机钻到地板下面
  },

  // 交互
  animSeconds: 0.6,
  holdLift: 0.08, // 拿起时抬高多少米
  pushImpulse: 1.5, // 推的冲量 = 质量 × 这个系数

  // 解码器（压缩过的 GLB 需要）
  dracoPath: 'https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/libs/draco/gltf/',
  basisPath: 'https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/libs/basis/',
};
