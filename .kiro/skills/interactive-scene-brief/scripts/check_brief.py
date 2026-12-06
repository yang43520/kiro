#!/usr/bin/env python3
"""检查《项目指引》和《提示词》的格式和硬规则。只依赖 Python 标准库。

用法：python check_brief.py <项目指引.md> <提示词.md>
退出码：0 通过（可能有警告），1 有错误，2 文件读不了。

只查格式和能机械判断的规则；画面写得好不好，脚本查不出来。
"""
import os
import re
import sys

SECTIONS = [
    "一、基本信息", "二、视觉基调", "三、场景分层清单", "四、物体与交互总表", "五、防穿模",
    "六、去建模感和写实要点", "七、材质的两条路线", "八、背景和窗外", "九、动物", "十、网页体验",
    "十一、网页版的取舍", "十二、底线和限制", "十三、验收要点",
]
STYLE_ITEMS = ["氛围", "色彩脚本", "光线", "构图", "可走动范围", "环境动态"]
REALISM_ITEMS = ["画质档位", "光照贴图", "光照探针", "后期", "光柱", "浮尘", "热气", "材质扩展"]
TYPES = {"inspect", "hinge", "slide", "rotate", "toggle", "button", "pickup", "push"}
TABLE_COLUMNS = ["id", "名称", "层次", "父物体", "交互", "活动范围", "接触和安全距离", "碰撞体", "质量", "点击说明"]
ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
NONE_WORDS = {"无", "—", "-", "", "没有"}
TERMS = ["倒角修改器", "加权法线", "AgX", "光照贴图", "色彩脚本", "三分法", "法线贴图", "粗糙度"]
PROMPT_MUST = ["$interactive-scene", "检查点", "validate_manifest", "check_scene", "check_glb", "verify_page"]


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def split_sections(text):
    parts = {}
    current = None
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            current = m.group(1)
            parts[current] = []
        elif current:
            parts[current].append(line)
    return {k: "\n".join(v) for k, v in parts.items()}


def tables(text):
    """返回 [(表头列表, [行列表])]。"""
    out, cur = [], None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cur is None:
                cur = (cells, [])
            elif all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                continue
            else:
                cur[1].append(cells)
        else:
            if cur:
                out.append(cur)
            cur = None
    if cur:
        out.append(cur)
    return out


