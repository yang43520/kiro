---
name: interactive-scene
description: 写实可交互 3D 场景 skill：用 Blender 建模、材质和烘焙，导出 glTF 到 three.js，做成画面里每个看得见的物体都能交互的网页场景。用于"做一个可以交互的……场景""把这个房间/街角/工作台做成网页里能点、能开、能拿的 3D 场景""Blender 场景搬到 three.js 并加交互"。不用于纯动画短片、只出渲染图、或不需要交互的产品转台。Builds a photoreal Blender scene and ships it to three.js where every visible object is interactive, driven by an interaction manifest and verified with scripts and screenshots.
metadata:
  author: yang43520
  version: "0.3"
---

# 写实可交互场景（interactive-scene）

全程用中文和用户沟通。目标：交出一个**足够写实、还原度高、画面里看得见的东西都能交互**的 three.js 网页场景，源头是一个能重新编辑的 Blender 文件。

画面质量优先，越写实越好、细节越丰富越好；在帧率预算内，宁可砍看不见的面，也不砍看得见的细节。

整条管线靠一份**交互清单**（`scene.manifest.json`）串起来：清单先写，Blender 按清单建模并把交互写进物体的自定义属性，导出 glTF 后变成 three.js 里的 `userData`，网页按它自动绑定交互，脚本再按清单逐项验收。清单就是"所见之物都可交互"的唯一依据，不靠记忆。

## 0. 先读规则文件

| 文件 | 什么时候读 |
|---|---|
| `references/interaction-manifest.md` | **第一步就读**：清单的字段、交互类型、每种类型必填什么 |
| `references/interaction-patterns.md` | 定交互时读：每种交互在 Blender 里怎么摆原点和轴，在网页里怎么动，常见的坑 |
| `references/blender-modeling.md` | 建模前读：拆分和命名、原点、单位、去建模感（起形方法、三级细节、倒角修改器、加权法线）、个体差异 |
| `references/anti-clipping.md` | 建模和定交互时读：静止接触和**活动范围内**的防穿模，安全距离按尺度取 |
| `references/realism.md` | **做光、材质、粒子前读（0.3）**：离线和实时的分工、画质档位、光照贴图怎么烘、glTF 材质扩展、粒子配置、对比参考图先查什么，每一项都写了开源出处 |
| `references/materials-web.md` | 做材质前读：Blender 渲染和 Web 实时两条路线，哪些能直接导出、哪些必须烘焙或在 three.js 里重做 |
| `references/lighting-color.md` | 打光前读：烘焙光照贴图（lightmap）和 AO、实时光、HDRI、AgX 两端统一、色彩脚本 |
| `references/scene-direction.md` | 定方向时读：风格路线、氛围、色彩、构图、初始机位和可走动范围、光线、粒子各写到什么程度 |
| `references/export-optimize.md` | 导出时读：glTF 导出设置、gltf-transform 压缩管线、贴图尺寸 |
| `references/threejs-runtime.md` | 写网页时读：加载、按 `userData.ix` 绑定交互、Rapier 物理、相机控制、调试接口 `window.__scene` |
| `references/performance-budget.md` | 定方向和导出时读：按目标设备分配三角面、贴图显存、draw call |
| `references/verification.md` | 每个检查点读：脚本检查、Blender 渲染和网页截图并排对比、逐项触发交互、完成标准 |
| `assets/manifest.schema.json` | 清单的 JSON Schema |
| `assets/manifest.example.json` | 示例清单：黄昏的老木书桌 |
| `assets/web-template/` | three.js 页面模板（WebGPURenderer，自动退回 WebGL 2），已实现按清单绑定交互、`window.__scene` 调试接口和 `realism.js` 的真实感效果；项目设置写在 `public/scene.config.json` |

## 1. 工作流程和检查点

每一步结束都停下来给用户看结果，用户点头再往下走。越早发现问题越便宜：先在文字和清单里改，再在灰模里改，最后才是材质和网页。

