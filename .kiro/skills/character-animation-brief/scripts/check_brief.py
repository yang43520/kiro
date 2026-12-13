#!/usr/bin/env python3
"""检查人物建模动画的《项目指引》和《提示词》：格式、硬规则、量化项和几处数字自洽。只用标准库。

用法：python3 check_brief.py <项目指引.md> <提示词.md> [--mode 创意|设定|还原] [--route 写实|动画长片|三渲二|Q版]
退出码：0 通过（可能有 WARN），1 有 ERROR，2 读不了文件。
脚本靠关键词和数字判断，会多报也会漏；多报时按规则的本意写实，别硬凑词。
"""
import argparse
import re
import sys

SECTIONS = [
    "一、基本信息", "二、参考图解析", "三、角色设定", "四、形体比例和身体搭建", "五、头和脸",
    "六、皮肤、头发、服装和道具", "七、绑定、形变和表情控制", "八、表演和动作", "九、场景和空间关系",
    "十、镜头和构图", "十一、光、色彩和渲染", "十二、接触和防穿模", "十三、量化验收", "十四、底线和限制",
]
TONES = {
    "剧情电影": ((2, 6), {"Base Contrast", "Medium High Contrast", "Medium Low Contrast"}, {"类似色", "互补", "单色加点缀"}),
    "动画长片": ((2, 4), {"Base Contrast", "Punchy", "Standard"}, {"三角", "互补", "类似色"}),
    "自然纪录": ((2, 4), {"Base Contrast", "Punchy", "Medium High Contrast"}, {"类似色", "互补", "单色加点缀"}),
    "温馨童话": ((2, 4), {"Punchy", "Base Contrast"}, {"类似色", "同类暖色", "三角"}),
    "东方意境": ((1.5, 5), {"Base Contrast", "Medium High Contrast"}, {"类似色", "单色加点缀", "同类冷色"}),
    "夜景都市": ((4, 10), {"Medium High Contrast", "Base Contrast", "Punchy"}, {"互补", "分裂互补", "三角"}),
    "梦幻奇景": ((6, 16), {"Base Contrast", "Medium High Contrast"}, {"单色加点缀", "分裂互补", "类似色"}),
    "手作定格": ((2, 4), {"Base Contrast", "Medium Low Contrast"}, {"类似色", "同类暖色", "互补"}),
    "潮流插画": ((1.5, 3), {"Base Contrast", "Standard"}, {"类似色", "三角", "分裂互补"}),
}
SCHEMES = ["分裂互补", "互补", "类似色", "三角", "单色加点缀", "同类暖色", "同类冷色"]
PLUGINS = ["Rigify", "CloudRig", "MPFB2", "AnimAide", "Wiggle 2", "Add Camera Rigs", "Sun Position", "Gaffer", "LeoMoon LightStudio"]
COMMERCIAL = r"Auto-?Rig Pro|Human Generator|Face[Ii]t\b|Hair ?Tool|KeenTools|FaceBuilder|Quad Remesher|Character Creator|MetaHuman|Daz ?3D|ZBrush|Marvelous|iClone|Rokoko|DeepMotion|Move\.ai"
NEG = r"不用|不要|别|不能|不许|禁止|没有|不做|不写|不出现|不照搬|不还原"
ERR, WARN = [], []


def err(m):
    ERR.append(m)


def warn(m):
    WARN.append(m)


def read(path):
    with open(path, "rb") as f:
        raw = f.read()
    return raw.startswith(b"\xef\xbb\xbf"), raw.decode("utf-8-sig")


def sections(text):
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            cur = m.group(1)
            out[cur] = []
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def tables(text):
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


def find_table(text, *keys):
    for head, rows in tables(text):
        joined = "｜".join(head)
        if all(k in joined for k in keys):
            return head, rows
    return None, []


def pos(text):
    """去掉带否定词的分句，剩下正面写的内容。"""
    parts = re.split(r"[。；;，,\n]", text)
    return "。".join(p for p in parts if not re.search(NEG, p))


def line_after(text, label):
    m = re.search(label + r"[：:]\s*([^\n]+)", text)
    return m.group(1) if m else ""


def num(s):
    m = re.search(r"(\d+(?:\.\d+)?)", s.replace(",", ""))
    return float(m.group(1)) if m else None


