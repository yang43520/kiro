# 材质：Blender 渲染和 Web 实时两条路线

同一个物体在 Blender 里用 Cycles 出参考图，在网页里用 three.js 实时渲染。glTF 只能带走 Principled BSDF 的一部分参数，所以每种材质都要想好两条路线。

## 一、能直接导出的

Blender 5.0 自带的 glTF 导出器把 Principled BSDF 上直接连贴图（或固定值）的这些参数导出，three.js 用 MeshStandardMaterial 或 MeshPhysicalMaterial 读：

- 基础色（Base Color）、Alpha
- 金属度（Metallic）、粗糙度（Roughness），导出时会打包成一张 ORM 贴图
- 法线贴图（Normal Map 节点）
- 自发光颜色和强度（KHR_materials_emissive_strength）
- 透射（Transmission）、IOR、体积厚度和吸收（KHR_materials_transmission、ior、volume），用于玻璃、清水
- 清漆（Coat）、光泽（Sheen）、高光（Specular）、各向异性（Anisotropic）

具体支持哪些以导出结果为准：导出后在 three.js 里看材质参数，或者用 gltf-transform `inspect` 看扩展列表。

## 二、导不出去，要烘焙或重做的

| Blender 里的 | 网页里怎么办 |
|---|---|
| 程序化纹理（噪波、Voronoi、渐变、混合多层） | 烘焙成基础色、粗糙度、法线贴图 |
| 多个材质用遮罩混合（干净木头和磨损木头） | 烘焙成一套贴图 |
| 置换（Displacement） | 近景重要的起伏真的建出来；其余烘焙成法线贴图 |
| 次表面散射（皮肤、蜡烛、玉、牛奶） | 没有真 SSS。用烘焙进基础色的透光感，加 MeshPhysicalMaterial 的 transmission 和 thickness 近似，或者写自定义着色器 |
| 体积散射（雾、光柱、烟） | 不导出。用贴片加渐变透明、屏幕空间效果或自定义着色器做 |
| AO 和接触阴影 | 烘焙 AO 贴图（导出器支持 occlusion 贴图），静物也可以烘进光照贴图 |
| 毛发、粒子系统 | 转成网格卡片（hair cards）再导出 |

烘焙的做法：Cycles 的 Bake 面板，按 Diffuse（只要颜色）、Roughness、Normal 分别烘，贴图尺寸按 `blender-modeling.md` 第四节的层次分配。烘焙完把 Principled BSDF 改接烘焙结果，再导出。

## 三、写实的材质要有使用痕迹

- 磨损集中在手常碰的地方：桌面中间和边缘、抽屉拉手、门把手、椅子扶手。
- 灰尘落在朝上的面和角落，墙角、窗台、书顶。
- 污渍有来源：杯口的茶渍、窗下的水渍、桌腿底部的鞋印擦痕。
- 粗糙度贴图比颜色更重要：同一张木桌，磨亮的地方粗糙度低、反光亮，缝里积灰的地方粗糙度高。
- 每种材质都有瑕疵：油漆的流挂和起皮、金属的氧化和指纹、玻璃的灰和波纹。

## 四、glTF 扩展、次表面散射、CC0 贴图

见 `realism.md` 第四节：three.js r187 能读的材质扩展和 Principled BSDF 的对应关系、次表面散射的两种近似（烘焙透光感或 `MeshSSSNodeMaterial`）、Poly Haven 和 ambientCG 的 CC0 贴图、贴图密度和粗糙度。

## 五、网页里两条路线对不上时

先查色彩管理：贴图色彩空间（基础色和自发光是 sRGB，其余是 Non-Color），两边都用 AgX。再查环境光：网页的环境贴图和 Blender 的世界光是不是同一张 HDRI。最后才调材质参数。调过的参数记进交付回复里的"网页版损失"。
