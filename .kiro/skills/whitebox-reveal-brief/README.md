# 白模到成片（whitebox-reveal-brief）通用分享版 1.0

把一个场景或角色创意写成一条一镜到底的 Blender 5.0 主文件：前一段展示白模搭建，中间一段展示材质、灯光、天气一层层盖上去，最后一段展示成片。

## 安装

把整个 `whitebox-reveal-brief` 文件夹放进项目的 `.kiro/skills/` 目录（或你所用 AI 工具的 skills 目录）。

## 使用

对 AI 说，例如："用白模到成片 skill 做一个赛博朋克高楼飞跃，30 秒，前 10 秒白模，中间 8 秒过渡，后 12 秒成片，1080p。"

写完后检查：

    python3 scripts/check_reveal.py <主文件.md> --stages 10,8,12

## 目录

- `SKILL.md`：流程、硬性规则、自查清单、回复格式
- `references/`：三段结构、白模段、过渡段、成片段、结构做法、粒子和氛围、防过曝、防穿模、角色、题材预设
- `templates/main-file-template.md`：主文件骨架（带占位符，直接跑检查脚本会报错，属正常）
- `examples/`：四条完整示例（赛博朋克高楼飞跃、集装箱港口城、环轨太空城、御剑飞行）
- `scripts/check_reveal.py`：格式和必写内容检查（只需 Python 3，无第三方依赖）