def check_guide(path, mode_arg, route_arg):
    bom, t = read(path)
    if not bom:
        err("项目指引要存成 UTF-8 带 BOM")
    m = re.search(r"^#\s+(.+?)：项目指引\s*$", t, re.M)
    if not m:
        err("第一行要是「# <标题>：项目指引」")
    title = m.group(1) if m else ""
    sec = sections(t)
    names = [s for s in SECTIONS if s in sec]
    for s in SECTIONS:
        if s not in sec:
            err(f"缺少章节「## {s}」")
        elif len(sec[s].strip()) < (8 if s == "二、参考图解析" else 40):
            err(f"「{s}」几乎是空的")
    if names != [s for s in sec if s in SECTIONS]:
        err("十四节的顺序要和模板一致")
    g = lambda s: sec.get(s, "")
    info = g("一、基本信息")

    # 入口和路线
    entry = line_after(info, "入口")
    mode = mode_arg or ("还原" if "还原" in entry else "设定" if ("设定" in entry or "图片" in entry) else "创意")
    rline = line_after(info, "路线")
    route = route_arg or ("Q版" if re.search(r"Q\s*版", rline) else "三渲二" if "三渲二" in rline
                          else "动画长片" if ("动画长片" in rline or "风格化" in rline) else "写实")
    real = route == "写实"

    # 规格
    if not re.search(r"Blender 5\.\d+\.\d+", info):
        err("基本信息没写 Blender 版本（默认 Blender 5.0.0）")
    mt = re.search(r"(\d+(?:\.\d+)?)\s*秒[^。\n]{0,40}?（时长允许\s*(\d+(?:\.\d+)?)–(\d+(?:\.\d+)?)\s*秒）", info)
    mn = re.search(r"共\s*(\d+)\s*帧", info)
    T = N = None
    if not mt:
        err("基本信息要写时长和允许区间，例如「12 秒……（时长允许 10–12 秒）」")
    else:
        T, lo, hi = float(mt.group(1)), float(mt.group(2)), float(mt.group(3))
        if not lo <= T <= hi:
            err(f"时长 {T:g} 秒不在允许区间 {lo:g}–{hi:g} 秒里")
        lim = (4, 15.6) if mode == "还原" else (8, 15.6)
        if lo < lim[0] or hi > lim[1]:
            err(f"{mode}模式的允许区间要在 {lim[0]:g}–{lim[1]:g} 秒以内")
        if hi > 12:
            warn("上限超过 12 秒，要先征得用户同意")
    if "30 帧/秒" not in info:
        err("基本信息要写「30 帧/秒」")
    if not mn:
        err("基本信息要写总帧数「共 N 帧」")
    else:
        N = int(mn.group(1))
        if T and N != round(T * 30):
            err(f"总帧数 {N} 和时长 {T:g} 秒 × 30 对不上")
    if not re.search(r"1280×720|720×1280", info):
        err("基本信息要写分辨率 1280×720（竖图 720×1280）")
    if not re.search(r"没有声音|无声", info):
        err("基本信息要写没有声音")

    # 二、参考图解析
    ref = g("二、参考图解析")
    if mode == "创意":
        if "没有参考图" not in ref:
            err("创意入口第二节写「本任务没有参考图。」（有图时入口要写图片）")
    else:
        head, rows = find_table(ref, "文件名", "取什么")
        if not rows or not any("不取" in h for h in head):
            err("图片入口第二节要有用途表：文件名｜内容和视角｜用途｜取什么｜不取什么")
        head, rows = find_table(ref, "图里", "定稿")
        if len(rows) < 8:
            err(f"图片入口第二节要有测量表（项目｜图里量到的｜定稿）至少 8 行，现在 {len(rows)} 行")
        if mode == "还原" and not re.search(r"第\s*1\s*帧", ref):
            err("还原模式要写第 1 帧对齐哪张参考图")

    # 三、角色设定
    role = g("三、角色设定")
    card = line_after(role, "角色设定")
    if not card:
        err("第三节缺「角色设定：」一句")
    else:
        for pat, label in ((r"\d+\s*岁|岁|少年|青年|中年|老|童|孩", "年龄"), (r"\d+\s*厘米", "身高（厘米）"),
                           (r"\d+(?:\.\d+)?\s*个头", "头身比"), (r"瘦|胖|壮|匀称|体型|结实|单薄", "体型"),
                           (r"脸|颧|下颌|眉", "脸型特征"), (r"发", "发型发色"), (r"穿|衣|衫|裙|裤|褂|外套|服", "服装"),
                           (r"性格|性子|脾气|安静|开朗|内向|温和|倔|害羞|活泼|沉稳|话少", "性格")):
            if not re.search(pat, card):
                err(f"「角色设定：」缺{label}")
    if "原创" not in role or not re.search(r"不像", t):
        err("要写角色是原创的，并写一句不像任何真人、名人或已有作品里的角色")
    feats = [x for x in re.split(r"[；;]", line_after(role, "识别特征")) if x.strip()]
    if len(feats) < 5:
        err(f"「识别特征：」至少 5 处，用「；」隔开，现在 {len(feats)} 处")
    if "不对称" not in role:
        warn("第三节没写「不对称：」")

    # 四、形体
    body = g("四、形体比例和身体搭建")
    head, rows = find_table(body, "标志点", "离地")
    if len(rows) < 12:
        err(f"标志点表（标志点｜离地高度｜按头高算｜说明）至少 12 行，现在 {len(rows)} 行")
    vals = [num(r[1]) for r in rows if len(r) > 1]
    if vals and None in vals:
        err("标志点表每行的离地高度要写数字")
    vals = [v for v in vals if v is not None]
    if any(b > a + 0.01 for a, b in zip(vals, vals[1:])):
        err("标志点表要从高到低排，离地高度一行比一行低")
    stature = num(re.search(r"\d+(?:\.\d+)?\s*厘米", card).group(0)) if re.search(r"\d+(?:\.\d+)?\s*厘米", card) else None
    if stature and vals and abs(vals[0] - stature) > 1.5:
        err(f"标志点表第一行（头顶 {vals[0]:g}）要等于角色设定里的身高 {stature:g} 厘米")
    for keys, n_min, label in ((("宽", "厚"), 10, "宽和厚表（位置｜宽｜厚｜截面形状）"),
                               (("部位", "接"), 12, "角色搭建表（部位｜形状和截面｜尺寸｜和相邻部位怎么接）")):
        _, rs = find_table(body, *keys)
        if len(rs) < n_min:
            err(f"{label}至少 {n_min} 行，现在 {len(rs)} 行")
        elif sum(1 for r in rs if re.search(r"\d", "".join(r[1:]))) < len(rs):
            err(f"{label}每行都要有尺寸数字")
    if not re.search(r"Human Base Meshes|MPFB2|放样|曲线转网格", body):
        err("第四节要写起形方式（Human Base Meshes、MPFB2，或按剖面放样）")
    for k in ("四边面", "环形布线", "4K"):
        if k not in body:
            err(f"第四节没写「{k}」")
    if re.search(r"雕刻", pos(body)) and not re.search(r"雕刻[^。]{0,12}(只|小地方)", body):
        warn("雕刻只修小地方，别当主要做法（制作方靠写操作做不出雕刻）")

    # 五、头和脸
    face = g("五、头和脸")
    mh = re.search(r"头高约?\s*(\d+(?:\.\d+)?)\s*厘米", face)
    mr = re.search(r"(\d+(?:\.\d+)?)\s*个头", card)
    if not mh:
        err("「头的尺寸：」要写头高（厘米）")
    elif stature and mr:
        ratio = stature / float(mh.group(1))
        if abs(ratio - float(mr.group(1))) > 0.2:
            err(f"身高 {stature:g} ÷ 头高 {mh.group(1)} = {ratio:.1f} 个头，和角色设定写的 {mr.group(1)} 个头对不上")
    _, rs = find_table(face, "下巴", "宽")
    if len(rs) < 8:
        err(f"头的剖面表（离下巴底｜正面宽｜耳屏往前到前沿｜耳屏往后到后沿｜说明）至少 8 行，现在 {len(rs)} 行")
    _, rs = find_table(face, "五官", "尺寸")
    if len(rs) < 10:
        err(f"五官表至少 10 行，现在 {len(rs)} 行")
    eye = set(re.findall(r"角膜|虹膜|瞳孔|巩膜|眼睑|泪线|泪阜|睫毛", t))
    if len(eye) < 4:
        err("眼睛结构写得不够：角膜、虹膜、瞳孔、巩膜、眼睑、泪线、泪阜、睫毛里至少 4 样")
    if len(set(re.findall(r"眉弓|颧骨|鼻梁|下颌|鼻唇沟|颊脂垫|眼袋|下巴", face))) < 4:
        err("「骨相和软组织：」至少写 4 样（眉弓、颧骨、鼻梁、下颌、鼻唇沟、颊脂垫、眼袋、下巴）")
    if "正面和侧面轮廓" not in face:
        err("第五节缺「正面和侧面轮廓：」")
    if re.search(r"布尔", pos(face)):
        err("眼窝用形态键推，别用布尔挖")
    if not real and not re.search(r"放大|简化", face):
        err("风格化路线要写「放大和简化：」哪几处放大多少、哪几处简化")

    # 六、皮肤头发服装
    mat = g("六、皮肤、头发、服装和道具")
    if real:
        for pat, label in (("次表面散射", "次表面散射"), ("毛孔", "毛孔分区"), (r"打碎|T 区|油亮", "高光被毛孔打碎"), ("固有色", "固有色")):
            if not re.search(pat, mat):
                err(f"写实皮肤缺{label}")
    elif re.search(r"毛孔", pos(mat)):
        err("风格化路线别正面写毛孔（大眼配毛孔级皮肤是禁配）")
    if re.search(r"发", mat):
        if real and "曲线毛发" not in mat:
            err("写实头发要用曲线毛发（引导毛、成簇、碎发）")
        if real and "发际线" not in mat:
            warn("头发没写发际线的过渡")
        ver = re.search(r"Blender 5\.(\d+)", info)
        if ver and int(ver.group(1)) < 2 and re.search(r"毛发动力学|Hair Dynamics", pos(t)):
            err("Blender 5.0 的新毛发曲线没有内置动力学：短发跟头皮走，长发用骨骼链加 Wiggle 2；5.2 LTS 起才有 Hair Dynamics 节点组")
    _, rs = find_table(mat, "衣物", "厚")
    if not rs:
        err("要有服装表（层｜衣物｜面料和固有色｜厚度｜构造｜怎么动｜碰撞和钉固）")
    elif not all(re.search(r"毫米|厘米", r[3] if len(r) > 3 else "") for r in rs):
        warn("服装表每层的厚度要写毫米")
    if not re.search(r"布料模拟|修正形态键", mat):
        err("服装要写怎么动（布料模拟，或贴身部分跟骨骼加修正形态键）")
    flaws = [x for x in re.split(r"[；;]", line_after(mat, "瑕疵")) if x.strip()]
    if len(flaws) < 3:
        err(f"「瑕疵：」至少 3 种，用「；」隔开，现在 {len(flaws)} 种")

    # 七、绑定
    rig = g("七、绑定、形变和表情控制")
    _, rs = find_table(rig, "关节", "范围")
    if len(rs) < 10:
        err(f"关节活动范围表至少 10 行，现在 {len(rs)} 行")
    elif sum(1 for r in rs if "°" in "".join(r) or re.search(r"\d", "".join(r[2:]))) < len(rs):
        err("关节活动范围表每行要写度数")
    for k in ("Rigify|CloudRig", "IK", "FK", "旋转限制约束", "修正形态键", r"动作单元|AU\d"):
        if not re.search(k, rig):
            err(f"第七节没写「{k.split('|')[0]}」")
    _, rs = find_table(rig, "部位", "切换")
    if not rs:
        err("要有 IK/FK 表（部位｜方式｜第几帧切换｜切换时怎么不跳）")

    # 八、表演
    act = g("八、表演和动作")
    if "情绪" not in act or not re.search(r"(快|慢|幅度|停)[^。]{0,4}", act):
        err("第八节要写情绪，以及它怎么改变快慢、幅度和停顿")
    chain = [x for x in re.split(r"[；;]", line_after(act, "因果链")) if x.strip()]
    if len(chain) < 3:
        err(f"「因果链：」至少 3 环，现在 {len(chain)} 环")
    curve = line_after(act, "强度曲线")
    if not re.search(r"第\s*\d+(?:\.\d+)?\s*秒[^。]{0,10}最强|最强[^。]{0,10}第\s*\d+", curve):
        err("「强度曲线：」要写第几秒最强")
    beats_line = line_after(act, "表演节拍")
    beats = [x for x in re.split(r"[；;]", beats_line) if x.strip()]
    if not 3 <= len(beats) <= 5:
        err(f"「表演节拍：」3–5 拍，用「；」隔开，现在 {len(beats)} 拍")
    for i, b in enumerate(beats, 1):
        if not re.search(r"想|要|打算|决定|忍不住|舍不得|看到|听到|发现|觉得|被|没想到|试着", b):
            err(f"表演节拍第 {i} 拍没写意图（想干什么，或被什么触动）")
        if not re.search(r"停|定住|顿|僵|稳住|愣", b):
            err(f"表演节拍第 {i} 拍没写停在哪个姿势")
    for k in ("预备", "重心"):
        if beats_line and k not in beats_line:
            err(f"表演节拍没写{k}")
    head, rs = find_table(act, "帧", "姿势")
    if len(rs) < 6:
        err(f"关键姿势表至少 6 行，现在 {len(rs)} 行")
    else:
        frames = []
        for r in rs:
            fm = re.search(r"第?\s*(\d+)\s*帧", "｜".join(r[:2]))
            if fm:
                frames.append(int(fm.group(1)))
        if len(frames) < len(rs):
            err("关键姿势表每行的帧列要写「第 N 帧」")
        if any(b <= a for a, b in zip(frames, frames[1:])):
            err("关键姿势表的帧要从小到大")
        if N and frames and (frames[0] != 1 or frames[-1] != N):
            err(f"关键姿势表第一行是第 1 帧、最后一行是第 {N} 帧")
        if N and any(f < 1 or f > N for f in frames):
            err("关键姿势表里有帧超出 1 到总帧数")
    if not find_table(act, "动作", "数值")[1]:
        err("要有动作数值表（动作｜数值）")
    if not re.search(r"(眼睛|视线|眼)[^。]{0,8}先[^。]{0,40}头[^。]{0,60}(肩|身|胸|髋)", act):
        err("没写眼、头、身的先后（视线先到，头晚几帧，肩胸再晚，髋最后）")
    if not re.search(r"眨[^。]{0,30}第\s*\d+\s*帧|第\s*\d+\s*帧[^。]{0,30}眨", act):
        err("「眨眼：」要写第几帧眨、每次几帧")
    if not re.search(r"手指|指腹|指尖", act):
        err("第八节要写手（哪几根手指、指腹贴在哪、离表面几毫米）")
    segs = [(float(a), float(b)) for a, b in re.findall(r"第\s*(\d+(?:\.\d+)?)\s*[–-]\s*(\d+(?:\.\d+)?)\s*秒（", act)]
    if len(segs) < 3:
        err(f"时段段落「第 X–Y 秒（段落名）」至少 3 段，现在 {len(segs)} 段")
    else:
        if segs[0][0] != 0:
            err("第一段要从第 0 秒开始")
        if any(abs(b[0] - a[1]) > 0.01 for a, b in zip(segs, segs[1:])):
            err("时段段落要首尾相接")
        if T and abs(segs[-1][1] - T) > 0.01:
            err(f"最后一段要写到第 {T:g} 秒")
    if len(re.findall(r"看点", act)) < 2:
        err("要有 2–3 个看点（「是第 N 个看点：」）")
    mm = re.search(r"(一直在动|从头到尾都在动|一刻不停|始终在动)[^：:]*[：:]([^\n]+)", act)
    if not mm or len([x for x in re.split(r"[、，,]", mm.group(2)) if x.strip()]) < 8:
        err("最后一句写全片一直在动的东西，至少 8 样（用顿号隔开），要有远处的")
    kinds = {
        "A": r"前倾|后仰|靠回|起身|坐下|走|转身|抬起|放低|伸手", "B": r"表情|形态键|鼓|皱|呼吸|胸口起伏",
        "C": r"手指|捏|握|铰链|镜腿|扣", "D": r"余摆|跟随|晚\s*\d+\s*帧|甩", "E": r"湖|水面|涟漪|水珠|雨|波纹",
        "F": r"热气|蒸汽|烟|雾气|呼出的白气", "G": r"柳絮|尘|粒子|花瓣|落叶|雪|火星", "H": r"布料|衣角|衬衫|裙|围巾|纸",
        "I": r"刚体|碰倒|滚落|掉在", "J": r"群|鸟群|一群", "K": r"光斑|光.{0,4}(移|晃|变)|阳光|影子.{0,4}(移|晃)",
        "L": r"湿|泪膜|泛红|变亮|变暗", "M": r"被他|吹偏|压弯|压出|被风|惊起|被.{0,6}带起", "N": r"云|远处|树梢|柳条|风",
    }
    got = [k for k, p in kinds.items() if re.search(p, act + g("九、场景和空间关系"))]
    if len(got) < 10:
        err(f"动态形式按 A–N 只认出 {len(got)} 类（{''.join(got)}），至少 10 类、四层都要有")

    # 九、场景
    scene = g("九、场景和空间关系")
    sp = re.search(r"空间关系[：:]\s*\n((?:\s*[-·•].+\n?)+)", scene + "\n")
    n_sp = len(re.findall(r"^\s*[-·•]", sp.group(1), re.M)) if sp else 0
    if n_sp < 8:
        err(f"「空间关系：」分行写 8–15 条，现在 {n_sp} 条")
    for k in ("远景", "尺度参照", "凑近了看得到", "最低要求"):
        if k not in scene:
            err(f"第九节没写「{k}」")
    if mode == "还原" and "逐样还原" not in scene:
        err("还原模式第九节要写「逐样还原：」")

    # 十、镜头
    cam = g("十、镜头和构图")
    route_txt = line_after(cam, "镜头路线") if mode != "还原" else cam
    fl = set(re.findall(r"(\d+)\s*毫米镜头|焦距约?\s*(\d+)\s*毫米", cam))
    fl = {a or b for a, b in fl}
    if len(fl) != 1:
        err(f"全片一个焦距，写成「N 毫米镜头」（现在认出 {len(fl)} 个：{'、'.join(sorted(fl)) or '无'}）")
    for k in ("f/", "起幅", "落幅", "缓入", "缓出", "占画面高度"):
        if mode == "还原" and k in ("起幅", "落幅", "缓入", "缓出"):
            continue
        if k not in cam:
            err(f"第十节没写「{k}」")
    if mode == "还原" and "相机匹配" not in cam:
        err("还原模式要写「相机匹配：」")
    p = pos(route_txt)
    moves = [n for n, pat in (("推进", r"推进|推近|往前推"), ("后拉", r"后拉|往后拉|拉远"), ("横移", r"横移"),
                              ("上升", r"上升|升高|往上升"), ("下降", r"下降|降低|往下降"), ("环绕", r"环绕"))
             if re.search(pat, p)]
    if len(moves) > 2 or {"推进", "后拉"} <= set(moves) or {"上升", "下降"} <= set(moves):
        err(f"镜头最多两种移动、不折返，现在：{'、'.join(moves)}")
    if len(re.findall(r"焦点[^。]{0,12}(移到|拉到|转到|回到)", cam)) > 2:
        warn("转焦超过两次")
    if "海报帧" not in cam:
        err("第十节没写「海报帧：」")

    # 十一、光色
    lt = g("十一、光、色彩和渲染")
    mt2 = re.search(r"视觉基调[：:]\s*([^\s。，,]+)", lt)
    tone = mt2.group(1) if mt2 else ""
    if tone not in TONES:
        err(f"「视觉基调：」要从基调表里选（现在是「{tone}」）")
    if real and len(set(re.findall(r"\d[\d,]*\s*K\b", lt))) < 2:
        err("光至少写两种色温（开尔文），每层写在哪、多大、照亮什么")
    mr2 = re.search(r"光比约?\s*(\d+(?:\.\d+)?)\s*[:：∶]\s*1", lt)
    if not mr2:
        err("要写一个光比（「光比约 4:1」）")
    elif tone in TONES:
        lo, hi = TONES[tone][0]
        if not lo <= float(mr2.group(1)) <= hi:
            err(f"光比 {mr2.group(1)}:1 不在「{tone}」的范围 {lo:g}–{hi:g} 里")
    looks = re.findall(r"Base Contrast|Medium High Contrast|Medium Low Contrast|High Contrast|Punchy|Standard", pos(lt))
    if tone in TONES and looks and not set(looks) <= TONES[tone][1]:
        err(f"AgX 观感 {'、'.join(set(looks))} 不在「{tone}」允许的范围里")
    if "AgX" not in lt:
        err("渲染要写 AgX 色彩管理和观感")
    sch = next((s for s in SCHEMES if f"配色方式是{s}" in lt or f"配色方式：{s}" in lt or f"配色方式为{s}" in lt), "")
    if not sch:
        err("要写「配色方式是……」")
    elif tone in TONES and sch not in TONES[tone][2]:
        err(f"配色方式「{sch}」不在「{tone}」允许的范围里")
    if len(re.findall(r"第\s*\d+(?:\.\d+)?\s*秒", lt)) < 3:
        err("色彩脚本要写三个「第 N 秒」")
    if real and "曝光以" not in lt:
        err("写实片要写「曝光以……为准」")
    if "眼神光" not in lt:
        warn("没写眼神光在两眼的几点钟方向")
    if re.search(r"Fog Glow", pos(lt)):
        err("别用 Fog Glow")
    if re.search(r"辉光", pos(lt)) and "阈值" not in lt:
        err("写了辉光就要写阈值调高、只给最亮的点")
    if not re.search(r"Cycles|EEVEE", lt) or not re.search(r"降噪|OpenImageDenoise", lt):
        err("渲染要写引擎（Cycles 或 EEVEE）和降噪")
    if not real:
        for k in ("色板", "阴影色", "闪"):
            if k not in lt:
                err(f"风格化路线第十一节要写「{k}」相关的内容（风格设定、颜色以色板为准、阴影色、防闪）")

    # 十二、接触
    ct = g("十二、接触和防穿模")
    _, rs = find_table(ct, "接触", "距离")
    if len(rs) < 6:
        err(f"接触表（接触｜做法｜安全距离｜发生在哪几帧）至少 6 行，现在 {len(rs)} 行")
    else:
        if not all(re.search(r"毫米|厘米", "".join(r)) for r in rs):
            err("接触表每行都要写安全距离（毫米或厘米）")
        joined = "".join("".join(r) for r in rs)
        if not re.search(r"脚", joined) or not re.search(r"手", joined):
            err("接触表至少要有一处脚、一处手")
    heavy = [n for n, pat in (("布料", r"布料模拟"), ("液体", r"液体模拟|流体模拟"), ("烟火", r"烟雾模拟|烟火模拟"),
                              ("刚体", r"刚体模拟")) if re.search(pat, pos(t))]
    if len(heavy) > 2:
        err(f"重模拟最多 2 种，现在：{'、'.join(heavy)}")
    if "布料" in heavy and not re.search(r"预跑|提前.{0,6}帧|第 1 帧前", t):
        warn("布料模拟要写从第 1 帧前多少帧开始预跑")

    # 十三、验收
    acc = g("十三、量化验收")
    _, rs = find_table(acc, "项目", "标准")
    if len(rs) < 15:
        err(f"验收表至少 15 行，现在 {len(rs)} 行")
    else:
        nodigit = [r[0] for r in rs if len(r) > 1 and not re.search(r"\d", r[1])]
        if nodigit:
            err(f"验收表这些行的标准没有数字：{'、'.join(nodigit[:5])}")
        joined = "\n".join("｜".join(r) for r in rs)
        for pat, label in ((r"头身比|身高", "比例"), (r"锁脚|滑", "锁脚"), (r"穿透|穿模", "穿透"), (r"关节", "关节范围"),
                           (r"关键姿势", "关键姿势"), (r"眨眼", "眨眼"), (r"焦距|镜头", "镜头"), (r"光比", "光比"),
                           (r"闪烁|噪点", "噪点和闪烁"), (r"1280|720|帧/秒|分辨率", "规格")):
            if not re.search(pat, joined):
                err(f"验收表没覆盖「{label}」")
        if mode == "还原" and not re.search(r"参考图", joined):
            err("还原模式验收表要有第 1 帧和参考图的偏差")

    # 十四、底线
    bl = g("十四、底线和限制")
    if "不可改变的内容" not in bl:
        err("第十四节缺「不可改变的内容：」")
    if not re.search(r"(不用|别用|不要)[^。]{0,8}动作捕捉", t):
        err("要写不用动作捕捉、面部捕捉和动作库")
    if "可借助" not in bl or sum(1 for p_ in PLUGINS if p_ in bl) < 2:
        err("第十四节要用「可借助……」写至少 2 个内置或开源插件")
    if "别用基本几何体" not in bl or len(re.findall(r"别是|别做成|别像", bl)) < 2:
        err("「别用基本几何体拼凑」后面点名至少两样（「手别是……」「头发别做成……」）")
    if not re.search(r"没写到的构件", bl):
        err("第十四节要写「没写到的构件别自己加」")
    if re.search(r"三个人|几个人|一群人|人群|路人", pos(t)):
        err("人物片最多 2 个人")
    if mode != "还原" and not re.search(r"(别|不)[^。]{0,10}(可读的?文字|文字)", t):
        warn("没写画面里别出现可读文字和商标")
    return title, mode, route, t


