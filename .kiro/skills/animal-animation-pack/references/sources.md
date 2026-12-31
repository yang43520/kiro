# 开源来源表（只给写的人看）

本包只收开源项目（有 OSI 认可的许可证）和公有领域资料。每一项都写了借鉴了什么、主文件里能不能点名。核对日期：2026 年 12 月。

## 一、用到的项目

| 项目 | 许可证 | 版本和状态 | 借鉴了什么 | 主文件里怎么提 |
|---|---|---|---|---|
| [Infinigen](https://github.com/princeton-vl/infinigen)（普林斯顿） | BSD-3-Clause | 持续更新 | 生物按部位生成：每个部位是一块网格加一条贯穿中心的骨架曲线，参数是长度、起止半径、宽高比、朝向角；部位用"沿父部位多远、朝哪边、贴表面多深"接上去；部位之间做融合平滑；同类部位的参数可以在物种之间插值。生成器覆盖食肉兽、食草兽、鸟、鱼、甲虫、甲壳动物、蜻蜓，材质有眼球、角质喙、几丁质、黏液、鳞片、虎纹、长颈鹿斑。见 `body-build.md` | 可以写"可借助 Infinigen 的生物生成器起形"，主做法仍要能用 Blender 自带功能完成（进阶版 `organisms.md` 的规定） |
| Rigify（Blender 自带） | GPL | 随 Blender 5.0 | 猫、马、狼、鸟、鲨鱼的元骨骼，四肢 IK/FK 切换 | 照写模板名字 |
| Blender 毛发几何节点资产（Blender 自带） | GPL | Blender 5.0 手册的 Hair Nodes 一章 | 引导曲线、插值、成簇、卷曲、毛躁、缩裹、修剪等节点组。见 `fur-feathers.md` | 照写节点名字 |
| [Keyframe Coach](https://github.com/Guilherme-M-Mateus/keyframe-coach) | MIT | 2026 年更新 | 四足慢走、小跑、袭步，六足三足交替、八足四足交替的落脚相位和着地占比；"两个弹跳的球"（髋跟后腿、胸跟前腿）；头抵消胸口起伏、尾巴比髋晚 2–4 帧；摆动腿要折起才不擦地；蜘蛛腿走弧线、前一对腿高而慢地探路；慢速时从后往前的波形步态。它的检查脚本查脚滑、穿地、悬空、循环接缝、四元数翻转，本包把这些写成动作属性。见 `gaits.md` | 不点名，写成画面内容 |
| [animated-asset-skill](https://github.com/rehan-remade/animated-asset-skill) | MIT | 2026 年更新 | 步态按数值核对而不是看图：每只支撑脚都要往尾巴方向扫并贴着地；袭步要有四脚离地的一帧；单次动作要回到起始姿势；步态按腿长缩放；腿太短的动物袭步不成立，看起来像快速小跑；屁股比头高或尾巴翘起的动物容易被做反方向。13 个动作名（待机、慢走、袭步、吃草、警觉、小跑、跳、坐、睡、甩水、伸懒腰、环顾、人立）。见 `gaits.md`、`behaviors.md` | 不点名 |
| [spider_walker](https://github.com/iltaen/spider_walker) | MIT | 需要 Blender 5.2 | 多足动物的落脚：每条腿往下射线找地面，按顺序轮流迈步，按身体速度把落点往前预判；腿的控制骨不能是身体中心骨的子级；最后烘焙成普通的动作。见 `contact-secondary.md` | 进阶版主文件按 Blender 5.0 写，这个插件装不上，**不点名**，只写它的效果（落点贴着地面、轮流迈、落在身体前面）；5.0 里用缩裹约束做 |
| [FishSim](https://github.com/nerk987/FishSim) | GPL-2.0 或更新（代码头部声明） | 4.02 版，标称 Blender 4.2 起，5.0 未验证 | 鱼跟着一个动画目标游，模拟出身体摆动和转弯；金鱼元骨骼带胸鳍摆动和"悬停"（停在原地靠胸鳍划和鳔）；大群时用群集带目标、每个目标复制一套骨骼。插件附带的鱼模型**不用**（素材规则）。见 `species-motion.md` | 可以写"可借助 FishSim"，主做法写骨骼链加从头往尾错开的摆动 |
| [Wiggle 2](https://github.com/shteeve3d/blender-wiggle-2) | GPL-3.0 | 最后发布 2.2.3（2023 年 8 月）；4.5 安装和 5.0 兼容都有未合并的问题 | 骨骼的二级摆动：钉住（阻尼追踪约束）、和网格碰撞（摩擦、反弹）、预滚让模拟先稳下来、循环模拟、烘焙成关键帧、Quality 是约束求解的迭代次数，链越长调得越高。见 `contact-secondary.md` | 不当主做法。主做法写关键帧错帧加余摆；可以写"也可借助 Wiggle 2 一类的骨骼摆动插件，渲染前烘焙" |
| [MammalNet](https://github.com/Vision-CAIR/MammalNet)（CVPR 2023） | 代码 MIT | — | 只用论文里的行为分组：觅食（吃、喝、捕猎）、繁殖（喂幼崽等）、清洁（理毛）、争斗、维持（睡等）；"行为是一串原子动作"（捕猎 = 跑、追、扑）。视频数据来自网络，**不用**。见 `behaviors.md` | 不点名 |
| 迈布里奇《Animal Locomotion》《Animals in Motion》《The Attitudes of Animals in Motion》 | 公有领域 | [Project Gutenberg 版](https://www.gutenberg.org/ebooks/37743)，美国国会图书馆和 archive.org 有扫描 | 落脚顺序、马慢走时两到三只脚着地 | 照片不进片子，可以写"落脚顺序按迈布里奇的连续摄影" |

## 二、科学资料（方法本身，不是项目）

- **动力相似性**：Alexander 和 Jayes 1983 年的论文（*Journal of Zoology*）提出，体型不同的动物，Froude 数（速度的平方除以重力加速度乘髋高）相同时，步态相似：步幅和腿长的比例、着地占比、相位都接近。慢走转小跑大约在 Froude 数 0.5，小跑转袭步大约在 2–3。Alexander 1976 年（*Nature*）的步幅估算：步幅约等于髋高乘 2.3 再乘 Froude 数的 0.3 次方。`gaits.md` 和 `gait_calc.py` 用这两条。
- **甩水频率**：Dickerson 等 2012 年（*Journal of the Royal Society Interface*）测过湿身哺乳动物甩水的频率，体型越小甩得越快，狗约每秒 4–5 次。
- **猫喝水**：Reis 等 2010 年（*Science*）测出家猫舔水约每秒 4 下，舌尖往下一点、往上一拉带起一根水柱。

## 三、查过但不用的（没有开源许可证或限制商用）

| 项目 | 原因 |
|---|---|
| AI4Animation、MANN（四足动捕和神经网络动画） | 没有开源许可证，数据限研究和教学；而且进阶版不用外部动作数据 |
| SMAL、SMALR、BITE、Animal3D（参数化四足体型） | MPI 的非商用许可 |
| Animal Kingdom、APT-36K（动物动作和姿态数据集） | 没有开源许可证 |
| morph（ETH，参数化四足骨架和按动力相似性推步态） | 仓库没有许可证；它用的动力相似性来自上面第二节的论文，本包直接引用论文 |
| Spring Bones（骨骼弹簧插件） | 仓库没有许可证，作者标明是早期试验品 |
| Hair Groom to Feathers（毛发转羽毛的几何节点工具）、Bird Generator | 免费下载但没有开源许可证；羽片实例化本包用 Blender 自带的几何节点写 |
| Blender Studio 的 Cat、Dog 角色（CC-BY） | 是开放内容，但进阶版规定 Blender Studio 角色只拆开来学、不当模型用；Cat 是风格化的拟人猫，只在卡通动物里看它的绑定分层 |
