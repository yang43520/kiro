#!/usr/bin/env python3
"""步态换算（只给写主文件的人用，输出不写进主文件）。

四足动物按动力相似性换算：
  Froude 数 Fr = v^2 / (g * h)，h 是髋高（米）
  步幅（一个完整步态周期身体前进的距离）约 = 2.3 * h * Fr^0.3   (Alexander 1976)
  慢走转小跑约在 Fr 0.5，小跑转袭步约在 Fr 2-3   (Alexander & Jayes 1983)
相位和着地占比参考 Keyframe Coach（MIT）的 legs.md 和迈布里奇的连续摄影。
多足动物（6、8 条腿）没有通用的步幅公式，用 --stride 给步幅，或用 --body 按体长的六成估。

例子：
  python3 gait_calc.py --species 赤狐 --speed 0.8
  python3 gait_calc.py --hip 0.5 --gait trot
  python3 gait_calc.py --legs 6 --body 0.006 --speed 0.03
  python3 gait_calc.py --legs 8 --body 0.02 --speed 0.1 --gait wave
"""
import argparse
import sys

G = 9.81

# 髋高（米），取常见值；体型特殊的标记
SPECIES = {
    "家猫": {"hip": 0.25},
    "赤狐": {"hip": 0.38},
    "中型犬": {"hip": 0.52},
    "狼": {"hip": 0.72},
    "猎豹": {"hip": 0.80},
    "马": {"hip": 1.55, "gallop": "gallop_t"},
    "非洲象": {"hip": 3.0, "no_aerial": True},
    "腊肠犬": {"hip": 0.22, "short_legs": True},
    "刺猬": {"hip": 0.06, "short_legs": True},
}

# 每种步态：代表 Fr（没给速度时用）、着地占比、每条腿落地的相位、落脚顺序的说法
QUAD = {
    "walk": dict(name="慢走", fr=0.25, duty=0.65,
                 phase={"左后": 0.0, "左前": 0.25, "右后": 0.5, "右前": 0.75},
                 order="左后、左前、右后、右前依次落，四拍，多数时候两到三只脚在地上"),
    "trot": dict(name="小跑", fr=1.0, duty=0.45,
                 phase={"左后": 0.0, "右前": 0.0, "右后": 0.5, "左前": 0.5},
                 order="对角两条腿一起落，两拍，每拍之间有很短的腾空"),
    "canter": dict(name="跑步（三拍）", fr=2.2, duty=0.40,
                   phase={"左后": 0.0, "右后": 0.30, "左前": 0.30, "右前": 0.55},
                   order="一条后腿、对角一对、领先的前腿，三拍，最后有一段腾空"),
    "gallop_t": dict(name="横向袭步（马）", fr=6.0, duty=0.28,
                     phase={"左后": 0.0, "右后": 0.10, "左前": 0.40, "右前": 0.50},
                     order="两后腿先后落、两前腿先后落（同侧领先），四拍，前腿离地后四脚收拢在肚子下面腾空一次"),
    "gallop_r": dict(name="旋转袭步（猫狗、猎豹）", fr=6.0, duty=0.22,
                     phase={"左后": 0.0, "右后": 0.10, "右前": 0.50, "左前": 0.60},
                     order="两后腿先后落、两前腿先后落（绕一圈），四拍，后腿蹬出后四腿伸展腾空一次、前腿蹬出后四腿收拢腾空一次，脊柱一屈一伸"),
}

MULTI = {
    6: {
        "tripod": dict(name="三足交替", duty=0.55,
                       phase={"左1": 0.0, "右2": 0.0, "左3": 0.0, "右1": 0.5, "左2": 0.5, "右3": 0.5},
                       order="左前、右中、左后一组，右前、左中、右后一组，两组交替，始终三只脚在地上"),
        "wave": dict(name="波形（慢爬）", duty=0.75,
                     phase={"左3": 0.0, "左2": 1 / 3, "左1": 2 / 3, "右3": 0.5, "右2": 5 / 6, "右1": 1 / 6},
                     order="每一侧从后往前一条接一条迈，两侧错开半个周期"),
    },
    8: {
        "tetrapod": dict(name="四足交替", duty=0.67,
                         phase={"左1": 0.0, "右2": 0.0, "左3": 0.0, "右4": 0.0,
                                "右1": 0.5, "左2": 0.5, "右3": 0.5, "左4": 0.5},
                         order="左1、右2、左3、右4一组，另外四条一组，两组交替，始终四只脚在地上"),
        "wave": dict(name="波形（慢爬）", duty=0.80,
                     phase={"左4": 0.0, "左3": 0.25, "左2": 0.5, "左1": 0.75,
                            "右4": 0.5, "右3": 0.75, "右2": 0.0, "右1": 0.25},
                     order="每一侧从后往前一条接一条迈，两侧错开半个周期"),
    },
}


def pick_quad_gait(fr, species):
    if species.get("no_aerial"):
        return "walk"
    if fr < 0.5:
        return "walk"
    if fr < 2.5 or species.get("short_legs"):
        return "trot"
    return species.get("gallop", "gallop_r")


def aerial_windows(phase, duty):
    """返回一个周期里没有脚着地的区间（相位）。"""
    steps = 1000
    out, start = [], None
    for i in range(steps):
        t = i / steps
        down = any(((t - p) % 1.0) < duty for p in phase.values())
        if not down and start is None:
            start = t
        if down and start is not None:
            out.append((start, t))
            start = None
    if start is not None:
        out.append((start, 1.0))
    return out


def min_feet_down(phase, duty):
    steps = 1000
    return min(sum(((i / steps - p) % 1.0) < duty for p in phase.values()) for i in range(steps))


