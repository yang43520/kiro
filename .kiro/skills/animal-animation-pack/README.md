# 动物动画制作补充包（animal-animation-pack）1.0

给进阶版动画创意 skill（animation-brief-advanced 3.18）用的补充包：写实动物的体型搭建、步态按体型换算、锁脚和落脚贴地形、次级运动、毛发和羽毛、鱼和多足动物、行为和表演节拍、动物的防穿模距离。只收开源项目（BSD、MIT、GPL）和公有领域资料，来源和许可证见 `references/sources.md`。

## 安装

把整个 `animal-animation-pack` 文件夹放进项目的 `.kiro/skills/`，和 `animation-brief-advanced` 放在一起。

## 使用

照常用进阶版写主文件。片子里有动物时，对 AI 说"按动物补充包写动物"，或者直接写，进阶版的 `animals.md` 会指向本包。

写之前算步态：

    python3 scripts/gait_calc.py --species 赤狐 --speed 0.8
    python3 scripts/gait_calc.py --hip 0.5 --gait trot
    python3 scripts/gait_calc.py --legs 6 --body 0.006 --speed 0.03

写完以后检查：

    python3 scripts/check_animal.py <主文件.md> [--cartoon] [--species 赤狐,乌鸦]

两个脚本只要 Python 3，没有第三方依赖。

## 目录

- `SKILL.md`：什么时候用、和进阶版的关系、写动物的顺序、必写项
- `references/sources.md`：开源来源表，以及查过但不开源、不用的项目
- `references/body-build.md`：按 Infinigen 的部位定义写搭建表，常见物种比例
- `references/gaits.md`：动力相似性换算、相位和着地占比、身体跟着步子动、必写的步态属性、抬脚高度
- `references/contact-secondary.md`：锁脚和落脚贴地形、次级运动、动物防穿模清单
- `references/fur-feathers.md`：Blender 5.0 毛发几何节点、羽片实例化、鳞片和甲壳
- `references/species-motion.md`：鱼、昆虫和蜘蛛、鸟的补充
- `references/behaviors.md`：行为分组和原子动作
- `references/brief-example.md`：雪地赤狐的完整写法
- `scripts/gait_calc.py`、`scripts/check_animal.py`
