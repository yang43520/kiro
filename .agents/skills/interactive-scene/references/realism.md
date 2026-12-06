# 真实感：光线、材质、粒子、后期（0.3）

网页版要尽量接近 Blender 参考图。做法是"Blender 能离线算的都离线算好，算不了的交给 three.js r187 自带的实时效果"。下面每一项都写了出处，改模板之前先看出处里的例子。

## 一、分工总表

| 画面里的东西 | 离线（Blender） | 实时（网页） | 出处 |
|---|---|---|---|
| 天光照在静物上、墙角和缝里的暗、颜色互相染（全局光照） | `bake_lightmaps.py` 用 Cycles 烘光照贴图 | 贴第二套 UV 的 `lightMap` | [The Lightmapper](https://github.com/Naxela/The_Lightmapper)（Blender 光照贴图插件，思路相同），[0beqz/lightmap_interior_test](https://github.com/0beqz/lightmap_interior_test)（Blender 烘焙加 three.js 的室内示例） |
| 太阳直射和它的影子 | 不烘 | 实时方向光，4096 阴影贴图加软化，跟着窗扇、抽屉动 | three.js `webgpu_shadowmap` |
| 太阳的反弹光 | 烘进光照贴图（单独一次，只烘间接） | — | 同上 |
| 会动的东西（抽屉、拿起的杯子、推走的凳子）受的间接光 | — | 光照探针网格 `LightProbeGrid`，加载后在网页里烘一次，开关灯后重烘 | three.js `webgpu_lightprobes` |
| 物体贴着桌面、墙角的接触阴影 | 静物的已经在光照贴图里 | 屏幕空间阴影 `sss()`，只乘到太阳的阴影上 | three.js `webgpu_postprocessing_sss` |
| 环境光遮蔽 | 静物的在光照贴图里 | high 档 GTAO `ao()`，只压暗间接光那一项；ultra 档 SSGI `ssgi()` 同时给 AO 和一次反弹 | three.js `webgpu_postprocessing_ao`、`webgpu_postprocessing_ssgi`；[N8AO](https://github.com/N8python/n8ao)（WebGL 版的同类做法） |
| 亮漆、水磨石、玻璃上的反射 | — | 环境贴图（HDRI）加 ultra 档 SSR `ssr()`，按粗糙度只在光滑表面上生效 | three.js `webgpu_postprocessing_ssr` |
| 灯管、灯泡、屏幕的光晕 | — | 只对自发光做辉光（MRT 的 emissive 通道进 `bloom()`），阈值以上才亮 | three.js `webgpu_postprocessing_bloom_emissive` |
| 光柱 | — | 体积材质 `VolumeNodeMaterial` 的盒子，按灯光和阴影散射，窗棂的影子会出现在光柱里 | three.js `webgpu_volume_lighting_traa` |
| 光柱里的浮尘 | — | 实例化的 `SpriteNodeMaterial`，在光柱盒子里慢慢往上飘，边缘淡出 | three.js `webgpu_particles_soft` |
| 热气、烟 | — | 软粒子 `softParticles()`，挂在物体上跟着走，碰到桌面不出硬边 | three.js `webgpu_particles_soft`；更复杂的特效可以用 [three.quarks](https://github.com/Alchemist0823/three.quarks) |
| 抗锯齿和去闪烁 | — | TRAA `traa()`（时间抗锯齿，也让 AO、接触阴影、体积光的噪点收敛） | three.js `webgpu_postprocessing_traa` |
| 色调 | AgX | `AgXToneMapping`，曝光对着参考图调 | — |

渲染器是 `WebGPURenderer`：浏览器支持 WebGPU 就用 WebGPU，不支持自动退回 WebGL 2，同一套代码。所有效果都在 `assets/web-template/src/realism.js`。

## 二、画质档位

| 档位 | 效果 | 用在 |
|---|---|---|
| `ultra` | SSGI + SSR + 接触阴影 + 自发光辉光 + TRAA + 体积光 + 粒子 | 台式机独显，最接近参考图 |
| `high`（默认） | GTAO + 接触阴影 + 自发光辉光 + TRAA + 体积光 + 粒子 | 台式机独显、好一点的笔记本 |
| `low` | 不做后期，只有光照贴图、光照探针、实时阴影和粒子 | 手机；没有显卡的机器上跑交互验收 |

地址后面加 `?quality=ultra` 可以临时切换，方便对比。

## 三、光照贴图怎么烘

```
blender -b blender/scene.blend --python scripts/blender/bake_lightmaps.py -- scene.manifest.json web/public/lightmaps --size 1024 --samples 256 --gpu --open --save
```

- 光照贴图是半精度 HDR，一张 2048 的约 32 MB 显存，1024 的约 8 MB。预算里要算上它们。

- 只烘不动的东西：清单里 inspect 类型、自己和祖先都不会动的物体，加上它们下面不在清单里的子网格。会动的东西靠光照探针。
- 分两次烘再相加：A 只开世界环境，烘 Diffuse 的直接加间接；B 只开太阳，世界调黑，只烘间接。所以贴图里是"天光全部加太阳的反弹"，太阳直射留给实时光，开关窗、拉抽屉时影子才对。
- 能开关的灯不进贴图，烘的时候所有自发光临时关掉。
- 结果乘 π 存成 HDR（three.js 的 lightMap 是辐照度）。
- 每个网格自动加第二套 UV `lightmap`。必须 `--save` 存回 .blend 再导出，压缩时 `optimize.sh` 已经加了 `--prune-attributes false`，第二套 UV 才不会被删。
- 贴图尺寸按离镜头远近：近景大件 1024–2048，中景 512–1024，远景 256。采样 256 起步，噪点多就加到 512 或者用 The Lightmapper 带降噪的流程。
- 烘完在 `public/scene.config.json` 里写 `"realism": { "lightmaps": { "manifest": "./public/lightmaps/lightmaps.json" } }`。
- 光照贴图的静物不再吃光照探针（模板给它们单独设了不含探针的灯光列表），环境光降到 `envIntensityOnBaked`（默认 0.4），只留反射，避免天光算两遍。

## 四、材质

three.js r187 的 GLTFLoader 能读这些 glTF 扩展，Blender 5.0 的导出器会按 Principled BSDF 的参数写出来：

| 扩展 | Principled BSDF 里的 | 用在 |
|---|---|---|
| `KHR_materials_clearcoat` | Coat | 亮漆家具、搪瓷、车漆 |
| `KHR_materials_sheen` | Sheen | 布面、绒面、毛线 |
| `KHR_materials_transmission`、`_volume`、`_ior` | Transmission、IOR、体积吸收 | 玻璃、清水、薄塑料 |
| `KHR_materials_anisotropy` | Anisotropic | 拉丝金属 |
| `KHR_materials_specular` | Specular IOR Level、Tint | 塑料、陶瓷的高光强弱 |
| `KHR_materials_iridescence` | Thin Film | 肥皂泡、油膜、旧玻璃的彩虹色 |
| `KHR_materials_emissive_strength` | Emission Strength | 灯管、屏幕 |
| `KHR_materials_dispersion` | — | 水晶、切面玻璃 |
| `KHR_texture_basisu` | — | KTX2 贴图，显存小 |

- 次表面散射（西瓜瓤、蜡烛、窗帘、叶子）导不出去。网页里两种办法：烘进基础色的透光感（简单），或者在网页里把这几个材质换成 `MeshSSSNodeMaterial` 并给厚度贴图（three.js `webgpu_materials_sss`，更真，但每个材质要单独调）。
- 写实的底子靠扫描贴图：[Poly Haven](https://polyhaven.com/license) 和 ambientCG 的贴图、HDRI 都是 CC0，可以商用、不用署名。用了在交付回复里列出来源。
- 贴图密度统一：近景每米 1024–2048 像素，同一个画面里不要一块糊一块清楚。
- 粗糙度贴图比颜色贴图更重要：磨亮的地方粗糙度低，缝里积灰的地方高。SSR 只在粗糙度低的地方明显，所以亮漆和水磨石的粗糙度要真的有变化，反射才不像一面镜子。
- 法线贴图给大面加几乎看不出来的起伏，反射里的窗户才会轻微扭曲。

## 五、粒子

在 `public/scene.config.json` 的 `realism` 里配：

```json
{
  "realism": {
    "sunVolume": { "enabled": true, "center": [x, y, z], "size": [w, h, d], "density": 0.05, "steps": 16 },
    "dust": { "enabled": true, "center": [x, y, z], "size": [w, h, d], "count": 400 },
    "emitters": [
      { "attach": "物体名", "offset": [0, 0.1, 0], "count": 24, "height": 0.15, "spread": 0.015,
        "sizeRange": [0.02, 0.07], "speed": 0.25, "opacity": 0.12, "softDistance": 0.05, "color": [1, 1, 1] }
    ]
  }
}
```

- 坐标是 three.js 的：Y 朝上，Blender 的 (x, y, z) 对应 (x, z, -y)，单位米。
- 光柱盒子罩住太阳光穿过的那一段空间（从窗户到地面光斑），不要罩满整个房间，否则整个画面发灰。`density` 从 0.03 开始调，光柱看得出来但不能遮住后面的东西。
- 浮尘和光柱用同一个盒子；数量几百颗，颗粒 1.5–4 毫米，往上飘的速度每秒一厘米左右。
- 热气、烟挂在物体上，拿起来跟着走；透明度 0.1 左右，太浓就像假的。
- 0.3 的粒子是固定循环，不能随交互开关（比如拔了瓶塞才冒气）。

## 五点五、环境循环动画

窗帘轻摆、沙发巾流苏抖、树叶和晾的衣服动：在 Blender 里用形态键或几根骨骼做成五到八秒的无缝循环，导出成 glTF 动画，模板加载后用 `AnimationMixer` 全部循环播放（`window.__scene.realism.ambientClips` 列出名字）。只能动形态键和不在清单里的子网格，清单物体的位置归交互管。

## 五点五点一、重力

`public/scene.config.json` 里写 `"physics": { "gravity": [0, -1.62, 0] }`（three.js 坐标，Y 朝上）。月球 1.62，火星 3.71，失重写 0。重力小了，拿起放下的东西落得慢，推一下的东西滑得远，这是对的。

## 五点六、柜子里面的光

柜门、抽屉关着的时候烘光照贴图，柜子里面是全黑的，网页里一开门就露馅。`bake_lightmaps.py` 加 `--open` 会在烘之前把所有 hinge、slide 摆到最远的一端（门全开、抽屉全拉出），烘完放回；通向室外的门用 `--keep-closed id` 保持关着。柜体内壁是静物，开着门烘才照得进光；门和抽屉本身会动、不烘，由光照探针照亮。门关上以后柜子里会比真实情况亮一点，这是可以接受的取舍。

## 六、对比参考图时先查什么

1. 曝光和色调：两边都是 AgX，曝光以主体为准。
2. 太阳方向和阴影软硬：方向光的角度和 Blender 一致，阴影软化 `sunShadowSoftness` 对着参考图调。
3. 暗部亮度：先看光照贴图有没有贴上（`window.__scene.realism.lightmappedMeshes`），再调 `environmentIntensity` 和 `envIntensityOnBaked`。
4. 会动的东西是不是比周围暗一截或亮一截：看光照探针有没有烘（`realism.probes`），探针盒子有没有罩住它们。
5. 反射：亮漆、玻璃上该有窗户的反射；没有就换 `ultra` 档或检查 HDRI。
6. 光柱和浮尘：看得出来但不抢戏。