def fmt_len(m):
    if m >= 1:
        return f"{m:.2f} 米"
    if m >= 0.01:
        return f"{m * 100:.1f} 厘米"
    return f"{m * 1000:.1f} 毫米"


def report(gait, v, stride, fps, extra_lines):
    freq = v / stride
    cycle_s = 1 / freq
    frames = cycle_s * fps
    print(f"步态：{gait['name']}")
    print(f"  落脚顺序：{gait['order']}")
    print(f"  速度 {fmt_len(v)}/秒，步幅（一个周期身体前进的距离）约 {fmt_len(stride)}")
    print(f"  每秒约 {freq:.2f} 个周期（每条腿每秒迈 {freq:.2f} 次），一个周期约 {cycle_s:.2f} 秒 = {frames:.1f} 帧（{fps} 帧/秒）")
    if frames < 8:
        print(f"  注意：一个周期不到 8 帧，{fps} 帧/秒下腿会闪成乱跳；主文件写成腿糊成虚影加运动模糊，或者按升格放慢")
    print(f"  着地占比约 {gait['duty']:.0%}：每只脚在地上约 {gait['duty'] * frames:.1f} 帧，空中约 {(1 - gait['duty']) * frames:.1f} 帧")
    print(f"  同一时刻最少 {min_feet_down(gait['phase'], gait['duty'])} 只脚在地上")
    air = aerial_windows(gait["phase"], gait["duty"])
    if air:
        parts = [f"第 {a * frames:.1f}–{b * frames:.1f} 帧" for a, b in air]
        print(f"  腾空（没有脚着地）：{'、'.join(parts)}")
    else:
        print("  没有腾空")
    print("  每条腿在周期里的落地和抬起帧：")
    for leg, p in gait["phase"].items():
        down = p * frames
        up = (p + gait["duty"]) % 1.0 * frames
        print(f"    {leg}：第 {down:.1f} 帧落，第 {up:.1f} 帧抬")
    print(f"  支撑脚在地上不动，相对身体以每秒 {fmt_len(v)}的速度往尾巴方向扫")
    for line in extra_lines:
        print("  " + line)
    print("  写进主文件时取整、口语化，例如\"每秒迈一步半\"\"三分之二的时间脚在地上\"。")


def main():
    ap = argparse.ArgumentParser(description="步态换算：Froude 数、步态、步幅、步频、相位和着地占比")
    ap.add_argument("--species", help="预设物种：" + "、".join(SPECIES))
    ap.add_argument("--hip", type=float, help="髋高（米），四足动物用")
    ap.add_argument("--speed", type=float, help="速度（米/秒）")
    ap.add_argument("--gait", help="四足：walk trot canter gallop_t gallop_r；六足：tripod wave；八足：tetrapod wave")
    ap.add_argument("--legs", type=int, default=4, choices=[4, 6, 8])
    ap.add_argument("--stride", type=float, help="多足动物的步幅（米）")
    ap.add_argument("--body", type=float, help="多足动物的体长（米），没给 --stride 时按体长六成估步幅")
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args()

    if a.legs == 4:
        sp = SPECIES.get(a.species, {}) if a.species else {}
        if a.species and not sp:
            sys.exit(f"没有预设物种 {a.species}，请用 --hip 给髋高")
        h = a.hip or sp.get("hip")
        if not h:
            sys.exit("四足动物要给 --hip 或 --species")
        if a.gait and a.gait not in QUAD:
            sys.exit("四足步态只有：" + " ".join(QUAD))
        if a.speed is None and not a.gait:
            sys.exit("要给 --speed 或 --gait")
        if a.speed is None:
            fr = QUAD[a.gait]["fr"]
            v = (fr * G * h) ** 0.5
        else:
            v = a.speed
            fr = v * v / (G * h)
        key = a.gait or pick_quad_gait(fr, sp)
        gait = dict(QUAD[key])
        extra = [f"髋高 {h:.2f} 米，Froude 数 {fr:.2f}"]
        if sp.get("no_aerial"):
            if key != "walk":
                extra.append("警告：这个物种不腾空，快的时候用快走（着地占比仍在一半以上），不用小跑和袭步")
            elif fr >= 0.5:
                gait["name"] = "快走"
                gait["duty"] = 0.55
                extra.append("这个物种快的时候仍是四拍的走，着地占比降到一半略多，始终有脚在地上，不腾空")
        if sp.get("short_legs") and key.startswith("gallop"):
            extra.append("警告：腿太短的动物袭步看起来像快速小跑，建议改成 trot")
        if fr < 0.5 and key != "walk":
            extra.append(f"提醒：Froude 数 {fr:.2f} 在慢走的范围（0.5 以下），这个速度一般是慢走")
        if fr >= 2.5 and key in ("walk",):
            extra.append(f"提醒：Froude 数 {fr:.2f} 已到袭步的范围（2–3 以上），慢走走不到这么快")
        stride = 2.3 * h * fr ** 0.3
        report(gait, v, stride, a.fps, extra)
        return

    table = MULTI[a.legs]
    key = a.gait or ("tripod" if a.legs == 6 else "tetrapod")
    if key not in table:
        sys.exit(f"{a.legs} 条腿的步态只有：" + " ".join(table))
    if a.speed is None:
        sys.exit("多足动物要给 --speed")
    stride = a.stride or (a.body * 0.6 if a.body else None)
    if not stride:
        sys.exit("多足动物要给 --stride 或 --body")
    extra = ["多足动物的步幅是估的，写之前对一下 animals.md 第九节"]
    if a.legs == 8:
        extra.append("蜘蛛的腿尖沿弧线往外再往后走，不是直线往后；最前一对腿抬得高、动得慢，像在探路")
    report(dict(table[key]), a.speed, stride, a.fps, extra)


if __name__ == "__main__":
    main()
