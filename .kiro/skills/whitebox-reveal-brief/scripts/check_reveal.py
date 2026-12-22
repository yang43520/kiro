#!/usr/bin/env python3
"""白模到成片主文件检查（whitebox-reveal-brief 1.0）。

用法：python3 check_reveal.py <主文件.md> [--stages 10,8,12] [--fps 30]
只检查格式和必写内容，不判断画面好坏。ERROR 必须改，WARN 看情况。
"""
import argparse
import re
import sys

ERR, WARN = [], []


def err(m):
    ERR.append(m)


def warn(m):
    WARN.append(m)


HEADS = ["## 场景和主体", "## 动作和镜头", "## 关键效果和做法", "## 灯光和画面", "## 底线和限制"]


def section(t, start, end=None):
    i = t.find(start)
    if i < 0:
        return ""
    j = t.find(end, i + 1) if end else -1
    return t[i:j] if j > 0 else t[i:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--stages", default="10,8,12", help="白模,过渡,成片 各几秒")
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args()
    t = open(a.path, encoding="utf-8-sig").read()
    stages = [float(x) for x in a.stages.split(",")]
    if len(stages) != 3:
        sys.exit("--stages 要三个数，例如 10,8,12")
    total = sum(stages)
    b1, b2 = stages[0], stages[0] + stages[1]

    # 一、结构
    if not t.lstrip().startswith("# "):
        err("第一行要是一级标题")
    pos = -1
    for h in HEADS:
        p = t.find(h)
        if p < 0:
            err(f"缺少大节“{h}”")
        elif p < pos:
            err(f"大节“{h}”顺序不对")
        else:
            pos = p
    scene = section(t, HEADS[0], HEADS[1])
    act = section(t, HEADS[1], HEADS[2])
    eff = section(t, HEADS[2], HEADS[3])
    light = section(t, HEADS[3], HEADS[4])
    limit = section(t, HEADS[4])

    # 二、规格
    first = next((x for x in t.splitlines()[1:] if x.strip()), "")
    if not first.startswith("用 Blender"):
        err("标题后第一句要以“用 Blender 5.0.0 做一条……”开头")
    m = re.search(r"(\d+(?:\.\d+)?)\s*秒", first)
    if not m:
        err("第一句没写时长")
    elif abs(float(m.group(1)) - total) > 0.01:
        err(f"第一句的时长 {m.group(1)} 秒和 --stages 加起来的 {total:g} 秒对不上")
    if "时长允许" not in first:
        err("第一句没写“时长允许”区间")
    mf = re.search(r"共\s*(\d+)\s*帧", first)
    if not mf:
        err("第一句没写总帧数")
    elif int(mf.group(1)) != int(round(total * a.fps)):
        err(f"总帧数 {mf.group(1)} 和时长×帧率（{int(round(total * a.fps))}）对不上")
    for k in ("帧/秒", "16:9", "没有声音"):
        if k not in first:
            warn(f"第一句没写“{k}”")
    if not re.search(r"\d{3,4}×\d{3,4}", first):
        err("第一句没写分辨率")

    # 三、三段
    intro = t[: t.find(HEADS[0])] if HEADS[0] in t else t
    for lo, hi, name in ((0, b1, "白模"), (b1, b2, "过渡"), (b2, total, "成片")):
        pat = rf"第\s*{lo:g}\s*[–-]\s*{hi:g}\s*秒是{name}"
        if not re.search(pat, intro):
            err(f"总述里没写“第 {lo:g}–{hi:g} 秒是{name}”")
    if "最要紧的五件事" not in intro:
        err("缺少“最要紧的五件事：”")
    if not re.search(r"同一套模型|同一套几何", t):
        err("没写白模和成片是同一套模型（同一套几何，只换材质）")
    if not re.search(r"先后", intro):
        warn("“最要紧的五件事”里没写过渡的先后")

    # 四、场景和主体
    for k in ("空间关系", "凑近了看得到", "结构做法和最终效果", "建模做法", "远景", "尺度参照", "成片的东西"):
        if k not in scene:
            err(f"“场景和主体”缺少“{k}”")
    if len(re.findall(r"(?:近景物件搭建|前景植物搭建|近景动物搭建)（", scene)) + ("角色搭建" in scene) < 2:
        err("两个看点各要一张搭建表（近景物件搭建、前景植物搭建、近景动物搭建或角色搭建）")
    rel = re.search(r"空间关系[：:]\s*\n((?:\s*-.+\n?)+)", scene)
    n_rel = len(re.findall(r"^\s*-", rel.group(1), re.M)) if rel else 0
    if n_rel < 8:
        err(f"“空间关系：”只有 {n_rel} 条，至少 8 条")
    if rel and "远景" not in rel.group(1):
        err("“空间关系：”里要有一条远景在画面哪一块、没有被挡完")
    sm = re.search(r"结构做法和最终效果[^\n]*\n((?:\s*-.+\n?)+)", scene)
    rows = re.findall(r"^\s*-.+", sm.group(1), re.M) if sm else []
    if len(rows) < 6:
        err(f"“结构做法和最终效果”只有 {len(rows)} 条，至少 6 条")
    thin = [r.strip()[2:12] for r in rows if "最终效果" not in r]
    if thin:
        err(f"“结构做法和最终效果”这几条没写“最终效果”：{'、'.join(thin[:4])}")
    if rows and not any("白模" in r for r in rows):
        err("“结构做法和最终效果”最后要有一条“白模材质”")
    if not re.search(r"大形是[^。]+中形是[^。]+小形是", scene):
        err("没写“大形是……；中形是……；小形是……”")

    # 五、动作和镜头
    for k in ("镜头路线", "分段运镜", "构图关键帧", "因果链", "强度曲线", "从头到尾都在动的有"):
        if k not in act:
            err(f"“动作和镜头”缺少“{k}”")
    if len(re.findall(r"看点", act)) < 2:
        err("“动作和镜头”里要有两个看点")
    seg_block = re.search(r"分段运镜[^\n]*\n((?:\s*-.+\n?)+)", act)
    n_seg = len(re.findall(r"^\s*-", seg_block.group(1), re.M)) if seg_block else 0
    if n_seg < 5:
        err(f"“分段运镜”只有 {n_seg} 段，至少 5 段")
    comp = re.search(r"构图关键帧[^\n]*\n((?:\s*-.+\n?)+)", act)
    n_comp = len(re.findall(r"^\s*-", comp.group(1), re.M)) if comp else 0
    if n_comp < 5:
        err(f"“构图关键帧”只有 {n_comp} 个，至少 5 个")
    mc = re.search(r"因果链[：:]([^\n]+)", act)
    if mc and len([x for x in mc.group(1).split("；") if x.strip()]) < 5:
        err("“因果链：”至少 5 环，用“；”隔开")
    segs = re.findall(r"^第\s*([\d.]+)\s*[–-]\s*([\d.]+)\s*秒（([^）]+)）", act, re.M)
    if len(segs) < 5:
        err(f"按秒分段的段落只有 {len(segs)} 段，至少 5 段")
    prev = 0.0
    for s, e, name in segs:
        s, e = float(s), float(e)
        if abs(s - prev) > 1e-6:
            err(f"段落“{name}”从第 {s:g} 秒开始，应接在第 {prev:g} 秒")
        prev = e
    if segs and abs(prev - total) > 1e-6:
        err(f"最后一段结束在第 {prev:g} 秒，应到第 {total:g} 秒")
    bounds = {float(x[0]) for x in segs} | {float(x[1]) for x in segs}
    for b in (b1, b2):
        if segs and b not in bounds:
            warn(f"第 {b:g} 秒是三段的分界，但不在段落的分界上")
    carry = r"被|带|推|顺着|跟着|余势|还在|余波|余摆|随着|于是|一路|接着|留下|引|压|吹|弹回|没停|还没"
    for blk in re.split(r"^(?=第\s*[\d.]+\s*[–-]\s*[\d.]+\s*秒（)", act, flags=re.M)[2:]:
        body = re.sub(r"^第[^，]*，", "", blk, count=1)[:30]
        if not re.search(carry, body):
            nm = re.match(r"第[^（]*（([^）]+)）", blk)
            warn(f"段落“{nm.group(1) if nm else '?'}”开头没有承接上一段")
    mv = re.search(r"从头到尾都在动的有[：:]([^\n]+)", act)
    if mv and len(re.split(r"[、，；]", mv.group(1))) < 8:
        warn("“从头到尾都在动的有：”少于 8 样")

    # 六、关键效果和做法
    for k, label in ((r"制作顺序", "制作顺序"), (r"白模", "白模段做法"), (r"粒子", "粒子动态"),
                     (r"氛围", "氛围"), (r"瑕疵[：:]", "瑕疵"), (r"接触和防穿模[：:]", "接触和防穿模"),
                     (r"防过曝", "防过曝"), (r"难点做法", "难点做法")):
        if not re.search(k, eff):
            err(f"“关键效果和做法”缺少{label}")
    if "粒子" in eff:
        if "生命周期" not in eff:
            err("粒子没写生命周期")
        if not re.search(r"近处的少而大|近处的?[^。]{0,8}少[^。]{0,20}远处的?[^。]{0,8}密", eff):
            err("粒子没写前后分层（近处的少而大、远处的密而小）")
        if "白模阶段不放" not in eff:
            warn("没写白模阶段不放粒子")
    mcl = re.search(r"接触和防穿模[：:]([^\n]+)", eff)
    if mcl:
        items = [x for x in mcl.group(1).split("；") if x.strip()]
        if len(items) < 6:
            err(f"“接触和防穿模：”只有 {len(items)} 处，至少 6 处")
        words = r"碰撞|障碍物|最小间距|避让|反向动力学|地板约束|缩裹约束|子级约束|钉|留约|品质步数|边距|厚度"
        bad = [x.strip()[:10] for x in items if not re.search(words, x)]
        if bad:
            err(f"“接触和防穿模：”这几处没写方法：{'、'.join(bad[:4])}")
        if not re.search(r"\d+\s*(?:毫米|厘米)", mcl.group(1)):
            err("“接触和防穿模：”没写安全距离（带毫米或厘米）")
    oe = section(eff, "防过曝", "难点做法")
    n_oe = len(re.findall(r"^\s*-", oe, re.M))
    if n_oe < 6:
        err(f"“防过曝”只写了 {n_oe} 条做法，至少 6 条")
    for k, label in ((r"AgX", "AgX"), (r"曝光[^。]{0,8}以", "曝光基准"), (r"钳制", "间接光钳制"),
                     (r"阈值", "Bloom 阈值"), (r"纯白|不设成 ?0", "白色不设纯白或镜面不设 0 粗糙度")):
        if not re.search(k, oe):
            warn(f"“防过曝”里没写{label}")
    mf = re.search(r"瑕疵[：:]([^\n]+)", eff)
    if mf and len([x for x in mf.group(1).split("；") if x.strip()]) < 4:
        warn("“瑕疵：”少于 4 处")

    # 七、灯光和画面
    for k, label in ((r"视觉基调[：:]", "视觉基调"), (r"白模阶段", "白模阶段的光"), (r"分阶段的光", "分阶段的光"),
                     (r"光比", "光比"), (r"曝光以[^。]{0,40}为准", "曝光基准"), (r"那么亮", "整体亮度"),
                     (r"配色方式", "配色方式"), (r"色彩脚本", "色彩脚本"), (r"海报帧", "海报帧"),
                     (r"防闪", "防闪"), (r"Cycles|EEVEE", "渲染引擎"), (r"Bloom", "辉光"), (r"AgX", "AgX")):
        if not re.search(k, light):
            err(f"“灯光和画面”缺少{label}")
    if re.search(r"Fog Glow", light) and not re.search(r"不用 ?Fog Glow", light):
        err("写了 Fog Glow：只用阈值调高的 Bloom")
    if len(re.findall(r"第\s*[\d.]+\s*秒", section(light, "色彩脚本", "最亮"))) < 3:
        warn("色彩脚本少于 3 个时刻")

    # 八、底线和限制
    for k, label in ((r"不可改变的内容", "不可改变的内容"), (r"别用基本几何体拼凑主体", "基本几何体禁忌"),
                     (r"原创", "原创说明"), (r"没写到的构件", "没写到的构件别自己加")):
        if not re.search(k, limit):
            err(f"“底线和限制”缺少{label}")
    if len(re.findall(r"别是", limit)) < 4:
        warn("“别用基本几何体拼凑主体”点名少于 4 样")

    # 九、写法
    for pat, label in ((r"\(\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*\)", "坐标"),
                       (r"#[0-9A-Fa-f]{6}\b", "十六进制色值"), (r"\d+\.\d{3,}", "三位以上的小数"),
                       (r"bpy\.|import |def |\(\)\s*$", "代码")):
        mm = re.search(pat, t, re.M)
        if mm:
            err(f"出现了{label}：“{mm.group(0)}”，改成口语化的说法")

    for x in ERR:
        print("ERROR", x)
    for x in WARN:
        print("WARN ", x)
    print(f"结果：{len(ERR)} 个 ERROR，{len(WARN)} 个 WARN")
    sys.exit(1 if ERR else 0)


if __name__ == "__main__":
    main()
