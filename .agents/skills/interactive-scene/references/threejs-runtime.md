# three.js 网页

从 `assets/web-template/` 复制到项目的 `web/` 目录起步。模板不需要构建，静态服务器就能跑：

```
cd web && python3 -m http.server 8000
```

依赖通过 import map 从 jsDelivr 加载：three 0.187.0（`three` 和 `three/webgpu` 都指向 `three.webgpu.js`，`three/tsl` 指向 `three.tsl.js`，和官方 WebGPU 示例一样），Rapier（`@dimforge/rapier3d-compat`）0.21.0。离线环境把它们下载到 `web/vendor/` 并改 `index.html` 里的 import map。

渲染器是 `WebGPURenderer`，浏览器不支持 WebGPU 时自动退回 WebGL 2。`window.__scene.realism.backend` 会写实际用的是哪个。

**项目设置不改 `config.js`**：在 `web/public/scene.config.json` 里只写要覆盖的字段，加载时深度合并。真实感相关的都在 `realism` 下面，见 `realism.md`。

## 一、文件

| 文件 | 内容 |
|---|---|
| `index.html` | 页面、提示框、说明面板、import map |
| `src/config.js` | 默认设置：模型路径、HDRI、曝光、相机范围、交互参数、真实感（`realism`）。项目里用 `public/scene.config.json` 覆盖 |
| `src/realism.js` | 后期管线（三档）、光照贴图、光照探针、太阳光柱、浮尘、热气 |
| `src/main.js` | 渲染器（AgX、阴影）、环境光、加载 GLB（支持 Draco、KTX2、meshopt）、相机、主循环、`window.__scene` |
| `src/registry.js` | 读 `userData.ix` 建登记表；Blender 轴到 three.js 轴的换算；摆状态；开关的灯和材质 |
| `src/interactions.js` | 悬停、点击、每种交互的标准动作、拿起和放下 |
| `src/physics.js` | Rapier 刚体和碰撞体 |

## 二、加载后发生什么

1. 遍历场景：名字以 `_col` 结尾的节点隐藏，记作碰撞体；带 `userData.ix` 的节点进登记表。
2. 不属于任何登记物体的可见网格记进 `unowned`，验收时报错。
3. toggle 的目标：记下灯光和自发光的原始亮度作为倍数 1；目标网格的材质单独复制，免得共用材质的别的物体跟着亮。然后按 `initial` 摆好初始状态。
4. 物理：pickup、push 是动态刚体；其他带碰撞体的是运动学刚体，每步跟着模型走（抽屉拉出来，碰撞体也跟着出来）。
5. 有名为 `cam_main` 的相机就用它的位置，否则用 `config.camera`。
6. toggle 的 `spin`、`oscillate` 目标记下初始朝向；每帧在 `registry.update(dt)` 里按当前转速推进角度，再叠到初始朝向上（先摆再转）。转速按 `ramp_s` 匀加速、匀减速。

## 三、轴的换算

清单里的轴是 Blender 局部轴。导出器把 Blender 的 (x, y, z) 变成 glTF 的 (x, z, -y)，所以：

| 清单 | three.js 局部轴 |
|---|---|
| `x` | (1, 0, 0) |
| `y` | (0, 0, -1) |
| `z` | (0, 1, 0) |

这个换算是正交且不翻转手性的，转角不用变号。换算在 `registry.js` 的 `BLENDER_AXIS`，别在别处再换一次。

## 四、物理

- 步长 1/120 秒，动态刚体开 CCD 和软 CCD 预测（`setSoftCcdPrediction`）。实测 Rapier 0.21 在 1/60 秒步长下，只开 CCD 时，木椅从 42 厘米高落到 2 厘米厚的地板会直接穿过去；1/120 秒步长或软 CCD 任一项都能拦住，模板两样都用。
- 质量用清单的 `mass_kg`，摩擦 0.6，回弹 0.05。玻璃、金属这类滑的东西可以在 `physics.js` 里按材质单独调。
- 碰撞体形状：`box` 取 `_col` 的包围盒；`capsule` 只在 `_col` 沿局部 Y 最长时用胶囊，否则退回凸包；`convex` 取凸包；`mesh` 用可见网格建三角网格，只给不受物理控制的物体用。

## 五、调试接口 window.__scene

`verify_page.mjs` 通过它驱动页面，手动调试也能在控制台里用：

| 成员 | 作用 |
|---|---|
| `ready` | 加载完是 true |
| `ids` | 登记的物体 id |
| `unowned` | 不属于任何物体的可见网格 |
| `errors` | 加载和运行时的错误 |
| `interact(id)` | 做一次标准动作，返回动作后的状态 |
| `state(id)` | 当前状态：值、开关状态、世界坐标；toggle 还有 `motions`（每个转动目标的转速、角度、振幅、是否已经稳定） |
| `focus(id)` | 镜头对准某个物体 |
| `stats()` | 帧率、draw call、三角面、贴图和几何体数量 |
| `bodies()` | 物理刚体一览，排查掉落、飞出时用 |
| `realism` | 后端（WebGPU 或 WebGL2）、画质档位、生效的效果、烘了光照贴图的网格数、光照探针有没有烘 |
| `warnings` | 不致命的问题（光照贴图没贴上、粒子挂的物体找不到等） |
| `bakeProbes()` | 手动重烘光照探针 |

## 六、改模板时注意

- 新加交互类型时，`validate_manifest.py`、`check_scene.py`、`registry.js`、`interactions.js`、`verify_page.mjs` 要一起改，清单 Schema 也要加。
- 别在页面代码里按物体名写特殊逻辑。需要的东西加进清单字段。
- 手机上像素比限到 2，阴影贴图可以降到 1024。