def check_guide(path, errors, warnings):
    text = read(path)
    if not re.search(r"^#\s+.+：项目指引\s*$", text, re.M):
        errors.append("项目指引第一行要是「# <标题>：项目指引」")
    secs = split_sections(text)
    for s in SECTIONS:
        if s not in secs:
            errors.append(f"项目指引缺少章节「## {s}」")
        elif len(secs[s].strip()) < (4 if s == "九、动物" else 20):
            errors.append(f"「{s}」几乎是空的")

    tone = secs.get("二、视觉基调", "")
    if "### 真实感配置" not in tone:
        errors.append("「二、视觉基调」缺少小标题「### 真实感配置」（画质档位、光照贴图、光照探针、后期、光柱、浮尘、热气烟、材质扩展）")
    else:
        part = tone.split("### 真实感配置", 1)[1].split("\n### ", 1)[0]
        for item in REALISM_ITEMS:
            if item not in part:
                errors.append(f"「真实感配置」没写到「{item}」（不用也要写'不用'和原因）")
    for item in STYLE_ITEMS:
        if item not in tone:
            errors.append(f"「二、视觉基调」没写到「{item}」")

    # 物体总表
    ids = {}
    rows = []
    for header, body in tables(secs.get("四、物体与交互总表", "")):
        if header and header[0].lower() == "id":
            if header != TABLE_COLUMNS:
                errors.append(f"物体总表的列要是：{'｜'.join(TABLE_COLUMNS)}")
            rows = body
            break
    if not rows:
        errors.append("「四、物体与交互总表」里没有以 id 开头的物体表")
    for r in rows:
        if len(r) != len(TABLE_COLUMNS):
            errors.append(f"物体总表有一行列数不对：{'|'.join(r)[:60]}")
            continue
        oid = r[0].strip("` ")
        if not ID_RE.match(oid):
            errors.append(f"id「{oid}」只能用小写字母、数字和下划线")
            continue
        if oid in ids:
            errors.append(f"id「{oid}」重复")
        ids[oid] = r
    for oid, r in ids.items():
        _, name, layer, parent, ix, rng, contact, collider, mass, desc = r
        m = re.match(r"^`?([a-z]+)`?", ix)
        t = m.group(1) if m else ""
        if t not in TYPES:
            errors.append(f"{oid}: 交互要以八种类型之一开头（{', '.join(sorted(TYPES))}），现在是「{ix}」")
        p = parent.strip("` ")
        if p not in NONE_WORDS and p not in ids:
            errors.append(f"{oid}: 父物体「{p}」不在总表里")
        if not name:
            errors.append(f"{oid}: 缺名称")
        if layer not in {"近景", "中景", "远景"}:
            errors.append(f"{oid}: 层次写近景、中景或远景")
        if len(desc) < 4:
            errors.append(f"{oid}: 缺点击说明")
        if t in {"hinge", "slide", "rotate", "toggle", "button"}:
            if rng in NONE_WORDS:
                errors.append(f"{oid}: {t} 要写活动范围")
            if contact in NONE_WORDS and t != "toggle":
                errors.append(f"{oid}: 能动的物体要写接触和安全距离")
        if t in {"hinge", "slide", "button"} and not re.search(r"\d", rng):
            errors.append(f"{oid}: {t} 的活动范围要有数字（度、厘米、毫米）")
        if t in {"pickup", "push"}:
            if not re.search(r"\d", mass):
                errors.append(f"{oid}: {t} 要写质量（千克）")
            if "网格" in collider or collider in NONE_WORDS:
                errors.append(f"{oid}: {t} 的碰撞体要用盒子、胶囊或凸包")
            if p not in NONE_WORDS:
                errors.append(f"{oid}: {t} 的物体会被拿走，不能有父物体")
    # 交互底线（1.1）
    def itype(r):
        m = re.match(r"^`?([a-z]+)`?", r[4])
        return m.group(1) if m else ""

    has_light = False
    for oid, r in ids.items():
        name, rng, t = r[1], r[5], itype(r)
        # 1. 看得见的柜门、抽屉、门、窗扇、纱窗、盖子、碟仓、页都能开合
        if re.search(r"(门|抽屉|盖|窗扇|纱窗|碟仓|页)", name) and not re.search(r"(框|罩|门口|门外)", name) and t == "inspect":
            errors.append(f"{oid}（{name}）: 看得见的门、抽屉、窗扇、纱窗、盖子都要能开合，不能是 inspect")
        # 2. 灯都能开
        if name.endswith("灯") and t != "toggle":
            errors.append(f"{oid}（{name}）: 灯要能开关，交互用 toggle")
        if t == "toggle" and "灯" in name:
            has_light = True  # 电视屏幕的光不算灯
        # 3. 会转的东西真的转
        if re.search(r"(风扇|台扇|落地扇|吊扇|排气扇|唱片机|电唱机|转盘)$", name):
            if t != "toggle" or not re.search(r"\d+(\.\d+)?\s*转/秒", rng):
                errors.append(f"{oid}（{name}）: 会转的东西要用 toggle 加连续转动，活动范围里写每档几转/秒")
        if "模糊盘" in rng and not re.search(r"转/秒", rng):
            errors.append(f"{oid}（{name}）: 不能只切换模糊盘假装在转，要写连续转动的转速")
    if ids and not has_light:
        errors.append("场景里至少要有一盏能开的灯（名称里带'灯'的 toggle，比如日光灯、台灯、吊灯）；电视屏幕的光不算")
    for oid, r in ids.items():
        if itype(r) == "inspect" and re.search(r"柜$", r[1]):
            kids = [k for k, kr in ids.items() if kr[3].strip("` ") == oid and itype(kr) in {"hinge", "slide"}]
            if not kids:
                errors.append(f"{oid}（{r[1]}）: 柜子要有能开的门或能拉的抽屉，单独列进总表")

    if 0 < len(ids) < 8:
        warnings.append(f"物体总表只有 {len(ids)} 条，确认画面里看得见的东西都列进去了")
    movable = sum(1 for r in ids.values() if not r[4].startswith(("inspect", "`inspect")))
    if ids and movable < 3:
        warnings.append(f"能动的物体只有 {movable} 个，交互偏少")

    # 口语化：不写色值、坐标、三位小数
    body = re.sub(r"```.*?```", "", text, flags=re.S)
    for pat, what in [
        (r"#[0-9a-fA-F]{6}\b", "色值"),
        (r"\(\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*\)", "坐标"),
        (r"(?<![\d.])\d+\.\d{3,}(?![\d.])", "三位以上小数"),
    ]:
        hits = re.findall(pat, body)
        if hits:
            errors.append(f"项目指引里有{what}（{', '.join(hits[:3])}），改成口语化的说法")

    missing_terms = [t for t in TERMS if t not in text]
    if len(missing_terms) > len(TERMS) // 2:
        warnings.append(f"专业术语偏少，没出现：{'、'.join(missing_terms)}")
    return len(ids)


def check_prompt(path, guide_path, errors, warnings):
    text = read(path)
    if not re.search(r"^#\s+.+：给 Codex 的提示词\s*$", text, re.M):
        errors.append("提示词第一行要是「# <标题>：给 Codex 的提示词」")
    for word in PROMPT_MUST:
        if word not in text:
            errors.append(f"提示词里没有「{word}」")
    guide_name = os.path.basename(guide_path)
    if guide_name not in text:
        errors.append(f"提示词里没有指向项目指引「{guide_name}」")
    if re.search(r"\[[^\]]*(不在 PATH|如果用户想一次做完)[^\]]*\]", text):
        warnings.append("提示词里还留着模板的方括号占位，按任务替换或删掉")


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    guide, prompt = argv[1], argv[2]
    errors, warnings = [], []
    try:
        n = check_guide(guide, errors, warnings)
        check_prompt(prompt, guide, errors, warnings)
    except OSError as e:
        print(f"读不了文件：{e}")
        return 2
    for w in warnings:
        print(f"警告：{w}")
    for e in errors:
        print(f"错误：{e}")
    status = "未通过" if errors else "通过"
    print(f"{status}：{len(errors)} 个错误，{len(warnings)} 个警告，物体总表 {n} 条")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