1. **定方向**：**用户给了《项目指引》（由 Kiro 端的 interactive-scene-brief skill 写）时跳过这一步**，物体总表、尺寸、光线、色彩、机位、防穿模和验收要点都以项目指引为准，从第 2 步开始。没有项目指引时，用户说出想法后，先给 2–4 个方向，用表格列出：
   `方向｜场景和尺度｜画面里的物体（前中远景）｜主要交互｜风格路线和氛围｜写实难点｜预算估计`
   推荐 1–2 个并说明理由。只在会明显改变结果的问题上提问，每个问题都给默认答案。
2. **写清单**：按 `references/interaction-manifest.md` 写 `scene.manifest.json`，列出画面里每一个看得见的物体和它的交互。跑 `python scripts/validate_manifest.py scene.manifest.json`，通过后把物体表（id、名称、交互、活动范围、接触）给用户确认。
3. **灰模**：在 Blender 里按清单搭出每个物体的形和比例，原点放在铰链或旋转中心，碰撞体单独建。跑 `scripts/blender/apply_manifest.py` 把清单写进自定义属性，再跑 `scripts/blender/check_scene.py`，比例、命名、悬空、穿模（含活动范围）全部通过才进下一步。给用户看灰模截图和检查报告。
4. **细化、材质和光**：按 `blender-modeling.md` 做到三级细节，按 `realism.md`、`materials-web.md` 和 `lighting-color.md` 做材质和灯光。出 2–3 张 Blender 渲染作为**参考图**，和用户确认画面。确认后跑 `bake_lightmaps.py --save` 烘光照贴图。
5. **导出和压缩**：跑 `scripts/blender/export_glb.py`，再用 `scripts/web/optimize.sh` 压缩（不要用 `gltf-transform optimize` 的默认设置，它会把物体合并成一块）。跑 `node scripts/web/check_glb.mjs` 核对清单里每个物体都在、都带交互数据、预算没超。
6. **网页**：从 `assets/web-template/` 起步，按 `threejs-runtime.md` 接上模型、光、物理和交互；按 `realism.md` 在 `public/scene.config.json` 里配画质档位、光照贴图、光照探针、光柱、浮尘和热气。
7. **验收**：按 `references/verification.md`，用 `scripts/web/verify_page.mjs` 在无头浏览器里截图、逐项触发交互、记录报错和帧率；把参考图和网页截图并排给用户看，**写明网页版比渲染版丢了什么**。

## 2. 硬性规则

### 2.1 所见之物都可交互

- 画面里每个看得见的网格，要么本身在清单里，要么是清单里某个物体的子物体（跟着父物体动，算父物体的一部分）。`check_scene.py` 会把不属于任何清单物体的可见网格报成错误。
- 最低一档交互是 `inspect`（悬停高亮，点击显示名称和说明）。远景、墙、地面这类不该动的东西也至少是 `inspect`。
- 能动的东西按真实世界的方式动：抽屉沿导轨滑、门绕合页转、杯子能拿起放下、灯能开关。别给静物乱加旋转缩放这类不合常理的交互。
- **交互底线**（0.2 起）：
  - 会转的东西真的转：风扇扇叶、吊扇、唱片机、转盘用 toggle 的 `spin` 连续转动，风扇摇头用 `oscillate`；不准用一张静态的模糊盘代替转动。转速高时可以在转动的扇叶上叠一层半透明的模糊盘，但扇叶本身必须在转。
  - 灯都能开关：场景里看得见的每一盏灯都是 toggle（或由 button 控制的 toggle），开灯同时改灯光和灯泡、灯管、灯罩的自发光。
  - 看得见的柜门、抽屉、门、窗扇、纱窗、盖子都能开合，不能只做 inspect。里面要建出内壁和里面的东西。
