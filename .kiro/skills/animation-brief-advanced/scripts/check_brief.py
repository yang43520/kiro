#!/usr/bin/env python3
"""检查一个动画任务是否符合“进阶版动画创意”（animation-brief-advanced）规则。

进阶版 1.1（考点说明写了“**规范版本**：进阶版 1.1”）检查电影级要求是否用人能写出来的口语写法写进了主文件：
视觉基调（光比、焦距、AgX 观感是否在基调范围内）、每段的镜头和构图、特写、焦点、“全片一直在动的有”、
还原数值、替代做法、三层光和色温光比、配色和色彩脚本、海报帧、渲染那一句、三级细节和近看的小细节；
同时禁止坐标、十六进制色值、三位以上小数这类像机器算出来的内容。rubric 要有四个电影级关键项。


3.x 格式（默认）：主文件 <标题>.md（含“## 场景和主体”等五节），同时核对 <标题>考点说明.md 和 rubric.json；
3.3 起还按主类目检查制作底线、专业术语、推荐插件、材质做法和重模拟数量；
3.4 起（考点说明写了“**规范版本**：3.4”）还检查动态总表、还原数值、光线色温光比、每段构图、配色和色彩脚本、三级细节和微细节，
并要求 rubric 有“动态密度”“电影级画面”“细节精致度”三个关键项。
2.x 格式：主文件 <标题>.md（含“## Prompt 与剧本”），同时核对 <标题>剧本.md 和 <标题>考点说明.md。
1.x 格式：<标题>_制作需求.md 和对应剧本。

进阶版 3.0 起只有主文件：类目和标签用命令行给（--cat、--style、--render、--rhythm、--timing、--bg、--mat、--cut），
规范版本跟 SKILL.md 走，--ver 可以指定。3.1 起合并人物和机器人的类目、底线和基调，类目是角色动画时再查角色部分。
3.2 起只查格式、硬规则和少量提醒；3.8 起再按 references/quality-v38.md 用 ERROR 查画面质量（防穿模、起形、背景质感、
风格七件事、动态和看点、角色和人物专项、场景里的写实动物），不再查篇幅。给了 --cat 就按 3.0 以后的格式查。
3.15 起再查卡通动物和有脸的幻想生物的正面和侧面轮廓、口鼻、眼窝、嘴、爪子、毛领、配饰、姿势和天鹅绒；3.14 及以前的角色任务用 --ver 3.14。
3.16 起再查卡通动物的头的剖面、身子的侧面、放样、过渡圆角、眼窝不用布尔、嘴的长度，以及所有类目的“瑕疵：”；3.15 及以前的任务用 --ver 3.15。

用法：python3 check_brief.py <任务文件夹>/<标题>.md --cat 一级/二级/三级 [其他标签] [--ver 3.0]
      python3 check_brief.py <任务文件夹>/<标题>.md [--taxonomy 路径]
      python3 check_brief.py <任务文件夹>/<标题>_制作需求.md [--taxonomy 路径]
退出码：有 ERROR 时为 1，否则为 0。
"""
import os
import glob
import json
import re
import sys

ERR, WARN = [], []
def err(m): ERR.append(m)
def warn(m): WARN.append(m)

HERE = os.path.dirname(os.path.abspath(__file__))
SINGLE = {"视觉造型", "渲染风格", "动态节奏", "灯光氛围", "背景环境", "色彩基调", "时序结构", "复杂度等级"}
REQUIRED = {"视觉造型", "材质质感", "渲染风格", "动态节奏", "动画行为", "灯光氛围", "背景环境", "时序结构", "复杂度等级"}
ALL_GROUPS = REQUIRED | {"色彩基调", "应用场景"}
MAIN_OK = {"位移与运动", "结构与装配", "形变与生长", "物理与特效"}


def read(path):
    raw = open(path, "rb").read()
    if not raw.startswith(b"\xef\xbb\xbf"):
        err(f"{os.path.basename(path)} 不是 UTF-8 带 BOM")
    return raw.decode("utf-8-sig")


def find_up(start, rel):
    d = os.path.abspath(start)
    while True:
        p = os.path.join(d, rel)
        if os.path.exists(p):
            return p
        nd = os.path.dirname(d)
        if nd == d:
            return None
        d = nd


def table_rows(text):
    rows = []
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|") or re.match(r"^\|\s*-{2,}", s):
            continue
        rows.append([c.strip() for c in s.strip("|").split("|")])
    return rows


CHAR_REF = os.path.join(HERE, "..", "references", "character")
ROBOT_REF = os.path.join(HERE, "..", "references", "robot")
EXTRA_TAX = [os.path.join(CHAR_REF, "character-taxonomy.md"), os.path.join(ROBOT_REF, "robot-taxonomy.md")]
EXTRA_BASE = [os.path.join(CHAR_REF, "character-baseline.md"), os.path.join(ROBOT_REF, "robot-baseline.md")]
EXTRA_TONES = [os.path.join(CHAR_REF, "character-tones.md"), os.path.join(ROBOT_REF, "robot-tones.md")]


def load_taxonomy(path):
    """3.1 起人物和机器人的类目并进来了：正式类目表之外，再认 references/character 和 references/robot 里的类目。"""
    cats, tags, beh = _load_taxonomy_file(path)
    for x in EXTRA_TAX:
        if os.path.exists(x) and os.path.abspath(x) != os.path.abspath(path):
            cats |= _load_taxonomy_file(x)[0]
    return cats, tags, beh


def excluded_cats(path):
    """类目表里标了“（不纳入）”的三级类目（例如角色动画/简易人形/写实人体），不能当主类目用。"""
    out = set()
    for x in [path] + EXTRA_TAX:
        if os.path.exists(x):
            for r in table_rows(open(x, encoding="utf-8-sig").read()):
                if len(r) >= 7 and r[5].count("/") == 2 and "不纳入" in r[6]:
                    out.add(r[5])
    return out


def _load_taxonomy_file(path):
    t = open(path, encoding="utf-8-sig").read()
    cats = set()
    sec2 = t.split("## 二、")[1].split("## 三、")[0] if "## 二、" in t else ""
    for r in table_rows(sec2):
        if len(r) >= 6 and r[5].count("/") == 2:
            cats.add(r[5])
    tags, behaviors = {}, set()
    sec3 = t.split("## 三、")[1].split("## 四、")[0] if "## 三、" in t else ""
    for block in re.split(r"\n### ", sec3)[1:]:
        head = block.splitlines()[0]
        name = re.sub(r"^[\d.]+\s*", "", head).strip()
        rows = table_rows(block)[1:]
        if name == "动画行为":
            for r in rows:
                if len(r) >= 3:
                    behaviors.add((r[0], r[1], r[2]))
        else:
            tags[name] = {r[0] for r in rows if r}
    return cats, tags, behaviors


def recipe_ok(tier, grades):
    n = {g: grades.count(g) for g in ("L1", "L2", "L3", "L4")}
    desc = " + ".join(f"{v}×{k}" for k, v in n.items() if v)
    if tier == "基准档":
        if n["L3"] or n["L4"]:
            return False, f"基准档不能有 L3/L4（现在是 {desc}）"
        if n["L2"] == 1 and n["L1"] <= 1:
            return True, ""
        if n["L2"] == 0 and 2 <= n["L1"] <= 3:
            return True, ""
        return False, f"基准档只能是单个 L2（最多附带 1 个 L1）或 2～3 个 L1（现在是 {desc}）"
    if tier == "进阶档":
        if n["L4"]:
            return False, f"进阶档不能有 L4（现在是 {desc}）"
        core = (n["L3"] == 1 and n["L2"] == 0) or (n["L3"] == 0 and n["L2"] == 2)
        if core and n["L1"] <= 2:
            return True, ""
        return False, f"进阶档只能是单个 L3 或 L2 + L2，最多附带 2 个 L1（现在是 {desc}）"
    if n["L1"] > 2:
        return False, f"上限档最多附带 2 个 L1（现在是 {desc}）"
    if n["L4"] == 1 and n["L3"] == 0 and n["L2"] <= 1:
        return True, ""
    if n["L4"] == 0 and n["L3"] == 1 and 1 <= n["L2"] <= 2:
        return True, ""
    if n["L4"] == 0 and n["L3"] == 2 and n["L2"] == 0:
        return True, ""
    return False, f"上限档只能是单个 L4（最多附带 1 个 L2）、L3 + L2（可再加 1 个 L2）或 L3 + L3（现在是 {desc}）"


def section(text, start, end=None):
    if start not in text:
        return ""
    s = text.split(start, 1)[1]
    if end and end in s:
        s = s.split(end, 1)[0]
    return s



TOPIC_H = "## Prompt 与剧本"
TP_H = "## 考点"


def check_tp_section(sec, tp_path):
    tp = {}
    for r in table_rows(section(open(tp_path, encoding="utf-8-sig").read(), "## 考点表", "## 档位配方")):
        if len(r) >= 4 and r[0].isdigit():
            tp[r[0]] = (r[2], r[3])
    trs = [r for r in table_rows(sec) if r and r[0].isdigit()]
    if not trs:
        err("「考点」里没有考点")
    grades, ids = [], []
    for r in trs:
        if len(r) < 5:
            err(f"考点行应有 5 列：{r}"); continue
        if r[0] not in tp:
            err(f"考点编号 {r[0]} 不在考点表中"); continue
        name, g = tp[r[0]]
        if r[1] != name:
            err(f"考点 {r[0]} 的名称应为“{name}”，现在是“{r[1]}”")
        if r[2] != g:
            err(f"考点 {r[0]} 的分级应为 {g}，现在是 {r[2]}")
        grades.append(g); ids.append(r[0])
    mt = re.search(r"\*\*题目档位\*\*[：:]\s*(基准档|进阶档|上限档)", sec)
    if not mt:
        err("缺少“题目档位”（基准档/进阶档/上限档）")
    elif grades:
        ok, why = recipe_ok(mt.group(1), grades)
        if not ok:
            err(f"考点组合不符合{mt.group(1)}的配方：{why}")
    if "**耦合链**" not in sec:
        err("缺少“耦合链”说明")
    mg = re.search(r"\*\*最高分级\*\*[：:]\s*(L\d)", sec)
    if not mg:
        err("缺少“最高分级”")
    elif grades and mg.group(1) != max(grades):
        err(f"最高分级应为 {max(grades)}，现在写的是 {mg.group(1)}")
    return tp, ids


def check_tp_file(main_path, require_cat=False):
    """检查和主文件同目录的 <标题>考点说明.md（内部校验用，不交给制作方）。"""
    folder = os.path.dirname(main_path)
    title = os.path.basename(main_path)[:-3]
    name = f"{title}考点说明.md"
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        if require_cat:
            err(f"缺少考点说明文件 {name}")
        else:
            warn(f"缺少考点说明文件 {name}（已有任务可以忽略；新任务必须有）")
        return None
    tp_path = find_up(folder, ".kiro/steering/animation-test-points.md") \
        or os.path.join(HERE, "..", "references", "test-points.md")
    if not os.path.exists(tp_path):
        warn("找不到考点表，跳过考点说明检查")
        return None
    e0, w0 = len(ERR), len(WARN)
    t = read(path)
    if not t.lstrip().startswith(f"# {title}考点说明"):
        err(f"标题应为“# {title}考点说明”")
    check_tp_section(t, tp_path)
    mt = re.search(r"\*\*题目档位\*\*[：:]\s*(基准档|进阶档|上限档)", t)
    ms = re.search(r"\*\*档位来源\*\*[：:]\s*(默认|用户指定)", t)
    if not ms:
        err("缺少“档位来源”（默认/用户指定）")
    if mt and mt.group(1) == "基准档":
        if not ms or ms.group(1) != "用户指定":
            err("档位低于进阶档：新任务默认至少进阶档；只有用户明确提到基准档时才能用基准档，"
                "并写“档位来源：用户指定”")
        else:
            warn("本题是基准档（用户指定），请确认用户确实明确提到了基准档")
    cat = None
    mc = re.search(r"\*\*主类目\*\*[：:]\s*(\S+)", t)
    if mc:
        cat = mc.group(1)
        tax = find_up(folder, ".kiro/steering/animation-taxonomy.md") \
            or os.path.join(HERE, "..", "references", "animation-taxonomy.md")
        if os.path.exists(tax):
            cats, _, _ = load_taxonomy(tax)
            if cat not in cats:
                err(f"主类目“{cat}”不在类目表中")
    elif require_cat:
        err("缺少“主类目”（一级/二级/三级）")
    if require_cat:
        tax = find_up(folder, ".kiro/steering/animation-taxonomy.md") \
            or os.path.join(HERE, "..", "references", "animation-taxonomy.md")
        check_tags(t, tax)
    ERR[e0:] = [f"{name}：{m}" for m in ERR[e0:]]
    WARN[w0:] = [f"{name}：{m}" for m in WARN[w0:]]
    return cat


def check_tags(text, tax_path):
    """检查“## 类目与标签”里的标签表是否符合类目表第三、四节的规则。"""
    sec = section(text, "## 类目与标签")
    if not sec:
        err("缺少“## 类目与标签”一节")
        return
    if not os.path.exists(tax_path):
        warn("找不到类目表，跳过标签检查")
        return
    _, tags, behaviors = load_taxonomy(tax_path)
    rows = table_rows(sec)
    if not rows or rows[0][:3] != ["标签组", "选定标签", "必要说明"]:
        err("标签表的表头应为：标签组｜选定标签｜必要说明")
        return
    seen, n_beh, n_main = set(), 0, 0
    for r in rows[1:]:
        if len(r) < 2:
            continue
        g, v = r[0], r[1]
        seen.add(g)
        if g not in ALL_GROUPS:
            err(f"未知的标签组“{g}”"); continue
        if v.startswith("不填") or v == "":
            if g in REQUIRED:
                err(f"必填标签组“{g}”没有填写")
            elif len(r) < 3 or not r[2].strip():
                warn(f"选填标签组“{g}”不填时，最好写一句理由")
            continue
        if g == "动画行为":
            n_beh += 1
            is_main = v.startswith("主行为")
            n_main += is_main
            path = re.sub(r"^(主行为|辅助行为)[：:]", "", v).strip()
            parts = tuple(x.strip() for x in path.split("/"))
            if len(parts) != 3 or parts not in behaviors:
                err(f"动画行为“{path}”不在类目表中（应写成 大类/行为类/标签名）")
            elif is_main and parts[0] not in MAIN_OK:
                err(f"主行为“{path}”的大类不能作为主行为")
            continue
        names = [re.sub(r"[（(].*?[）)]", "", x).strip() for x in re.split(r"[、,，]", v) if x.strip()]
        for n in names:
            if n not in tags.get(g, set()):
                err(f"标签组“{g}”里没有“{n}”")
        if g in SINGLE and len(names) != 1:
            err(f"标签组“{g}”只能单选，现在有 {len(names)} 个")
        if g == "材质质感" and not 1 <= len(names) <= 3:
            err("材质质感应为 1–3 个")
        if g == "应用场景" and len(names) > 2:
            err("应用场景最多 2 个")
    for g in sorted(ALL_GROUPS - seen):
        err(f"标签表缺少“{g}”这一组（选填组不填时写“不填”）")
    if not 1 <= n_beh <= 4:
        err(f"动画行为应为 1–4 个，现在有 {n_beh} 个")
    if n_main != 1:
        err(f"必须有且只有 1 个主行为，现在有 {n_main} 个")


GENERAL_BASELINE = {"PBR 贴图或程序化纹理": r"PBR|程序化纹理", "倒角": r"倒角", "接触阴影": r"接触阴影",
                    "AgX 色彩管理": r"AgX", "采样": r"采样", "100% 查看细节": r"100%", "尺度参照": r"尺度参照",
                    "防重复": r"重复"}
HEAVY_SIMS = {"液体模拟": r"液体模拟|FLIP", "烟雾模拟": r"烟雾模拟|烟火模拟", "布料模拟": r"布料模拟",
              "刚体模拟": r"刚体模拟"}
METHOD_WORDS = r"模拟|绑定|修改器|几何节点|驱动器|形态键|置换|散布|实例化|动态绘画|反向动力学|硬表面|程序化|体积|粒子|路径跟随|材质|遮罩|贴图|骨骼|自发光|建模|全局光照|光照门户|IES|力场|灯光"


def _clean_terms(s):
    s = re.sub(r"（[^）]*）|\([^)]*\)", "", s)
    return [x.strip(" 。") for x in re.split(r"[、，,]", s) if x.strip(" 。")]


def _plugin_key(name):
    n = re.sub(r"（[^）]*）|\([^)]*\)", "", name).strip()
    n = re.sub(r"^内置", "", n)
    m = re.match(r"[A-Za-z][\w.\-]*(?: [A-Z][\w.\-]*)*", n)
    return m.group(0) if m else n


def load_baseline(path):
    """3.1 起再合进人物（T11–T13）和机器人（T14–T16）的制作底线。"""
    rows, mods = _load_baseline_file(path)
    for x in EXTRA_BASE:
        if os.path.exists(x) and os.path.abspath(x) != os.path.abspath(path):
            r2, m2 = _load_baseline_file(x)
            rows.update(r2)
            mods.update(m2)
    return rows, mods


def _load_baseline_file(path):
    t = open(path, encoding="utf-8-sig").read()
    rows, mods = {}, {}
    for line in t.splitlines():
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(c) == 6 and c[0] not in ("二级类目",) and not c[0].startswith("-"):
            rows[c[0]] = {"terms": _clean_terms(c[3]), "plugins": [_plugin_key(p) for p in re.split(r"[、，,]", c[4]) if p.strip()],
                          "mods": re.findall(r"T\d+", c[5])}
    for m in re.finditer(r"## 技术模块 (T\d+)：.+?\n(.+?)(?=\n## 技术模块|\Z)", t, re.S):
        body = m.group(2)
        mt = re.search(r"\*\*专业术语\*\*：(.+)", body)
        plugs = [_plugin_key(r[0]) for r in table_rows(body)[1:] if r and r[0] != "插件"]
        mods[m.group(1)] = {"terms": _clean_terms(mt.group(1)) if mt else [], "plugins": plugs}
    return rows, mods


