#!/usr/bin/env python3
"""检查一个平台动画（platform-animation）主文件是否符合平台版 1.0 的格式和硬规则。

主文件结构见 references/prompt-template.md：
  # <标题>
  ## 平台设置        一张表（平台和模型、生成方式、时长、画幅和清晰度、帧率、声音、提示词自动扩写、负面提示词、正文字数）
  ## 正文提示词      一个 text 代码块，直接粘贴进平台
  ## 负面提示词      一个 text 代码块
  按需：## 精简版（N 字以内）、## 英文版（...）、## 首帧图提示词

ERROR 是必须修的格式和硬规则；WARN 是要看一眼的内容提醒。

用法：python3 check_prompt.py <任务文件夹>/<标题>.md
        [--platform kling4|kling3|seedance25|seedance20|wan3|veo|omni|h3]
        [--limit 正文字数上限] [--cat 一级/二级/三级] [--style 写实|卡通|半写实|风格化]
退出码：有 ERROR 时为 1，否则为 0。
"""
import os
import re
import sys

ERR, WARN = [], []


def err(m):
    ERR.append(m)


def warn(m):
    WARN.append(m)


# 正文字数上限（字符，含标点和空格）。官方入口的上限更高时也按这个偏稳的数写，
# 第三方入口更短时用 --limit 指定，或者写精简版。数字来源见 references/platforms.md。
PLATFORM_LIMIT = {
    "kling4": 5000,      # 官方约 8,000 token，中文按偏稳的字数算
    "kling3": 2500,
    "seedance25": 5000,  # 即梦实测约 15,000 字，第三方入口 2,000 字
    "seedance20": 4000,
    "wan3": 5000,        # 官方约 20,000 字，第三方入口 800 字
    "veo": 2000,
    "omni": 4000,
    "h3": 2000,
}
PLATFORM_MAX_SEC = {"kling4": 30, "kling3": 15, "seedance25": 30, "seedance20": 15,
                    "wan3": 30, "veo": 8, "omni": 15, "h3": 15}

TONES = ["自然纪录", "产品广告", "奇幻史诗", "温馨童话", "微距美食", "科幻未来", "东方意境",
         "夜景都市", "梦幻奇景", "动画长片", "手作定格", "潮流插画", "剧情电影", "科技发布"]

SETTINGS_ROWS = ["平台和模型", "生成方式", "时长", "画幅和清晰度", "声音", "负面提示词", "正文字数"]

BLOCKS = ["场景：", "镜头：", "光线和色彩：", "时间线：", "一直在动的：", "接触：", "保持一致：", "声音："]

# 只在 Blender 或其他软件里有意义的操作名，视频模型执行不了（ERROR）
SOFTWARE_TERMS = [
    "Blender", "修改器", "几何节点", "着色器", "约束", "骨骼", "形态键", "关键帧动画",
    "粒子系统", "刚体", "布料模拟", "流体模拟", "烟雾模拟", "动态绘画", "碰撞边距", "碰撞体", "体素重构",
    "蒙皮", "布尔", "置换修改器", "阵列修改器", "倒角修改器", "加权法线", "反向动力学", "Rigify",
    "Wiggle", "Sapling", "Sun Position", "Cycles", "EEVEE", "采样", "噪点阈值", "降噪", "OpenImageDenoise",
    "灯光树", "光泽过滤", "间接光钳制", "Fog Glow", "辉光阈值", "AgX", "Base Contrast", "Punchy",
    "Medium High Contrast", "PBR", "贴图", "插件", "渲染一张小图", "灰模", "视图变换",
]
# 英文缩写：前后不是英文字母才算（中文字符在正则里也算单词字符，不能用 \b）
SOFTWARE_WORDS = ["IK", "FK", "HDRI", "UV"]

# 软件参数类的写法（WARN）
PARAM_HINTS = [(r"粗糙度约?\s*\d", "粗糙度数值"), (r"折射率约?\s*\d", "折射率数值"), (r"各向异性", "各向异性"),
               (r"金属度", "金属度"), (r"\d+\s*(W(?![A-Za-z])|瓦(?![当垄片楞顶]))", "灯光瓦数")]