- 多个状态之间的联动写进清单（比如开关 `toggle` 同时改台灯的光和灯罩的自发光），别在网页代码里临时硬写。

### 2.2 能交互的前提

- 每个能动的物体都是**独立物体**，不和别的物体合并网格；原点放在它真实的转轴或铰链上，局部轴对准运动方向。
- 应用缩放和旋转（Apply Scale / Rotation），单位是米，按真实尺寸建（书桌高约 75 厘米，椅面约 45 厘米）。
- 可见网格和碰撞体分开：碰撞体用盒子、胶囊或简化的凸包，命名为 `<id>_col`，作为该物体的子物体，导出后在网页里隐藏。
- 命名只用小写字母、数字和下划线，id 在整个场景里唯一，Blender 物体名就是清单 id。

### 2.3 写实

- 去建模感：每个物体用合适的起形方法，有大形、中等起伏、细节三级细节；硬边用倒角修改器（Bevel）配加权法线（Weighted Normal），别出现锋利的零倒角边；同类物体有个体差异，不复制粘贴。细则在 `blender-modeling.md`。
- 防穿模：每处接触写清谁和谁接触、怎么贴、留多少安全距离；能动的物体在**整个活动范围**里都不穿过别的物体。细则在 `anti-clipping.md`。
- 背景要有真实的造型和质感，不靠重复的基本几何体铺满。
- 场景里出现动物时按写实做：结构、表皮、眼睛、动作数值、锁脚都要对。
- 材质要有使用痕迹、瑕疵和分层（磨损集中在手常碰的地方，灰尘落在朝上的面）。
- 网页和 Blender 用同一种色调映射（AgX），参考图和网页截图的色彩要对得上。

### 2.4 帧率和预算

- 默认目标是台式机独立显卡上稳定 60 fps，1920×1080；手机只保证能打开和看，交互可以降级。用户另有要求时以用户为准。
- 预算按 `performance-budget.md` 在第 2 步就分好，导出时用 `check_glb.mjs` 核对；超了先砍看不见的面和背面、合并不动的远景材质，最后才降可见细节，降之前问用户。

### 2.5 不自报完成

- 脚本没跑过、截图没看过的项目不算完成。验收报告里每一项都写结果和证据（报告文件、截图路径）；做不到的写明原因。

## 3. 交付物

项目目录默认结构（用户另有约定时以用户为准）：

```
<project>/
  scene.manifest.json      交互清单
  blender/scene.blend      可编辑的源文件
  renders/                 Blender 参考图
  web/                     three.js 页面（从 assets/web-template 复制）
    public/scene.glb       压缩后的模型
  reports/                 check_scene、check_glb、verify_page 的报告和截图
```

交付回复里写：场景说明、物体和交互总表、预算实际值、参考图和网页截图的对比、网页版的损失和已知问题、怎么本地运行。

## 4. 脚本

