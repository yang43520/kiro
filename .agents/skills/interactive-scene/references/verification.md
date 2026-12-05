# 验收

没跑过的检查、没看过的截图都不算完成。每个检查点把报告文件和截图路径写进回复。

## 一、各步的检查

| 步骤 | 命令 | 通过标准 |
|---|---|---|
| 写清单 | `python scripts/validate_manifest.py scene.manifest.json` | 没有错误 |
| 灰模 | `apply_manifest.py` 后跑 `check_scene.py --report reports/check_scene.json` | 没有错误；警告逐条看过并说明 |
| 细化后 | 再跑一遍 `check_scene.py` | 同上，细化常常带来新的穿模 |
| 导出压缩后 | `node scripts/web/check_glb.mjs web/public/scene.glb scene.manifest.json --report reports/check_glb.json` | 没有错误，预算没超 |
| 网页 | `node scripts/web/verify_page.mjs <地址> scene.manifest.json reports/web` | 没有错误，每个物体都测到，截图逐张看过 |

## 二、verify_page.mjs 做了什么

1. 打开页面，等 `window.__scene.ready`。
2. 截总览图 `overview.png`。
3. 静置 4 秒：记录帧率；检查 pickup 和 push 的物体有没有自己往下掉（碰撞体没包住、支撑面太薄）。
4. 每个清单物体：镜头对准它，截一张；做标准动作并截图（toggle 每个状态一张，hinge 和 slide 开一张关一张）；检查控制台报错；pickup 和 push 动完后不能比原来低 5 厘米以上；hinge 和 slide 关上后要回到原位。
5. 写 `verify.json`：渲染器、帧率、每个物体动作前后的状态、所有截图文件名、错误和警告。

## 三、截图要看什么

脚本只能查报错和位置，画面对不对要看截图：

- 动作截图里物体确实动了，方向对（门往屋里开、抽屉往外拉）。
- 没有穿模、闪烁、黑面（法线反了）、贴图拉伸。
- 开灯后灯泡亮了、桌面有光池。
- 拿起放下后物体落稳，没有斜插进桌面。

## 四、参考图和网页对比

在 Blender 里用 `cam_main` 出参考图，网页用同一个机位截图，并排放在一起给用户看。逐项写网页版和参考图的差别，例如：

- 软阴影变硬了，接触阴影变浅（实时阴影的限制）。
- 蜡烛的次表面散射没了，改成烘焙的透光感。
- 窗外的体积光柱没了。
- 远景贴图从 2K 降到 1K。

差别要写具体，"基本一致"不算结论。

## 五、完成标准

- 清单里每个物体都在网页里，都能触发交互，没有 `unowned`。
- 所有检查脚本没有错误。
- 截图逐张看过，没有上面第三节的问题。
- 参考图和网页对比做过，损失写清楚了。
- 帧率在真显卡上测过；没有条件测时在回复里写明"只在软件渲染下测过"。