def check_common(t, label):
    body = re.sub(r"```.*?```", "", t, flags=re.S)
    for pat, what in ((r"#[0-9a-fA-F]{6}\b", "色值"),
                      (r"\(\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*\)", "坐标"),
                      (r"(?<![\d.])\d+\.\d{3,}(?![\d.])", "三位以上小数")):
        hits = re.findall(pat, body)
        if hits:
            err(f"{label}里有{what}（{'、'.join(hits[:3])}），改成口语化的说法")
    m = re.search(r"\d+\.\d{2,}\s*秒|0\.[1-46-9]\s*秒", body)
    if m:
        err(f"{label}里有零点几秒（{m.group(0)}），短间隔用帧写")
    m = re.search(r"考点|考察|考题|档位|评分|rubric|耦合链", body)
    if m:
        err(f"{label}里出现了「{m.group(0)}」：考点、档位、评分只写在回复里")
    m = re.search(r"写脚本|写代码|(?<!色彩)脚本|代码|bpy|\bimport\b|\bdef\b|API|函数|\.py\b", body)
    if m:
        err(f"{label}里出现了「{m.group(0)}」：不写代码、API 名和编程步骤")
    m = re.search(COMMERCIAL, body)
    if m:
        err(f"{label}里出现了商业插件或外部软件「{m.group(0)}」")
    if re.search(r"Mixamo|动作库|动作捕捉|面部捕捉|动捕", pos(body)):
        err(f"{label}正面写了动作捕捉或动作库：动作和表情用关键帧、骨骼和形态键做")