# 平台参数不进正文（WARN）
SPEC_IN_BODY = [(r"\d{3,4}\s*[×xX*]\s*\d{3,4}", "分辨率"), (r"(?<![0-9A-Za-z])(480|720|1080|2160)\s*[pP](?![A-Za-z])", "清晰度"),
                (r"(?<![0-9A-Za-z])4K(?![A-Za-z])", "4K"), (r"帧/秒|(?<![A-Za-z])fps(?![A-Za-z])", "帧率"),
                (r"16\s*:\s*9|9\s*:\s*16", "画幅"), (r"共\s*\d+\s*帧", "总帧数")]

FILLER = ["8K", "超高清", "大师级", "杰作", "masterpiece", "best quality", "高品质", "极致画质", "超写实大片"]

TEST_WORDS = ["考题", "考点", "考察", "档位", "评分", "rubric", "验收"]


def read(path):
    raw = open(path, "rb").read()
    if not raw.startswith(b"\xef\xbb\xbf"):
        err(f"{os.path.basename(path)} 不是 UTF-8 带 BOM")
    return raw.decode("utf-8-sig")


def section(text, title_prefix):
    """返回以 '## <title_prefix>' 开头的二级标题下的内容（到下一个二级标题为止）。"""
    m = re.search(r"^## " + re.escape(title_prefix) + r"[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1) if m else None


def section_title(text, title_prefix):
    m = re.search(r"^## (" + re.escape(title_prefix) + r"[^\n]*)$", text, re.M)
    return m.group(1) if m else None


def code_block(sec):
    if sec is None:
        return None
    m = re.search(r"```text\n(.*?)\n```", sec, re.S)
    return m.group(1) if m else None


def parse_settings(sec):
    rows = {}
    for line in sec.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] and not set(cells[0]) <= set("-: "):
            rows[cells[0]] = cells[1]
    return rows


def count_chars(s):
    return len(re.sub(r"\s", "", s))


def check_timeline(body, duration):
    m = re.search(r"时间线：\s*\n(.*?)(?=\n\s*\n|\Z)", body, re.S)
    if not m:
        err("正文的“时间线：”下面没有时间段（每段一行，“0–3 秒：……”）")
        return
    lines = [l.strip() for l in m.group(1).splitlines() if l.strip()]
    segs = []
    for l in lines:
        mm = re.match(r"(?:镜头\s*\d+\s*[（(])?\s*(\d+(?:\.\d+)?)\s*[–\-—~～到至]\s*(\d+(?:\.\d+)?)\s*秒[）)]?\s*[：:](.*)", l)
        if mm:
            segs.append((float(mm.group(1)), float(mm.group(2)), mm.group(3)))
        else:
            warn(f"时间线里这一行不是“A–B 秒：”的格式：{l[:30]}…")
    if len(segs) < 3:
        err(f"时间线只有 {len(segs)} 段，至少要 3 段（起因、过程、结果）")
        return
    if segs[0][0] != 0:
        err("时间线要从 0 秒开始")
    for (a1, b1, _), (a2, b2, _) in zip(segs, segs[1:]):
        if a2 != b1:
            err(f"时间段没有首尾相接：{a1:g}–{b1:g} 秒之后是 {a2:g}–{b2:g} 秒")
    if duration is not None and segs[-1][1] != duration:
        err(f"时间线写到第 {segs[-1][1]:g} 秒，和平台设置的时长 {duration:g} 秒不一致")
    long_ok = duration is not None and duration > 15
    for a, b, t in segs:
        n = b - a
        if n <= 0:
            err(f"{a:g}–{b:g} 秒：结束时间要比开始时间晚")
            continue
        if n > (6 if long_ok else 5):
            warn(f"{a:g}–{b:g} 秒一段 {n:g} 秒，偏长；每段只放一个主要变化，约 2–5 秒（30 秒的片子可以到 6 秒）")
        if n < 1.5:
            warn(f"{a:g}–{b:g} 秒一段不到 1.5 秒，偏短，动作容易被跳过")
        if "结束时" not in t:
            err(f"{a:g}–{b:g} 秒：没有写“结束时”画面里看得见的状态")
        if a != int(a) or b != int(b):
            warn(f"{a:g}–{b:g} 秒：时间段用整秒，平台按整秒理解节奏")