def check_baseline(t, tp_text, folder, cat):
    """3.3 起：按主类目检查主文件是否写进了制作底线、专业术语和推荐插件。"""
    base = find_up(folder, ".kiro/skills/animation-brief-advanced/references/production-baseline.md") \
        or os.path.join(HERE, "..", "references", "production-baseline.md")
    if not cat or not os.path.exists(base):
        warn("找不到主类目或 production-baseline.md，跳过制作底线检查")
        return
    rows, mods = load_baseline(base)
    parts = cat.split("/")
    second = parts[1] if len(parts) > 1 else ""
    if second not in rows:
        warn(f"production-baseline.md 里没有二级类目“{second}”，跳过类目底线检查")
        return
    row = rows[second]
    terms = list(dict.fromkeys(row["terms"] + [x for m in row["mods"] for x in mods.get(m, {}).get("terms", [])]))
    hit = [x for x in terms if x in t]
    need = max(5, -(-len(terms) * 3 // 10))
    if len(hit) < need:
        miss = [x for x in terms if x not in t]
        err(f"类目“{second}”和技术模块 {'、'.join(row['mods']) or '无'} 的专业术语只写进了 {len(hit)} 个，"
            f"至少要 {need} 个（还没用的有：{'、'.join(miss[:12])}）")
    plugs = list(dict.fromkeys(row["plugins"] + [x for m in row["mods"] for x in mods.get(m, {}).get("plugins", [])]))
    plugs = list(dict.fromkeys(y.strip() for x in plugs for y in re.split(r"[、，,]", x) if y.strip()))
    ms = re.search(r"可借助(.+?)(这些|等)插件", section(t, "## 底线和限制"), re.S)
    sentence = ms.group(1) if ms else ""
    ph = [p for p in plugs if p and p in sentence]
    if plugs and len(ph) < min(2, len(plugs)):
        err(f"插件建议里只写了 {len(ph)} 个类目推荐插件，至少要 2 个（可选：{'、'.join(plugs)}）")
    if parts[0] != "图形动画":
        for k, pat in GENERAL_BASELINE.items():
            if k == "AgX 色彩管理" and _stylized(t, tp_text):
                pat = r"AgX|Standard"
            if not re.search(pat, t):
                err(f"主文件缺少通用底线“{k}”")
    eff = section(t, "## 关键效果和做法", "## 灯光和画面")
    items = re.findall(r"^\d+\.\s*(.+)$", eff, re.M)
    for it in items:
        if not re.search(r"一镜到底|运镜|镜头", it.split("：", 1)[0]) and not re.search(METHOD_WORDS, it):
            warn(f"关键效果“{it[:12]}…”没有写用什么方法做（专业术语）")
    if items and not any(re.search(r"材质|质感", it.split("：", 1)[0]) for it in items):
        err("“关键效果和做法”里至少要有 1 条专门写材质和建模做法（标题里带“材质”或“质感”）")
    heavy = [k for k, pat in HEAVY_SIMS.items() if re.search(pat, t)]
    if len(heavy) > 2:
        err(f"重模拟有 {len(heavy)} 种（{'、'.join(heavy)}），最多 2 种，其余动态改用骨骼、驱动器、形态键等轻量做法")
    sec = section(tp_text, "## 制作底线清单", "## 类目与标签")
    if adv_version(tp_text) >= (3, 0):
        pass
    elif not sec:
        err("考点说明缺少“## 制作底线清单”一节（3.3 起必填）")
    else:
        m2 = re.search(r"\*\*二级类目\*\*[：:]\s*(\S+)", sec)
        if not m2 or m2.group(1) != second:
            err(f"制作底线清单的“二级类目”应为“{second}”")
        if "**技术模块**" not in sec:
            err("制作底线清单缺少“技术模块”")


COMPOSITION = r"三分法|引导线|框景|负空间|对角线|对称|中心构图|S 形|S形|剪影|层次纵深"
REAL_NUM = r"\d[\d.,]*\s*(秒|公里|千米|米|厘米|毫米|°|度|K|倍|%|赫兹|帧|克|千克|升|毫升|次|颗|条|只|根|段|层|处|个)|折射率\s*约?\s*\d"
CINE_DIMS = ["动态密度", "电影级画面", "细节精致度"]


def is_adv(tp_text):
    return bool(re.search(r"\*\*规范版本\*\*[：:]\s*进阶版", tp_text or ""))


def is_v34(tp_text):
    if is_adv(tp_text):
        return True
    m = re.search(r"\*\*规范版本\*\*[：:]\s*([\d.]+)", tp_text or "")
    return bool(m) and tuple(int(x) for x in m.group(1).split(".")[:2]) >= (3, 4)


AGX_LOOKS = ["Very High Contrast", "Medium High Contrast", "Medium Low Contrast", "Very Low Contrast",
             "High Contrast", "Low Contrast", "Base Contrast", "Punchy", "Greyscale", "Standard"]
ADV_DIMS = ["海报帧与视觉基调"]
COORD = r"\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)"


def _range(cell):
    m = re.search(r"([\d.]+)\s*[–-]\s*([\d.]+)", cell)
    return (float(m.group(1)), float(m.group(2))) if m else None


def load_tones(folder):
    """视觉基调表；3.1 起再合进人物（剧情电影、动画长片）和机器人（科技发布）的基调。"""
    p = find_up(folder, ".kiro/skills/animation-brief-advanced/references/visual-tones.md") \
        or os.path.join(HERE, "..", "references", "visual-tones.md")
    if not os.path.exists(p):
        return None
    out = _tones_file(p, {})
    if not out:
        return None
    for x in EXTRA_TONES:
        if os.path.exists(x):
            _tones_file(x, out)
    return out


def _tones_file(p, out):
    rows = table_rows(open(p, encoding="utf-8-sig").read())
    if not rows:
        return out
    head = rows[0]
    for r in rows[1:]:
        if len(r) != len(head):
            continue
        g = lambda k: next((r[i] for i, h in enumerate(head) if h.startswith(k)), "")
        hm = re.search(r"配色方式可选[：:]([^。]+)", g("配色"))
        out[r[0]] = {"ratio": _range(g("主辅光比")), "focal": _range(g("焦距")),
                     "harmony": [x.strip() for x in re.split(r"[、,，]", hm.group(1))] if hm else [],
                     "looks": [x.strip() for x in re.split(r"[、,，]", g("AgX 观感")) if x.strip()]}
    return out


def _items(text):
    return [x for x in re.split(r"[、；;，,]", text.strip().rstrip("。")) if x.strip()]


PARTICLE_NOUN = r"粒子|沙粒|沙尘|碎屑|木屑|火花|微尘|浮尘|尘|雨滴|雨丝|雪花|雪|火星|水点|水珠|种子|花粉|萤火虫|灰|气泡|水沫|飞絮|糖粉|冰晶|火山弹"
SIZE_UNIT = r"\d[\d.]*\s*(?:–\s*\d[\d.]*\s*)?(?:毫米|厘米|微米)"


def adv_version(tp_text):
    m = re.search(r"\*\*规范版本\*\*[：:]\s*进阶版\s*(\d+)\.(\d+)", tp_text or "")
    return (int(m.group(1)), int(m.group(2))) if m else (1, 0)


def _check_v12(t, tp_text, act, eff, light):
    """进阶版 1.2：色彩、色调、粒子、打光、构图、材质和风格都要写到能落地。1.1 的任务只提醒。"""
    strict = adv_version(tp_text) >= (1, 2)
    say = err if strict else warn
    intro = t.split("## 场景和主体")[0]
    if not re.search(r"像[^。]{0,30}(片|纪录片|广告|电影|摄影|大片|航拍|棚拍|画|绘本)", intro):
        say("开头没有一句风格参照（用片种说，例如“像自然纪录片里的航拍”“像高端腕表广告的棚拍”）")
    soft = re.findall(r"柔光|硬光|软光|影子边|阴影边|边缘[很]?[软硬虚利]|光源[^。]{0,10}[大小]|硬朗|柔和的影|锐利的影|影子[^。]{0,6}[软硬虚]", light)
    if len(soft) < 2:
        say("打光没写软硬：每层光要写光源大小或影子边是软是硬")
    if len(re.findall(r"(?:主色|辅色|点缀色)[^。；]{0,40}?(?:[六五四三两二一]成|一半|大半|\d+\s*%|一小块|一点点)", light)) < 2:
        say("色彩没写面积比例：主色、辅色、点缀色大概各占多少（例如六成、三成、一成）")
    if "饱和" not in light:
        say("色彩没写饱和度怎么控制（例如只有点缀色允许高饱和）")
    if "档" not in light:
        say("色调没写主体和背景的明暗关系（例如“背景比主体暗两档”）")
    if re.search(r"粒子系统|粒子", t):
        sized = re.search(rf"(?:{PARTICLE_NOUN})[^。；]{{0,30}}{SIZE_UNIT}|{SIZE_UNIT}[^。；]{{0,8}}(?:{PARTICLE_NOUN})", t)
        if not sized:
            say("粒子没写大小（带毫米、厘米这类单位）")
        layered = re.search(r"前景[^。]{0,40}(少|稀|大|虚|糊)[^。]{0,60}(远|后)[^。]{0,40}(密|小|细)", t)
        if not layered:
            say("粒子没按前后分层（前景的少而大、虚焦，远处的密而小）")
    blocks = [b for b in re.split(r"^(?=第\s*[\d.]+\s*–\s*[\d.]+\s*秒（)", act, flags=re.M) if re.match(r"第\s*[\d.]+", b)]
    v23 = adv_version(tp_text) >= (2, 3)
    for term in (() if v23 else ("对角线", "三分法")):
        n = sum(1 for b in blocks if term in b)
        if n > 1:
            say(f"“{term}”用在了 {n} 段里，同一条片子里最多用一次，换成别的构图手法")
    size_pat = r"占[了满]?[^。]{0,6}(画面|画幅)|画面的?(一半|大半|小半|[二三四五六]分之[一二]|一小块|一角)"
    sized_segs = sum(1 for b in blocks if re.search(size_pat, b))
    if v23:
        route = _route(act)
        sized_segs += len(re.findall(size_pat, route))
    if sized_segs < 2:
        say(f"只有 {sized_segs} 段写了主体在画面里占多大，至少 2 段")
    for it in re.findall(r"^\d+\.\s*(.+)$", eff, re.M):
        head, _, body = it.partition("：")
        if re.search(r"材质|质感", head):
            if len(re.findall(REAL_NUM, body)) < 3:
                say("质感那一条至少写 3 种主材质各自可测的物理特征（带单位）")
            if "高光" not in body:
                say("质感那一条没写高光：每种材料的高光是宽是窄、是锐是糊")

GENRE = r"(?:纪录片|广告|电影|大片|短片|冒险片|文艺片|灾难片|山水画|画|绘本|摄影|动画)"
PAINTERLY = r"水墨|山水画|三渲二|平涂|描边|赛璐璐|油画感|水彩感|版画感"


def _neg_free(text):
    """去掉“别/不要/不能……”这类否定句，剩下的才算正面要求。"""
    return "。".join(c for c in re.split(r"[。；]", text) if not re.search(r"别|不[要能做用是准拿靠以许叠画加]|禁忌|禁止|避免", c))


def _check_style_mix(t, tp_text, light, limit):
    """进阶版 1.3：一个主风格，最多借一种镜头或光的手法；冲突的风格不能叠在一起。1.3 以下只提醒。"""
    say = err if adv_version(tp_text) >= (1, 3) else warn
    intro = re.sub(r"^.*?没有声音。", "", t.split("## 场景和主体")[0], count=1, flags=re.S)
    anchors = re.findall(rf"像[^。：]{{0,40}}?{GENRE}", intro)
    if len(anchors) > 1:
        say(f"开头有 {len(anchors)} 个风格参照（{'；'.join(a[:16] for a in anchors)}），只留一个主风格")
    first = re.split(r"[：:]", intro, 1)[0]
    if re.search(r"又有|又像|同时又|只是[^。]{0,20}(一点|换成|改成|再)|带一点[^。]{0,10}(感|气魄|味|风)|混合|融合", first):
        say("风格参照那句用了“又有/只是……一点/带一点……感”这类叠风格的句式，只写一个主风格")
    body = _neg_free(t.replace(limit, ""))
    m = re.search(PAINTERLY, body)
    photoreal = _is_photoreal(t, tp_text)
    if m and photoreal:
        say(f"写实渲染的片子里出现了“{m.group(0)}”，渲染风格只能二选一")
    if re.search(r"定格(?:动画|短片|片|跳帧)", body) and "运动模糊" in body:
        say("写了定格（动画/短片），又要运动模糊和流畅动作，两种节奏只能选一种")
    tone_m = re.search(r"\*\*视觉基调\*\*[：:]\s*(\S+)", tp_text or "")
    tone = tone_m.group(1) if tone_m else ""
    anchor_txt = "".join(anchors)
    bad_pairs = {"奇幻史诗": r"纪录片", "温馨童话": r"纪录片", "自然纪录": r"童话|绘本|动画|奇幻", "东方意境": r"山水画|水墨|霓虹", "产品广告": r"纪录片|灾难片", "夜景都市": r"黑色电影"}
    if tone == "东方意境" and not photoreal:
        bad_pairs["东方意境"] = r"霓虹"
    if tone in bad_pairs and re.search(bad_pairs[tone], anchor_txt):
        say(f"视觉基调是{tone}，风格参照却是“{anchors[0][:16]}…”，两者的运镜、调色或景深要求互相打架")
    if "Punchy" in light:
        hot = len(re.findall(r"霓虹|荧光|原色|糖果|高饱和", body))
        if hot >= 3 or re.search(r"\| 色彩基调 \| 高饱和明快", tp_text or ""):
            say("题材本身颜色就很鲜（霓虹、原色、糖果等），再选 Punchy 会溢色，改用 Base Contrast 或 Medium High Contrast")
    tag = re.search(r"\| 色彩基调 \| ([^|]+)\|", tp_text or "")
    if tag and "黑金奢华" in tag.group(1) and tone != "产品广告":
        say("色彩基调标签“黑金奢华”是产品广告用的，和视觉基调对不上")

def _check_term_list(t, tp_text):
    """制作底线清单里列出的专业术语和近景贴图精度，必须真的写进主文件。"""
    m = re.search(r"\*\*本片要用的专业术语\*\*[：:](.+)", tp_text or "")
    if m:
        terms = [x.strip(" 。") for x in re.split(r"[、，,]", re.sub(r"（[^）]*）|\([^)]*\)", "", m.group(1))) if x.strip(" 。")]
        miss = [x for x in terms if x not in t]
        if miss:
            err(f"制作底线清单里的专业术语有 {len(miss)} 个没写进主文件：{'、'.join(miss)}（补进主文件，或从清单里删掉片子确实不用的）")
    if not re.search(r"近景贴图精度|\d+\s*K\s*贴图|贴图[^。]{0,6}\d+\s*K", t):
        err("主文件没写近景贴图精度（例如“近景贴图精度 4K”）")

def _check_organisms(t, tp_text):
    """动植物：比例要先用侧面剪影自查；拍不出来的高频振翅要写成虚影或放慢。只提醒。"""
    cat = re.search(r"\*\*主类目\*\*[：:]\s*(\S+)", tp_text or "")
    if cat and cat.group(1).startswith("角色动画/动物") and not re.search(r"灰模|剪影[^。]{0,20}(比例|对一下|对照)|侧面[^。]{0,10}剪影", t):
        warn("动物做主体时，写一句灰模自查（侧面剪影加四分之三角度两张灰模，对比例）")
    for m in re.finditer(r"(?:振翅|扇翅|翅膀[^。]{0,12}?扇)[^。]{0,20}?每秒[^。]{0,6}?(\d+)", t):
        if int(m.group(1)) >= 15:
            sent = t[max(0, m.start() - 80): m.end() + 120]
            if not re.search(r"虚影|模糊|高速摄影|放慢", sent):
                warn(f"写了每秒 {m.group(1)} 次的振翅，30 帧/秒拍不出来，写成运动模糊的虚影或按高速摄影放慢")

PRIMS = r"立方体|正方体|长方体|圆柱体?|球体|UV 球|圆球|圆锥体?|圆环|三棱柱|胶囊体"


def _check_primitive(t, tp_text, v38=False):
    """进阶版 1.4：要有灰模自查；正文不能正面写用基本几何体来做东西。1.3 及以下不查。3.8 起不查灰模自查（主文件不写检查步骤）。"""
    if adv_version(tp_text) < (1, 4):
        return
    if not v38 and not re.search(r"灰模|白模", t):
        err("缺少灰模自查（例如“开工前先渲两张灰模，一张侧面剪影、一张四分之三角度，看比例和有没有几何体拼出来的地方”）")
    cat = re.search(r"\*\*主类目\*\*[：:]\s*(\S+)", tp_text or "")
    if cat and cat.group(1).startswith("图形动画/几何图形"):
        return
    body = _neg_free(t)
    m = re.search(rf"(?:用|拿|以|靠)[^。，；]{{0,8}}(?:{PRIMS})[^。；]{{0,12}}?(?:做|当|拼|堆|凑|搭|组成|代替)", body)
    if m:
        err(f"正文里正面写了用基本几何体做东西：“{m.group(0)}”，改写成真正的起形方法（见 references/anti-primitive.md）")

def _tag(tp_text, group):
    m = re.search(rf"\|\s*{group}\s*\|\s*([^|]+?)\s*\|", tp_text or "")
    return m.group(1) if m else ""


def _is_photoreal(t, tp_text):
    """按考点说明的标签判断是不是写实渲染：视觉造型是“写实”，渲染风格是“真实渲染”。没有标签时看主文件有没有“照片级写实”。"""
    shape, render = _tag(tp_text, "视觉造型"), _tag(tp_text, "渲染风格")
    if shape or render:
        return shape.strip() == "写实" and ("真实渲染" in render or not render)
    return "照片级写实" in t


def _stylized(t, tp_text):
    """进阶版 2.1 起的风格化任务：按 references/stylized.md 的规则查。"""
    return adv_version(tp_text) >= (2, 1) and not _is_photoreal(t, tp_text)


DYN_CLASSES = {
    "A": r"冲出|爬|跑|游动|飞出|飞过|往前推|漂|驶|横穿|滑下|钻|下坠",
    "B": r"形变|变形|形态键|展开|鼓起|缩回|卷曲|生长|化成|羽化|下凹|膨胀|弯下",
    "C": r"齿轮|联动|铰链|传动|开合|擒纵|转盘|轮系|伸缩",
    "D": r"余摆|二级摆动|滞后|慢半拍|跟着晃|轻颤|颤一下|弹回",
    "E": r"液体|水冠|水珠|浪|涟漪|水流|洪流|溅|滴水|水帘|雨滴",
    "F": r"烟|雾|蒸汽|水汽|沙尘|热气",
    "G": r"粒子|火星|落叶|雪花|浮尘|灰尘|沙粒|种子|冰晶|孢子",
    "H": r"布料|帆|绳|柔体|缆|电线|柳条|染布|床单|旗",
    "I": r"刚体|碰撞|撞上|砸|滚|弹跳|碎块|碎成",
    "J": r"群集|一排接一排|一层接一层|一座接一座|依次|鸟群|鱼群|鸽群|蚂蚁|Boids|一串串",
    "K": r"闪电|扫过|光柱|亮起|熄灭|暗下去|光斑|日出|变暗",
    "L": r"打湿|变湿|变干|发光|结冰|褪色|变深|变透明|亮痕|化开",
    "M": r"被[^。]{0,6}(?:惊|吹|砸|冲|震|压|带|卷)|扬起|压弯|惊起|震落",
    "N": r"远处[^。]{0,16}(?:动|飘|走|晃|闪|推|翻|点头)|云[^。]{0,4}(?:走|移)",
}
ANIMALS = r"甲虫|步甲|蚂蚁|蜻蜓|蝴蝶|蜜蜂|蜗牛|螃蟹|寄居蟹|海鸥|鸽子|鸽群|鸟|鱼|猫|狗|鹿|海龟|青蛙|鲲"
NOT_ANIMAL = r"鸟笼|铅笔猫|画的猫|猫头鹰形|雀斑|鼠标|龟裂|龟背纹|蜂窝|蜂蜡|燕尾|鹰嘴|鸭舌|牛仔|羊毛|狗尾巴草|鱼尾纹|鱼鳞瓦|鱼鳞纹|鱼鳞状|鱼骨|鱼肚白|鱼线|鱼竿|鱼丸|鸟瞰|鸟巢蕨|鸟居|猫眼|猫爪纹|狗尾草|马赛克|马路|马头墙|蝴蝶结|蝶形|龙骨|龙脑香|龙头"


def _fauna_text(text):
    return re.sub(NOT_ANIMAL, "", text)


def _check_dyn_cover(t, tp_text):
    """进阶版 1.4：动态形式按 A–N 至少 10 类、四层齐全。按关键词估算，只提醒。"""
    if adv_version(tp_text) < (1, 4):
        return
    body = _neg_free(section(t, "## 动作和镜头", "## 底线和限制"))
    got = {k for k, pat in DYN_CLASSES.items() if re.search(pat, body)}
    layers = {"主动作": "ABC", "次级": "DGE", "环境响应": "M", "氛围": "NK"}
    miss = [n for n, ks in layers.items() if not any(k in got for k in ks)]
    need_n = 8 if adv_version(tp_text) >= (2, 7) else 10
    if len(got) < need_n or miss:
        warn(f"动态形式大约覆盖了 {len(got)} 类（{''.join(sorted(got))}），要至少 {need_n} 类"
             + (f"，缺少{'、'.join(miss)}层" if miss else "") + "（分类见 references/richness-dynamics.md）")
    scene = _fauna_text(section(t, "## 场景和主体", "## 动作和镜头"))
    if re.search(ANIMALS, scene) and not re.search(r"体长|翼展|身长|\d+\s*条腿|\d+\s*节|\d+\s*对", scene):
        warn("场景里有动物，但没写结构拆解（体长比例、腿和节的数量等，见 references/organisms.md）")

CLIP_METHOD = r"碰撞|障碍物|厚度|碰撞距离|实体化|边距|子步|品质步数|效果器"


def _check_clipping(t, tp_text):
    """防穿模（1.5 起，所有进阶版任务都查）：接触清单、重模拟的碰撞做法、走路爬行的反向动力学和贴地。"""
    sents = re.split(r"[。\n]", t)
    if not any(re.search(r"线框|X 射线|逐帧", x) and len(re.findall(r"第\s*[\d.]+\s*秒", x)) >= 3 for x in sents):
        err("缺少接触清单（一句话列 3–5 个“第 S 秒 + 谁和谁”的关键接触，写明用线框和 X 射线视图逐帧看）")
    eff = section(t, "## 关键效果和做法", "## 灯光和画面")
    for it in re.findall(r"^\d+\.\s*(.+)$", eff, re.M):
        if any(re.search(p, it) for p in HEAVY_SIMS.values()) and not re.search(CLIP_METHOD, it):
            err(f"关键效果“{it.split('：')[0][:14]}…”用了重模拟，但没写碰撞体或障碍物的做法（厚度、碰撞距离、步数等）")
    if re.search(r"步态|助跑|爬行|行走|走路|步足|横着走|迈步", t):
        if "反向动力学" not in t or not re.search(r"地板约束|缩裹约束|锁住|贴住|贴地|不滑|不打滑", t):
            err("有走路或爬行的动作，要写反向动力学和贴地、锁脚的做法（地板约束或缩裹约束、支撑脚锁住）")


def _clauses(text):
    body = text.split("\n", 3)[-1]
    out = set()
    for c in re.split(r"[。；！？\n]", body):
        c = re.sub(r"\s+", "", c)
        if len(c) >= 18 and not c.startswith(("#", "可借助", "视觉基调")):
            out.add(c)
    return out


def _check_reuse(t, folder):
    """同一仓库里其他进阶版任务的正文：整句重复太多时提醒。"""
    root = os.path.dirname(os.path.abspath(folder))
    mine = _clauses(t)
    me = os.path.abspath(folder)
    hits = []
    for tp in glob.glob(os.path.join(root, "*", "*考点说明.md")):
        d = os.path.dirname(os.path.abspath(tp))
        if d == me:
            continue
        try:
            if not is_adv(open(tp, encoding="utf-8-sig").read()):
                continue
            mains = [f for f in glob.glob(os.path.join(d, "*.md")) if "考点说明" not in f and "执行清单" not in f]
            if not mains:
                continue
            other = _clauses(open(mains[0], encoding="utf-8-sig").read())
        except OSError:
            continue
        same = mine & other
        if len(same) >= 4:
            hits.append((len(same), os.path.basename(d), sorted(same, key=len)[-1]))
    for n, name, ex in sorted(hits, reverse=True)[:3]:
        warn(f"和“{name}”有 {n} 句一模一样（例如“{ex[:24]}…”），换成这条片子自己的说法")


TREES = r"树干|树皮|主干|胸径|老树|古树|老樱"
BUILDS = r"砖墙|砖楼|灰泥|石墙|石垣|瓦片|木构|老楼|楼群|仓库|寺|塔楼|城堡|城墙|民居|骑楼|吊脚楼"
WEATHER = r"返潮|泥溅|流痕|水痕|青苔|地衣|锈痕|锈迹|磨亮|磨凹|剥落|霉斑|盐霜|积灰|雨渍|水位线"
FAUNA = ANIMALS + r"|鸭|鳐|鹰|熊|狐|狼|蟹|蛇|蜥|巨兽|鹤|鹭|蜂"


def _check_surface(t, tp_text, v38=False):
    """进阶版 1.6：材质细节。写实任务里的树、建筑和动物，表面要写到能落地（见 references/surface-detail.md）。"""
    if adv_version(tp_text) < (1, 6) or not _is_photoreal(t, tp_text):
        return
    cat = re.search(r"\*\*主类目\*\*[：:]\s*(\S+)", tp_text or "")
    cat = cat.group(1) if cat else ""
    if not (cat.startswith("场景动画") or (v38 and cat.startswith("现象动画"))) or "玩具" in cat:
        return
    scene = section(t, "## 场景和主体", "## 动作和镜头")
    sents = re.split(r"[。\n]", t)
    if len(re.findall(TREES, scene)) >= 2:
        if not re.search(r"根张|板根", t):
            err("写实场景里有树，但没写根张或板根（树干贴地处怎么张开、怎么埋进土里，见 references/surface-detail.md 第二节）")
        if not any("树皮" in s and re.search(r"\d+\s*(?:厘米|毫米)", s) for s in sents):
            err("写了树，但树皮没写带单位的起伏（沟深、脊宽或鳞块大小，例如“沟深 2–4 厘米”）")
        if not re.search(r"顺着树干|沿着?树干|三平面", t):
            err("树皮没写贴图方向（顺着树干往上走，分叉和根张用三平面投影贴图）")
    if re.search(BUILDS, scene):
        got = set(re.findall(WEATHER, t))
        if len(got) < 2:
            err("写实场景里有建筑，但按高度和朝向分布的风化不到两处（返潮、泥溅、流痕、青苔、锈痕、磨亮等，见 references/surface-detail.md 第四节）")
    if len(re.findall(FAUNA, _fauna_text(scene))) >= 3 and not re.search(r"(?:毛|羽|鳞|甲壳|皮|刻点|盾鳞|骨板)[^。]{0,30}?\d+\s*(?:厘米|毫米)", t):
        err("写实场景里有动物，但表皮没写到带单位的尺寸（毛长、羽片、鳞片、刻点或褶皱，见 references/surface-detail.md 第三节）")


FAUNA_WIDE = r"鳄|鸟|鸽|鸦|鸭|鹅|鹰|雀|燕|鹤|鹭|鸥|鱼|鲑|鳐|鲸|蟹|虾|蚁|蝶|蛾|蜂|蜓|甲虫|蜗牛|蛙|蛇|蜥|龟|狐|狼|鹿|熊|猫|狗|猴|鼠|巨兽"


def _check_animals(t, tp_text, folder, v38=False):
    """进阶版 1.7：写实场景里动物是主要元素时，按 references/animals.md 写到结构、表皮、动作数值和接触。"""
    if adv_version(tp_text) < (1, 7) or not _is_photoreal(t, tp_text):
        return
    cat = re.search(r"\*\*主类目\*\*[：:]\s*(\S+)", tp_text or "")
    if not cat or not (cat.group(1).startswith("场景动画") or (v38 and cat.group(1).startswith("现象动画"))):
        return
    scene = _fauna_text(section(t, "## 场景和主体", "## 动作和镜头"))
    if len(re.findall(FAUNA_WIDE, scene)) < 3:
        return
    body = _fauna_text(t)
    if not re.search(r"体长|翼展|身长|肩高|体高", scene):
        err("动物：没写体长、翼展或肩高（按相对体长写比例，见 references/animals.md）")
    if not re.search(r"\d+\s*(?:条腿|条附肢|节|根(?:初级|次级|飞羽|尾羽)|片翅|对)|[一二三四五六七八两]\s*(?:条腿|对)|\d+ 条", scene):
        err("动物：结构拆解没写到数量（腿几条、每条几节、飞羽几根、鳍或翅几片）")
    if not re.search(r"(?:毛|羽|鳞|甲壳|皮|刻点|盾鳞|骨板|鳍)[^。]{0,30}?\d+\s*(?:厘米|毫米)", body):
        err("动物：表皮没写到带单位的尺寸")
    if not re.search(r"沾|挂着|裹着|带着[^。]{0,6}(?:泥|水|沙|雪|灰|盐)|嵌[^。]{0,4}(?:沙|泥)", body):
        err("动物：没写身上沾了什么环境（泥、水珠、沙、雪、灰、盐）")
    if not re.search(r"每秒[^。]{0,12}\d|\d+\s*(?:次|下)\s*/\s*秒|每分钟[^。]{0,8}\d", body):
        err("动物：动作没写真实数值（速度、每秒几步、几次扇翅或摆尾）")
    if not re.search(r"Rigify|骨骼", body):
        err("动物：没写绑定（用哪套 Rigify 模板或骨骼链）")
    rp = os.path.join(folder, "rubric.json")
    dims = {}
    if os.path.exists(rp):
        try:
            dims = {c["dimension"]: c for c in json.loads(open(rp, encoding="utf-8").read())["criteria"]}
            if "动物形体与动作" not in dims or not dims["动物形体与动作"].get("critical"):
                err("动物：rubric 缺少关键项“动物形体与动作”")
        except Exception:
            pass
    if adv_version(tp_text) < (1, 8):
        return
    if re.search(r"毛|羽", scene) and not re.search(r"曲线毛发|毛发系统|(?:羽|羽片|羽毛)[^。]{0,20}实例化|实例化[^。]{0,20}(?:羽|羽片|羽毛)", body):
        err("动物（1.8）：毛和羽不能只靠贴图，写曲线毛发或用几何节点按羽区一片片实例化")
    if not re.search(r"角膜|瞳孔|虹膜", body):
        err("动物（1.8）：中景以上的动物要写眼睛结构（角膜和反光、虹膜、按物种的瞳孔形状）")
    if re.search(r"腿|爪|蹄|趾|足", scene) and not (re.search(r"反向动力学", body) and re.search(r"锁住|锁脚|地板约束|缩裹约束|包住|扣住|贴住", body)):
        err("动物（1.8）：有腿的动物要写反向动力学加地板约束或缩裹约束，支撑脚锁住、爪包住栖木")
    if not re.search(r"不比[^。]{0,16}(?:鲜|艳)|按真实物种|按物种", body):
        warn("动物（1.8）：写一句颜色按真实物种、不比环境更鲜")
    an = dims.get("动物形体与动作", {}).get("score_anchors", {}).get("0", "")
    if dims.get("动物形体与动作") and not re.search(r"玩具|游戏模型", an):
        err("动物（1.8）：rubric“动物形体与动作”的 0 分锚点要写到“看起来像玩具或游戏模型”")


WHEELED = r"轿车|汽车|小车|公交|巴士|卡车|货车|SUV|跑车|摩托|电车|火车|列车|车厢"


def _check_vehicles(t, tp_text, folder):
    """进阶版 1.9：载具动画的主体，按 references/vehicles.md 写到比例、表面、内部结构、材质分层、使用痕迹和运动。"""
    if adv_version(tp_text) < (1, 9):
        return
    cat = re.search(r"\*\*主类目\*\*[：:]\s*(\S+)", tp_text or "")
    cat = cat.group(1) if cat else ""
    if not cat.startswith("载具动画"):
        return
    scene = section(t, "## 场景和主体", "## 动作和镜头")
    if not re.search(r"(?:分缝|缝)[^。]{0,16}\d+(?:–\d+)?\s*(?:毫米|厘米)|\d+(?:–\d+)?\s*(?:毫米|厘米)[^。]{0,8}(?:的分缝|的缝|间隙)", t):
        err("车辆（1.9）：没写分缝或间隙的宽度（带毫米或厘米，见 references/vehicles.md 第三节）")
    if not re.search(r"清漆|闪片|底漆|色漆|涂层", t):
        err("车辆（1.9）：没写漆面分层（底漆、色漆、清漆或金属闪片）")
    marks = set(re.findall(r"泥点|泥带|泥|刹车粉|划痕|漆点|虫渍|水渍|掉漆|磨亮|油渍|积碳|焊痕|积灰|锈", t))
    if len(marks) < 2:
        err("车辆（1.9）：使用痕迹不到两处（泥、刹车粉、划痕、掉漆、磨亮、油渍等，按位置分布）")
    wheeled = cat.startswith("载具动画/陆地载具") or len(re.findall(WHEELED, scene)) >= 3
    if wheeled:
        if not (re.search(r"车长|全长|车身长", scene) and re.search(r"轴距|转向架", t)):
            err("车辆（1.9）：轮式车辆要写车长和轴距（或转向架中心距）")
        if not re.search(r"(?:轮胎|车轮|轮辋)[^。]{0,20}(?:\d+\s*(?:厘米|寸|毫米)|R\d+)", t):
            err("车辆（1.9）：没写轮胎或车轮的尺寸")
        if not re.search(r"特征线|腰线|肩线", t):
            err("车辆（1.9）：没写车身的特征线（肩线、腰线）")
        if not re.search(r"反射碗|透镜|灯珠|灯腔", t):
            err("车辆（1.9）：车灯没写内部结构（反射碗或透镜、灯珠、灯腔）")
        if not re.search(r"轮辋|辐条|刹车盘|卡钳|胎面|轮缘", t):
            err("车辆（1.9）：轮子没写内部结构（轮辋、辐条、刹车盘、卡钳、胎面花纹）")
        if not re.search(r"不打滑|轮半径|半径|按行驶距离|Rigacar", t):
            err("车辆（1.9）：没写车轮转速和车速的联动（不打滑，或用 Rigacar 按行驶距离转）")
        if not re.search(r"侧倾|点头|点下|抬头|微抬|悬挂|转向架", t):
            err("车辆（1.9）：没写车身姿态（加速抬头、刹车点头、转弯侧倾或悬挂）")
    m = re.search(r"车标|品牌标|车牌号", _neg_free(t))
    if m:
        err(f"车辆（1.9）：正文正面写了“{m.group(0)}”，车辆不出现车标和可读车牌")
    rp = os.path.join(folder, "rubric.json")
    if os.path.exists(rp):
        try:
            dims = {c["dimension"]: c for c in json.loads(open(rp, encoding="utf-8").read())["criteria"]}
            if "车辆造型与运动" not in dims or not dims["车辆造型与运动"].get("critical"):
                err("车辆（1.9）：rubric 缺少关键项“车辆造型与运动”")
        except Exception:
            pass


def _check_lighting(t, tp_text, folder, v38=False):
    """进阶版 2.0：光影写到有物理依据（见 references/lighting.md）。"""
    if adv_version(tp_text) < (2, 0):
        return
    light = section(t, "## 灯光和画面", "## 底线和限制")
    intro = t.split("## 场景和主体")[0]
    if _stylized(t, tp_text):
        if not v38 and not re.search(r"灰度|去色|剪影", light):
            err("风格化（2.1）：海报帧自查没写灰度或剪影检查（见 references/stylized.md 第一节）")
        if not re.search(r"跳出来|分出来|分开|分离|勾出", light):
            err("光影（2.0）：没写主体靠什么从背景里跳出来（亮暗、冷暖、轮廓、焦外里至少两种）")
        return
    if not re.search(r"曝光值|EV\s*\d|\d[\d,]*\s*(?:勒克斯|lx|流明)|像[^。]{0,12}(?:阴天|晴天|正午|傍晚|黄昏|夜里|雨夜|深夜|夜晚|夜|月夜|室内|清晨|日出|日落|蓝调)[^。]{0,12}那么亮", light):
        err("光影（2.0）：“灯光和画面”没写整体亮度（曝光值，或照度、流明，或“像阴天正午那么亮”，见 references/lighting.md 第一节）")
    if not re.search(r"张角|角度约|见方|光源[^。]{0,12}(?:\d|很?[大小])|\d+(?:\.\d+)?\s*米[^。]{0,4}(?:宽|长|外|远)|整片[^。]{0,8}(?:天|柔光)|整个天空|大柔光|火苗[^。]{0,8}[大小]|指头大", light):
        err("光影（2.0）：没写影子软硬的依据（光源多大、离多远，或太阳的张角，见 references/lighting.md 第二节）")
    studio = re.search(r"棚|柔光箱", light)
    if re.search(r"太阳|阳光|夕阳|朝阳", _neg_free(re.sub(r"没有[^。，；]{0,6}(?:阳光|太阳)", "", light))) and not studio:
        if not re.search(r"(?:离地平线|高度|仰角|高约)[^。]{0,8}\d+\s*°|\d+\s*°[^。]{0,6}(?:高|仰角)", light):
            err("光影（2.0）：外景写了太阳，但没写太阳高度（离地平线几度，见 references/lighting.md 第三节）")
        if not re.search(r"(?:太阳|阳光|夕阳|朝阳)[^。]{0,40}(?:镜头|画面)[^。]{0,6}(?:左|右|前|后|对面|背后|身后|正对)|(?:左|右)(?:前|后)方|镜头(?:背后|身后|对面)|[东西南北]边|山口", light):
            err("光影（2.0）：外景写了太阳，但没写太阳在镜头的哪个方位（逆光、左后方等）")
    mt = re.search(r"\*\*视觉基调\*\*[：:]\s*(\S+)", tp_text or "")
    tone = mt.group(1) if mt else ""
    if tone == "夜景都市" or re.search(r"夜景|深夜|雨夜|夜里", intro):
        ks = set(re.findall(r"(\d[\d,]*)\s*K\b", light))
        if len(ks) < 2:
            err("光影（2.0）：夜景至少写两种色温的实用光，并写清各自照亮哪里（见 references/lighting.md 第四节）")
    if not re.search(r"曝光以[^。]{0,30}为准|中灰", light):
        err("光影（2.0）：没写曝光基准（“曝光以受光的××为准”或用 18% 中灰卡，见 references/lighting.md 第六节）")
    if not v38 and not re.search(r"伪色|False Color|去色|灰度", light):
        err("光影（2.0）：海报帧自查没写用伪色和灰度检查（见 references/lighting.md 第六节）")
    if not re.search(r"跳出来|分出来|分开|分离|勾出", light):
        err("光影（2.0）：没写主体靠什么从背景里跳出来（亮暗、冷暖、轮廓、焦外里至少两种，见 references/lighting.md 第五节）")
    rp = os.path.join(folder, "rubric.json")
    if os.path.exists(rp):
        try:
            dims = {c["dimension"]: c for c in json.loads(open(rp, encoding="utf-8").read())["criteria"]}
            dn = "光影与画质" if adv_version(tp_text) >= (2, 7) else "光影与曝光"
            if dn not in dims or not dims[dn].get("critical"):
                err(f"光影（2.0）：rubric 缺少关键项“{dn}”")
        except Exception:
            pass


STYLE_KIND = [
    ("三渲二", lambda tags, t: "平涂描边" in tags or re.search(r"三渲二|赛璐璐|日式动画", t)),
    ("水墨", lambda tags, t: "水墨" in tags),
    ("手作定格", lambda tags, t: re.search(r"黏土|毛毡|纸艺", tags) or re.search(r"定格", tags)),
    ("低多边形体素", lambda tags, t: re.search(r"低多边形|体素", tags)),
    ("潮流插画", lambda tags, t: "渐变柔光" in tags),
    ("绘画感", lambda tags, t: re.search(r"油画|水彩", t)),
    ("卡通", lambda tags, t: "卡通" in tags),
]
STYLE_REQ = {
    "三渲二": [(r"[两二三四]\s*阶|\d\s*阶", "明暗分几阶"), (r"Shader to RGB", "Shader to RGB"),
             (r"Line Art|Freestyle|外壳描边|反转法线|实体化修改器", "描边做法（Line Art、Freestyle 或外壳描边）")],
    "水墨": [(r"焦|浓淡|[四五]\s*阶", "墨色分阶"), (r"Line Art|Freestyle|线", "线的做法"), (r"宣纸|纸纹|纸色", "宣纸或纸色")],
    "手作定格": [(r"指纹|绒毛|纤维|折痕|毛边|按压", "材料痕迹（指纹、绒毛、纸纤维、折痕）"),
              (r"二拍|三拍|一拍|每秒\s*\d+\s*个|拍子", "动作的拍数（二拍、三拍）")],
    "低多边形体素": [(r"\d+\s*个面|几十个面|二三十个面|方块\s*\d|\d+\s*厘米的方块|每个方块", "面数或方块尺寸"),
                (r"平直着色|顶点颜色", "平直着色或顶点颜色")],
    "潮流插画": [(r"渐变", "渐变背景"), (r"糖果色|马卡龙|色板", "色板")],
    "绘画感": [(r"Kuwahara|笔触", "Kuwahara 滤镜或笔触"), (r"画布|水彩纸|纸纹", "画布或纸的纹理")],
    "卡通": [(r"倒角|圆角", "统一的圆角或倒角"), (r"挤压拉伸|预备动作|夸张", "卡通的动作原则（挤压拉伸、预备动作）")],
}


def _check_stylized(t, tp_text, folder):
    """进阶版 2.1：风格化任务按 references/stylized.md 查。"""
    if not _stylized(t, tp_text):
        return
    tags = " ".join(_tag(tp_text, g) for g in ("视觉造型", "渲染风格", "材质质感", "动态节奏"))
    kinds = [k for k, f in STYLE_KIND if f(tags, _neg_free(t))]
    if not re.search(r"风格[^。]{0,20}(?:是|：|按)|整片是[^。]{0,20}风格", t):
        err("风格化（2.1）：没写一句风格设定（整片是哪种风格、简化到什么程度，见 references/stylized.md 第一节）")
    if not re.search(r"色板|设计稿", t):
        err("风格化（2.1）：没写“颜色以色板为准”（风格化的颜色是设计出来的）")
    if not re.search(r"阴影[^。]{0,12}(?:是|偏|往|色)", t):
        err("风格化（2.1）：没写阴影是什么颜色（例如“阴影偏紫灰”）")
    if not re.search(r"不闪|不抖|不爬|闪烁|防闪", t):
        err("风格化（2.1）：没写色阶、描边或笔触的防闪做法")
    if not kinds:
        warn("风格化（2.1）：认不出是哪种风格，请检查“视觉造型”“渲染风格”“材质质感”标签")
    for k in kinds[:1]:
        for pat, label in STYLE_REQ[k]:
            if not re.search(pat, t):
                err(f"风格化（2.1）：{k}没写{label}（见 references/stylized.md）")
    cat = re.search(r"\*\*主类目\*\*[：:]\s*(\S+)", tp_text or "")
    if (2, 9) <= adv_version(tp_text) < (3, 1) and cat and cat.group(1).startswith("角色动画/动物") and "卡通" in tags:
        m = re.search(r"识别特征[：:]([^\n]+)", t)
        if not m or len([x for x in re.split(r"[；;]", m.group(1)) if x.strip()]) < 5:
            err("风格化（2.9）：卡通动物要写一句“识别特征：”，至少 5 处，用“；”隔开，每处写形状、位置和大小（见 references/stylized.md 第二节）")
        if not re.search(r"色块[^。]{0,40}(?:照片|参考)|(?:照片|参考)[^。]{0,40}色块", t):
            err("风格化（2.9）：灰模自查要加一张只有色块的正面和侧面图，和这个物种的照片比色块位置")
    if re.search(r"照片贴图|毛孔|返潮|青苔", _neg_free(t)):
        warn("风格化（2.1）：正文正面写了照片贴图、毛孔或写实风化，风格化片子一般不叠写实细节")
    rp = os.path.join(folder, "rubric.json")
    if os.path.exists(rp):
        try:
            dims = {c["dimension"]: c for c in json.loads(open(rp, encoding="utf-8").read())["criteria"]}
            dn = "风格与画质" if adv_version(tp_text) >= (2, 7) else "风格一致性"
            if dn not in dims or not dims[dn].get("critical"):
                err(f"风格化（2.1）：rubric 缺少关键项“{dn}”")
        except Exception:
            pass


CHAR_EMO = r"期待|开心|高兴|兴奋|得意|满足|放松|疲惫|累|困|紧张|害怕|慌|好奇|犹豫|惊讶|吃惊|委屈|失落|生气|着急|害羞|专注|不耐烦|骄傲|心疼"
CHAR_EYEW = r"眼睛|眼神|视线|目光|眼珠|摄像头|镜头模组"
CHAR_EYE = r"角膜缘|角膜|虹膜|眼睑|泪线|泪阜|眼白|睫毛"
CHAR_FACE = r"眉弓|颧骨|鼻梁|下颌|鼻唇沟|颊脂|人中|下巴"
CHAR_AU = r"眉头内侧上抬|眉尾上抬|皱眉|眯眼|睁大|脸颊上提|嘴角上扬|嘴角下拉|抿嘴|皱鼻|上唇上提|下巴上推|嘴角往两侧"
CHAR_UNCANNY = [r"湿润|反光", r"焦点", r"眨眼", r"次表面散射", r"牙齿|牙龈", r"眼轮匝肌", r"不对称", r"呼吸", r"发际线", r"胸锁乳突肌|脖子"]
ROBOT_KNOWN = (r"Atlas|Optimus|Spot|Sophia|Ameca|ASIMO|Figure 0\d|Unitree|宇树|波士顿动力|擎天柱|阿特拉斯|"
               r"终结者|T-800|瓦力|WALL-E|超能陆战队|高达|新世纪福音战士|变形金刚|阿童木|哆啦A梦|机器猫|C-3PO|R2-D2|BB-8|钢铁侠|"
               r"Ex Machina|底特律|Detroit|西部世界|赛博坦")
ROBOT_DRIVES = r"发条|蒸汽活塞|气缸|凸轮|擒纵|无刷电机|电机|减速器|推杆|丝杠|液压缸|人工肌肉|钢丝绳|同步带|连杆|舵机"
PEOPLE = r"行人|路人|人群|老人|小孩|孩子|男人|女人|少年|少女|姑娘|老师傅|游客|乘客|摊主"
LIMBS = r"腿|(?<![山墙])脚(?!下|边)|爪|蹄|前肢|后肢|手臂|胳膊|双手|手指|手掌|(?<![扶把])手(?![工法艺感柄机电])|臂"
CARD = {
    "人物": [(r"\d+\s*岁|岁上下|中年|老年|老人|少年|少女|青年|孩子|小女孩|小男孩", "年龄段"), (r"个头", "头身比"),
           (r"\d+\s*(?:厘米|米)", "身高"), (r"体型|身材|偏瘦|偏胖|壮|瘦|胖", "体型"), (r"脸", "脸型"),
           (r"发", "发型发色"), (r"穿|衣|裙|裤|褂|衫|服", "服装"), (r"性格|脾气|性子", "性格")],
    "机器人": [(r"原型", "原型"), (r"工业写实|消费电子白壳|机械朋克", "外观路线"), (r"\d+\s*(?:厘米|米|毫米)", "尺寸"),
            (r"材料|铝|钢|黄铜|紫铜|铸铁|碳纤维|塑料|橡胶|钛|陶瓷", "主要材料"), (ROBOT_DRIVES, "驱动方式"), (r"自由度", "自由度")],
    "动物": [(r"物种|原型|一只|一头|一条", "物种"), (r"\d+\s*(?:厘米|米|毫米)", "尺寸"), (r"个头|头身", "头身比"),
           (r"性格|脾气|性子", "性格")],
    "幻想生物": [(r"\d+\s*(?:厘米|米|毫米)", "尺寸"), (r"身体[^。；]{0,10}(?:是|由)|做成|质地|材质|像[^。；]{0,8}一样", "身体是什么做的"),
             (r"性格|脾气|性子", "性格")],
    "角色": [(r"\d+\s*(?:厘米|米|毫米)", "尺寸"), (r"性格|脾气|性子", "性格")],
}


def _char_kind(cat):
    if cat.startswith(("角色动画/写实人物", "角色动画/风格化人物")):
        return "人物"
    for k, pre in (("机器人", "角色动画/仿生机器人"), ("动物", "角色动画/动物"), ("幻想生物", "角色动画/幻想生物")):
        if cat.startswith(pre):
            return k
    return "角色"


def _check_character(t, tp_text, folder, v38=False):
    """进阶版 3.1：人物和机器人 skill 并进来以后，角色动画的四类主体（人物、卡通动物和萌宠、幻想生物、仿生机器人）
    都按 references/character-animation.md 查：角色设定、识别特征、表演节拍、眼头身的先后和眨眼、情绪改变节奏、
    IK/FK 和锁脚锁手、镜头路线里交代脸；人物和机器人再按 references/character/ 和 references/robot/ 查专项。"""
    if adv_version(tp_text) < (3, 1):
        return
    mc = re.search(r"\*\*主类目\*\*[：:]\s*(\S+)", tp_text or "")
    cat = mc.group(1) if mc else ""
    if not cat.startswith("角色动画"):
        return
    kind = _char_kind(cat)
    scene = section(t, "## 场景和主体", "## 动作和镜头")
    act = section(t, "## 动作和镜头", "## 关键效果和做法")
    eff = section(t, "## 关键效果和做法", "## 灯光和画面")
    pos = _neg_free(t)
    e0, w0 = len(ERR), len(WARN)

    m = re.search(r"角色设定[：:]([^\n]+)", scene)
    card = m.group(1) if m else ""
    if not m:
        err("“场景和主体”缺少一句“角色设定：”（这个角色是谁、多大、什么性格，见 references/character-animation.md 第二节）")
    else:
        need = CARD[kind] + ([(r"无脸面罩|机械脸|仿生脸", "面部路线")] if cat.endswith("人形机器人") else [])
        miss = [label for pat, label in need if not re.search(pat, card)]
        if miss:
            err(f"“角色设定：”缺少{'、'.join(miss)}")
    if not (re.search(r"原创", scene) and re.search(r"不像|不参照|不照搬", t)):
        err("“场景和主体”要写明角色是原创的，并写一句不像任何真人、现有角色或产品")
    mm = re.search(r"动作捕捉|动捕|面部捕捉|面捕|mocap|Mixamo|动作库", pos, re.I)
    if mm:
        err(f"正文正面写了“{mm.group(0)}”：动作和表情用关键帧、骨骼和形态键做，不用外部动作数据")
    if kind != "人物":
        clauses = [c for c in re.split(r"[。；，,\n]", scene + act)
                   if not re.search(r"没有|没|无|别|不|像|如同|那么|一样|尺度参照|高的", c)]
        mm = re.search(PEOPLE, "。".join(clauses))
        if mm:
            err(f"画面里出现了人（“{mm.group(0)}”）：只有写实人物、风格化人物两类可以有人")
    elif re.search(r"三个人|几个人|一群人|人群", pos):
        err("人物片最多 1–2 个原创人物")
    look = _tag(tp_text, "视觉造型")
    if kind in ("动物", "幻想生物") and look == "写实":
        err(f"{kind}类目按卡通或半写实做（类目表不纳入写实动物和写实幻想生物），检查时要给 --style 卡通或 --style 半写实")

    m = re.search(r"识别特征[：:]([^\n]+)", t)
    if not m or len([x for x in re.split(r"[；;]", m.group(1)) if x.strip()]) < 5:
        err("要写一句“识别特征：”，至少 5 处，用“；”隔开，每处写形状、位置和大小（一眼认出是谁、是什么物种）")
    if kind == "动物" and v38 and look != "写实":
        if not re.search(r"遮罩", t):
            err("卡通动物的色块要写清从哪到哪，用平滑的遮罩（UV 遮罩贴图或几何节点算出的遮罩）做，分界留柔边，别用低面数顶点颜色（见 references/character-animation.md 第二点五节）")
        if re.search(r"曲线毛发|毛发粒子", _neg_free(re.sub(r"胡须[^。]{0,30}", "", t))):
            warn("3D 卡通动物身体不用毛发（天鹅绒着色加一点法线噪波），曲线毛发只用在胡须和少量翘毛上")
    if kind == "动物" and not v38 and not re.search(r"色块[^。]{0,40}(?:照片|参考)|(?:照片|参考)[^。]{0,40}色块", t):
        err("灰模自查要加一张只有色块的正面和侧面图，和这个物种的照片比色块位置")

    m = re.search(r"表演节拍[：:]([^\n]+)", act)
    if not m:
        err("“动作和镜头”缺少一句“表演节拍：”（3–5 拍，每拍写角色想干什么、预备、重心往哪走、停在哪个姿势）")
    else:
        beats = [x for x in re.split(r"[；;]", m.group(1)) if x.strip()]
        if not 3 <= len(beats) <= 5:
            err(f"表演节拍应为 3–5 拍，用“；”隔开，现在有 {len(beats)} 拍")
        for i, b in enumerate(beats, 1):
            if not re.search(r"想|要|打算|决定|忍不住|舍不得|以为|试着|看到|听到|发现|觉得|被|没想到", b):
                err(f"表演节拍第 {i} 拍没写角色想干什么，或是被什么触动的（意图或动机）")
            if not re.search(r"停|定格|顿|僵|稳住|愣|定住", b):
                err(f"表演节拍第 {i} 拍没写停在哪个姿势（定格或停住）")
        for k in ("预备", "重心"):
            if k not in m.group(1):
                err(f"表演节拍没写{k}")
    eyeless = bool(re.search(r"没有眼睛|没长眼睛|无眼", scene))
    face = re.search(r"无脸面罩|机械脸|仿生脸", card + scene)
    if not eyeless:
        if not re.search(rf"(?:{CHAR_EYEW})[^。]{{0,6}}先[^。]{{0,40}}头[^。]{{0,40}}(?:身|肩|躯干|胸|腰|髋|背)", t):
            err("没写眼、头、身的先后（视线先到，头跟上，身体最后转）")
        blink_ok = kind != "机器人" or (face and face.group(0) == "仿生脸")
        if blink_ok and not re.search(r"眨[^。]{0,3}眼[^。]{0,24}(?:\d+(?:\.\d+)?\s*秒|第\s*[\d.]+\s*秒)|(?:第\s*[\d.]+\s*秒|\d+(?:\.\d+)?\s*秒)[^。]{0,24}眨[^。]{0,3}眼", t):
            err("没写眨眼的时机（第几秒眨、隔几秒一次，眨眼跟着转头或想法变化）")
    if not re.search(CHAR_EMO, act):
        err("“动作和镜头”没写角色的情绪（开心、疲惫、紧张、好奇……）")
    elif not re.search(rf"(?:{CHAR_EMO})[^。]{{0,40}}(?:快|慢|幅度|停|拖|收着|弹|节奏|放慢|加快)", act):
        err("没写情绪怎么改变节奏（快慢、幅度、停多久，见 references/character-animation.md 第四节）")
    mb = re.search(r"角色搭建[：:]\s*\n((?:\s*[-·•].+\n?)+)", scene)
    limb_text = (mb.group(1) + card) if mb else scene  # 有角色搭建表时只看角色自己的部位，别把架子腿、桌腿算成角色的腿
    if re.search(LIMBS, limb_text):
        if not re.search(r"(?:IK|反向动力学)[^。]{0,40}(?:FK|正向动力学)|(?:FK|正向动力学)[^。]{0,40}(?:IK|反向动力学)", t):
            err("没写 IK/FK 怎么分工和切换（支撑、抓握用 IK，甩动、挥动用 FK）")
        if not re.search(r"锁脚|锁手|锁住|钉住|钉在|地板约束|子级约束", t):
            err("没写支撑脚和抓握的手怎么锁住（地板约束、子级约束或 IK 钉住）")
    routes = "".join(_routes(act))
    if routes and not re.search(r"脸|面部|眼睛|表情|面罩|摄像头|头部", routes):
        err("“镜头路线：”没交代脸：起幅、落幅或靠近的那一刻，脸或眼睛在画面哪里、占多大")
    if not re.search(r"(?:脸|头|面部|面罩)[^。]{0,16}(?:占|画面高度)", act):
        warn("没写表情关键时刻脸在画面里占多大")
    ERR[e0:] = [f"角色（3.1）：{x}" for x in ERR[e0:]]
    WARN[w0:] = [f"角色（3.1）：{x}" for x in WARN[w0:]]
    if kind == "人物":
        _check_human(t, tp_text, cat, scene, act, eff, pos, v38)
    elif kind == "机器人":
        _check_robot(t, cat, card, scene, act, eff, pos)


def _check_human(t, tp_text, cat, scene, act, eff, pos, v38=False):
    """人物：原人物 skill 的检查（references/character/）。路线按类目定。"""
    e0, w0 = len(ERR), len(WARN)
    route = "写实" if "写实人物" in cat else "风格化"
    look = _tag(tp_text, "视觉造型")
    if route == "写实" and look and look != "写实":
        err(f"类目是写实人物，--style 却是“{look}”")
    if route == "风格化" and look == "写实":
        err("类目是风格化人物，--style 要给卡通或半写实")
    if not re.search(r"\d+(?:\.\d+)?\s*(?:–\s*\d+(?:\.\d+)?\s*)?个头", scene):
        err("没写头身比（例如“约 7 个头”，见 references/character/anatomy-proportions.md）")
    if not re.search(r"(?:身高|高约|个子)[^。]{0,8}\d+\s*(?:厘米|米)", scene):
        err("没写身高（带单位）")
    if not v38 and not re.search(r"灰模[^。]{0,40}(?:比例格|头高|侧面|正面)", t):
        err("灰模自查要包括人物比例（正面、侧面加比例格）")
    if len(set(re.findall(CHAR_EYE, t))) < 3:
        err("眼睛写得不够：角膜、虹膜、眼睑厚度、泪线、泪阜、睫毛里至少写三样")
    if len(set(re.findall(CHAR_FACE, scene))) < 2:
        err("面部骨相和软组织写得不够：眉弓、颧骨、鼻梁、下颌、鼻唇沟、颊脂垫里至少写两样")
    if not (re.search(r"动作单元|AU\d", t) or len(set(re.findall(CHAR_AU, t))) >= 3):
        err("表情没有按面部动作单元写（例如“眉头内侧上抬加嘴角下拉”，见 references/character/face-expression.md）")
    if not re.search(r"不对称|一边嘴角|一侧嘴角|一边眉", t):
        err("表情没写左右不对称")
    if not re.search(r"眉眼先|眼睛先|眉先|眼先|先动[^。]{0,10}嘴|嘴后动", t):
        err("表情没写先后（眉眼先动、嘴后动）")
    if re.search(r"笑", act) and route == "写实" and "眼轮匝肌" not in t:
        err("写实人物笑的时候要写眼轮匝肌收缩（只动嘴角是假笑）")
    if route == "写实":
        for k, msg in ((r"次表面散射", "次表面散射"), (r"毛孔", "毛孔分区"), (r"高光[^。]{0,12}(?:碎|打碎|油)|T 区|油亮", "高光的碎变化")):
            if not re.search(k, t):
                err(f"写实皮肤缺少{msg}（见 references/character/skin-hair-cloth.md）")
        hits = sum(1 for p in CHAR_UNCANNY if re.search(p, t))
        if hits < 6:
            err(f"恐怖谷清单只落实了 {hits} 条，写实路线至少写进 6 条（见 references/character/style-routes.md 第三节）")
    else:
        mm = re.search(r"毛孔|照片贴图的皮肤|皮肤照片", pos)
        if mm:
            err(f"风格化路线正面写了“{mm.group(0)}”：风格化比例配写实皮肤是禁配")
    if re.search(r"头发|发型|发丝|辫|发梢", scene):
        if "曲线毛发" not in t:
            err("头发没写做法（用曲线毛发：引导毛、成簇、碎发）")
        if "发际线" not in t:
            warn("头发没写发际线的过渡（稀疏的短碎发，不是一条硬边）")
    if re.search(r"裙|外套|围巾|斗篷|衣角|长袍|褂|衫", t) and not re.search(r"布料模拟|修正形态键", t):
        err("写了服装，但没写服装怎么动（布料模拟以身体为碰撞体，或贴身部分跟骨骼加修正形态键）")
    for k, msg in ((r"预备", "预备动作"), (r"重心", "重心"), (r"跟随|余摆|滞后", "跟随和余摆"), (r"视线|眼神|眼睛先", "视线")):
        if not re.search(k, act + eff):
            err(f"表演缺少{msg}（见 references/character/performance-motion.md）")
    if "呼吸" not in t:
        warn("没写呼吸：静止时胸口和肩也跟着呼吸起伏")
    if re.search(r"拿|握|抓|捏|递|接过|端起|扶", act) and not re.search(r"手指|指腹|指尖|指节", t):
        err("有手拿东西的动作，但没写手指和指腹怎么贴住物体")
    if not re.search(r"(?:近景|特写)[^。]{0,60}(?:脸|面部|眼睛)|(?:脸|面部)[^。]{0,30}(?:占|画面高度)", act):
        warn("表情的关键时刻没有一段近景或特写")
    ERR[e0:] = [f"人物（3.1）：{x}" for x in ERR[e0:]]
    WARN[w0:] = [f"人物（3.1）：{x}" for x in WARN[w0:]]


def _check_robot(t, cat, card, scene, act, eff, pos):
    """仿生机器人：原机器人 skill 的检查（references/robot/）。原型、外观路线和面部路线从“角色设定：”里读。"""
    e0, w0 = len(ERR), len(WARN)
    humanoid = cat.endswith("人形机器人")
    look = re.search(r"工业写实|消费电子白壳|机械朋克", card)
    face = re.search(r"无脸面罩|机械脸|仿生脸", card)
    if len(set(re.findall(r"工业写实|消费电子白壳|机械朋克", card))) > 1:
        err("外观只走一条路线：工业写实、消费电子白壳、机械朋克选一个")
    if not re.search(r"原型", scene):
        err("“场景和主体”要写明机器人的原型（以什么动物或人为原型、借了哪些结构）")
    mm = re.search(ROBOT_KNOWN, pos)
    if mm:
        err(f"正文出现了现有机器人或作品的名字：“{mm.group(0)}”，机器人要原创")
    if humanoid and not re.search(r"\d+(?:\.\d+)?\s*个头", scene):
        err("人形机器人没写头身比（例如“约 7.5 个头”）")
    if not re.search(r"身高|体长|肩高|翼展|全长", scene):
        err("没写机器人的尺寸（身高、体长、肩高或翼展）")
    if "自由度" not in t:
        err("没写关节的自由度（见 references/robot/bio-mech-mapping.md）")
    if len(re.findall(r"\d+\s*°|\d+\s*度", t)) < 3:
        err("关节转动范围写得不够：至少写三处带度数的转动范围")
    if len(set(re.findall(ROBOT_DRIVES, t))) < 2:
        err("没写清驱动方式（电机加减速器、推杆、液压缸、钢丝绳、同步带、连杆里至少两种）")
    if not re.search(r"(?:间隙|缝)[^。]{0,12}\d+(?:–\d+)?\s*毫米|\d+(?:–\d+)?\s*毫米[^。]{0,8}(?:间隙|的缝)", t):
        err("没写外壳的分缝或关节处的间隙（带毫米）")
    if not re.search(r"旋转限制约束|限制旋转约束", t):
        err("没写旋转限制约束（每个关节的转动范围）")
    if "父子级" not in t:
        err("没写刚性零件用父子级绑定")
    if not re.search(r"质心|重心", act + eff):
        err("没写平衡：质心或重心在支撑面内")
    if not re.search(r"过冲|伺服", t):
        err("没写电机的动作特性（到位的极小过冲、静止时的伺服修正）")
    if not re.search(r"线缆|护套|管", t):
        warn("没写线缆、护套或管路：跨关节处的弯曲余量和余摆")
    if humanoid:
        if not face:
            err("人形机器人的“角色设定：”要写面部路线（无脸面罩、机械脸或仿生脸）")
        if not (re.search(r"手指|指节", t) and "拇指" in t and "指腹" in t):
            err("人形机器人的手要写手指分节、拇指对掌和指腹（橡胶垫）")
        if face and face.group(0) == "仿生脸" and not re.search(r"动作单元|AU\d", t):
            err("仿生脸要按面部动作单元写驱动点（见 references/character/face-expression.md）")
        if not re.search(r"视线|摄像头|镜头模组", scene + act):
            err("人形机器人要写眼睛（摄像头）的位置和视线")
    if look and look.group(0) == "消费电子白壳" and re.search(r"油管|液压管|裸露的线缆", pos):
        warn("消费电子白壳路线里出现了外露的油管或线缆，确认没有混进工业写实")
    if look and look.group(0) == "机械朋克":
        m2 = re.search(r"屏幕|霓虹|灯带|LED|塑料白壳|电子元件|无刷电机|锂电", pos)
        if m2:
            err(f"机械朋克路线里出现了“{m2.group(0)}”，这条路线只用发条、蒸汽、齿轮和连杆，不混进电子元件")
        if not re.search(r"黄铜|紫铜|铸铁", t):
            err("机械朋克路线要写黄铜、紫铜或铸铁这些主材料")
    ERR[e0:] = [f"机器人（3.1）：{x}" for x in ERR[e0:]]
    WARN[w0:] = [f"机器人（3.1）：{x}" for x in WARN[w0:]]


def _check_checklist(t, tp_text, folder):
    """进阶版 2.2：每条任务带一份《执行清单》，和主文件一起交给制作方；清单要按当前主文件重新生成。"""
    if adv_version(tp_text) < (2, 2) or adv_version(tp_text) >= (3, 0):
        return
    import hashlib
    m = re.search(r"^#\s*(.+)$", t, re.M)
    title = m.group(1).strip() if m else ""
    p = os.path.join(folder, f"{title}执行清单.md")
    if not os.path.exists(p):
        warn(f"执行清单（2.2）：缺少 {title}执行清单.md（3.0 起不再生成执行清单，旧任务可以忽略）")
        return
    raw = open(p, "rb").read()
    if not raw.startswith(b"\xef\xbb\xbf"):
        err("执行清单（2.2）：执行清单不是 UTF-8 带 BOM")
    c = raw.decode("utf-8-sig")
    h = hashlib.sha1(t.encode("utf-8")).hexdigest()[:10]
    if f"依据主文件：{h}" not in c:
        warn("执行清单（2.2）：执行清单和当前主文件对不上（主文件改过）；3.0 起不再生成执行清单，可以删掉旧清单，或把任务升到 3.0")
    if re.search(r"考点|L[1-4]\b|rubric|评分|档位", c):
        err("执行清单（2.2）：执行清单里不能出现考点、分级、档位和评分的内容")


CAM_MOVES = {
    "推进": r"推进|往前推|推近|推向|慢慢推|靠近",
    "后拉": r"后拉|拉远|往后退|退回|后退|往后拉",
    "横移": r"横移|平移|侧移|往左移|往右移",
    "上升": r"升起|升高|往上升|上升|抬升|升到",
    "下降": r"下降|降到|降低|往下降|往下落",
    "环绕": r"环绕|绕着[^。，]{0,6}转|绕到",
}


def _routes(act):
    return re.findall(r"^镜头路线[^：:\n]{0,16}[：:][^\n]+", act, re.M)


def _route(act):
    return "\n".join(_routes(act))


def _is_cut(t, tp_text):
    """2.8：选了考点 18，或正文正面写了剪辑、切镜，就是多镜头任务。"""
    return bool(re.search(r"^\|\s*18\s*\|", tp_text or "", re.M) or re.search(r"剪辑|切镜|切到[^。，；]{0,8}镜头|第二个镜头", _neg_free(t)))


def _is_loop(tp_text):
    return bool(re.search(r"\|\s*时序结构\s*\|\s*(?:无缝循环|乒乓往复)", tp_text or ""))


def _has_pause_rhythm(tp_text):
    return bool(re.search(r"\|\s*动态节奏\s*\|\s*(?:机械节奏|定格跳帧)", tp_text or ""))


def _no_horizon_bg(tp_text):
    m = re.search(r"\|\s*背景环境\s*\|\s*([^|]+)\|", tp_text or "")
    return m.group(1).strip() if m and re.search(r"无缝影棚|纯色渐变|透明背景", m.group(1)) else ""


def _affirm(text):
    """按逗号切成小句，去掉带否定词的小句。"""
    return "，".join(c for c in re.split(r"[，。；]", text) if c and not re.search(r"不|别|没有|禁止|避免", c))


def load_cam_caps(folder):
    p = find_up(folder, ".kiro/skills/animation-brief-advanced/references/camera-motion.md") \
        or os.path.join(HERE, "..", "references", "camera-motion.md")
    caps = {}
    if os.path.exists(p):
        for r in table_rows(section(open(p, encoding="utf-8-sig").read(), "## 三、", "## 四、")):
            if len(r) >= 3:
                m = re.search(r"(\d+)\s*°", r[2])
                if m:
                    caps[re.sub(r"（[^）]*）", "", r[0]).strip()] = int(m.group(1))
    return caps


def _check_camera(t, tp_text, folder):
    """进阶版 2.3：一镜到底只有一条镜头路线，最多两种移动、不折返、缓入缓出、一个焦距（见 references/camera-motion.md）。"""
    if adv_version(tp_text) < (2, 3):
        return
    act = section(t, "## 动作和镜头", "## 关键效果和做法")
    routes = _routes(act)
    route = "\n".join(routes)
    v28 = adv_version(tp_text) >= (2, 8)
    cut = v28 and _is_cut(t, tp_text)
    loop = v28 and _is_loop(tp_text)
    if not routes:
        err("运镜（2.3）：“动作和镜头”第一段要写“镜头路线：”（起幅、哪一两种移动、速度、焦距、落幅，见 references/camera-motion.md 第四节）")
        return
    if cut and len(routes) < 2:
        err("运镜（2.8）：有剪辑的任务，每个镜头各写一段“镜头路线（第 N 个镜头）：”")
    for r in routes:
        for k in ("起幅", "落幅", "缓入", "缓出"):
            if k not in r:
                err(f"运镜（2.3）：镜头路线“{r[:10]}…”没写“{k}”")
        if not re.search(r"每秒[^。，]{0,10}\d|不动|固定", r):
            err("运镜（2.3）：镜头路线没写速度（每秒约多少米或多少度）")
    if len(set(re.findall(COMPOSITION, route))) < 2:
        err("运镜（2.3）：镜头路线里至少写两种构图（起幅、落幅各一种）")
    if loop and not re.search(r"回到起幅|回到第一帧|首尾", route):
        err("运镜（2.8）：循环任务的镜头路线要写最后怎么回到起幅（首尾相接）")
    for r in routes:
        cam = r if cut else r + "。" + "。".join(c for c in re.split(r"[。；：，]", act.replace(route, "")) if "镜头" in c)
        cam = _affirm(cam)
        got = [k for k, pat in CAM_MOVES.items() if re.search(pat, cam)]
        if not loop:
            for a, b in (("推进", "后拉"), ("上升", "下降")):
                if a in got and b in got:
                    err(f"运镜（2.3）：镜头既{a}又{b}，来回折返；一条路线只往一个方向走")
        if len(got) > 2:
            err(f"运镜（2.3）：镜头动作有 {len(got)} 种（{'、'.join(got)}），最多两种")
    mt = re.search(r"\*\*视觉基调\*\*[：:]\s*(\S+)", tp_text or "")
    cap = load_cam_caps(folder).get(mt.group(1) if mt else "")
    if cap:
        for d in re.findall(r"每秒[^。，]{0,6}?(\d+)\s*°", route):
            if int(d) > cap:
                err(f"运镜（2.3）：镜头每秒转 {d}°，超过视觉基调的上限 {cap}°")
    n_focus = len(re.findall(r"焦点从|转焦|焦点[^。，]{0,6}(?:移到|转到)", act))
    if n_focus > 2:
        warn(f"运镜（2.3）：转焦写了 {n_focus} 次，一镜到底最多两次，每次都要有原因")
    rp = os.path.join(folder, "rubric.json")
    if os.path.exists(rp):
        try:
            dims = {c["dimension"]: c for c in json.loads(open(rp, encoding="utf-8").read())["criteria"]}
            if adv_version(tp_text) >= (2, 7):
                if not re.search(r"镜头路线|运镜", dims.get("画面设计", {}).get("criterion", "")):
                    err("运镜（2.3）：rubric“画面设计”要写到镜头路线")
            elif "运镜连贯" not in dims or not dims["运镜连贯"].get("critical"):
                err("运镜（2.3）：rubric 缺少关键项“运镜连贯”")
        except Exception:
            pass


HORIZON = r"地平线|水平线|天际线|山脊线|海平线"
HARMONY = ["分裂互补", "互补", "类似色", "三角", "单色加点缀", "同类暖色", "同类冷色"]


def _rubric_dims(folder):
    rp = os.path.join(folder, "rubric.json")
    try:
        return {c["dimension"]: c for c in json.loads(open(rp, encoding="utf-8").read())["criteria"]}
    except Exception:
        return None


def _check_color(t, tp_text, folder):
    """进阶版 2.4：配色方式、面积比例、颜色层次、明度分块、三个色彩关键帧和分区调色（见 references/color.md）。"""
    if adv_version(tp_text) < (2, 4):
        return
    light = section(t, "## 灯光和画面", "## 底线和限制")
    m = re.search(r"配色方式[^。]{0,4}?(?:是|用|按|：)\s*(" + "|".join(HARMONY) + ")", light)
    if not m:
        err("色彩（2.4）：没写配色方式（互补、分裂互补、类似色、三角、单色加点缀、同类暖色、同类冷色，见 references/color.md 第一节）")
    else:
        mt = re.search(r"\*\*视觉基调\*\*[：:]\s*(\S+)", tp_text or "")
        tone = (load_tones(folder) or {}).get(mt.group(1) if mt else "", {})
        if tone.get("harmony") and m.group(1) not in tone["harmony"]:
            err(f"色彩（2.4）：配色方式“{m.group(1)}”不在视觉基调允许的范围里（可选：{'、'.join(tone['harmony'])}）")
    sents = re.split(r"[。\n]", t)
    layered = [x for x in sents if "亮部" in x and re.search(r"暗部|阴影", x) and re.search(r"偏|往", x)]
    if len(layered) < 2:
        err("色彩（2.4）：主色和辅色要各写一句亮部、暗部各往哪偏（见 references/color.md 第三节）")
    if not re.search(r"反到|反上|染上|染成|溢到|映到|反射到|带上一点|带一点[^。]{0,4}(?:暖|冷|蓝|红|黄|青)", t):
        err("色彩（2.4）：没写光色染到了哪里（反光、溢色，例如“地面把暖光反到墙根”）")
    if not re.search(r"明度[^。]{0,12}(?:分成|分为|分|块)", light):
        err("色彩（2.4）：没写明度分块（画面按明度分 3–4 块，各是什么，见 references/color.md 第四节）")
    sc = re.search(r"色彩脚本[^。]*。", light)
    if not sc or len(re.findall(r"第\s*[\d.]+\s*秒", sc.group(0))) < 3:
        err("色彩（2.4）：色彩脚本要写成三个关键帧（“第 N 秒……”至少 3 个）")
    elif not re.search(r"出现|消失|冒出|褪|退掉|只剩|铺满|铺到|变大|变小|收成|缩成|越来越多|越来越少", sc.group(0)):
        err("色彩（2.4）：色彩脚本里没有一种颜色出现、消失或面积明显变化")
    grade = [x for x in sents if re.search(r"Color Balance|Color Correction", x)]
    if not grade or not any(re.search(r"暗部|阴影", x) and re.search(r"亮部|高光", x) for x in grade):
        err("色彩（2.4）：调色那一句要写暗部、亮部各往哪偏，用 Color Balance 或 Color Correction 节点（见 references/color.md 第六节）")
    if "矢量示波器" not in t:
        err("色彩（2.4）：没写矢量示波器自查（色相不能只挤成一团）")
    r = re.findall(r"(?:主色|辅色|点缀色)[^。；]{0,40}?(六成|三成|不到一成)", light)
    if r[:3] == ["六成", "三成", "不到一成"]:
        warn("色彩（2.4）：面积比例正好是“六成、三成、不到一成”，确认是按这条片子的画面写的")
    dims = _rubric_dims(folder)
    if dims is not None and adv_version(tp_text) >= (2, 7):
        if not re.search(r"配色", dims.get("画面设计", {}).get("criterion", "")):
            err("色彩（2.4）：rubric“画面设计”要写到配色方式")
    elif dims is not None and ("色彩设计" not in dims or not dims["色彩设计"].get("critical")):
        err("色彩（2.4）：rubric 缺少关键项“色彩设计”")


def _check_composition(t, tp_text, folder):
    """进阶版 2.4：每个构图点写位置和占比、前方留空、地平线、视线顺序，加镜头高度（见 references/composition.md）。"""
    if adv_version(tp_text) < (2, 4):
        return
    act = section(t, "## 动作和镜头", "## 关键效果和做法")
    light = section(t, "## 灯光和画面", "## 底线和限制")
    route = _route(act)
    if route:
        bg = _no_horizon_bg(tp_text) if adv_version(tp_text) >= (2, 8) else ""
        hz = HORIZON + (r"|台面|地面线|地面的弧线|没有地平线" if bg else "")
        if not re.search(hz, route):
            err("构图（2.4）：镜头路线没写地平线或主要水平线放在画面哪里")
        if not (re.search(r"离地约?\s*\d", route) and re.search(r"(?:俯|仰)[^。，]{0,6}?\d+\s*°|平视", route)):
            err("构图（2.4）：镜头路线没写镜头离地多高和俯仰几度（或平视）")
    static = adv_version(tp_text) >= (2, 8) and (_no_horizon_bg(tp_text) or re.search(r"\*\*主类目\*\*[：:]\s*产品动画", tp_text or ""))
    if not static and not re.search(r"前方[^。]{0,12}留|留出[^。]{0,12}(?:空|画面)", t):
        err("构图（2.4）：没写主体视线或运动方向的前方留空")
    if not re.search(r"(?:视线|眼睛)[^。]{0,8}先(?:落|看|被)|第一眼", t):
        err("构图（2.4）：没写观众的视线先落在哪、再到哪")
    pm = re.search(r"^海报帧([^\n]+)", light, re.M)
    if pm and not re.search(r"画面(?:的)?(?:左|右|上|下|正中|中间|中央)", pm.group(1)):
        err("构图（2.4）：海报帧没写主体在画面哪一块")
    if "构图参考线" not in t:
        err("构图（2.4）：没写用相机的构图参考线和安全框自查")
    names = set(re.findall(COMPOSITION, act))
    if len(names) > 3:
        warn(f"构图（2.4）：“动作和镜头”里用了 {len(names)} 个构图名字（{'、'.join(sorted(names))}），最多三个，跟着位置、留空、地平线和视线写")
    dims = _rubric_dims(folder)
    c = (dims or {}).get("画面设计" if adv_version(tp_text) >= (2, 7) else "构图与镜头")
    if dims is not None and c and not (re.search(HORIZON, c.get("criterion", "")) and "留" in c.get("criterion", "")):
        err("构图（2.4）：rubric“构图与镜头”（2.7 起是“画面设计”）要写到地平线和前方留空（见 references/composition.md 第八节）")


FLOW_MEDIUM = r"风|水|浪|流|重量|压|推|带|撞|碰|砸|光|热|拉|扯|吹|顶|托|冲|甩|震|转|卷|落|滑|传"
FLOW_TIME = r"\d+(?:\.\d+)?\s*秒|半秒|半拍|几帧|\d+\s*帧|一两秒|两三秒|紧接着"
FLOW_CARRY = r"被|带|推|顺着|跟着|余势|还在|余波|余摆|随着|于是|一路|接着|留下|引|压|吹|弹回|没停|还没"


def _check_flow(t, tp_text, folder):
    """进阶版 2.5：因果链写进主文件、强度曲线、动作重叠、先有预兆（见 references/causality-flow.md）。"""
    if adv_version(tp_text) < (2, 5):
        return
    act = section(t, "## 动作和镜头", "## 关键效果和做法")
    m = re.search(r"^因果链[：:]([^\n]+)", act, re.M)
    if not m:
        err("动势（2.5）：“动作和镜头”在镜头路线之后要写“因果链：”一段（至少 3 环，见 references/causality-flow.md 第一节）")
    else:
        links = [x for x in re.split(r"[；;]", m.group(1).strip().rstrip("。")) if x.strip()]
        if len(links) < 3:
            err(f"动势（2.5）：因果链只有 {len(links)} 环，至少 3 环，用“；”隔开")
        for x in links:
            if not re.search(FLOW_MEDIUM, x) or not re.search(FLOW_TIME, x):
                err(f"动势（2.5）：因果链“{x.strip()[:16]}…”没写通过什么传过去或传过去要多久")
    mi = re.search(r"^强度曲线[：:]([^\n]+)", act, re.M)
    if not mi or not re.search(r"第\s*[\d.]+\s*秒[^。]{0,12}最强|最强[^。]{0,8}第\s*[\d.]+\s*秒", mi.group(1)):
        err("动势（2.5）：没写“强度曲线：”一句，或没写第几秒最强")
    blocks = [b for b in re.split(r"^(?=第\s*[\d.]+\s*–\s*[\d.]+\s*秒（)", act, flags=re.M) if re.match(r"第\s*[\d.]+", b)]
    pause = adv_version(tp_text) >= (2, 8) and _has_pause_rhythm(tp_text)
    if pause:
        for x in re.split(r"[。；]", act):
            if re.search(r"停顿|停住|定住|顿一下|顿住", x) and not re.search(r"镜头|缓出|落幅|起幅", x) and not re.search(r"余摆|抖|颤|反光|晃|闪|还在", x):
                warn(f"动势（2.8）：“{x.strip()[:16]}…”写了停顿，但没写停顿时还在动的次级运动")
    if blocks and not pause and re.search(r"很静|静静|一切都很静|静止不动|偶尔", blocks[0]):
        err("动势（2.5）：第一段写成了静止（很静、静静的、偶尔），第一帧就要在动并带着下一件事的预兆")
    for b in blocks[1:]:
        name = re.match(r"第\s*[\d.]+\s*–\s*[\d.]+\s*秒（([^）]+)）", b)
        body = re.sub(r"^第[^，]*，", "", b, count=1)
        first = re.split(r"[。：]", body, 1)[0]
        first = "，".join(c for c in first.split("，") if not c.strip().startswith("镜头"))
        if not re.search(FLOW_CARRY, first):
            err(f"动势（2.5）：段落“{name.group(1) if name else '?'}”开头没有承接上一段（先写上一段留下了什么、怎么引出这一段）")
    if len(re.findall(r"还没[^。]{0,24}(?:就|已经)|没停[^。]{0,12}就|刚[^。]{0,12}就", act)) < (1 if pause else 2):
        err("动势（2.5）：至少写两处动作重叠（“……还没……，……已经……”）")
    if not re.search(r"越大[^。]{0,10}越|越强[^。]{0,10}越|越高[^。]{0,10}越|越猛[^。]{0,10}越|跟着[^。]{0,8}(?:强弱|风势|强度|一起变)", t):
        err("动势（2.5）：没写环境动态跟着主事件的强弱变（例如“风越大，草倒得越低”）")
    for x in re.split(r"[。；]", act):
        if re.search(r"突然|猛地", x) and not re.search(r"被|因为|撞|推|带|吹|压|顶|砸|冲", x):
            warn(f"动势（2.5）：“{x.strip()[:16]}…”写了突然，但没写是被什么引起的")
    dims = _rubric_dims(folder)
    if dims is not None and ("动势与因果" not in dims or not dims["动势与因果"].get("critical")):
        err("动势（2.5）：rubric 缺少关键项“动势与因果”")


def _check_noise(t, tp_text):
    """进阶版 2.6：渲染那一句按噪点来源写全（见 references/render-noise.md）。"""
    if adv_version(tp_text) < (2, 6):
        return
    light = section(t, "## 灯光和画面", "## 底线和限制")
    r = next((ln for ln in light.splitlines() if re.search(r"Cycles", ln)), "")
    if r:
        for pat, label in ((r"阈值", "自适应采样的噪点阈值"), (r"钳制", "间接光钳制"), (r"焦散", "关掉焦散"),
                           (r"灯光树", "灯光树"), (r"反照率", "降噪器的反照率数据"), (r"法线", "降噪器的法线数据")):
            if not re.search(pat, r):
                err(f"降噪（2.6）：渲染那一句没写{label}（见 references/render-noise.md 第二节）")
        body = _neg_free(t)
        if re.search(r"折射率\s*约?\s*1\.3|溪水|水面|水潭|泳池", body) and "折射焦散" not in r:
            err("降噪（2.6）：片子里有水面，渲染那一句要写关掉折射焦散")
        if re.search(r"体积雾|体积光|体积散射|体积云", body) and not (re.search(r"局部体积", t) and re.search(r"最多\s*\d+\s*步|最大步数", r)):
            err("降噪（2.6）：有体积时要写只用局部体积，并在渲染那一句写最大步数")
        if len(re.findall(r"叶子|叶片|落叶|草", body)) >= 8 and not re.search(r"远处的?[^。]{0,16}(?:简化|普通漫射|不开次表面|关掉次表面)", t):
            err("降噪（2.6）：叶子和草很多时，要写远处的叶子怎么简化（例如只给近处的叶子开次表面散射）")
    if re.search(r"太阳|阳光|晨光|夕阳|朝阳", light) and not re.search(r"直射[^。]{0,20}(?:落在|照到|打在|照在)", light):
        err("降噪（2.6）：外景写了太阳，但没写一束直射落在哪（主光被整片挡住时画面只剩间接光，最容易噪）")
    if r and not re.search(r"一半分辨率|半分辨率", t):
        err("降噪（2.6）：没写噪点试渲（正式渲染前先用一半分辨率渲最暗、雾最浓、水面最大的几帧放大看）")


def _secs(x):
    m = re.match(r"([\d.]+)", x)
    return float(m.group(1)) if m else 0.0


def _check_handoff(t, tp_text, T):
    """进阶版 2.7：最要紧的五件事、制作预算、点名易成基本几何体的东西、几处数字和方位的自洽（见 references/handoff.md）。"""
    if adv_version(tp_text) < (2, 7):
        return
    intro = t.split("## 场景和主体")[0]
    limit = section(t, "## 底线和限制")
    light = section(t, "## 灯光和画面", "## 底线和限制")
    act = section(t, "## 动作和镜头", "## 关键效果和做法")
    m = re.search(r"^最要紧的五件事[：:]([^\n]+)", intro, re.M)
    if not m:
        err("交付（2.7）：开头一段后面要写一行“最要紧的五件事：”（见 references/handoff.md 第一节）")
    else:
        items = [x for x in re.split(r"[；;]", m.group(1).strip().rstrip("。")) if x.strip()]
        if len(items) != 5:
            err(f"交付（2.7）：“最要紧的五件事”写了 {len(items)} 件，要正好 5 件，用“；”隔开")
        if not re.search(r"起形|节理|基本几何体|建模|造型", m.group(1)):
            err("交付（2.7）：“最要紧的五件事”里要有一件是造型底线（最容易做成基本几何体的东西怎么起形）")
        if not re.search(r"光|直射|曝光", m.group(1)):
            err("交付（2.7）：“最要紧的五件事”里要有一件是光位或曝光")
    mb = re.search(r"制作预算[：:]?[^\n]+", limit)
    if not mb or not (re.search(r"每帧", mb.group(0)) and re.search(r"分钟", mb.group(0))):
        err("交付（2.7）：“底线和限制”要写一句“制作预算：每帧渲染约 N 分钟以内……”（见 references/handoff.md 第二节）")
    elif not re.search(r"先[^。]{0,30}再[^。]{0,30}(?:最后|才)", mb.group(0)):
        err("交付（2.7）：制作预算那一句要写超了先砍什么、再砍什么、最后才动什么")
    elif re.search(r"先[^。]{0,8}(?:降|减)[^。]{0,4}采样", mb.group(0)):
        err("交付（2.7）：制作预算超了不能先降采样（会出噪点），先简化远景和模拟分辨率")
    if len(re.findall(r"别是", limit)) < 2:
        err("交付（2.7）：“底线和限制”要点名至少两样最容易做成基本几何体的东西（“石头别是……，树别是……”）")
    # 自洽：因果链时间
    mc = re.search(r"^因果链[：:]([^\n]+)", act, re.M)
    if mc and T:
        total = sum(float(x) for x in re.findall(r"约\s*([\d.]+)\s*秒", mc.group(1)))
        if total > T + 1:
            err(f"自洽（2.7）：因果链里各环的时间加起来约 {fmt_num(total)} 秒，比片长 {fmt_num(T)} 秒还长")
    mi = re.search(r"^强度曲线[：:]([^\n]+)", act, re.M)
    if mi and T:
        pk = re.search(r"第\s*([\d.]+)\s*秒[^。]{0,12}最强", mi.group(1))
        if pk and float(pk.group(1)) > T - 1 and not (adv_version(tp_text) >= (2, 8) and _is_loop(tp_text)):
            err(f"自洽（2.7）：最强在第 {pk.group(1)} 秒，离结尾不到 1 秒，留不出余波")
    # 自洽：太阳方位和影子
    sm = re.search(r"(?:太阳|阳光|夕阳|朝阳|窗光)[^。]{0,40}?镜头的?(左|右)", light)
    if sm:
        for sh in re.findall(r"影子[^。]{0,10}(?:往|朝|向|倒向)(左|右)", t):
            if sh == sm.group(1):
                err(f"自洽（2.7）：光从镜头{sm.group(1)}边来，影子却写成往{sh}倒")
    # 自洽：推拉的路程
    route = _route(act)
    if route and T:
        v = re.search(r"每秒约?\s*(?:推|拉|后拉|退|走)?\s*([\d.]+)\s*(米|厘米)", route)
        a = re.search(r"起幅[^。]{0,20}离[^，。]{0,12}约\s*([\d.]+)\s*(米|厘米)", route)
        b = re.search(r"落幅[^。]{0,20}离[^，。]{0,12}约\s*([\d.]+)\s*(米|厘米)", route)
        if v and a and b and re.search(r"推进|后拉|往前推|往后拉", route):
            k = lambda n, u: float(n) / (100 if u == "厘米" else 1)
            path = abs(k(*a.groups()) - k(*b.groups()))
            run = k(*v.groups()) * max(T - 2, 1)
            if path > 0 and not 0.3 <= run / path <= 3:
                warn(f"自洽（2.7）：镜头每秒约 {v.group(1)}{v.group(2)}，走全程约 {fmt_num(run)} 米，和起幅到落幅相差的约 {fmt_num(path)} 米对不上")


def check_adv(t, tp_text, T, segs, folder):
    """进阶版 1.1：电影级要求和可执行参数都用人能写出来的口语写法，专业术语照样要写。"""
    scene = section(t, "## 场景和主体", "## 动作和镜头")
    act = section(t, "## 动作和镜头", "## 关键效果和做法")
    eff = section(t, "## 关键效果和做法", "## 灯光和画面")
    light = section(t, "## 灯光和画面", "## 底线和限制")
    limit = section(t, "## 底线和限制")

    # 像人写的：不要坐标、色值和过细的小数
    for pat, label in ((r"\(\s*-?[\d.]+\s*,\s*-?[\d.]+\s*,\s*-?[\d.]+\s*\)", "坐标"),
                       (r"#[0-9A-Fa-f]{6}\b", "十六进制色值"),
                       (r"\d+\.\d{3,}", "三位以上的小数"),
                       (r"传感器宽", "传感器参数"),
                       (r"坐标[：:]", "坐标系说明")):
        mm = re.search(pat, t)
        if mm:
            err(f"主文件里出现了{label}：“{mm.group(0)}”，进阶版起改成口语化的说法")
    fine = sorted(set(re.findall(r"第\s*(\d+\.(?:[1-46-9]|\d\d+))\s*秒", t)))
    if fine:
        warn(f"时间写得过细：第 {'、'.join(fine)} 秒，一般取到 0.5 秒")
    if re.search(r"0\.\d[1-46-9]\s*秒|0\.[1-46-9]\s*秒", t):
        warn("有零点几秒的间隔，人一般写“紧接着”“一个接一个”，或取到 0.5 秒")
    for phrase in ("全片一直在动的有", "近看要看得到的小细节有", "这三个画面最该好看", "用的是三分法",
                   "尺寸和时间都是参考，可以微调，但先后顺序不能动", "所有东西都在 Blender 里自己建，别用立方体、圆柱、球、圆锥加噪波凑主体",
                   "别莫名其妙地卡一下", "画面要照片级写实，像", "一句话讲内容", "建模和材质的做法",
                   "焦点一直落在离镜头最近", "先用低分辨率渲出来", "最好看的画面", "别加镜头光晕和星芒",
                   "加一点暗角和极轻的胶片颗粒", "也别像一套崭新的布景", "辉光阈值设得很高",
                   "这些决定了", "高光留住层次，不爆白", "整件事是这样的"):
        if phrase in t:
            warn(f"用了模板里的套话“{phrase}”：意思和里面的专业术语都保留，只把句式换成这条片子自己的说法")
    _check_reuse(t, folder)
    _check_term_list(t, tp_text)
    _check_organisms(t, tp_text)
    _check_primitive(t, tp_text)
    _check_surface(t, tp_text)
    _check_animals(t, tp_text, folder)
    _check_vehicles(t, tp_text, folder)
    _check_lighting(t, tp_text, folder)
    _check_stylized(t, tp_text, folder)
    _check_character(t, tp_text, folder)
    _check_checklist(t, tp_text, folder)
    _check_camera(t, tp_text, folder)
    _check_color(t, tp_text, folder)
    _check_composition(t, tp_text, folder)
    _check_flow(t, tp_text, folder)
    _check_noise(t, tp_text)
    _check_handoff(t, tp_text, T)
    _check_dyn_cover(t, tp_text)
    _check_clipping(t, tp_text)
    if re.search(r"(?<!像小)瀑布", re.sub(r"像[^。，]{0,4}瀑布", "", t)) and not (re.search(r"水舌|唇|翻出", t) and re.search(r"白沫|泡沫|水沫", t)):
        warn("写了瀑布，但没分段写清崖口的水舌、往下碎开的白水和落点的白沫（见 references/anti-primitive.md 第五节）")
    n_chars = len(t)
    _mc = re.search(r"\*\*主类目\*\*[：:]\s*(\S+)", tp_text or "")
    char31 = adv_version(tp_text) >= (3, 1) and _mc and _mc.group(1).startswith("角色动画")
    cap = 7500 if char31 else 6500 if adv_version(tp_text) >= (2, 7) else 7000
    if n_chars > cap:
        warn(f"主文件约 {n_chars} 字，偏长，{'角色动画（3.1 起）' if char31 else '进阶版'}一般控制在 {cap:,} 字以内")

    # 视觉基调
    tones = load_tones(folder)
    tone = None
    m = re.search(r"视觉基调[：:]\s*([^。，,\s（(]+)", light.strip().split("\n", 1)[0])
    mt = re.search(r"\*\*视觉基调\*\*[：:]\s*(\S+)", tp_text)
    if not m:
        err("“灯光和画面”第一句应写“视觉基调：<基调名>。”")
    elif tones and m.group(1) not in tones:
        err(f"视觉基调“{m.group(1)}”不在 visual-tones.md 里（可选：{'、'.join(tones)}）")
    elif tones:
        tone = tones[m.group(1)]
        if not mt or mt.group(1) != m.group(1):
            err(f"考点说明的“视觉基调”应为“{m.group(1)}”")

    # 动作和镜头：每段有镜头和构图，有特写、焦距、焦点，有一句“一直在动”的总述
    blocks = re.split(r"^(?=第\s*[\d.]+\s*–\s*[\d.]+\s*秒（)", act, flags=re.M)
    for b in blocks:
        hm = re.match(r"第\s*[\d.]+\s*–\s*[\d.]+\s*秒（([^）]+)）", b)
        if not hm:
            continue
        if adv_version(tp_text) < (2, 3) and not re.search(COMPOSITION, b):
            err(f"段落“{hm.group(1)}”没有写构图方式（三分法、引导线、框景、负空间、对角线、对称、中心构图、S 形、剪影、层次纵深）")
        if "镜头" not in b:
            err(f"段落“{hm.group(1)}”没有交代镜头在哪、怎么动")
    if "特写" not in act:
        err("“动作和镜头”里没有安排近景特写")
    if "焦点" not in act + light:
        err("没有写焦点怎么安排")
    focals = [int(x) for x in re.findall(r"(\d+)\s*毫米(?:的?微距)?(?:镜头|焦距)", t)] + \
             [int(x) for x in re.findall(r"焦距[^。；，]{0,6}?(\d+)\s*毫米", t)]
    if not focals:
        err("没有写焦距（例如“用 35 毫米镜头”“焦距拉到 100 毫米”）")
    else:
        n_routes = max(1, len(_routes(act))) if adv_version(tp_text) >= (2, 8) and _is_cut(t, tp_text) else 1
        if adv_version(tp_text) >= (2, 3) and len(set(focals)) > n_routes:
            err(f"运镜（2.3）：全片出现了 {len(set(focals))} 个焦距（{'、'.join(map(str, sorted(set(focals))))} 毫米），一镜到底锁定一个焦距，景别靠镜头或主体走近走远来变（见 references/camera-motion.md）")
    if focals and tone:
        lo, hi = tone["focal"]
        bad = sorted({f for f in focals if not lo <= f <= hi})
        if bad:
            err(f"焦距 {'、'.join(map(str, bad))} 毫米不在视觉基调的范围 {fmt_num(lo)}–{fmt_num(hi)} 毫米内")
    if not re.search(r"f/\s*\d", t):
        err("没有写光圈（f/ 数值）")
    m = re.search(r"(?:一直在动|始终在动|一直没停|没停过|一刻不停|从头到尾[^：:\n]{0,8}动)[^：:\n]{0,12}[：:]([^\n]+)", act)
    if not m:
        err("“动作和镜头”末尾缺少一句总述全片一直在动的东西（例如“从头到尾都在动的有：……”）")
    else:
        it = _items(m.group(1))
        if len(it) < (6 if adv_version(tp_text) >= (2, 7) else 8):
            err(f"一直在动的东西只列了 {len(it)} 样，至少 8 样")
        if not re.search(r"远处|远景|最远|尽头|天边|对面", m.group(1)):
            err("一直在动的东西里要有远处在动的")

    # 关键效果：还原数值；至少 2 条写了做不出来时怎么办
    for it in re.findall(r"^\d+\.\s*(.+)$", eff, re.M):
        head = it.split("：", 1)[0]
        if re.search(r"一镜到底|运镜|镜头", head):
            continue
        if not re.search(REAL_NUM, it.split("：", 1)[-1]):
            err(f"关键效果“{head[:12]}…”没有写真实世界的数值作还原依据")
    if len(re.findall(r"退一步|实在做不出来|做不出来的话", eff)) < 2:
        err("关键效果里至少要有 2 条写明做不出来时的替代做法（“实在做不出来，可以……”）")
    if not re.search(r"先保住|一定要保住|优先保证|先顾|最要紧的是|保不住", limit):
        err("“底线和限制”里要有一句做不完时先保住哪几条效果")

    # 灯光和画面
    if not re.search(r"[三四五六3-6]\s*层", light):
        err("“灯光和画面”至少要写 3 层光")
    if not re.search(r"轮廓光|逆光|实用光", light):
        err("“灯光和画面”没有轮廓光、逆光或实用光")
    if not re.search(r"\d[\d,]{2,5}\s*K", light):
        err("“灯光和画面”至少给主光写一个色温（K）")
    ratios = re.findall(r"光比约?\s*(\d+(?:\.\d+)?)\s*[:：]\s*1", light)
    if not ratios:
        err("“灯光和画面”没有写主辅光比（例如“光比约 4:1”）")
    elif tone:
        lo, hi = tone["ratio"]
        for a in ratios:
            if not lo - 1e-9 <= float(a) <= hi + 1e-9:
                err(f"光比 {a}:1 不在视觉基调的范围 {fmt_num(lo)}–{fmt_num(hi)}:1 内")
    if not re.search(r"体积光|空气透视|体积雾|微尘|水汽|体积散射" + (r"|雾|淡出|远景[^。]{0,8}淡" if _stylized(t, tp_text) else ""), light):
        err("“灯光和画面”没有大气效果（体积光、空气透视、局部体积雾、微尘或水汽）")
    for k in ("主色", "辅色", "点缀色", "色彩脚本", "暗角", "颗粒", "最亮"):
        if k not in light:
            err(f"“灯光和画面”缺少“{k}”")
    looks = re.findall("|".join(AGX_LOOKS), light)
    if not looks:
        err("没有写 AgX 观感的名称（例如 Punchy、Base Contrast）")
    elif tone:
        for lk in set(looks):
            if lk not in tone["looks"]:
                err(f"AgX 观感 {lk} 不在视觉基调允许的范围内（可选：{'、'.join(tone['looks'])}）")
    m = re.search(r"海报帧([^\n]+)", light)
    if not m:
        err("“灯光和画面”缺少海报帧（全片最好看的 2–3 个画面）")
    else:
        n = len(re.findall(r"第\s*[\d.]+\s*秒", m.group(1)))
        if not 2 <= n <= 3:
            err(f"海报帧应写 2–3 个时刻，现在写了 {n} 个")
        if not re.search(r"自查|先.{0,6}渲", m.group(1)):
            err("海报帧要写明先用低分辨率渲出来看看")
    r = next((ln for ln in light.splitlines() if re.search(r"Cycles|EEVEE", ln)), "")
    if not r:
        err("“灯光和画面”没有写渲染引擎（Cycles 或 EEVEE）")
    else:
        need = ((r"采样", "采样"), (r"透射反弹", "透射反弹"))
        if _stylized(t, tp_text) and "EEVEE" in r:
            need = ((r"采样", "采样"), (r"阴影", "阴影"))
        for pat, label in need:
            if not re.search(pat, r):
                err(f"渲染那一句没有写{label}")
        if re.search(r"体积", t) and "体积步长" not in r:
            err("片子里有体积，渲染那一句要写体积步长")

    _check_v12(t, tp_text, act, eff, light)
    _check_style_mix(t, tp_text, light, limit)

    # 场景和主体：三级细节、近看的小细节
    for k in ("大形", "中形", "小形"):
        if k not in scene:
            err(f"“场景和主体”没有按三级写细节（缺“{k}”）")
    m = re.search(r"(?:小细节|细节有|凑近|近看|特写里|离得近|走近)[^：:\n]{0,16}[：:]([^\n]+)", scene)
    if not m:
        err("“场景和主体”缺少一句列出近看要看得到的小细节（例如“凑近了要看得到：……”）")
    elif len(_items(m.group(1))) < 6:
        err("近看要看得到的小细节至少写 6 样")
    elif len(_items(m.group(1))) < 8:
        (err if adv_version(tp_text) >= (1, 2) else warn)(f"近看的小细节只写了 {len(_items(m.group(1)))} 样，至少 8 样")


def check_cinematic(t, T, segs):
    """3.4 起：动态总表、还原数值、电影级光线/构图/色彩和细节精致度都要写进主文件。"""
    scene = section(t, "## 场景和主体", "## 动作和镜头")
    act = section(t, "## 动作和镜头", "## 关键效果和做法")
    eff = section(t, "## 关键效果和做法", "## 灯光和画面")
    light = section(t, "## 灯光和画面", "## 底线和限制")

    # 一、动态总表
    m = re.search(r"全片在动的东西共\s*(\d+)\s*类[：:](.+)", act)
    if not m:
        err("“动作和镜头”末尾缺少动态总表（“全片在动的东西共 N 类：……”）")
    else:
        n = int(m.group(1))
        items = [x for x in re.split(r"[；;]", m.group(2).strip().rstrip("。")) if x.strip()]
        if n < 8:
            err(f"动态总表只有 {n} 类，至少要 8 类")
        if len(items) != n:
            err(f"动态总表写的是 {n} 类，实际列出 {len(items)} 类")
        spans = []
        for it in items:
            mm = re.search(r"（第\s*([\d.]+)\s*[–-]\s*([\d.]+)\s*秒）", it)
            if mm:
                spans.append((float(mm.group(1)), float(mm.group(2))))
            elif "（全片）" in it:
                spans.append((0.0, T or 0.0))
            else:
                err(f"动态总表里“{it.strip()[:10]}…”没有标出时段（“（第 X–Y 秒）”或“（全片）”）")
        if "远景" not in m.group(2):
            err("动态总表里没有远景的动态（至少 1 类写明在远景）")
        if T and spans:
            w = 0.0
            while w + 2 <= T + 1e-9:
                c = sum(1 for s, e in spans if min(e, w + 2) - max(s, w) > 1e-6)
                if c < 3:
                    err(f"从第 {fmt_num(w)} 秒到第 {fmt_num(w + 2)} 秒只有 {c} 类动态，任意 2 秒至少要 3 类")
                    break
                w += 0.5
        for s, e, name in segs:
            s, e = float(s), float(e)
            if not any(s - 1e-6 <= a < e for a, _ in spans):
                err(f"段落“{name}”里没有新动态出场（动态总表里没有从这段开始的动态）")

    # 四、每段构图、特写、焦点
    blocks = re.split(r"^(?=第\s*[\d.]+\s*–\s*[\d.]+\s*秒（)", act, flags=re.M)
    for b in blocks:
        hm = re.match(r"第\s*[\d.]+\s*–\s*[\d.]+\s*秒（([^）]+)）", b)
        if not hm:
            continue
        body = b.split("全片在动的东西共")[0]
        if "构图" not in body or not re.search(COMPOSITION, body):
            err(f"段落“{hm.group(1)}”没有写构图（要有“构图”二字和三分法、引导线、框景、负空间、对角线等方式）")
    if "特写" not in act:
        err("“动作和镜头”里没有安排近景特写")
    if not re.search(r"\d+\s*毫米", act + light):
        err("没有写镜头焦距（毫米）")
    if not re.search(r"f/\s*\d", t):
        err("没有写光圈（f/ 数值）")
    if "焦点" not in act + light:
        err("没有写焦点怎么安排（焦点转移，或说明不做焦点转移）")

    # 二、还原数值
    for it in re.findall(r"^\d+\.\s*(.+)$", eff, re.M):
        head = it.split("：", 1)[0]
        if re.search(r"一镜到底|运镜|镜头", head):
            continue
        if not re.search(REAL_NUM, it.split("：", 1)[-1]):
            err(f"关键效果“{head[:12]}…”没有写真实世界的数值作还原依据")

    # 三、五、光线、氛围和色彩
    if not re.search(r"[三四五六3-6]\s*层", light):
        err("“灯光和画面”至少要写 3 层光")
    if not re.search(r"轮廓光|逆光|实用光", light):
        err("“灯光和画面”没有轮廓光、逆光或实用光")
    nk = len(re.findall(r"\d[\d,]{2,5}\s*K", light))
    if nk < 3:
        err(f"“灯光和画面”只写了 {nk} 个色温（K），至少要 3 个")
    if "光比" not in light or not re.search(r"\d+(\.\d+)?\s*[:：]\s*1", light):
        err("“灯光和画面”没有写主辅光比（例如“光比约 4:1”）")
    if not re.search(r"体积光|空气透视|体积雾|微尘|水汽|体积散射", light):
        err("“灯光和画面”没有大气效果（体积光、空气透视、局部体积雾、微尘或水汽）")
    for k in ("主色", "辅色", "点缀色", "色彩脚本", "暗角", "颗粒"):
        if k not in light:
            err(f"“灯光和画面”缺少“{k}”")

    # 六、细节精致
    for k in ("大形", "中形", "小形"):
        if k not in scene:
            err(f"“场景和主体”没有按三级写细节（缺“{k}”）")
    m = re.search(r"微细节共\s*(\d+)\s*处[：:]([^\n]+)", scene)
    if not m:
        err("“场景和主体”缺少微细节清单（“微细节共 N 处：……”）")
    else:
        n = int(m.group(1))
        k = len([x for x in re.split(r"[；;]", m.group(2).rstrip("。")) if x.strip()])
        if n < 6:
            err(f"微细节只有 {n} 处，至少要 6 处")
        if k != n:
            err(f"微细节写的是 {n} 处，实际列出 {k} 处")


HARD_COMMON = ["结构分件", "递进阶段", "布光层次"]
HARD_BY_TOP = {
    "产品动画": ["产品行为", "卖点细节", "组件数量", "材质种类"],
    "场景动画": ["资产种类", "环境动态源", "三层空间"],
    "载具动画": ["状态转换"],
    "图形动画": ["组织状态", "元素关系"],
    "现象动画": ["触发与交互"],
    "科教演示": ["观察方法"],
    "角色动画": [],
}


V3_HEADS = ["## 场景和主体", "## 动作和镜头", "## 关键效果和做法", "## 灯光和画面", "## 底线和限制"]
NEGATION = r"(不使用|不能使用|不能用|不用|不能出现|禁止使用|禁止|不导入|不能导入|别用|别)[^；。]*"
COMMERCIAL = (r"Hard ?Ops|Boxcutter|Launch Control|Auto-Rig Pro|The Grove|Geo-Scatter|RBDLab|Simply Cloth|"
              r"Physical Starlight|SceneCity|Photographer|Gaffer|FLIP Fluids|Botaniq|DECALmachine|KitOps")


def fmt_num(x):
    return f"{x:g}"


CUR_VER = {"v": (1, 0)}


def _v27():
    return CUR_VER["v"] >= (2, 7)


def check_rubric(folder, rng, cat=None, v34=False, adv=False):
    """检查任务文件夹里的 rubric.json。rng 是主文件里的允许时长区间 (A, B)。"""
    import json
    path = os.path.join(folder, "rubric.json")
    if not os.path.exists(path):
        err("缺少 rubric.json")
        return
    e0, w0 = len(ERR), len(WARN)
    raw = open(path, "rb").read()
    if raw.startswith(b"\xef\xbb\xbf"):
        err("应为不带 BOM 的 UTF-8")
        raw = raw[3:]
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as e:
        err(f"不是合法的 JSON：{e}")
        data = None
    if isinstance(data, dict):
        sp = data.get("scoring_policy", {})
        want = {"aggregation": "weighted_sum", "total_weight": 100, "total_threshold": 85,
                "require_all_critical_pass": True}
        for k, v in want.items():
            if sp.get(k) != v:
                err(f"scoring_policy.{k} 应为 {json.dumps(v)}")
        if not str(data.get("task", "")).strip():
            err("缺少 task")
        crit = data.get("criteria")
        if not isinstance(crit, list) or not crit:
            err("criteria 为空")
            crit = []
        v28r = CUR_VER["v"] >= (2, 8)
        hi = (26 if v28r else 24 if _v27() else 28) if adv else (25 if v34 else 22)
        if crit and not 12 <= len(crit) <= hi:
            warn(f"评价项有 {len(crit)} 项，一般为 {('20–26' if v28r else '16–24' if _v27() else '20–28') if adv else ('19–25' if v34 else '15–22')} 项")
        total, n_crit, dur_ok = 0, 0, False
        for i, c in enumerate(crit, 1):
            tag = f"第 {i} 项"
            if not isinstance(c, dict):
                err(f"{tag} 不是对象"); continue
            cid = c.get("criterion_id")
            if cid != f"R{i:02d}":
                err(f"{tag} 的编号应为 R{i:02d}，现在是 {cid}")
            tag = cid or tag
            for k in ("dimension", "criterion"):
                if not str(c.get(k, "")).strip():
                    err(f"{tag} 缺少 {k}")
            w = c.get("weight")
            if not isinstance(w, (int, float)) or isinstance(w, bool) or w <= 0:
                err(f"{tag} 的 weight 应为正数")
            else:
                total += w
            cr = c.get("critical")
            if cr is True:
                n_crit += 1
                if c.get("pass_threshold") != 100:
                    err(f"{tag} 是关键项，pass_threshold 应为 100")
            elif cr is False:
                if c.get("pass_threshold") is not None:
                    err(f"{tag} 不是关键项，pass_threshold 应为 null")
            else:
                err(f"{tag} 的 critical 应为 true 或 false")
            st = c.get("scoring_type")
            keys = {"binary": {"0", "100"}, "discrete": {"0", "50", "100"}}.get(st)
            if keys is None:
                err(f"{tag} 的 scoring_type 只能是 binary 或 discrete")
            else:
                an = c.get("score_anchors", {})
                if not isinstance(an, dict) or set(an) != keys:
                    err(f"{tag} 的 score_anchors 应正好包含 {sorted(keys, key=int)}")
                elif any(not str(v).strip() or "……" in str(v) or "..." in str(v) for v in an.values()):
                    err(f"{tag} 的锚点有空白或省略号")
            if str(c.get("dimension", "")).strip() == "时长":
                text = str(c.get("criterion", "")) + "".join(str(v) for v in c.get("score_anchors", {}).values())
                if rng and fmt_num(rng[0]) in text and fmt_num(rng[1]) in text:
                    dur_ok = True
                if st != "binary":
                    warn(f"{tag}（时长）一般用 binary")
        need = list(HARD_COMMON)
        if cat:
            top = cat.split("/")[0]
            if top in HARD_BY_TOP:
                need += HARD_BY_TOP[top]
            else:
                warn(f"不认识主类目的一级类目“{top}”，只检查通用硬指标")
        else:
            warn("没有主类目，只检查通用硬指标")
        by_dim = {str(c.get("dimension", "")).strip(): c for c in crit if isinstance(c, dict)}
        if _v27() and CUR_VER["v"] < (2, 8):
            c = by_dim.get("数量硬指标")
            if not c or c.get("critical") is not True:
                err("缺少关键项“数量硬指标”（2.7 起把 SKILL.md 3.7 的各项硬指标合成一项）")
            else:
                miss = [d for d in need if d not in str(c.get("criterion", ""))]
                if miss:
                    err(f"“数量硬指标”的 criterion 里没写到：{'、'.join(miss)}")
            need = []
        if _v27():
            n_c = sum(1 for x in crit if isinstance(x, dict) and x.get("critical") is True)
            lim = 22 if CUR_VER["v"] >= (2, 8) else 16
            if n_c > lim:
                warn(f"关键项有 {n_c} 个，一般不超过 {lim} 个，写法类的要求合进“画面设计”和“光影与画质”")
            for d, w in (("主体与目标", 7), ("动作完整性", 6)):
                c = by_dim.get(d)
                if c and c.get("weight", 0) < w:
                    err(f"“{d}”的权重只有 {c.get('weight')}，2.7 起至少 {w}")
        for d in need:
            c = by_dim.get(d)
            if not c:
                err(f"缺少数量硬指标项“{d}”（dimension 要和 SKILL.md 3.7 的维度名一致）")
                continue
            if c.get("critical") is not True:
                err(f"数量硬指标项“{d}”应为关键项")
            if not re.search(r"\d", str(c.get("criterion", ""))):
                err(f"数量硬指标项“{d}”的 criterion 里没有写出数量")
        mq = by_dim.get("材质与制作底线")
        if not mq:
            err("缺少关键项“材质与制作底线”（3.3 起必填）")
        elif mq.get("critical") is not True:
            err("“材质与制作底线”应为关键项")
        if adv:
            if True:
                c = by_dim.get("接触与防穿模")
                if not c:
                    err("缺少关键项“接触与防穿模”（进阶版 1.5 起必填）")
                elif c.get("critical") is not True:
                    err("“接触与防穿模”应为关键项")
            for d in (["画面设计"] if _v27() else ADV_DIMS):
                c = by_dim.get(d)
                if not c:
                    err(f"缺少关键项“{d}”（进阶版必填）")
                elif c.get("critical") is not True:
                    err(f"“{d}”应为关键项")
        if v34:
            for d in CINE_DIMS:
                if _v27() and d == "电影级画面":
                    continue
                c = by_dim.get(d)
                if not c:
                    err(f"缺少{'' if _v27() else '关键'}项“{d}”（3.4 起必填）")
                elif c.get("critical") is not True and not _v27():
                    err(f"“{d}”应为关键项")
        if abs(total - 100) > 1e-9:
            err(f"权重合计应为 100，现在是 {fmt_num(total)}")
        if not n_crit:
            err("没有关键项")
        if rng and not dur_ok:
            err(f"时长项没有写出主文件的允许区间 {fmt_num(rng[0])}–{fmt_num(rng[1])} 秒")
        if re.search(r"考点|L[1-4]\b|进阶档|上限档|基准档", raw.decode("utf-8", "ignore")):
            err("rubric 里不应写考点、分级或档位")
    elif data is not None:
        err("顶层应为对象")
    ERR[e0:] = [f"rubric.json：{m}" for m in ERR[e0:]]
    WARN[w0:] = [f"rubric.json：{m}" for m in WARN[w0:]]


META = {}
META_KEYS = {"--style": ("视觉造型", "写实"), "--render": ("渲染风格", "真实渲染"), "--rhythm": ("动态节奏", "自然流畅"),
             "--timing": ("时序结构", "多段序列"), "--bg": ("背景环境", "完整场景"), "--mat": ("材质质感", "")}


def skill_version():
    """SKILL.md 里写的当前版本（3.1 起只有主文件的任务按它查，也可以用 --ver 指定）。"""
    v = META.get("--ver", "")
    if not v:
        sk = os.path.join(HERE, "..", "SKILL.md")
        m = re.search(r'version:\s*"(\d+\.\d+)"', open(sk, encoding="utf-8-sig").read()) if os.path.exists(sk) else None
        v = m.group(1) if m else "3.0"
    if not re.fullmatch(r"\d+\.\d+", v) or tuple(map(int, v.split("."))) < (3, 0):
        err(f"--ver 应写成 3.0 或更高的版本号，现在是“{v}”")
        v = "3.0"
    return v


def _meta_v30(t, folder):
    """进阶版 3.0：只交主文件，不再有考点说明。类目和几个会改变检查规则的标签由命令行给，拼成一份内部用的说明。
    3.1 起规范版本跟 SKILL.md 走（--ver 可以指定，例如用 --ver 3.0 查 3.0 写的任务）。"""
    cat = META.get("--cat", "")
    tax = find_up(folder, ".kiro/steering/animation-taxonomy.md") or os.path.join(HERE, "..", "references", "animation-taxonomy.md")
    cats, tags, _ = load_taxonomy(tax) if os.path.exists(tax) else (set(), {}, set())
    if not cat:
        err("进阶版 3.0 只有主文件：检查时要用 --cat 给出主类目，例如 --cat 场景动画/自然环境/森林植被")
    elif cats and cat not in cats:
        err(f"主类目“{cat}”不在类目表中")
    elif cat in excluded_cats(tax):
        err(f"主类目“{cat}”在类目表里标着不纳入（人物用角色动画/写实人物或风格化人物，动物用卡通动物的类目）")
    mt = re.search(r"视觉基调[：:]\s*([^。，,\s（(]+)", section(t, "## 灯光和画面", "## 底线和限制"))
    lines = [f"**规范版本**：进阶版 {skill_version()}", f"**主类目**：{cat}", f"**视觉基调**：{mt.group(1) if mt else ''}"]
    for k, (g, d) in META_KEYS.items():
        v = META.get(k, d)
        for n in [x for x in re.split(r"[、,，]", v) if x]:
            if tags and n not in tags.get(g, set()):
                err(f"{k} 的“{n}”不是标签组“{g}”里的标签")
        lines.append(f"| {g} | {v} |")
    if "--cut" in META:
        lines.append("| 18 | 多机位剪辑与景深焦点转移 | L2 | | |")
    for w in ("考点", "考察", "考题", "档位", "评分"):
        if w in t:
            err(f"主文件里出现了“{w}”，考点只用来判断难度，不写进主文件")
    return cat, "\n".join(lines)


PROCESS_WORDS = [
    (r"灰模|白模", "灰模自查"), (r"自查", "自查"), (r"试渲|低分辨率渲|一半分辨率", "试渲"), (r"渲[^。]{0,4}(?:一张|两张)?[^。]{0,4}小图", "渲小图对照"),
    (r"伪色|False Color", "伪色检查"), (r"去色看|切去色|灰度检查|看灰度", "去色检查"), (r"矢量示波器|示波器", "矢量示波器"),
    (r"构图参考线|安全框", "构图参考线和安全框"), (r"逐帧", "逐帧检查"), (r"线框和 ?X 射线|X 射线视图", "线框和 X 射线检查"),
    (r"制作预算|每帧渲染约", "制作预算"), (r"开工前|开工以后|正式渲染前|渲完", "制作步骤"),
    (r"时间不够|做不完|先保住", "做不完时的取舍"), (r"实在做不出来|做不出来的话|退一步", "做不出来的退路"),
    (r"放大到 ?100%", "放大检查"), (r"连续渲三帧|连渲", "连渲检查"),
]


def _check_v35(t, tp_text, act, segs):
    """进阶版 3.5：和验收标准直接挂钩的几条（事件的起因、过程和结果，阶段承接，动态四层）。"""
    m = re.search(r"^因果链[：:]([^\n]+)", act, re.M)
    links = [x for x in re.split(r"[；;]", m.group(1).strip().rstrip("。")) if x.strip()] if m else []
    if len(links) < 3:
        err("“动作和镜头”要写“因果链：”至少 3 环，用“；”隔开（验收要求有起因、过程和结果，前一阶段引出后一阶段，见 references/brief-v32.md 第三节）")
    blocks = [b for b in re.split(r"^(?=第\s*[\d.]+\s*–\s*[\d.]+\s*秒（)", act, flags=re.M) if re.match(r"第\s*[\d.]+", b)]
    for b in blocks[1:]:
        name = re.match(r"第\s*[\d.]+\s*–\s*[\d.]+\s*秒（([^）]+)）", b)
        first = re.split(r"[。：]", re.sub(r"^第[^，]*，", "", b, count=1), 1)[0]
        first = "，".join(c for c in first.split("，") if not c.strip().startswith("镜头"))
        if not re.search(FLOW_CARRY, first):
            err(f"段落“{name.group(1) if name else '?'}”开头没有承接上一段（上一段的结果怎么引出这一段）")
    body = _neg_free(section(t, "## 动作和镜头", "## 底线和限制"))
    got = {k for k, pat in DYN_CLASSES.items() if re.search(pat, body)}
    layers = {"主动作": "ABC", "次级": "DGE", "环境响应": "M", "氛围": "NK"}
    miss = [n for n, ks in layers.items() if not any(k in got for k in ks)]
    if miss:
        err(f"动态缺少{'、'.join(miss)}层（主动作、次级、环境响应、氛围四层都要有，见 references/richness-dynamics.md）")
    say = err if adv_version(tp_text) >= (3, 8) else warn
    if len(got) < 10:
        say(f"动态形式大约只有 {len(got)} 类（{''.join(sorted(got))}），验收要求至少 10 类")
    if not re.search(r"看点", act):
        say("“动作和镜头”没写看点（镜头慢下来、离主体约 2 米、停留 1 秒以上让细节看得清的 2–3 处）")


CLIP_WORDS = (r"碰撞|边距|厚度|实体化|反向动力学|IK|地板约束|缩裹约束|子级约束|钉在|钉住|锁住|锁在|最小间距|避让|间距|留约|"
              r"贴住|贴着|不穿过|不陷|吃水|约束|保持约|留约|不碰")
ONE_LAYER = {"两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6}


def _check_v38(t, tp_text, folder, cat, scene, act, eff, light):
    """进阶版 3.8：画面质量优先，不限字数。主文件里把防穿模、去建模感、动态、人物和动物、背景质感、
    各风格的氛围、色彩、构图、运镜、光线和粒子写到能落地（见 references/quality-v38.md）。
    这些都是要生成的画面内容和做法，不是给制作模型的检查步骤，所以按 ERROR 查。"""
    e0, w0 = len(ERR), len(WARN)
    pos = _neg_free(t)
    limit = section(t, "## 底线和限制")
    photoreal = _is_photoreal(t, tp_text)
    graphic = cat.startswith("图形动画")
    # 一、防穿模：每处接触写谁和谁、怎么防、留多远
    m = re.search(r"接触和防穿模[：:]([^\n]+)", t)
    items = [x for x in re.split(r"[；;]", m.group(1)) if x.strip()] if m else []
    if len(items) < 3:
        err("要写一句“接触和防穿模：”，至少 3 处，用“；”隔开，每处写谁和谁接触、用什么做法防穿（碰撞距离、IK 钉住、地板约束、最小间距……）、留多大的距离")
    else:
        bad = [x.strip()[:12] for x in items if not re.search(CLIP_WORDS, x)]
        if bad:
            err(f"“接触和防穿模：”里这几处没写做法：{'、'.join(bad)}")
        if not re.search(r"\d+(?:\.\d+)?\s*(?:毫米|厘米)", m.group(1)):
            err("“接触和防穿模：”没写安全距离（带毫米或厘米）")
    for it in re.findall(r"^\d+\.\s*(.+)$", eff, re.M):
        if it.startswith(("难点做法", "制作顺序")):
            continue
        if any(re.search(p, _neg_free(it)) for p in HEAVY_SIMS.values()) and not re.search(CLIP_METHOD, it):
            err(f"关键效果“{it.split('：')[0][:14]}…”用了重模拟，但没写碰撞体的做法（碰撞距离、厚度、步数）")
    if re.search(r"步态|助跑|爬行|行走|走路|迈步|小跑|奔跑", pos) and not (
            re.search(r"反向动力学|IK", t) and re.search(r"地板约束|缩裹约束|锁住|锁在|钉住|贴地|不滑", t)):
        err("有走路、跑或爬的动作，要写反向动力学加地板约束（或缩裹约束），支撑脚锁住不滑")
    # 二、去建模感
    if not graphic:
        if not re.search(r"起形", t):
            err("没写主体从什么起形（曲线加蒙皮修改器、元球加体素重构、高精度地形网格、Sapling……），见 references/anti-primitive.md")
        if not re.search(r"大形|三级|中形|小形|凑近了看得到|近看", scene):
            err("“场景和主体”没写三级细节（大形、部件、小细节）和近看看得到的东西")
        named = re.findall(r"别是|别做成|别让[^。；]{0,10}(?:是|成)", limit)
        if "基本几何体" not in limit or len(named) < 2:
            err("“底线和限制”要写“别用基本几何体拼凑主体”，并点名至少两样最容易做成基本体的东西（“树别是……，石头别是……”）")
        mp = re.search(rf"(?:用|拿|以|靠)[^。，；]{{0,8}}(?:{PRIMS})[^。；]{{0,12}}?(?:做|当|拼|堆|凑|搭|组成|代替)", pos)
        if mp:
            err(f"正文里正面写了用基本几何体做东西：“{mp.group(0)}”，改写成真正的起形方法")
    # 三、背景质感：写实片子的远景和成片的东西不能靠重复的几何体
    if photoreal and not graphic:
        if re.search(r"散布|实例化|阵列|复制", t) and not re.search(r"变体|个体差异|随机|各不相同|都不一样|不重复|高矮|大小不一", t):
            err("用了散布、实例化或阵列，但没写变体和个体差异（几种不同的模型、随机缩放旋转、高矮粗细不同），成片的东西别一眼看出是复制的")
        far = re.search(r"远景[：:][^\n]+", scene)
        if not far:
            err("“场景和主体”要单独写一段“远景：”，远景也写造型和质感（剪影形状、层次、表面起伏、空气透视），别用一张平面或几块方体凑")
        elif not re.search(r"置换|侵蚀|起伏|纹|风化|剪影|层|淡|质感|苔|锈|雪|林|岩|雾", far.group(0)):
            err("“远景：”只写了有什么，没写它的形和质感（剪影、层次、起伏、风化、空气透视）")
        if not re.search(r"PBR|程序化纹理", t):
            err("没写材质用 PBR 贴图或程序化纹理")
        if not re.search(r"\d+\s*K\b[^。]{0,4}贴图|贴图精度", t):
            err("没写近景贴图精度（例如“近景贴图精度 4K”）")
    # 四、各风格的氛围、色彩、构图、运镜、光线、粒子
    harm = [h for h in HARMONY if h in light]
    if not harm:
        err(f"“灯光和画面”没写配色方式（{'、'.join(HARMONY)}里选一种，要在视觉基调允许的范围里）")
    if not re.search(r"约占|[一二三四五六七八九]成|[一二两三四]半", light):
        err("色彩没写主色、辅色、点缀色各占画面多少")
    if not re.search(r"亮部", light) or not re.search(r"暗部", light):
        err("色彩没写主色的亮部和暗部各往哪偏")
    if len(re.findall(r"第\s*[\d.]+\s*秒", light)) < 3:
        err("色彩没写色彩脚本（三个“第 N 秒”，至少一种颜色出现、消失或面积变化）")
    if not re.search(r"最亮", light):
        err("没写画面里最亮的是什么、会不会爆白，最暗处是什么颜色")
    ml = re.search(r"光分\s*([两二三四五六2-6])\s*层|([两二三四五六2-6])\s*层光", light)
    nl = (ONE_LAYER.get(ml.group(1) or ml.group(2)) or int(ml.group(1) or ml.group(2))) if ml else 0
    if nl < 3:
        err("光要写到至少 3 层（例如主光、补光、轮廓光或实用光），每层写在哪、什么色温、软硬、照亮什么")
    if photoreal and len(set(re.findall(r"(\d[\d,]*)\s*K\b", light))) < 2:
        err("光没写色温（每层光写一个色温，至少两种）")
    if not re.search(r"软|硬|柔", light):
        err("光没写软硬")
    if "光比" not in light:
        err("光没写光比")
    if not re.search(r"雾|体积|霾|空气透视|水汽|烟|尘|大气|淡出", light + scene):
        warn("没写大气和氛围（雾、体积光、空气透视这类，影棚和纯色背景可以没有）")
    if not re.search(r"Cycles|EEVEE", light) or not re.search(r"AgX|Standard", light):
        err("渲染那一句没写引擎和色彩管理（Cycles 或 EEVEE，AgX 和观感）")
    if not re.search(r"景深|焦点", light + act):
        err("没写景深和焦点")
    route = _route(act)
    if route:
        for pat, label in ((r"毫米", "焦距"), (r"起幅", "起幅"), (r"落幅", "落幅"), (r"每秒", "移动速度"),
                           (r"缓入|缓出|缓缓|慢慢停住|停住", "起步和停住的缓入缓出"), (r"不折返|只有[^。]{0,10}(?:一种|两种)", "移动种类和不折返")):
            if not re.search(pat, route):
                err(f"“镜头路线：”没写{label}")
        if not re.search(COMPOSITION + r"|三分之一|三分", route):
            err("“镜头路线：”没写构图（三分法、引导线、框景、负空间……，主体在画面哪一块）")
        if not re.search(r"占[^。]{0,6}画面|画面[^。]{0,6}(?:高度|宽)[^。]{0,4}的?[一二三四五六七八九]成|宽约占|一半", route):
            err("“镜头路线：”没写主体在画面里占多大")
        if not (re.search(HORIZON, route) or _no_horizon_bg(tp_text) or "没有地平线" in route):
            err("“镜头路线：”没写地平线或主要水平线在画面哪里")
        if not re.search(r"留空|留着|留出", route):
            err("“镜头路线：”没写主体前方留空")
        if not re.search(r"视线|眼睛先落", route):
            err("“镜头路线：”没写视线先落在哪、再到哪")
    if re.search(r"粒子", eff):
        if not re.search(rf"(?:{PARTICLE_NOUN}|每颗|每片|每丝|每滴)[^。；]{{0,30}}{SIZE_UNIT}|{SIZE_UNIT}[^。；]{{0,8}}(?:{PARTICLE_NOUN})", t):
            err("粒子没写大小（带毫米、厘米）")
        if "生命周期" not in t:
            err("粒子没写生命周期")
        if not re.search(r"近[^。]{0,20}(?:少|稀|大|虚)[^。]{0,40}远[^。]{0,20}(?:密|小|细)", t):
            err("粒子没按前后分层（近处的少而大、虚焦，远处的密而小）")
        if not re.search(r"逆光|照透|照亮|被[^。]{0,6}照", t):
            warn("粒子没写怎么被光照到（多数只在逆光里看得见）")
    if photoreal:
        _check_lighting(t, tp_text, folder, v38=True)
    else:
        _check_stylized(t, tp_text, folder)
    # 五、人物、角色和动物
    if cat.startswith("角色动画"):
        m = re.search(r"角色搭建[：:]\s*\n((?:\s*[-·•].+\n?)+)", scene)
        rows = re.findall(r"^\s*[-·•].*\d", m.group(1), re.M) if m else []
        if len(rows) < 8:
            err(f"“角色搭建：”要分行写 8–15 个部位，每行写形状、尺寸和接法（现在有数字的只有 {len(rows)} 行），比例全部从这张表来")
        _check_character(t, tp_text, folder, v38=True)
    _check_animals(t, tp_text, folder, v38=True)
    _check_surface(t, tp_text, v38=True)
    ERR[e0:] = [x if x.startswith(("角色", "人物", "机器人", "动物", "风格化", "光影")) else f"3.8 质量：{x}" for x in ERR[e0:]]
    WARN[w0:] = [x if x.startswith(("角色", "人物", "机器人", "动物", "风格化", "光影")) else f"3.8 质量：{x}" for x in WARN[w0:]]



CONNECTORS = r"钢丝绳|铁链|链条|链子|拉索|拉链|浪风索|缆绳|缆索|钢索|电线|电缆|管线|拉杆|斜杆|撑杆|旗杆"
LOW_AGX = r"Medium Low Contrast|Low Contrast|Very Low Contrast"


def _check_v39(t, tp_text, cat, scene, act, eff, light):
    """进阶版 3.9：画面清透（雾、曝光、天空空气密度、辉光、AgX 观感）和附属构件不穿模（见 references/quality-v38.md 第九、十节）。"""
    e0 = len(ERR)
    pos = _neg_free(t)
    limit = section(t, "## 底线和限制")
    photoreal = _is_photoreal(t, tp_text)
    foggy = re.search(r"雾|霾|体积", pos)
    if photoreal and foggy:
        if not re.search(r"(?:近景|中景)[^。]{0,30}(?:清清楚楚|清楚|清晰|干净|反差)", t):
            err("写实片写了雾或体积，但没写近景和中景要清楚到什么程度（例如“近景和中景的轮廓清清楚楚，反差不被雾冲淡”）")
        if not re.search(r"(?:离地|贴地|贴着)[^。]{0,10}\d+\s*米|\d+\s*米(?:以下|以内|以外|开外)|(?:公里|米)外[^。]{0,10}(?:才|淡)|[一两二三四五几十百]+\s*(?:公里|米)(?:以外|以下|以内|开外)", t):
            err("雾没写范围（贴地多高以下、多远以外才看得出），别只写浓淡")
        mm = re.search(r"越远越浓|靠[^。]{0,6}雾[^。]{0,4}(?:柔化|柔)|雾里[^。]{0,8}(?:散开的光|的光)[^。]{0,6}(?:当|作|算)|晨雾里散开的光", pos)
        if mm:
            if adv_version(tp_text) >= (3, 17) and _is_cyber(t, cat):
                warn(f"赛博朋克（3.17）：写了“{mm.group(0)}”，远处的霾可以有，但别浓到看不清楼的轮廓")
            else:
                err(f"写了“{mm.group(0)}”：雾只是氛围，不能当一层光，也别越远越浓、靠雾柔化，会把整片冲成奶白")
        m3 = re.search(r"第三层是[^。；]{0,12}雾", light)
        if m3:
            err(f"“{m3.group(0)}”：雾不能算进布光层次，第三层写轮廓光、逆光或实用光")
    if photoreal and (foggy or re.search(r"逆光|晨|黄昏|日落|日出|夕阳|朝阳", light)):
        m2 = re.search(LOW_AGX, light)
        if m2:
            err(f"有雾、逆光或晨昏的写实片用了 AgX 的“{m2.group(0)}”，会发灰发白，改用 Base Contrast 或 Medium High Contrast")
    if re.search(r"Fog Glow", pos):
        err("写了 Fog Glow：辉光会给全画面罩一层白晕，只用阈值调高的辉光给最亮的点")
    if re.search(r"辉光|Glare|Bloom", pos) and not re.search(r"阈值", t):
        err("写了辉光，但没写阈值调高、只让最亮的点泛光")
    neg = re.sub(r"(?:不|别|没|不要|不能)[^。，；]{0,6}(?:加|提高|拉高|提|调高|加大)[^。，；]{0,6}(?:曝光|空气密度)", "", pos)
    mm = re.search(r"(?:加|提高|拉高|提)[^。，；]{0,4}曝光|曝光[^。]{0,4}(?:加|提高|拉高)[^。]{0,4}(?:一点|半档|一档)|空气密度[^。]{0,6}(?:调高|加大|提高)", neg)
    if mm:
        err(f"写了“{mm.group(0)}”：曝光以受光的主体为准，别整体加曝光，物理天空的空气密度保持接近默认")
    for cw in sorted(set(re.findall(CONNECTORS, _neg_free(scene + eff)))):
        ctx = " ".join(x for x in re.split(r"[。\n]", t) if cw in x)
        if not re.search(r"从[^。]{0,30}(?:接到|连到|拉到|挂到|垂到|穿到|走到)|下垂|垂成|垂度|沿着|贴着|顺着|端点|两端|一头|落在|挂在|钉在|系在|拴在|穿过[^。]{0,6}(?:导向|环|管)", ctx):
            err(f"写了“{cw}”，但没写它两端接在哪、中间怎么走（自然下垂或贴着构件表面走），别用两点写死的直杆跨过曲面")
    if not cat.startswith("图形动画") and not re.search(r"没写[^。]{0,6}的?构件[^。]{0,12}别[^。]{0,4}加|没写到的[^。]{0,20}别[^。]{0,6}加", limit):
        err("“底线和限制”要写一句“主文件没写到的构件（拉杆、拉索、支架、管线……）别自己加，要加也得贴着构件表面走、不穿过别的东西”")
    ERR[e0:] = [f"3.9 清透与构件：{x}" for x in ERR[e0:]]


PLANTS_NEAR = r"芦苇|花枝|樱花枝|竹|草丛|蕨|麦|稻|灌木|花丛|枝条|树枝|苔|野菊|芦花|杏花"


def _block_rows(scene, name):
    m = re.search(name + r"[^：:\n]{0,30}[：:]\s*\n((?:\s*[-·•].+\n?)+)", scene)
    return re.findall(r"^\s*[-·•].*\d", m.group(1), re.M) if m else []


def _near(text, words, limit):
    for sent in re.split(r"[。；\n]", text):
        if re.search(words, _fauna_text(sent)):
            for d in re.findall(r"离镜头[^。；]{0,6}?(?:最近)?约?\s*(\d+(?:\.\d+)?)\s*米", sent):
                if float(d) <= limit:
                    return True
    return False


def _check_v310(t, tp_text, cat, scene, act, eff, light):
    """进阶版 3.10：近景动物和前景植物的搭建表、逆光写清迎着镜头的一面、天空分层、远处群体按画面算大小（references/quality-v38.md 第十一节）。"""
    e0 = len(ERR)
    photoreal = _is_photoreal(t, tp_text)
    if (photoreal and cat.startswith(("场景动画", "现象动画"))) or (adv_version(tp_text) >= (3, 11) and not cat.startswith(("图形动画", "角色动画"))):
        if _near(scene + act, FAUNA_WIDE, 10) and len(_block_rows(scene, "近景动物搭建")) < 6:
            err("离镜头 10 米以内有动物，要写一段“近景动物搭建：”，分行写 6–12 个部位，每行写形状、尺寸和接法，再写这个物种一眼认得出的轮廓和在这条片子的光里是什么颜色")
        if _near(scene + act, PLANTS_NEAR, 5) and len(_block_rows(scene, "前景植物搭建")) < 5:
            err("离镜头 5 米以内有植物框住画面，要写一段“前景植物搭建：”，分行写秆或枝、叶、花或穗的结构和尺寸，丛的长法、几种变体、每平方米多少株、按真实物种和季节的颜色")
        for sent in re.split(r"[。\n]", scene):
            if re.search(r"群", sent):
                for d in re.findall(r"离镜头\s*(?:约\s*)?(\d+)(?:\s*–\s*(\d+))?\s*米", sent):
                    far = int(d[1] or d[0])
                    if far > 300:
                        err(f"群体离镜头约 {far} 米，按焦距算一只在画面里可能不到两个像素，会糊成一团烟；拉近到两三百米以内、缩小群的范围，或换长焦，并写清一只在画面里多大")
                        break
    if photoreal and re.search(r"逆光|逆着照", light.split("。")[0] + light[:400]):
        if not re.search(r"迎着镜头|朝着镜头|朝镜头|背光的?(?:一面|一侧|面)|背光面|背着太阳", light):
            err("主光是逆光，但没写迎着镜头（背光）的一面靠什么照亮、是什么颜色、多暗，制作时容易被照成顺光")
    route = _route(act)
    if photoreal and re.search(r"天空|天色|晚霞|太阳在画面", route) and not re.search(r"天顶|渐变|分层|分段|一路往上|往上[^。]{0,10}(?:变|转|褪)", light):
        err("起幅或落幅里有一大块天空，但没写天空从地平线（或太阳周围）到天顶怎么分层变色，容易整片一个颜色")
    ERR[e0:] = [f"3.10 近景与光：{x}" for x in ERR[e0:]]


KANDIAN_PLANTS = r"芦苇|芦花|花枝|樱花|杏花|花树|竹|草丛|草叶|蕨|麦|稻|灌木|花丛|枝条|树枝|藤|葱|辣椒叶|雏菊|仙人掌|瓦松|嫩叶|柳枝"
TINY_COUNT = r"(?:几百|上百|上千|几千|成千上万|[一二两三四五六七八九十]万|\d[\d,]{2,})\s*(?:只|盏|辆|个|顶|条|头|把)"


def _check_v311(t, tp_text, cat, scene, act, eff, light):
    """进阶版 3.11：看点里的主角都有搭建表、写实片写固有色、小东西按画面算大小（references/quality-v38.md 第十二节）。"""
    if cat.startswith("图形动画"):
        return
    e0 = len(ERR)
    photoreal = _is_photoreal(t, tp_text)
    kind = _char_kind(cat) if cat.startswith("角色动画") else ""
    has_char = len(_block_rows(scene, "角色搭建")) >= 8
    chunks = re.findall(r"(?:是第[一二三四]个看点|这是第[一二三四]个看点)[：:]([^\n]+?)(?:。|$)", act)
    if not chunks:  # 看点写成“……约 2 米，是第一个看点；”时，用这一段里看点前后的句子
        chunks = [x for p in re.findall(r"^第\s*[\d.]+\s*–[^\n]*看点[^\n]*", act, re.M) for x in re.split(r"。", p) if "看点" in x]
    need = set()
    for c in chunks:
        c2 = _fauna_text(c)
        c3 = re.sub(r"竹篾|竹筐|竹篮|竹扫帚|竹杆|竹竿", "", c2)
        hit = False
        if re.search(FAUNA_WIDE, c2):
            need.add("近景动物搭建"); hit = True
        if re.search(KANDIAN_PLANTS, c3):
            need.add("前景植物搭建"); hit = True
        selfw = r"她|他|它|眼睛|脸|手指|指腹|指关节|耳廓|眉头|额角|嘴角|肉垫|身体|身子|裙边|气泡|羽片|胸窗|光圈|叉瓦|发条|齿轮|擒纵|脸盘|爪尖"
        body_parts = r"头顶|尾巴|翅膀|羽|爪|喙|胸口|肩上|趾|毛|鳞|眼睛|角膜"
        others = [x for x in re.split(r"[，、；]", c3) if x.strip() and not re.search(FAUNA_WIDE + "|" + KANDIAN_PLANTS + "|" + body_parts + ("|" + selfw if has_char else ""), x)]
        if len(others) >= 2:
            need.add("近景物件搭建")
    mins = {"近景动物搭建": 6, "前景植物搭建": 5, "近景物件搭建": 5}
    if kind in ("动物", "幻想生物") and has_char:
        # 主角色自己的看点用角色搭建；只在看点里出现别的物种时才要近景动物搭建
        if not any(re.search(r"蜗牛|水黾|麻雀|鸽|鸟|蝴蝶|蜻蜓|鱼|蟹", _fauna_text(c)) for c in chunks):
            need.discard("近景动物搭建")
    for name in sorted(need):
        if len(_block_rows(scene, name)) < mins[name]:
            err(f"看点里有要近看的{ {'近景动物搭建': '动物', '前景植物搭建': '植物', '近景物件搭建': '东西'}[name] }，要在“场景和主体”写一段“{name}：”，分行写至少 {mins[name]} 行，每行写形状、尺寸（带单位）和接法，比例全部从这张表来")
    if photoreal and "固有色" not in t:
        err("写实片没写固有色：每种主材质写一句它在白光下本来的颜色，再写在这条片子的光里看起来什么样；暖冷的观感来自光，别刷进材质")
    far_tiny = False
    for sent in re.split(r"[。\n]", scene + eff + act):
        if re.search(TINY_COUNT, sent):
            ds = [int(x.replace(",", "")) for x in re.findall(r"(\d[\d,]*)\s*米", sent)]
            if (ds and max(ds) > 300) or re.search(r"\d+\s*公里", sent):
                far_tiny = True
    if far_tiny:
        if not re.search(r"像素|画面里[^。]{0,10}(?:一个|一粒|小)?(?:点|亮点|黑点)", t):
            err("几百上千个的小东西放在了几百米外，没写一个在画面里多大（例如“每盏灯在画面里约两三个像素的亮点”）；小于两个像素会糊成一团、亮的会闪，拉近、换焦距或当成整体的光写")
    ERR[e0:] = [f"3.11 看点与固有色：{x}" for x in ERR[e0:]]


def _block_text(scene, name):
    m = re.search(name + r"[^：:\n]{0,30}[：:]\s*\n((?:\s*[-·•].+\n?)+)", scene)
    return m.group(1) if m else ""


def _check_v312(t, tp_text, cat, scene, act, eff, light):
    """进阶版 3.12：近景动物的姿势和朝向、画面里的太阳不出光晕、叶子是扁带、群体有疏密、写到的远景看得见（quality-v38.md 第十三节）。"""
    if cat.startswith("图形动画"):
        return
    e0 = len(ERR)
    animal = _block_text(scene, "近景动物搭建")
    if animal and not re.search(r"姿势|朝向|侧身|面朝|头朝", animal):
        err("“近景动物搭建：”没写姿势和朝向（侧身还是正对、头朝哪边、和镜头视线成多少度、哪几条边朝着主光），轮廓容易认不出")
    if re.search(r"太阳在画面|就在画面里|在画面里的?(?:太阳|月亮)|(?:太阳|月亮)[^。]{0,12}画面(?:左|右|中|上|下)(?![^。，]{0,3}后)", t):
        if not re.search(r"光晕", t):
            err("太阳或强光源在画面里，但没写不出镜头光晕、星芒和大片泛光（只是一个小亮圆加一小圈亮，挡在前面的东西只勾细亮边）")
    plant = _block_text(scene, "前景植物搭建")
    leaf = [x for x in plant.split("\n") if re.search(r"^\s*[-·•]\s*(?:叶|草叶|叶片)", x)]
    if leaf and not any(re.search(r"扁|薄带|薄片|宽窄|扭", x) for x in leaf):
        err("“前景植物搭建：”的叶子没写成扁平的薄带（宽窄从根到尖怎么变、多厚、怎么扭转和卷），容易做成粗细一样的细管")
    if re.search(r"鸟群|鱼群|虫群|蜂群|鸽群", scene) and re.search(r"[一二两三四五六七八九十百千万]+只|\d[\d,]*\s*只", scene):
        if not re.search(r"中心[^。]{0,12}(?:密|黑)|最密|往外[^。]{0,8}稀|越往外|疏密|外沿", scene):
            err("写了鸟群或鱼群，但没写疏密怎么分布（中心多密、往外怎么变稀、外沿多清楚），容易做成均匀撒开的一层点")
    if re.search(r"^远景[：:]", scene, re.M):
        rel = _block_text(scene, "空间关系")
        if not re.search(r"地平线|远景|远山|天际线|对岸|山脊", rel):
            err("写了远景，但“空间关系：”里没写它在画面哪一块、前面有没有东西挡着（前景别把地平线挡完）")
    ERR[e0:] = [f"3.12 姿势光晕疏密：{x}" for x in ERR[e0:]]


CROWD = r"鸟群|鱼群|虫群|蜂群|鸽群|花瓣带|花带|灯河|车流|萤火"


def _check_v313(t, tp_text, cat, scene, act, eff, light):
    """进阶版 3.13：大量的小东西别排成线、别出条纹（quality-v38.md 第十四节）。"""
    e0 = len(ERR)
    pos = _neg_free(t)
    crowd = re.search(CROWD, scene + eff) and re.search(TINY_COUNT + r"|几百只|上千只|几千只|一万|万只", t)
    if crowd:
        if not re.search(r"不排成|不成行|不成列|别排成|不许[^。]{0,12}排成|不拉成|不拧成|别被[^。]{0,10}拧成", t):
            err("写了成百上千的群体，但没写它们不排成线（行、列、一串串），起点要随机散点、每个的朝向大小相位随机")
        if re.search(r"漩涡力场|涡流力场", pos):
            err("正面写了漩涡力场去带群体：它会把几千个粒子收成一股股竖着的流，改成用移动的目标点或路线带着走")
        if re.search(r"运动模糊", light + eff) and not re.search(r"拖成线|拖成竖线|拖成条纹|拖不到|拖影不超过", t):
            err("群体开了运动模糊，但没写每个在一帧里拖多长、不被拖成线（按速度、快门和画面大小算）")
    ERR[e0:] = [f"3.13 群体不成线：{x}" for x in ERR[e0:]]

def _check_v315(t, tp_text, cat, scene, act, eff, light):
    """进阶版 3.15：卡通动物和有脸的幻想生物写正面和侧面轮廓、口鼻伸出和额段、眼窝、闭着的嘴、
    爪子按腿粗、毛领是一整块、配饰贴身、姿势行、天鹅绒不像塑料（quality-v38.md 第十五节）。"""
    if not (cat.startswith("角色动画/动物") or cat.startswith("角色动画/幻想生物")):
        return
    if _tag(tp_text, "视觉造型") == "写实":
        return
    e0 = len(ERR)
    build = _block_text(scene, "角色搭建")
    rows = [x.strip() for x in build.split("\n") if x.strip()]
    def row(pat):
        return [x for x in rows if re.match(r"[-·•]\s*(?:" + pat + ")", x)]
    m = re.search(r"正面和侧面轮廓[：:]([^\n]+)", scene)
    if not m:
        err("角色搭建表后面没写“正面和侧面轮廓：”（正面看头和五官是什么形状、在哪；侧面看头顶、额段、鼻梁或喙、下巴、脖子、背线怎么连；点名最容易做歪的两三样）")
    elif not re.search(r"别", m.group(1)):
        err("“正面和侧面轮廓：”没点名这个物种最容易做歪的两三样（例如“别做成平脸”“别让眼睛像两颗贴在脸两边的球”）")
    snout = row(r"口鼻|吻部|吻|喙|鼻子")
    if snout:
        if not any(re.search(r"伸出|往前伸|凸出|伸长", x) for x in snout):
            err("搭建表里的口鼻或喙没写往前伸出多少（写成楔形、截锥这类往前伸的形状，写根部、前端的宽高和伸出的长度），容易做成平脸")
        if not re.search(r"额段|喙根|从头上长出|接在头", build + (m.group(1) if m else "")):
            err("没写额段（鼻梁和额头之间往下凹多深）或喙怎么从头上长出来，眼睛、鼻头和嘴容易落在同一个平面上")
    for x in row(r"眼睛|眼珠|眼"):
        if "眼窝" not in x:
            err("搭建表里的眼睛没写先挖眼窝再放眼珠（眼裂形状大小、最多鼓出多少、两眼间距几只眼宽、在头高的哪里），容易做成贴在脸上的球")
        if re.search(r"半球", _neg_free(x)):
            err("眼睛写成了“半球嵌在头上”，会做成两颗鼓出来贴在脸上的球；改成埋在眼窝里、写最多鼓出多少")
        break
    for x in row(r"嘴"):
        if "闭" not in x:
            err("搭建表里的嘴没写闭着时的样子（嘴线从哪分开、沿哪走、嘴角在哪，从正面看露出什么），容易画成一条横贯脸的线")
    for x in rows:
        if re.search(r"爪|蹄|脚掌|手掌", x.split("：")[0] + x[:12]) and not re.search(r"腕|踝|比腿|腿粗|只比|和前爪一样|同前爪|和前蹄一样", x):
            err(f"“{x[:12]}…”没按腿粗写爪子或蹄（只比腕或踝粗一两成、趾头怎么分开、肉垫在底面），容易做成手套或圆饼")
    for x in row(r"毛领|鬃|胸毛|围脖|颈毛"):
        pos_x = "，".join(c for c in re.split(r"[，。；]", x) if not re.search(r"别|不", c))
        if re.search(r"\d\s*团|几团|一团团|[两三四五六]\s*团", pos_x):
            err("毛领或鬃毛写成了一团团的块，会做成一堆团子；写成身体表面的一整块，写最鼓多少、边沿起伏多少")
    for x in row(r"领巾|项圈|铃铛|围巾|布包|背包|小包|帽子|帽"):
        if not (re.search(r"贴", x) and re.search(r"离[^。；]{0,12}(?:毫米|厘米)|留约|约\s*\d+\s*毫米", x)):
            err(f"“{x[:10]}…”这件配饰没写怎么贴着身体走、离身体多远（带毫米），容易往外翘、看起来像身体的一部分")
    for verb, name in ((r"趴着|趴在|趴姿|趴下", "趴姿"), (r"坐起|坐着|坐在|坐好|坐下", "坐姿"), (r"蹲着|蹲下|蹲在", "蹲姿"), (r"躺着|躺在|躺下", "躺姿")):
        if re.search(verb, act + scene) and not row(name):
            err(f"片子里有{name[0]}的姿势，但搭建表里没有一行“{name}：”（哪几处着地、腿怎么摆、头在哪、贴地那一面压平多少）")
    if "天鹅绒" in t and not re.search(r"塑料|搪胶", t):
        err("写了天鹅绒，但没写不像塑料或搪胶（加顺着毛向的细长法线纹理、粗糙度约 0.6–0.7、镜面反射调低）")
    ERR[e0:] = [f"3.15 卡通动物：{x}" for x in ERR[e0:]]


FLAW_WORDS = r"划痕|刮痕|锈|掉漆|剥落|磨亮|磨损|磨圆|流痕|污渍|水渍|裂缝|裂纹|缺角|缺口|凹痕|补丁|补过|褪色|指纹|灰尘|泥点|霉斑|水碱|焊口|烧痕|胶带"


def _check_v316(t, tp_text, cat, scene, act, eff, light):
    """进阶版 3.16：卡通动物的头和身子按剖面表放样、交接写过渡圆角、眼窝不用布尔、嘴写长度（quality-v38.md 第十六节）；
    所有类目写“瑕疵：”（第十七节）。"""
    e0 = len(ERR)
    if (cat.startswith("角色动画/动物") or cat.startswith("角色动画/幻想生物")) and _tag(tp_text, "视觉造型") != "写实":
        build = _block_text(scene, "角色搭建")
        rows = [x.strip() for x in build.split("\n") if x.strip()]
        def row(pat):
            return [x for x in rows if re.match(r"[-·•]\s*(?:" + pat + ")", x)]
        if row(r"口鼻|吻部|吻|喙|鼻子"):
            sec = row(r"头的剖面")
            if not sec or len(re.findall(r"宽约?\s*[\d.]+", sec[0])) < 6:
                err("有口鼻或喙，但搭建表里没有一行“头的剖面：”写至少 6 处（从鼻尖往后量，每处的宽、顶面和底面比鼻尖高多少），头容易拼成几块、口鼻像插上去的楔子")
        if any(re.search(r"腿|后脚", x[:8]) for x in rows):
            side = row(r"身子的侧面")
            if not side or not (re.search(r"背线", side[0]) and re.search(r"下沿|离地", side[0])):
                err("有腿，但搭建表里没有一行“身子的侧面：”（从胸前往后至少 5 处的背线和下沿离地多高，身长和肩高、腿露出多少的比例），容易做成腿长身短")
        if not re.search(r"放样|曲线转网格", t):
            err("没写头和身子按剖面放样成一整块（路径曲线加每处的截面，几何节点的曲线转网格或放样），几块融合容易留下台阶")
        if not re.search(r"过渡[^。]{0,20}半径|半径[^。]{0,20}过渡", t):
            err("没写部件交接处的过渡圆角半径（头和脖子、腿和身子、尾巴和臀……约 1–2 厘米，看不到接缝和台阶）")
        for x in row(r"眼睛|眼珠|眼"):
            if re.search(r"布尔", _neg_free(x)):
                err("眼窝正面写了布尔修改器，会挖出硬边的深坑；改成形态键或置换往里推几毫米、边缘平滑过渡")
            break
        if re.search(r"布尔修改器挖出[^。]{0,6}眼窝|眼窝[^。]{0,10}布尔修改器", _neg_free(t)):
            err("建模做法里眼窝用布尔修改器挖，会挖出硬边的深坑；改成形态键或置换往里推")
        for x in row(r"嘴"):
            if not (re.search(r"嘴角", x) and re.search(r"每边[^。；]{0,8}[\d.]+\s*厘米|长约\s*[\d.]+\s*厘米", x)):
                err("嘴没写每边多长、在剖面哪一处是嘴角，容易画成一道从鼻子划到眼睛下面的黑缝")
    if not cat.startswith("图形动画"):
        m = re.search(r"瑕疵[：:]([^\n]+)", eff)
        need = 2 if cat.startswith("产品动画") else 3
        if not m:
            err("“关键效果和做法”的质感那一条里没写一句“瑕疵：”（至少 3 种现实里有的瑕疵：划痕、锈迹、掉漆、磨亮、流痕……，各写在哪、多大，按真实成因分布）")
        else:
            kinds = set(re.findall(FLAW_WORDS, m.group(1)))
            if len(kinds) < need:
                err(f"“瑕疵：”只写了 {len(kinds)} 种，至少要 {need} 种（划痕、锈迹、掉漆、磨亮、流痕、污渍、裂缝、缺角……）")
            if not re.search(r"边|角|下面|下沿|接缝|低处|高处|常被|根部|底部|顶|螺钉|焊口|把手|离地", m.group(1)):
                err("“瑕疵：”没写瑕疵长在哪（边角、接缝、螺钉周围、窗台下面、离地近的地方……），按真实成因分布")
    ERR[e0:] = [f"3.16 剖面与瑕疵：{x}" for x in ERR[e0:]]


def _is_cyber(t, cat):
    return "赛博朋克" in t[:600] or "赛博朋克" in cat


def _check_v317(t, tp_text, cat, scene, act, eff, light):
    """进阶版 3.17：赛博朋克画面路线（quality-v38.md 第十八节）。"""
    if not _is_cyber(t, cat):
        return
    e0 = len(ERR)
    pos = _neg_free(t)
    if not re.search(r"光柱|光束", pos) or not re.search(r"低雾|贴地[^。]{0,8}雾", pos):
        err("赛博朋克要写霓虹和车灯前面的局部光柱，以及街面上一层贴地的低雾（局部体积、密度低）")
    if not re.search(r"霾", pos):
        err("赛博朋克要写远处的楼群隔着一层霾，一排比一排淡")
    if not (re.search(r"Bloom", t) and re.search(r"阈值", t)):
        err("赛博朋克的霓虹要有柔和辉光：写 Glare 用 Bloom，阈值按招牌的亮度定")
    if len(re.findall(r"(?:照亮|染)[^。；]{0,20}(?:墙|楼面|积水|路面|车顶|车身)", light + eff)) < 2:
        err("赛博朋克要写至少两种颜色的光各照亮、染红染青哪一块（墙、楼面、积水、车身）")
    if re.search(r"不参与照明|关掉[^。]{0,12}漫反射|对漫反射的贡献", pos):
        err("赛博朋克的招牌和亮窗照样参与照明，别为了去噪关掉它们的照明，去噪靠灯光树、采样和钳制")
    if not re.search(r"线缆|电线|管线|管道", scene):
        err("赛博朋克要写头顶成束下垂的线缆和管道（垂直和杂乱的层次）")
    if not re.search(r"(?:离镜头|镜头前)[^。]{0,12}(?:[1-5](?:\.\d)?\s*米|[一二两三四五]\s*米)", scene + act):
        err("赛博朋克要写看点里最近的杂物（招牌、线缆、外机、栏杆）离镜头 5 米以内，镜头贴近，不隔着空地远看")
    n = len(t)
    if n > 12000:
        warn(f"赛博朋克主文件约 {n} 字，3.17 建议约 8,000–10,000 字，画面写足、规则写短")
    ERR[e0:] = [f"3.17 赛博朋克：{x}" for x in ERR[e0:]]


FACADE_MAT = r"面砖|瓷砖|马赛克|涂料|灰泥|抹灰|铝板|铝合金板|玻璃幕墙|清水混凝土|混凝土|红砖|青砖|砖墙|石材|花岗岩|金属板|铁皮|波纹板|格栅|木板|水刷石|陶板|穿孔板"
MASSING = r"裙楼|退台|挑出|飘窗|阳台层|切角|圆角|加建|楼顶|塔冠|斜顶|凸出|缩进"


def _check_v318(t, tp_text, cat, scene, act, eff, light):
    """进阶版 3.18：每一栋看得见的楼都有自己的外墙（buildings.md 第十三节）。"""
    city = cat.startswith("场景动画/城市街景") or cat.startswith("场景动画/建筑空间/建筑外观")
    n_bld = len(re.findall(r"高楼|楼栋|楼群|住宅楼|写字楼|大楼|楼面|超高层|塔楼|公寓楼|商住楼|握手楼|老楼", scene))
    if not (city and n_bld >= 2) and n_bld < 3:
        return
    if cat.startswith("场景动画/建筑空间/建筑外观") and not re.search(r"楼栋|高楼|商住楼|住宅楼|写字楼|超高层|握手楼", scene):
        return
    e0 = len(ERR)
    m = re.search(r"楼栋表[^：:\n]{0,30}[：:]\s*\n((?:\s*[-·•].+\n?)+)", scene)
    rows = [x for x in (m.group(1).split("\n") if m else []) if x.strip()]
    if len(rows) < 6:
        err(f"写到了楼，但“楼栋表：”只有 {len(rows)} 行，看得见的楼一栋一行，至少 6 行（楼型和层数、体量起伏、主次材料带模块尺寸、窗型、楼顶）")
    else:
        mats = set(re.findall(FACADE_MAT, "".join(rows)))
        if len(mats) < 4:
            err(f"“楼栋表：”里外墙主材料只有 {len(mats)} 种，至少 4 种，相邻两栋要不一样")
        thin = [r.strip()[:10] for r in rows if len(set(re.findall(MASSING, r))) < 2 or not re.search(r"\d\s*(?:厘米|毫米)|×", r)]
        if thin:
            err(f"“楼栋表：”这几行没写至少两样体量起伏或材料的模块尺寸：{'、'.join(thin[:4])}")
    if not re.search(r"窗洞[^。]{0,10}(?:往里|退)", t):
        err("没写窗洞往里退多少（15–30 厘米），窗是真的洞，不是贴在平墙上的一张图")
    if not re.search(r"室内盒子|视差室内|窗后[^。]{0,10}房间", t) or not re.search(r"[6-9六七八九十]\s*种房间|房间变体", t):
        err("亮窗没写成窗后的房间（室内盒子或视差室内贴图，至少 6 种房间变体），容易做成一格格均匀发光的窗")
    if not re.search(r"(?:暖黄|冷白|电视)[^。]{0,8}约?\s*[一二三四五六七八九两\d]+\s*成", t):
        err("没写亮窗的色温比例（暖黄、冷白、电视蓝各约几成），容易整栋一种暖黄")
    if not re.search(r"[三四五]\s*排|三排", t) or not re.search(r"轮廓变体|[5-9五六七八]\s*种轮廓", t):
        err("远景的楼没写至少三排、每排至少 5 种轮廓变体，容易是一排整齐的长方体")
    ERR[e0:] = [f"3.18 外墙：{x}" for x in ERR[e0:]]


def check_v32(t, tp_text, folder, cat, T, segs):
    """进阶版 3.2：主文件只写要生成的内容（画面、动作、镜头、光、色、材质）和相关的专业术语，
    不写给制作模型的检查和制作步骤。检查只管格式和硬规则，内容只给少量提醒。"""
    scene = section(t, "## 场景和主体", "## 动作和镜头")
    act = section(t, "## 动作和镜头", "## 关键效果和做法")
    eff = section(t, "## 关键效果和做法", "## 灯光和画面")
    light = section(t, "## 灯光和画面", "## 底线和限制")
    # 硬规则：像机器算出来的数值
    for pat, label in ((COORD, "坐标"), (r"#[0-9A-Fa-f]{6}\b", "十六进制色值"), (r"\d+\.\d{3,}", "三位以上的小数")):
        mm = re.search(pat, t)
        if mm:
            err(f"主文件里出现了{label}：“{mm.group(0)}”，改成口语化的说法")
    # 硬规则：只有人物类目可以有人
    if not cat.startswith(("角色动画/写实人物", "角色动画/风格化人物")):
        clauses = [c for c in re.split(r"[。；，,\n]", scene + act)
                   if not re.search(r"没有|没|无|别|不|像|如同|那么|一样|尺度参照|高的", c)]
        mm = re.search(PEOPLE, "。".join(clauses))
        if mm:
            err(f"画面里出现了人（“{mm.group(0)}”）：只有写实人物、风格化人物两类可以有人")
    # 3.2：不写检查和制作步骤
    v37 = adv_version(tp_text) >= (3, 7)
    v38 = adv_version(tp_text) >= (3, 8)
    # 3.7 起只放开“制作顺序”里的渲小图对照（brief-v32.md 第六节），灰模自查、试渲这些照旧不写
    allowed = {"渲小图对照"} if v37 else set()
    hits = [label for pat, label in PROCESS_WORDS if label not in allowed and re.search(pat, t)]
    if hits:
        warn(f"主文件写了给制作模型的检查或制作步骤（{'、'.join(hits)}）：3.2 起只写要生成的内容和专业术语，这些删掉")
    # 少量内容提醒
    if "镜头路线" not in act:
        warn("“动作和镜头”没有一句“镜头路线：”（镜头从哪到哪、怎么动、多快、用多少毫米）")
    tones = load_tones(folder)
    m = re.search(r"视觉基调[：:]\s*([^。，,\s（(]+)", light)
    say38 = err if v38 else warn
    if not m:
        say38("“灯光和画面”没写视觉基调")
    elif tones and m.group(1) not in tones:
        say38(f"视觉基调“{m.group(1)}”不在基调表里（可选：{'、'.join(tones)}）")
    if len(re.findall(r"^\d+\.\s", eff, re.M)) < 3:
        warn("“关键效果和做法”少于 3 条")
    base = os.path.join(HERE, "..", "references", "production-baseline.md")
    if cat and os.path.exists(base):
        rows, mods = load_baseline(base)
        parts = cat.split("/")
        row = rows.get(parts[1] if len(parts) > 1 else "")
        if row:
            terms = list(dict.fromkeys(row["terms"] + [x for k in row["mods"] for x in mods.get(k, {}).get("terms", [])]))
            hit = [x for x in terms if x in t]
            if len(hit) < 5:
                warn(f"本类目的专业术语只写进了 {len(hit)} 个（可用的有：{'、'.join([x for x in terms if x not in t][:12])}）")
    if adv_version(tp_text) >= (3, 5):
        _check_v35(t, tp_text, act, segs)
    if v37:
        say37 = err if v38 else warn  # 3.8 起这几段是必写的画面内容
        if "制作顺序" not in eff:
            say37("“关键效果和做法”第一段没写“制作顺序：”（摆大块 → 一块块建 → 每块渲小图对照改对 → 整片渲染，见 references/brief-v32.md 第六节）")
        if "难点做法" not in eff:
            say37("“关键效果和做法”没写“难点做法：”（3–5 样最容易做坏的东西怎么建）")
        m = re.search(r"空间关系[：:]\s*\n((?:\s*[-·•].+\n?)+)", scene)
        n = len(re.findall(r"^\s*[-·•]", m.group(1), re.M)) if m else 0
        if n < 8:
            say37(f"“场景和主体”的“空间关系：”只有 {n} 条，一般写 8–15 条（谁和谁、什么关系、多远），分行列出")
        if cat.startswith("角色动画") and "角色搭建" not in scene:
            say37("角色片没写“角色搭建：”（每个部位的形状、尺寸和接法，见 references/character-animation.md 第二点五节）")
    if adv_version(tp_text) >= (3, 6) and "--stylized-ok" not in META:
        city = cat.startswith("场景动画/城市街景") or (cat.startswith("场景动画") and "赛博朋克" in t)
        shape, render = _tag(tp_text, "视觉造型"), _tag(tp_text, "渲染风格")
        if city and (shape != "写实" or render != "真实渲染"):
            err(f"城市和赛博朋克场景默认按写实做（视觉造型“写实”、渲染风格“真实渲染”），现在是“{shape}”“{render}”；用户明确要风格化时加 --stylized-ok，并在回复里说明")
        elif adv_version(tp_text) >= (3, 6) and cat.startswith("场景动画/建筑空间/建筑外观") and shape != "写实":
            warn("建筑外观（古城、街区）一般也按写实做，确认是用户要的风格化")
    if adv_version(tp_text) >= (3, 3) and len(re.findall(r"高楼|楼栋|楼群|住宅楼|写字楼|大楼|楼面|超高层|塔楼|公寓楼|商住楼", scene)) >= 3:
        form = set(re.findall(r"层高|窗洞|退台|裙楼|楼顶|女儿墙|楼板|竖框|设备层|避难层|首层|楼型|电梯机房", scene))
        if len(form) < 4:
            (err if adv_version(tp_text) >= (3, 18) else warn)(f"写到了楼，但写楼本身的形的词只有 {len(form)} 个（层高、窗洞、退台、裙楼、楼顶、楼板、竖框、设备层、首层、楼型……），楼容易做成盒子，见 references/buildings.md")
    if cat.startswith("角色动画"):
        for k in ("角色设定", "识别特征", "表演节拍"):
            if k not in t:
                warn(f"角色动画没写“{k}：”（见 references/character-animation.md）")
    cap = 7500 if cat.startswith("角色动画") or (adv_version(tp_text) >= (3, 4) and cat.startswith("场景动画/城市街景")) else 6500
    if v37:
        cap = 6500 if cat.startswith("角色动画") or cat.startswith("场景动画/城市街景") else 6000
    if v38:
        _check_v38(t, tp_text, folder, cat, scene, act, eff, light)
        if adv_version(tp_text) >= (3, 9):
            _check_v39(t, tp_text, cat, scene, act, eff, light)
        if adv_version(tp_text) >= (3, 10):
            _check_v310(t, tp_text, cat, scene, act, eff, light)
        if adv_version(tp_text) >= (3, 11):
            _check_v311(t, tp_text, cat, scene, act, eff, light)
        if adv_version(tp_text) >= (3, 12):
            _check_v312(t, tp_text, cat, scene, act, eff, light)
        if adv_version(tp_text) >= (3, 13):
            _check_v313(t, tp_text, cat, scene, act, eff, light)
        if adv_version(tp_text) >= (3, 15):
            _check_v315(t, tp_text, cat, scene, act, eff, light)
        if adv_version(tp_text) >= (3, 16):
            _check_v316(t, tp_text, cat, scene, act, eff, light)
        if adv_version(tp_text) >= (3, 17):
            _check_v317(t, tp_text, cat, scene, act, eff, light)
        if adv_version(tp_text) >= (3, 18):
            _check_v318(t, tp_text, cat, scene, act, eff, light)
    elif len(t) > cap:
        warn(f"主文件约 {len(t)} 字，偏长，一般控制在 {cap:,} 字以内")


def check_v3(path):
    t = read(path)
    title = os.path.basename(path)[:-3]
    if re.search(r"(v\d|版本|新版|修订|样稿|_\d+$)", title, re.I):
        err("标题里带有版本号")
    if not t.lstrip().startswith(f"# {title}\n"):
        err(f"第一行应为“# {title}”")
    pos = [t.find(h) for h in V3_HEADS]
    for h, p in zip(V3_HEADS, pos):
        if p < 0:
            err(f"缺少“{h}”一节")
    if all(p >= 0 for p in pos) and pos != sorted(pos):
        err("五个二级标题的顺序应为：" + " → ".join(h[3:] for h in V3_HEADS))
    first = t.split("\n## ", 1)[0].split("\n", 1)[-1].strip()
    if not first.startswith("用 Blender 5.0.0 做一条"):
        err("开头应写成“用 Blender 5.0.0 做一条……”")
    mt = re.search(r"做一条\s*约?\s*([\d.]+)\s*秒", first)
    mr = re.search(r"时长允许\s*([\d.]+)\s*[–-]\s*([\d.]+)\s*秒", first)
    T = float(mt.group(1)) if mt else None
    rng = (float(mr.group(1)), float(mr.group(2))) if mr else None
    if T is None:
        err("开头没有写目标时长（“做一条 T 秒的……”）")
    if not rng:
        err("开头没有写允许区间（“时长允许 A–B 秒”）")
    else:
        a, b = rng
        if a < 8 or b > 15.6 or a > b:
            err(f"允许区间 {fmt_num(a)}–{fmt_num(b)} 秒应在 8–15.6 秒以内")
        elif b > 12:
            warn(f"允许区间上限 {fmt_num(b)} 秒超过 12 秒，需确认用户已同意")
        if T is not None and not a <= T <= b:
            err(f"目标时长 {fmt_num(T)} 秒不在允许区间内")
    res = set(re.findall(r"(\d{3,4})×(\d{3,4})", t))
    fps = set(re.findall(r"(\d+)\s*帧/秒", t))
    if len(res) != 1 or len(fps) != 1:
        err(f"分辨率或帧率不一致或缺失：{res or '无'} / {fps or '无'}")
    mf = re.search(r"共\s*(\d+)\s*帧", first)
    if not mf:
        err("开头没有写总帧数")
    elif T and len(fps) == 1 and int(mf.group(1)) != round(T * int(next(iter(fps)))):
        err(f"总帧数 {mf.group(1)} 和目标时长×帧率不一致")
    if "没有声音" not in first and "无声音" not in first:
        err("开头没有写“没有声音”")
    out_spec = find_up(os.path.dirname(path), ".kiro/steering/animation-output-spec.md")
    if out_spec and len(res) == 1 and len(fps) == 1:
        o = open(out_spec, encoding="utf-8-sig").read()
        orr = re.search(r"(\d{3,4})×(\d{3,4})", o); ofr = re.search(r"(\d+)\s*帧/秒", o)
        if orr and ofr and ((orr.group(1), orr.group(2)) not in res or ofr.group(1) not in fps):
            warn("分辨率/帧率与 animation-output-spec.md 的默认值不同，需确认是用户要求的")
    _tp_main = os.path.join(os.path.dirname(path), f"{title}考点说明.md")
    newfmt = "--cat" in META or (not os.path.exists(_tp_main) and "最要紧的五件事" in t)
    act = section(t, "## 动作和镜头", "## 关键效果和做法")
    segs = re.findall(r"^第\s*([\d.]+)\s*–\s*([\d.]+)\s*秒（([^）]+)）", act, re.M)
    _tpp = os.path.join(os.path.dirname(path), os.path.basename(path)[:-3] + "考点说明.md")
    _min_segs = 4 if os.path.exists(_tpp) and adv_version(open(_tpp, encoding="utf-8-sig").read()) < (2, 7) else 3
    if len(segs) < _min_segs:
        err(f"“动作和镜头”应至少有 {_min_segs} 个“第 X–Y 秒（段落名）”段落，现在有 {len(segs)} 个")
    if segs:
        prev = 0.0
        for s, e, name in segs:
            s, e = float(s), float(e)
            if abs(s - prev) > 1e-6:
                err(f"段落“{name}”从第 {fmt_num(s)} 秒开始，应接在第 {fmt_num(prev)} 秒")
            if e <= s:
                err(f"段落“{name}”的时间范围不对")
            prev = e
        if T and abs(prev - T) > 1e-6:
            err(f"最后一段结束于 {fmt_num(prev)} 秒，和目标时长 {fmt_num(T)} 秒不一致")
        if T and len(segs) >= 1:
            last_len = float(segs[-1][1]) - float(segs[-1][0])
            if last_len < 1:
                warn("最后一段不到 1 秒，结果可能看不清")
        lens = [float(e) - float(s) for s, e, _ in segs]
        if max(lens) > 3.5 and not newfmt:
            warn(f"有段落长达 {fmt_num(max(lens))} 秒，确认每 2–3 秒都有新变化")
    if not re.search(r"画面(停|在)[^。]*(结束|那一刻)", act):
        warn("最后一段没有写画面在什么时刻结束")
    eff = section(t, "## 关键效果和做法", "## 灯光和画面")
    items = re.findall(r"^\d+\.\s*(.+)$", eff, re.M)
    if len(items) < 4 and not newfmt:
        warn(f"“关键效果和做法”只有 {len(items)} 条，一般不少于 4 条")
    for it in items:
        if not re.search(r"（(第\s*[\d.]+\s*[–-]\s*[\d.]+\s*秒|全片)", it[:40]):
            warn(f"关键效果“{it[:12]}…”没有在标题后标出时段")
    scene = section(t, "## 场景和主体", "## 动作和镜头")
    if len(scene) < 800:
        warn("“场景和主体”内容偏少，确认三层空间、8 类元素和尺度参照都已写出")
    for pat, label in ((r"bpy|\bAPI\b|Python|python|(?<!色彩)脚本|代码|函数", "代码或编程相关的词"),
                       (r"\b[a-z]+_[a-z_]+\b", "像属性变量名的英文"),
                       (r"\b[a-z]+\.[a-z_]+\(", "像函数调用的写法"),
                       (r"`", "代码格式的反引号")):
        mm = re.search(pat, t)
        if mm:
            err(f"正文里出现了{label}：“{mm.group(0)}”")
    for pat, label in ((r"考点|考题|考察", "“考点/考题/考察”字样"), (r"\bL[1-4]\b", "L1–L4 分级"),
                       (r"题目档位|基准档|进阶档|上限档", "题目档位"), (r"耦合链", "耦合链"),
                       (r"\*\*类目\*\*", "类目")):
        mm = re.search(pat, t)
        if mm:
            err(f"文件里出现了{label}：“{mm.group(0)}”（考点、分级、档位和类目不写进主文件）")
    positive = re.sub(NEGATION, "", t)
    mm = re.search(r"BlenderKit|Sketchfab|KitBash|素材库|HDRI|环境贴图|扫描模型|现成的?模型|模型资产", positive)
    if mm:
        err(f"正文里出现了外部素材：“{mm.group(0)}”（只允许插件和贴图）")
    mm = re.search(COMMERCIAL, t)
    if mm:
        err(f"正文里出现了商业插件：“{mm.group(0)}”")
    if "可借助" not in section(t, "## 底线和限制"):
        warn("“底线和限制”里没有插件建议（“可借助……等插件”）")
    if not re.search(r"立方体|基本几何体", t):
        warn("没有写“别用基本几何体拼凑主体”这条底线")
    folder = os.path.dirname(path)
    light = section(t, "## 灯光和画面", "## 底线和限制")
    if not re.search(r"[两三四五2-5]\s*层", light):
        warn("“灯光和画面”没有写明分几层光（布光层次 ≥ 2 层）")
    tpp = os.path.join(folder, f"{title}考点说明.md")
    # 3.8：命令行给了 --cat 就按 3.0 以后的格式查，文件夹里残留的旧考点说明不再把新任务带回旧规则
    v30 = newfmt
    if v30:
        cat, tp_text = _meta_v30(t, folder)
        if adv_version(tp_text) >= (3, 2):
            check_v32(t, tp_text, folder, cat, T, segs)
            report()
            return
    else:
        cat = check_tp_file(path, require_cat=True)
        tp_text = open(tpp, encoding="utf-8-sig").read() if os.path.exists(tpp) else ""
    v34 = is_v34(tp_text)
    has_script = os.path.exists(os.path.join(folder, f"{title}剧本.md"))
    if has_script:
        (err if v34 else warn)("3.x 格式不再输出单独的剧本文件，所有内容都写进主文件")
    e0 = len(ERR)
    check_baseline(t, tp_text, folder, cat)
    ERR[e0:] = [f"制作底线：{m}" for m in ERR[e0:]]
    adv = is_adv(tp_text)
    if adv:
        e0 = len(ERR); w0 = len(WARN)
        check_adv(t, tp_text, T, segs, folder)
        ERR[e0:] = [f"进阶版：{m}" for m in ERR[e0:]]
        WARN[w0:] = [f"进阶版：{m}" for m in WARN[w0:]]
    elif v34:
        e0 = len(ERR)
        check_cinematic(t, T, segs)
        ERR[e0:] = [f"电影级画面：{m}" for m in ERR[e0:]]
    if not adv:
        warn("考点说明没有“**规范版本**：进阶版 1.1”，没有按进阶版规则检查")
    CUR_VER["v"] = adv_version(tp_text) if adv else (1, 0)
    if not v30:
        check_rubric(folder, rng, cat, v34, adv)
    report()


def check_single(path, tax_path):
    t = read(path)
    if TOPIC_H not in t:
        err(f"缺少“{TOPIC_H}”一节")
        report(); return
    topic = section(t, TOPIC_H)
    paras = [x.strip() for x in topic.split("\n\n") if x.strip()]
    first = paras[0] if paras else ""
    m = re.match(r"基于《(.+?剧本)》，用 Blender 5\.0\.0", first)
    if not m:
        err("开头应写成“基于《X剧本》，用 Blender 5.0.0 制作……”")
    else:
        if f"以下是《{m.group(1)}》：" not in topic:
            err(f"缺少“以下是《{m.group(1)}》：”这一句，剧本正文要接在它后面")
        else:
            sp = os.path.join(os.path.dirname(path), f"{m.group(1)}.md")
            if not os.path.exists(sp):
                err(f"缺少只有剧本的文件 {m.group(1)}.md")
            else:
                st = read(sp)
                body = t.split(f"以下是《{m.group(1)}》：", 1)[1].strip()
                expect = f"# {m.group(1)}\n\n{body}"
                if st.strip() != expect.strip():
                    err(f"{m.group(1)}.md 的内容和主文件里的剧本正文不一致，需要重新同步")
    for pat, label in ((r"bpy|\bAPI\b|Python|python|(?<!色彩)脚本|代码|函数", "代码或编程相关的词"),
                       (r"\b[a-z]+_[a-z_]+\b", "像属性变量名的英文"),
                       (r"\b[a-z]+\.[a-z_]+\(", "像函数调用的写法"),
                       (r"`", "代码格式的反引号")):
        mm = re.search(pat, topic)
        if mm:
            err(f"正文里出现了{label}：“{mm.group(0)}”")
    positive = re.sub(r"(不使用|不能使用|不能用|不用|不能出现|禁止使用|禁止|不导入|不能导入)[^；。]*", "", topic)
    mm = re.search(r"BlenderKit|Sketchfab|KitBash|素材库|HDRI|环境贴图|扫描模型|现成的?模型|模型资产", positive)
    if mm:
        err(f"正文里出现了外部素材：“{mm.group(0)}”（项目只允许插件和贴图，不允许其他素材）")
    mm = re.search(r"Hard ?Ops|Boxcutter|Launch Control|Auto-Rig Pro|The Grove|Geo-Scatter|RBDLab|Simply Cloth|Physical Starlight|SceneCity|Photographer|Gaffer|FLIP Fluids|Botaniq|DECALmachine|KitOps", topic)
    if mm:
        err(f"正文里出现了商业插件：“{mm.group(0)}”（只用内置和开源插件）")
    if "可借助" not in topic.split("以下是《")[0]:
        warn("Prompt 里没有插件建议（“可借助……等插件”）")
    if "基本几何体" not in topic:
        warn("没有写“禁止用基本几何体拼凑”这条通用底线")
    md = re.search(r"约\s*([\d.]+)\s*秒", first)
    dur = float(md.group(1)) if md else None
    if dur is None:
        err("开头没有写时长")
    elif not 8 <= dur <= 15.6:
        err(f"时长 {dur} 秒超出 8–15.6 秒")
    res = set(re.findall(r"(\d{3,4})×(\d{3,4})", topic))
    fps = set(re.findall(r"(\d+)\s*帧/秒", topic))
    if len(res) != 1 or len(fps) != 1:
        err(f"分辨率或帧率不一致或缺失：{res or '无'} / {fps or '无'}")
    mf = re.search(r"共\s*(\d+)\s*帧", topic)
    if mf and dur and len(fps) == 1 and int(mf.group(1)) != round(dur * int(next(iter(fps)))):
        err(f"总帧数 {mf.group(1)} 和时长×帧率不一致")
    if "无声音" not in topic:
        warn("没有写“无声音”")
    if "重点效果要求如下" not in topic:
        err("缺少“重点效果要求如下：”")
    segs = re.findall(r"第\s*([\d.]+)–([\d.]+)\s*秒", topic)
    if not segs:
        err("剧本正文缺少“第 X–Y 秒”的分段")
    elif dur and abs(float(segs[-1][1]) - dur) > 0.5:
        warn(f"最后一段结束于 {segs[-1][1]} 秒，和时长 {dur} 秒不一致")
    if not re.search(r"结束[。]?", topic.split("以下是")[-1]):
        warn("剧本正文没有写画面在什么时刻结束")
    for pat, label in ((r"考点|考题|考察", "“考点/考题/考察”字样"), (r"\bL[1-4]\b", "L1–L4 分级"),
                       (r"题目档位|基准档|进阶档|上限档", "题目档位"), (r"耦合链", "耦合链"),
                       (r"\*\*类目\*\*", "类目")):
        mm = re.search(pat, t)
        if mm:
            err(f"文件里出现了{label}：“{mm.group(0)}”（考点、分级、档位和类目只在回复中说明）")
    if re.search(r"^## 考点", t, re.M):
        err("文件里不应有“## 考点”一节")
    check_tp_file(path)
    report()


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(2)
    brief_path = args[0]
    tax_path = None
    for i, a in enumerate(args):
        if a == "--cut":
            META["--cut"] = True
        elif a == "--stylized-ok":
            META["--stylized-ok"] = True
        elif a in META_KEYS or a in ("--cat", "--ver"):
            META[a] = args[i + 1] if i + 1 < len(args) else ""
    if "--taxonomy" in args:
        tax_path = args[args.index("--taxonomy") + 1]
    base = os.path.basename(brief_path)
    if not base.endswith("_制作需求.md"):
        for suffix, label in (("剧本.md", "剧本文件"), ("考点说明.md", "考点说明文件"), ("执行清单.md", "执行清单")):
            main_path = os.path.join(os.path.dirname(brief_path), base[:-len(suffix)] + ".md")
            if base.endswith(suffix) and os.path.exists(main_path):
                warn(f"请检查主文件（<标题>.md），{label}会随主文件一起核对")
                brief_path = main_path
                break
        if base == "rubric.json":
            mains = [f for f in os.listdir(os.path.dirname(brief_path) or ".")
                     if f.endswith(".md") and not f.endswith(("剧本.md", "考点说明.md", "执行清单.md"))]
            if len(mains) == 1:
                warn("请检查主文件（<标题>.md），rubric.json 会随主文件一起核对")
                brief_path = os.path.join(os.path.dirname(brief_path), mains[0])
        head = open(brief_path, encoding="utf-8-sig", errors="ignore").read()
        if "## 场景和主体" in head:
            check_v3(brief_path)
        else:
            check_single(brief_path, tax_path)
        return
    if not base.endswith("_制作需求.md"):
        err("制作需求文件名应为 <标题>_制作需求.md")
    title = base.replace("_制作需求.md", "")
    script_path = os.path.join(os.path.dirname(brief_path), f"{title}剧本.md")
    if not os.path.exists(script_path):
        err(f"找不到剧本 {title}剧本.md（剧本文件名不能带版本号）")
        report(); return
    if re.search(r"(v\d|版本|新版|修订|_\d+$)", title, re.I):
        err("标题里带有版本号")

    b = read(brief_path)
    s = read(script_path)

    # ---------- Prompt
    if "```text" not in b:
        err("制作需求里没有 ```text 代码块形式的 Prompt")
        report(); return
    p = b.split("```text", 1)[1].split("```", 1)[0].strip()
    if not p.startswith("使用 Blender 5.0.0"):
        err("Prompt 没有以“使用 Blender 5.0.0”开头")
    for pat, label in ((r"bpy|\bAPI\b|Python|python|(?<!色彩)脚本|代码|函数", "代码或编程相关的词"),
                       (r"\b[a-z]+_[a-z_]+\b", "像属性变量名的英文"),
                       (r"\b[a-z]+\.[a-z_]+\(", "像函数调用的写法"),
                       (r"`", "代码格式的反引号")):
        m = re.search(pat, p)
        if m:
            err(f"Prompt 里出现了{label}：“{m.group(0)}”（提示词不能包含代码、API 或属性名）")
    if f"《{title}剧本》" not in p:
        err(f"Prompt 里没有引用《{title}剧本》")
    m = re.search(r"约\s*([\d.]+)\s*秒", p)
    if not m:
        err("Prompt 开头没有写时长")
    else:
        dur = float(m.group(1))
        if dur < 8 or dur > 15.6:
            err(f"时长 {dur} 秒超出 8–15.6 秒")
        elif dur > 12:
            warn(f"时长 {dur} 秒超过默认的 12 秒，需确认用户已同意")
    if "不得少于 8 秒" not in p:
        warn("Prompt 没有写“不得少于 8 秒”")
    for k in ("核心效果：", "不可改变的内容：", "可调整范围：", "禁止：", "输出规格："):
        if k not in p:
            err(f"Prompt 缺少“{k}”段")
    if "质感要求：" not in p:
        warn("Prompt 没有“质感要求：”段（旧任务格式；新任务必须有）")
    if b.count("制作时同时提供") != 1 or b.find("制作时同时提供") > 200:
        warn("“制作时同时提供……”应只在文件开头出现一次")

    # ---------- resolution / fps consistency
    def spec(text, label):
        r = re.search(r"(\d{3,4})×(\d{3,4})", text)
        f = re.search(r"(\d+)\s*帧/秒", text)
        if not r or not f:
            err(f"{label} 没有写分辨率或帧率")
            return None
        return (r.group(1), r.group(2), f.group(1))
    acc_text = section(b, "## 四、试做验收要点", "## 五、")
    s_basic = section(s, "## 基本设定", "## ")
    specs = {"剧本「基本设定」": spec(s_basic, "剧本「基本设定」"),
             "Prompt「输出规格」": spec(section(p, "输出规格："), "Prompt「输出规格」"),
             "验收表": spec(acc_text, "验收表")}
    vals = {v for v in specs.values() if v}
    if len(vals) > 1:
        err("三处分辨率/帧率不一致：" + "；".join(f"{k}={v}" for k, v in specs.items()))
    out_spec = find_up(os.path.dirname(brief_path), ".kiro/steering/animation-output-spec.md")
    if out_spec and vals:
        o = open(out_spec, encoding="utf-8-sig").read()
        orr = re.search(r"(\d{3,4})×(\d{3,4})", o); ofr = re.search(r"(\d+)\s*帧/秒", o)
        if orr and ofr and (orr.group(1), orr.group(2), ofr.group(1)) not in vals:
            warn("分辨率/帧率与 animation-output-spec.md 的默认值不同（旧任务可以忽略）")

    # ---------- script hygiene
    for w in ("验收", "类目", "选定标签", "主行为"):
        if w in s:
            warn(f"剧本里出现“{w}”，剧本只应写画面内容")
    if "无声音" not in s_basic:
        warn("剧本「基本设定」没有写“无声音”")

    # ---------- test points (section 5)
    tp_path = find_up(os.path.dirname(brief_path), ".kiro/steering/animation-test-points.md") \
        or os.path.join(HERE, "..", "references", "test-points.md")
    sec5 = section(b, "## 五、考点与分级")
    if not sec5:
        warn("没有「五、考点与分级」一节（旧任务可以忽略；新任务必须有）")
    elif os.path.exists(tp_path):
        tp = {}
        for r in table_rows(section(open(tp_path, encoding="utf-8-sig").read(), "## 考点表", "## 档位配方")):
            if len(r) >= 4 and r[0].isdigit():
                tp[r[0]] = (r[2], r[3])
        trs = [r for r in table_rows(sec5) if r and r[0].isdigit()]
        if not trs:
            err("「五、考点与分级」里没有考点")
        grades = []
        for r in trs:
            if len(r) < 5:
                err(f"考点行应有 5 列：{r}"); continue
            if r[0] not in tp:
                err(f"考点编号 {r[0]} 不在考点表中"); continue
            name, g = tp[r[0]]
            if r[1] != name:
                err(f"考点 {r[0]} 的名称应为“{name}”，现在是“{r[1]}”")
            if r[2] != g:
                err(f"考点 {r[0]} 的分级应为 {g}，现在是 {r[2]}")
            grades.append(g)
        mt = re.search(r"\*\*题目档位\*\*[：:]\s*(基准档|进阶档|上限档)", sec5)
        if not mt:
            err("「五、考点与分级」缺少“题目档位”（基准档/进阶档/上限档）")
        elif grades:
            ok, why = recipe_ok(mt.group(1), grades)
            if not ok:
                err(f"考点组合不符合{mt.group(1)}的配方：{why}")
        if "**耦合链**" not in sec5:
            err("「五、考点与分级」缺少“耦合链”说明")
        mg = re.search(r"\*\*最高分级\*\*[：:]\s*(L\d)", sec5)
        if not mg:
            err("「五、考点与分级」缺少“最高分级”")
        elif grades and mg.group(1) != max(grades):
            err(f"最高分级应为 {max(grades)}，现在写的是 {mg.group(1)}")
        if "「五、考点与分级」" not in b.split("---", 1)[0]:
            warn("文件开头的说明没有写明「五、考点与分级」不属于制作输入")

    # ---------- acceptance quotes
    rows = table_rows(acc_text)
    if not rows or rows[0][:4] != ["来源", "要求原文", "通过时应看到的表现", "检查位置或方法"]:
        err("验收表的表头应为：来源｜要求原文｜通过时应看到的表现｜检查位置或方法")
    rows = rows[1:]
    quotes = []
    for i, r in enumerate(rows, 1):
        if len(r) != 4:
            err(f"验收表第 {i} 行不是 4 列"); continue
        src, q = r[0], r[1]
        quotes.append(q)
        if src == "Prompt":
            if q not in p:
                err(f"验收第 {i} 行原文不在 Prompt 中：{q}")
        elif src.startswith(f"《{title}剧本》"):
            if q not in s:
                err(f"验收第 {i} 行原文不在剧本中：{q}")
        else:
            err(f"验收第 {i} 行来源应为 Prompt 或《{title}剧本》+段落名：{src}")
        if q.startswith("禁止"):
            warn(f"验收第 {i} 行原文带了“禁止”前缀")
    if len(rows) < 20:
        warn(f"验收表只有 {len(rows)} 行，可能覆盖不全")

    def covered(item):
        item = item.strip().rstrip("。")
        if "剪辑" in item and any("连续镜头" in q or "剪辑" in q for q in quotes):
            return True
        return any(q in item or item in q for q in quotes)
    for name in ("不可改变的内容：", "禁止："):
        seg = section(p, name).split("\n\n", 1)[0]
        for it in [x for x in re.split(r"[；;]", seg) if x.strip()]:
            if not covered(it):
                warn(f"{name[:-1]}中的“{it.strip()[:40]}”没有对应的验收行")
    qual = section(p, "质感要求：", "不可改变的内容：")
    for line in qual.splitlines():
        line = line.strip()
        if line.startswith("- "):
            body = line[2:].split("：", 1)[-1]
            if not any(q in body for q in quotes):
                warn(f"质感要求“{line[2:22]}…”没有任何验收行引用")
    if not any("16:9" in q for q in quotes):
        err("验收表缺少输出规格一行")
    if not any(re.search(r"约\s*[\d.]+\s*秒", q) for q in quotes):
        err("验收表缺少时长一行")

    # ---------- taxonomy
    if not tax_path:
        tax_path = find_up(os.path.dirname(brief_path), ".kiro/steering/animation-taxonomy.md") \
            or os.path.join(HERE, "..", "references", "animation-taxonomy.md")
    if not os.path.exists(tax_path):
        warn("找不到分类表，跳过类目和标签检查")
        report(); return
    cats, tags, behaviors = load_taxonomy(tax_path)
    sec3 = section(b, "## 三、类目与标签", "## 四、")
    mc = re.search(r"\*\*主类目\*\*[：:]\s*(\S+)", sec3)
    if not mc:
        err("没有写主类目")
    elif mc.group(1) not in cats:
        err(f"主类目“{mc.group(1)}”不在分类表中")
    if "归类理由" not in sec3:
        err("没有写归类理由")
    trows = table_rows(sec3)
    if not trows or trows[0][:3] != ["标签组", "选定标签", "必要说明"]:
        err("标签表的表头应为：标签组｜选定标签｜必要说明")
    seen, n_beh, n_main = set(), 0, 0
    for r in trows[1:]:
        if len(r) < 2:
            continue
        g, v = r[0], r[1]
        seen.add(g)
        if g not in ALL_GROUPS:
            err(f"未知的标签组“{g}”"); continue
        if v.startswith("不填") or v == "":
            if g in REQUIRED:
                err(f"必填标签组“{g}”没有填写")
            continue
        if g == "动画行为":
            n_beh += 1
            is_main = v.startswith("主行为")
            n_main += is_main
            path = re.sub(r"^(主行为|辅助行为)[：:]", "", v).strip()
            parts = tuple(x.strip() for x in path.split("/"))
            if len(parts) != 3 or parts not in behaviors:
                err(f"动画行为“{path}”不在分类表中（应写成 大类/行为类/标签名）")
            elif is_main and parts[0] not in MAIN_OK:
                err(f"主行为“{path}”的大类不能作为主行为")
            continue
        names = [re.sub(r"[（(].*?[）)]", "", x).strip() for x in re.split(r"[、,，]", v) if x.strip()]
        for n in names:
            if n not in tags.get(g, set()):
                err(f"标签组“{g}”里没有“{n}”")
        if g in SINGLE and len(names) != 1:
            err(f"标签组“{g}”只能单选，现在有 {len(names)} 个")
        if g == "材质质感" and not 1 <= len(names) <= 3:
            err("材质质感应为 1–3 个")
        if g == "应用场景" and len(names) > 2:
            err("应用场景最多 2 个")
    for g in ALL_GROUPS - seen:
        err(f"标签表缺少“{g}”这一组")
    if not 1 <= n_beh <= 4:
        err(f"动画行为应为 1–4 个，现在有 {n_beh} 个")
    if n_main != 1:
        err(f"必须有且只有 1 个主行为，现在有 {n_main} 个")
    report()


def report():
    for m in ERR:
        print("ERROR", m)
    for m in WARN:
        print("WARN ", m)
    print(f"结果：{len(ERR)} 个 ERROR，{len(WARN)} 个 WARN")
    sys.exit(1 if ERR else 0)


if __name__ == "__main__":
    main()