def check_prompt(path, title, mode, guide_path):
    bom, t = read(path)
    if not bom:
        err("提示词要存成 UTF-8 带 BOM")
    if not re.search(rf"^#\s+{re.escape(title)}：给制作 AI 的提示词\s*$", t, re.M):
        err(f"提示词第一行要是「# {title}：给制作 AI 的提示词」")
    name = guide_path.replace("\\", "/").split("/")[-1]
    if name not in t:
        err(f"提示词里没有指向项目指引「{name}」")
    for k in ("Blender 5.0.0", "第十三节", "数据文件", "交付"):
        if k not in t:
            err(f"提示词里没有「{k}」")
    if len(set(re.findall(r"检查点\s*\d", t))) < 4:
        err("提示词至少要有 4 个检查点（比例、头和脸、表演预览、海报帧……）")
    if mode != "创意" and "参考图/" not in t:
        err("图片入口的提示词要写参考图的路径和文件名")
    if mode == "还原" and not re.search(r"第\s*1\s*帧", t):
        err("还原模式的提示词要写第 1 帧和参考图对齐")
    if re.search(r"\[[^\]]{2,}\]", re.sub(r"```.*?```", "", t, flags=re.S)):
        warn("提示词里还留着模板的方括号，按任务替换或删掉")
    check_common(t, "提示词")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("guide")
    ap.add_argument("prompt")
    ap.add_argument("--mode", choices=["创意", "设定", "还原"])
    ap.add_argument("--route", choices=["写实", "动画长片", "三渲二", "Q版"])
    a = ap.parse_args()
    try:
        title, mode, route, gt = check_guide(a.guide, a.mode, a.route)
        check_common(gt, "项目指引")
        check_prompt(a.prompt, title, mode, a.guide)
    except OSError as e:
        print(f"读不了文件：{e}")
        return 2
    for w in WARN:
        print(f"WARN：{w}")
    for e in ERR:
        print(f"ERROR：{e}")
    print(f"{'未通过' if ERR else '通过'}：入口 {mode}，路线 {route}，{len(ERR)} 个 ERROR，{len(WARN)} 个 WARN")
    return 1 if ERR else 0


if __name__ == "__main__":
    sys.exit(main())
