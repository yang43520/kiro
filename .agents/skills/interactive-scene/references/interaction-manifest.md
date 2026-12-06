# 交互清单（scene.manifest.json）

清单是整条管线的唯一依据：Blender 按它建模和写属性，网页按它绑定交互，脚本按它验收。先写清单，再动手建模。Schema 在 `assets/manifest.schema.json`，示例在 `assets/manifest.example.json`。

## 一、顶层字段

| 字段 | 写什么 |
|---|---|
| `version` | `"0.2"`（0.1 的旧清单也能用，但不能写 spin 和 oscillate） |
| `scene.name` | 场景代号，小写字母、数字、下划线 |
| `scene.title` | 中文标题 |
| `scene.unit` | 固定 `"m"` |
| `scene.style.route` | `photoreal`（照片级写实）或 `stylized`（风格化） |
| `scene.style.tone_mapping` | 固定 `"AgX"`，Blender 和网页统一 |
| `scene.style.mood` | 一两句话写氛围：时刻、主光方向和颜色、补光、整体色调 |
| `scene.target` | 目标设备、帧率、分辨率，默认台式机独显、60 fps、1920×1080 |
| `budget` | 三角面、贴图显存（MB）、draw call 上限，分法见 `performance-budget.md` |
| `objects` | 每个看得见的物体一条 |

## 二、物体字段

| 字段 | 必填 | 写什么 |
|---|---|---|
| `id` | 是 | 和 Blender 物体名一模一样；不能以 `_col` 结尾 |
| `label` | 是 | 中文名，悬停时显示 |
| `description` | 否 | 点击后显示的一两句说明 |
| `parent` | 否 | 父物体 id，要和 Blender 里的父级一致 |
| `layer` | 是 | `near`、`mid`、`far`，决定细节和贴图分配 |
| `interaction` | 是 | 见第三节 |
| `collider.type` | 是 | `box`、`capsule`、`convex` 要建 `<id>_col` 子物体；`mesh` 直接用可见网格（只能用在不受物理控制的物体上）；`none` 不参与碰撞 |
| `supported_by` | 否 | 静止时压在谁上面，用于悬空检查。会被拿走或推走的物体上面不能压不受物理控制的物体 |
| `contacts` | 否 | 和谁接触、间隙多少毫米、怎么接触。能动的物体必须写 |
| `material` | 否 | 一句话写材质和使用痕迹 |
| `notes` | 否 | 其他说明 |

## 三、交互类型

轴向一律用 **Blender 物体的局部轴**（`x`、`y`、`z`、`-x`、`-y`、`-z`），Blender 里 Z 朝上、-Y 朝前。网页模板会自动换算到 glTF 的 +Y 朝上。旋转方向按右手定则：大拇指指向轴的正方向，四指弯曲的方向就是角度增加的方向。

| 类型 | 必填 | 用在 | 网页里怎么动 |
|---|---|---|---|
| `inspect` | 无 | 墙、地面、远景、不该动的大件 | 悬停显示名字，点击显示说明 |
| `hinge` | `axis`、`range_deg`，可选 `rest_deg` | 门、窗扇、柜门、盖子、摇臂 | 点击在静止位置和最远端之间开合 |
| `slide` | `axis`、`range_m`，可选 `rest_m` | 抽屉、推拉门、滑轨 | 点击拉出或推回 |
| `rotate` | `axis`，可选 `range_deg`、`steps` | 旋钮、阀门、转盘 | 点击转一档；没有 `range_deg` 就是可以一直转 |
| `toggle` | `states`、`initial`、`effects` | 灯、屏幕、有状态的电器 | 点击切到下一个状态 |
| `button` | `axis`、`travel_m`、`triggers` | 开关、按键 | 按下再弹回，然后切换 `triggers` 指向的 toggle |
| `pickup` | `mass_kg` | 杯子、书、小摆件 | 点击拿起，跟着指针走，再点一下放下，受重力 |
| `push` | `mass_kg` | 椅子、箱子、能推的家具 | 点击沿视线方向推一下，受物理 |

`toggle` 的 `effects` 每条写 `target`（Blender 物体名，可以是灯或网格）、`property`、`values`（每个状态一个值）：

- `light_intensity`：倍数，1 就是 Blender 里设的亮度。所以 Blender 里要按**打开时**的亮度打光。
- `emissive_intensity`：倍数，1 就是 Blender 里设的自发光强度。
- `visible`：`true` 或 `false`。
- `spin`（0.2）：连续转动，`values` 是每个状态的转速（转/秒，0 是停）。必填 `axis`（目标物体的 Blender 局部轴，目标原点放在转轴上），可选 `ramp_s`（从停到最高档几秒，默认 1，减速一样快）。用在风扇扇叶、吊扇、唱片机转盘、地球仪自转。
- `oscillate`（0.2）：来回摆动，`values` 是每个状态的振幅（度，0 是不摆，最大 90）。必填 `axis` 和 `period_s`（来回一次几秒），可选 `ramp_s`。用在风扇摇头、挂钟钟摆、摇椅。

`spin` 和 `oscillate` 的目标一般是**不在清单里的子物体**（扇叶、摇头颈、钟摆），它自己不能再有 hinge、slide 这类交互，否则两种运动会打架。同一个目标的同一种运动只能由一个开关控制。转速参考：台扇和落地扇一档 4–5 转/秒、三档 8–10 转/秒，吊扇 2–4 转/秒，唱片机 33 转是 0.55 转/秒；超过 30 转/秒画面上会出现倒转的错觉。

例子：落地扇底座的琴键开关有四个状态，摇头钮单独一个开关：

```json
{ "id": "floor_fan", "interaction": { "type": "toggle", "states": ["off", "1", "2", "3"], "initial": "2",
  "effects": [{ "target": "fan_blades", "property": "spin", "axis": "y", "values": [0, 5, 7, 9], "ramp_s": 2 }] } }
{ "id": "floor_fan_swing_knob", "parent": "floor_fan_head", "interaction": { "type": "toggle", "states": ["fixed", "swing"], "initial": "swing",
  "effects": [{ "target": "fan_neck", "property": "oscillate", "axis": "z", "values": [0, 40], "period_s": 8, "ramp_s": 1.5 }] } }
```

## 四、写清单的规矩

1. **所见之物都在清单里**。按前景、中景、远景挨个过一遍画面，每个看得见的东西要么单独一条，要么是某一条的子物体。
2. 能动的东西按现实里的方式动。不确定怎么动的，问自己"真人站在这里会怎么碰它"。
3. 小零件跟着大件走：抽屉拉手是抽屉的子网格，不单独列；只有它自己能动时才单独列（比如旋钮）。
4. 能动的物体写 `contacts`：和谁接触、间隙多少毫米，见 `anti-clipping.md`。
5. 会被拿起或推动的物体不能有 `parent`，并写 `supported_by`。
6. 写完跑 `python scripts/validate_manifest.py scene.manifest.json`，再把物体表给用户确认：

   `id｜名称｜层次｜交互｜活动范围｜接触和间隙｜碰撞体`

## 五、以后可能补的类型（0.2 还没有）

拖拽连续调节（现在 hinge 和 slide 是点击开合）、布料（窗帘被拨开）、液体（倒水）、多物体组合动作（钥匙插进锁）、视频纹理（电视放节目）、声音。遇到这类需求先告诉用户 0.2 不支持，给出近似做法。
