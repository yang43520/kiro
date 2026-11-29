"""按主文件生成《执行清单》（进阶版 2.2 起；2.3 起加镜头路线的做法和自查）：和主文件一起交给制作方，按步骤做、每步过关再往下走。

用法：python3 make_checklist.py <任务文件夹>/<标题>.md
输出：同一文件夹下的 <标题>执行清单.md（UTF-8 带 BOM）。
清单只依据主文件，不读考点说明和 rubric；主文件改过以后要重新生成（检查脚本会核对“依据主文件”那一行）。
"""
import hashlib
import os
import re
import sys


def section(t, start, end=None):
    i = t.find(start)
    if i < 0:
        return ""
    j = t.find(end, i) if end else -1
    return t[i + len(start): j if j > 0 else len(t)]


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[。])", text) if s.strip()]


def find(text, pat):
    for s in sentences(text):
        if re.search(pat, s):
            return s
    return ""


def para(text, pat):
    for p in text.split("\n"):
        if re.search(pat, p):
            return p.strip()
    return ""


def main_hash(t):
    return hashlib.sha1(t.encode("utf-8")).hexdigest()[:10]


def build(t):
    title = re.search(r"^#\s*(.+)$", t, re.M).group(1).strip()
    scene = section(t, "## 场景和主体", "## 动作和镜头")
    act = section(t, "## 动作和镜头", "## 关键效果和做法")
    eff = section(t, "## 关键效果和做法", "## 灯光和画面")
    light = section(t, "## 灯光和画面", "## 底线和限制")
    limit = section(t, "## 底线和限制")
    stylized = bool(re.search(r"整片是[^。]{0,30}风格", t))
    has = lambda p: re.search(p, t) is not None

    gray = find(scene, r"灰模")
    order = para(limit, r"先后关系")
    m = re.search(r"(数字可以[^\n]+)", order)
    order = m.group(1) if m else order
    prio = find(limit, r"最要紧")
    contact = para(limit, r"线框|X 射线")
    poster = para(light, r"^海报帧")
    render = find(light, r"渲染用")
    hm = re.search(r"(全片不用重模拟[^。]*|重模拟只有[^。]*)", limit)
    heavy = hm.group(1) if hm else ""
    rm = re.search(r"^镜头路线[：:]([^\n]+)", act, re.M)
    route = rm.group(1).strip() if rm else ""
    segs = re.findall(r"^第\s*([\d.]+\s*–\s*[\d.]+)\s*秒（([^）]+)）", act, re.M)
    effs = re.findall(r"^\d+\.\s*([^（：]+)", eff, re.M)

    L = [f"# {title}执行清单", "",
         "> 和主文件一起交给制作方。按顺序做，每一步的“过关”没做到就别往下走；这份清单只管怎么做和怎么自查，画面要求以主文件为准，两者对不上时听主文件的。",
         f"> 依据主文件：{main_hash(t)}", ""]

    L += ["## 第 1 步 读稿，列清单", "",
          "- 把主文件从头到尾读一遍，再按“场景和主体”列一张资产清单：每样东西叫什么、多大（照主文件的尺寸）、从什么起形、要分成哪几个独立的件。",
          "- 按“动作和镜头”列时间线：" + "；".join(f"第 {a} 秒 {b}" for a, b in segs) + "。",
          "- 按“关键效果和做法”列出要攻的效果：" + "、".join(e.strip() for e in effs) + "。",
          "- 过关：清单里每样东西都写了尺寸和起形方法，没有一样写成“用一个方块”“用一个球”。", ""]

    L += ["## 第 2 步 灰模和自查", "",
          "- 先只建形，不上材质、不上颜色。主体按主文件写的起形方法做，转折处有倒角，部件长在一起，不是几块拼的。",
          f"- 照主文件这句做自查：{gray}" if gray else "- 渲两张灰模：一张黑白剪影，一张旁边放比例格的全景，对比例。",
          "- 再渲一张只有剪影的黑白图：主体和动作是不是一眼读得出。",
          ]
    if has(r"参考图|叠图|设定参考"):
        L.append("- 主文件要求对照参考图：把参考图用图像参考物体摆进正交视图，同角度半透明叠在灰模上，关键点对齐、剪影偏差在主文件写的范围内。")
    L += ["- 过关：灰模里找不到一个没改过形的基本几何体当主体；比例和主文件的尺寸对得上；剪影读得出。没过就改形，别急着上材质，材质救不了错的形。", ""]

    L += ["## 第 3 步 绑定和动画", "",
          "- 先把时间线上的关键姿势卡出来，再补中间；每个动作有缓入缓出。",
          f"- 先后关系一定照主文件：{order}" if order else "- 先后关系照主文件“底线和限制”最后一段。"]
    if has(r"反向动力学|锁脚|地板约束"):
        L.append("- 有脚着地的：腿用反向动力学，支撑脚加地板约束锁住，播放时看脚底不滑、不陷、不浮。")
    if has(r"二级摆动|慢半拍|余摆"):
        L.append("- 尾巴、鳍、绳、花枝这类跟随的部分，比带动它的部分晚半拍，到位后余摆两三下再停，不要和主体一起硬转。")
    if has(r"Rigacar|车轮"):
        L.append("- 车轮按行驶距离转，播放时盯着接地点：不能打滑，高速时不能看出倒转。")
    if has(r"驱动器"):
        L.append("- 联动的部件用驱动器挂在同一个控制值上，改一个值整串一起动，别逐个手调。")
    if route:
        L += [f"- 镜头照主文件的路线走：{route}",
              "- 镜头用跟随路径约束挂在一条控制点少、没有折角的贝塞尔曲线上，走多快用评估时间的 F 曲线控制：两头缓入缓出，中间是直线或平缓的弧；也可以用内置扩展 Add Camera Rigs 的轨道车或摇臂装置。",
              "- 镜头加标准跟踪约束对准一个空物体，空物体沿自己平滑的路线跟着主体走，别让镜头直接盯着抖动的主体。全片一个焦距，中途别改焦距。",
              "- 在曲线编辑器里看镜头位置和旋转的曲线：不能有折角、突然变陡和来回折返；有小抖动用 Butterworth 平滑。"]
    L += ["- 过关：按时间线播放一遍，每个动作都在主文件写的那一秒附近，先后没有颠倒" + ("；视口按 30 帧/秒实时播放，镜头从起幅平滑走到落幅，没有一顿一顿、急停急起和突然加速。" if route else "。"), ""]

    sims = []
    if has(r"FLIP|液体模拟"):
        sims.append("液体：模拟域只包主文件写的那一块；尺寸很小的水（水珠、细流、水帘）按主文件放大算再缩回；障碍物至少 3 个体素厚；先用低分辨率试算看水有没有从物体里漏过去，再提分辨率烘焙。")
    if has(r"布料模拟"):
        sims.append("布料：固定的一端用钉固或固定顶点组钉住；开自碰撞；碰撞物给厚度；快的那几帧把质量步数提上去；先低精度试算看有没有穿过去。")
    if has(r"烟雾模拟|烟火模拟"):
        sims.append("烟雾：模拟域只包需要的地方；先低分辨率试算看形状和方向，再烘焙；渲染时体积步长按主文件给。")
    if has(r"刚体模拟"):
        sims.append("刚体：很小的东西按主文件放大算；碰撞形状按主文件选；子步数和迭代给够；烘焙到关键帧后逐帧看有没有弹飞和穿插。")
    if has(r"Boids"):
        sims.append("群集：分离距离照主文件；碰撞物和要躲的东西都设上；每个个体的动作相位错开，别同步。")
    L += ["## 第 4 步 模拟（没有就跳过）", ""]
    L += [f"- 主文件的规定：{heavy}。"] if heavy else []
    L += [f"- {s}" for s in sims] if sims else ([] if heavy else ["- 这条片子不用重模拟，粒子、动态绘画和骨骼都按主文件做。"])
    L += ["- 过关：烘焙后按主文件的接触清单逐帧看一遍，没有穿模再往下走。", ""]

    L += ["## 第 5 步 材质和光", ""]
    if stylized:
        L += ["- 先按主文件把色板定下来：每种颜色的亮部和阴影各是什么色，渲出来要和色板一致。",
              "- 细节密度全片统一：圆角、线宽、纹理和笔触一样大小，别混进照片贴图和写实的磨损。"]
        if has(r"Shader to RGB"):
            L.append("- 色阶：降噪放在切色阶之前，阴影分辨率给高；色阶分界在镜头移动时不能闪。")
        if has(r"Line Art|Freestyle|描边"):
            L.append("- 描边：线锁定在物体上，线宽按主文件；连续渲三帧对比，线不能抖、不能断。")
        if has(r"Kuwahara|笔触"):
            L.append("- 笔触：强度和半径全片固定，笔触纹理贴在物体上；连续渲三帧对比，笔触不能闪、不能爬。")
    else:
        L += ["- 每种材料按主文件的数值给（粗糙度、厚度、折射率），风化和痕迹只放在主文件写的位置。",
              "- 光按主文件一层一层加，每加一层单独看一眼它照亮了哪里；用不上的灯删掉，不要用一盏大面光整体提亮。"]
        if has(r"曝光以|中灰"):
            L.append("- 曝光按主文件写的基准对，先放一块中灰卡测好再拿掉；切到伪色看一遍，主体不能过曝、暗部不能整片死黑。")
    if has(r"灯光链接"):
        L.append("- 主文件写了灯光链接的那盏灯，只照主文件说的物体，背景不能被它照亮。")
    L += ["- 过关：海报帧的小图里颜色、明暗和主文件对得上，主体从背景里跳得出来。", ""]

    L += ["## 第 6 步 自查", ""]
    if contact:
        L.append(f"- 接触清单：{contact}")
    if poster:
        L.append(f"- 海报帧：{re.sub(r'^海报帧[：:]', '', poster)}")
    L += ["- 整片低分辨率播一遍：画面不闪、没有破面，镜头不穿进任何东西，结尾停在主文件写的那一刻。",
          "- 过关：上面每一处都看过，有问题先修再渲。", ""]

    L += ["## 第 7 步 正式渲染", "",
          f"- {render}" if render else "- 按主文件“灯光和画面”的渲染那一句设。",
          "- 输出 1280×720、30 帧/秒，时长按主文件；先渲第一帧、中间一帧和最后一帧确认没问题，再渲全片。", ""]

    L += ["## 做不完时", "", f"- {prio}" if prio else "- 按主文件“底线和限制”里写的优先级先保住最要紧的几条。",
          "- 主文件每条关键效果都写了“实在做不出来”的退路，退的时候照那句退，别自己另想。", ""]

    traps = ["主体用基本几何体凑：每个主体都要按主文件的起形方法重新做形，倒角、轮廓变化和不完全对称都要有。",
             "穿模：接触清单里每一处都要逐帧在线框和 X 射线视图里看。"]
    if route:
        traps.append("运镜跳：每段各摆一个机位再连起来，镜头就会急转、折返、忽快忽慢；先按镜头路线把整条路径和速度曲线做好，再去卡主体的动作。")
    if stylized:
        traps.append("风格化闪烁：色阶分界、描边和笔触在动画里闪、抖、爬，渲连续三帧对比着看。")
    else:
        traps.append("材质像塑料：一种颜色、一层粗糙度、只靠法线贴图的表面一定会显假，按主文件把分层和痕迹做出来。")
    L += ["## 最容易翻车的地方", ""] + [f"- {x}" for x in traps] + [""]
    return title, "\n".join(L)


def main(path):
    t = open(path, encoding="utf-8-sig").read()
    title, out = build(t)
    op = os.path.join(os.path.dirname(path), f"{title}执行清单.md")
    open(op, "w", encoding="utf-8-sig").write(out)
    print(f"已生成 {op}（{len(out)} 字）")


if __name__ == "__main__":
    main(sys.argv[1])