def check_body(body, limit, duration, cat, style, label="正文"):
    n = count_chars(body)
    if limit and n > limit:
        err(f"{label}约 {n} 字，超过目标入口的上限 {limit} 字；按 platforms.md 第四节的顺序删，或写精简版")

    first = body.strip().splitlines()[0] if body.strip() else ""
    cut = bool(re.search(r"镜头\s*\d+\s*[（(]", body))
    if "一镜到底" not in first and not cut:
        err("正文第一句要写“一镜到底，不切镜头”（要剪辑时每个镜头单独写“镜头 1（0–4 秒）”）")

    for b in BLOCKS:
        if b not in body:
            err(f"正文缺少“{b}”一块")
    is_role = cat.startswith("角色动画") if cat else False
    if "主体：" not in body and "角色：" not in body:
        err("正文缺少“主体：”（角色片可以写“角色：”）一块")
    if "【" in body or "】" in body:
        err(f"{label}里有【】：即梦 Seedance 会把【】里的内容当成字幕，标签用“场景：”这样的写法")

    m = re.search(r"视觉基调[：:]\s*([^\s。，,；;]+)", body)
    if not m:
        err(f"{label}的“光线和色彩：”里没有“视觉基调：<基调名>。”")
    elif m.group(1) not in TONES:
        err(f"{label}的视觉基调“{m.group(1)}”不在基调表里（{('、'.join(TONES))}）")

    for t in SOFTWARE_TERMS:
        if t in body:
            err(f"{label}里有软件操作名“{t}”，视频模型执行不了，换成它做出来的画面（from-blender.md）")
    for w in SOFTWARE_WORDS:
        if re.search(r"(?<![A-Za-z])" + w + r"(?![A-Za-z])", body):
            err(f"{label}里有软件缩写 {w}，换成画面描述")
    for p, name in PARAM_HINTS:
        if re.search(p, body):
            warn(f"{label}里有{name}这类软件参数，写成看得见的质感（哑光、高光又窄又锐）")
    for p, name in SPEC_IN_BODY:
        if re.search(p, body):
            warn(f"{label}里写了{name}，这些在平台界面上选，写进平台设置表就行")
    for f in FILLER:
        if f.lower() in body.lower():
            warn(f"{label}里有质量套话“{f}”，不描述画面里的任何东西，删掉")
    for w in TEST_WORDS:
        if w in body:
            err(f"{label}里出现“{w}”，考点、档位、评分只写在回复里")

    if re.search(r"\(\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*\)", body):
        err(f"{label}里有坐标，改成画面里的位置")
    if re.search(r"#[0-9A-Fa-f]{6}\b", body):
        err(f"{label}里有十六进制色值，改成颜色词")
    if re.search(r"\d+\.\d{3,}", body):
        err(f"{label}里有三位以上的小数，取整")
    if re.search(r"0\.\d+\s*秒", body):
        warn(f"{label}里有零点几秒的时间，写成“紧接着”“一下”，时刻取整秒")

    if label != "正文":
        return

    check_timeline(body, duration)

    mm = re.search(r"一直在动的[：:](.*?)(?:\n\s*\n|\Z)", body, re.S)
    if mm:
        first_sentence = re.split(r"[；;。]", mm.group(1))[0]
        items = [x for x in re.split(r"[、，,]", first_sentence) if x.strip()]
        if len(items) < 8:
            err(f"“一直在动的：”只列了 {len(items)} 样，至少 8 样，要有远处的")

    mm = re.search(r"接触[：:](.*?)(?:\n\s*\n|\Z)", body, re.S)
    if mm:
        items = [x for x in re.split(r"[；;]", mm.group(1)) if x.strip()]
        if len(items) < 3:
            err(f"“接触：”只写了 {len(items)} 处，至少 3 处，每处写谁和谁、怎么接触、留多远（用分号隔开）")

    if not (cat or "").startswith("图形动画"):
        mm = re.search(r"瑕疵[：:](.*?)(?:\n|$)", body)
        if not mm:
            err("没有“瑕疵：”一句（至少 3 种现实里的瑕疵，写清在哪、多大）")
        else:
            seg = re.split(r"[。]", mm.group(1))[0]
            items = [x for x in re.split(r"[；;]", seg) if x.strip()]
            need = 2 if (cat or "").startswith("产品动画") else 3
            if len(items) < need:
                err(f"“瑕疵：”只写了 {len(items)} 种，至少 {need} 种（用分号隔开）")

    if (style or "写实") == "写实" and "固有色" not in body:
        warn("写实片没写“固有色”：主材质写它在白光下本来的颜色，暖冷来自光")
    if not re.search(r"(没有|不出现)[^。；]*文字", body):
        warn("没写“画面里没有文字”：视频模型容易在招牌、包装上出乱码")
    if not is_role and not re.search(r"没有人", body) and not (cat or "").startswith("角色动画"):
        warn("非人物类目没写“画面里没有人”")
    mm = re.search(r"保持一致[：:](.*?)(?:\n\s*\n|\Z)", body, re.S)
    if mm and count_chars(mm.group(1)) < 60:
        warn("“保持一致：”太短：写死数量和归属、不能乱的先后、只有一种风格、不像什么、不出现什么")
    if "大形" not in body or "小形" not in body:
        warn("没写大形、中形、小形三级细节")
    if "看点" not in body:
        warn("没写看点：2–3 处镜头慢下来、离主体近、停一秒以上的地方")
    if not re.search(r"\d[\d,]*\s*K\b", body):
        warn("“光线和色彩：”没写色温（K）")
    if "光比" not in body:
        warn("没写光比")
    if not re.search(r"没有声音|无声|没有对白", body) and not re.search(r"声音[：:].*[\"“{]", body):
        warn("“声音：”没写清楚：默认写“全片没有声音，没有对白、背景音乐和字幕”")


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(2)
    path = args[0]
    opts = {}
    for i, a in enumerate(args[1:], 1):
        if a.startswith("--") and i + 1 < len(args):
            opts[a] = args[i + 1]
    platform = opts.get("--platform", "kling4")
    if platform not in PLATFORM_LIMIT:
        err(f"--platform 只能是 {'、'.join(PLATFORM_LIMIT)}")
        platform = "kling4"
    limit = int(opts["--limit"]) if "--limit" in opts else PLATFORM_LIMIT[platform]
    cat = opts.get("--cat", "")
    style = opts.get("--style", "写实")

    text = read(path)
    title = os.path.splitext(os.path.basename(path))[0]
    if not re.match(r"#\s+" + re.escape(title) + r"\s*$", text.splitlines()[0] if text else ""):
        err(f"第一行要是“# {title}”，和文件名一致")
    if re.search(r"(版|v)\d+(\.\d+)?", title, re.I) or re.search(r"可灵|即梦|万相|Kling|Seedance|Wan|Veo", title):
        err("标题和文件名不带版本号和平台名")

    settings = section(text, "平台设置")
    body = code_block(section(text, "正文提示词"))
    neg_sec = section(text, "负面提示词")
    if settings is None:
        err("缺少“## 平台设置”")
        rows = {}
    else:
        rows = parse_settings(settings)
        for r in SETTINGS_ROWS:
            if r not in rows:
                err(f"平台设置表缺少“{r}”一行")
    if body is None:
        err("缺少“## 正文提示词”或它下面的 ```text 代码块")

    duration = None
    if "时长" in rows:
        m = re.search(r"(\d+(?:\.\d+)?)\s*秒", rows["时长"])
        if not m:
            err("平台设置的“时长”要写成“12 秒”这样的整秒数")
        else:
            duration = float(m.group(1))
            if duration != int(duration):
                err("时长写整秒，平台只能选整秒")
            if duration > 15:
                warn(f"时长 {duration:g} 秒超过 15 秒：确认用户同意过（越长越容易漂移和乱切）")
            if duration > PLATFORM_MAX_SEC[platform]:
                err(f"时长 {duration:g} 秒超过 {platform} 单条的上限 {PLATFORM_MAX_SEC[platform]} 秒，要拆成几条")
            if duration < 4:
                warn("时长不到 4 秒，装不下起因、过程和结果")
    if "声音" in rows and body and not re.search(r"关|无|没有", rows["声音"]) and "没有声音" in body:
        err("平台设置说有声音，正文却写了没有声音")

    outside = re.sub(r"```.*?```", "", text, flags=re.S)
    for w in TEST_WORDS:
        if w in outside:
            err(f"主文件里（代码块以外）出现“{w}”，考点、档位、评分只写在回复里")

    if body is not None:
        check_body(body, limit, duration, cat, style)
        if "正文字数" in rows:
            m = re.search(r"(\d[\d,]*)\s*字", rows["正文字数"])
            if m:
                said = int(m.group(1).replace(",", ""))
                real = count_chars(body)
                if abs(said - real) > max(200, real * 0.1):
                    warn(f"平台设置写正文约 {said} 字，实际约 {real} 字（不算空白），改一下")

    if neg_sec is None:
        err("缺少“## 负面提示词”（平台没有负面提示词栏时，代码块里写“不填”）")
    else:
        neg = code_block(neg_sec)
        if neg is None:
            err("“## 负面提示词”下面要有一个 ```text 代码块")
        elif neg.strip() != "不填":
            items = [x for x in re.split(r"[，,、]", neg) if x.strip()]
            if len(items) > 30:
                warn(f"负面提示词 {len(items)} 个，太多会冲淡重点，10–20 个就够")

    short_title = section_title(text, "精简版")
    if short_title:
        m = re.search(r"(\d[\d,]*)\s*字", short_title)
        short = code_block(section(text, "精简版"))
        if short is None:
            err("“## 精简版”下面要有一个 ```text 代码块")
        else:
            lim = int(m.group(1).replace(",", "")) if m else 2000
            check_body(short, lim, duration, cat, style, label="精简版")

    en_title = section_title(text, "英文版")
    if en_title:
        en_sec = section(text, "英文版")
        blocks = re.findall(r"```text\n(.*?)\n```", en_sec or "", re.S)
        if not blocks:
            err("“## 英文版”下面要有 ```text 代码块")
        for b in blocks:
            cjk = len(re.findall(r"[\u4e00-\u9fff]", b))
            if cjk > 20:
                err("英文版里有中文，Veo 和 Omni 用英文写")
            if "veo" in en_title.lower():
                for a, bb in re.findall(r"\[00:(\d\d)-00:(\d\d)\]", b):
                    if int(bb) > 8:
                        err(f"英文版的时间段写到第 {int(bb)} 秒，Veo 单条最长 8 秒，要拆条")
            for t in ("Blender", "Cycles", "EEVEE", "AgX", "modifier", "geometry nodes", "rigid body"):
                if t.lower() in b.lower():
                    err(f"英文版里有软件操作名“{t}”")

    print(f"检查：{path}（平台 {platform}，正文上限 {limit} 字）")
    if body is not None:
        print(f"正文约 {count_chars(body)} 字（不算空白）")
    for m in ERR:
        print("ERROR", m)
    for m in WARN:
        print("WARN ", m)
    print(f"共 {len(ERR)} 个 ERROR，{len(WARN)} 个 WARN")
    sys.exit(1 if ERR else 0)


if __name__ == "__main__":
    main()