| 脚本 | 运行方式 | 作用 |
|---|---|---|
| `scripts/validate_manifest.py` | `python scripts/validate_manifest.py scene.manifest.json` | 只依赖 Python 标准库，检查清单字段、id 唯一、父子关系、每种交互的必填项 |
| `scripts/blender/apply_manifest.py` | `blender -b scene.blend --python scripts/blender/apply_manifest.py -- scene.manifest.json --save` | 把清单写进同名物体的自定义属性 `ix`（JSON 字符串）和 `ix_type` |
| `scripts/blender/check_scene.py` | `blender -b scene.blend --python scripts/blender/check_scene.py -- scene.manifest.json --report reports/check_scene.json` | 检查缺失物体、未归属的可见网格、未应用的缩放、原点、碰撞体、悬空、静止穿模和活动范围内的穿模、三角面预算 |
| `scripts/blender/bake_lightmaps.py` | `blender -b scene.blend --python scripts/blender/bake_lightmaps.py -- scene.manifest.json web/public/lightmaps --size 1024 --samples 256 --gpu --open --save` | 给不动的物体加第二套 UV，用 Cycles 烘天光和太阳反弹的光照贴图（HDR），写 `lightmaps.json`；`--open` 先把门和抽屉全打开再烘，柜子里面才有光 |
| `scripts/blender/export_glb.py` | `blender -b scene.blend --python scripts/blender/export_glb.py -- web/public/scene.raw.glb` | 按固定设置导出 GLB（带 extras、应用修改器、+Y 朝上、导出灯光） |
| `scripts/web/optimize.sh` | `scripts/web/optimize.sh scene.raw.glb scene.glb [webp\|ktx2] [4096]` | 压缩网格和贴图，关掉合并网格、拍平层级、简化这些会破坏交互的步骤 |
| `scripts/web/check_glb.mjs` | `node scripts/web/check_glb.mjs web/public/scene.glb scene.manifest.json [--lightmaps web/public/lightmaps/lightmaps.json]` | 核对 GLB 里每个清单物体都在、带 `ix` 数据，统计三角面和贴图；给了 `--lightmaps` 再查每个烘焙网格都有第二套 UV |
| `scripts/web/verify_page.mjs` | `node scripts/web/verify_page.mjs http://localhost:8000 scene.manifest.json reports/web [--quality low]` | 用 Playwright 打开页面，截图，逐项触发交互，记录控制台报错、帧率和真实感效果是否生效；没有显卡的机器加 `--quality low` |

**本机试跑示例**：`python scripts/run_example.py`（可加 `--blender <路径>`、`--skip-web`、`--no-verify`、`--serve`）会用 `scripts/blender/build_example_scene.py` 搭灰模书桌，再把上表的脚本按顺序全跑一遍，结果在 `example-run/`。第一次用这个 skill，或者改过脚本以后，先跑它确认环境没问题。

Node 脚本的依赖写在 `scripts/web/package.json`，第一次用之前在该目录跑 `npm install`；`verify_page.mjs` 还需要 `npx playwright install chromium`。Blender 脚本按 Blender 5.0 写，`blender` 不在 PATH 上时用完整路径。

## 5. 版本记录

- 0.3：真实感。网页模板换成 WebGPURenderer（自动退回 WebGL 2），新增 `realism.js`：ultra/high/low 三档后期（SSGI 或 GTAO、SSR、太阳接触阴影、只对自发光的辉光、TRAA），光照贴图（按网格名、第二套 UV），光照探针网格（会动的东西用，开关灯后重烘），太阳光柱体积光，浮尘和挂在物体上的热气软粒子；项目设置改成 `public/scene.config.json` 覆盖默认值。新增 `bake_lightmaps.py`（Cycles 分两次烘天光和太阳反弹，关掉自发光，乘 π 存 HDR）。压缩保留第二套 UV；`check_glb.mjs` 查光照贴图；`verify_page.mjs` 记录真实感效果、加 `--quality`。新增 `references/realism.md`。网页自动循环播放 GLB 里的环境动画（窗帘、流苏、树叶）；`bake_lightmaps.py --open`；`verify_page.mjs` 对很慢的转动（挂钟指针）改成核对转速。物理重力可以在 `scene.config.json` 的 `physics.gravity` 里改（月球、火星、失重）；`bake_lightmaps.py --keep-closed`。
- 0.2：toggle 新增 `spin`（连续转动，转/秒）和 `oscillate`（来回摆动，振幅度数），都带加速减速；`check_scene.py` 检查转一圈、摆一遍扫过的空间，`verify_page.mjs` 核对每个档位真的在转或真的停了；父级按最近的清单祖先比，中间可以隔着不在清单里的转轴物体；写进交互底线。示例加了一台有两档和摇头的台扇。
- 0.1：初版。清单驱动的流程、硬性规则、清单 Schema 和示例、Blender 检查和导出脚本、three.js 模板。各 references 文件是初版要点，后续按实际任务补充。
