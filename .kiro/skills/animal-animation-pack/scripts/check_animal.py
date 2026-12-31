#!/usr/bin/env python3
"""查主文件里的动物写没写到动物补充包要求的几项（只给写主文件的人用）。

靠关键词判断，会多报也会漏。多报时按规则的本意把内容写实，别为了过检查硬凑词。

用法：
  python3 check_animal.py <主文件.md> [--cartoon] [--species 赤狐,乌鸦]
  --cartoon  卡通动物：不查毛发和羽毛的节点写法
  --species  指定要查的动物；不给时从"近景动物搭建：""角色设定：""角色搭建："几段里找
"""
import argparse
import re
import sys

QUAD = "猫|狗|犬|狐|狼|马|驴|鹿|麋|象|豹|狮|虎|熊|兔|牛|羊|猪|獾|鼬|貂|松鼠|浣熊|柯基|仓鼠|鼠|猴|猩|骆驼|长颈鹿|犀|河马|袋鼠|刺猬|水獭"
BIRD = "鸟|鸽|鸦|鸭|鹅|鸥|鹭|鹤|雀|燕|鹰|隼|雕|鸮|猫头鹰|椋|天鹅|火烈鸟|翠鸟|蜂鸟|孔雀|鸡|企鹅"
FISH = "鱼|鲤|鲑|鲨|鳐|鲸|海豚|金枪|沙丁"
WALKBUG = "蚁|甲虫|瓢虫|螳螂|蟋蟀|蚂蚱|蜘蛛|蟹|虾"
BUG = "蚁|蜂|蝶|蛾|甲虫|瓢虫|蜻蜓|螳螂|蝉|蟋蟀|蚂蚱|蜘蛛|蟹|虾"
MOVE = "慢走|走路|小跑|奔跑|袭步|飞奔|跑动|迈步|落脚|踱|走过|走来|走到|跑过|跑向|爬"
FAST = "袭步|飞奔|全速|狂奔|冲刺"
UNEVEN = "坡|石头|石块|树根|台阶|雪地|雪面|雪里|沙地|沙丘|泥地|岩|瓦|屋脊|树枝|枝条"
BEHAVIOR = ("嗅|警觉|环顾|甩水|甩雪|甩干|理毛|舔|喝水|吃草|啃|伸懒腰|坐下|趴下|蜷|扑|跳|挠|打哈欠|竖起耳朵|转向|叼|觅食"
            "|助跑|起飞|降落|理羽|梳羽|啄|盘旋|俯冲|逆流|跃出|悬停|缩进|探出|爬上|钻")
SOFT = "蜗牛|章鱼|水母|蛞蝓|乌贼|鱿鱼"
REPTILE = "龟|蛇|蜥|蛙|鳄|变色龙|蝾螈"
BODY = "腿|脚|爪|蹄|趾|尾|耳|毛|羽|鳍|翅|腕|它"
# 不是动物的常见词，识别前先去掉
EXCLUDE = ["雕刻", "雕出", "雕塑", "浮雕", "重雕", "精雕", "马上", "马赛克", "马克", "马路", "马达", "马车", "马灯", "马尾辫",
           "牛奶", "牛仔", "牛顿", "牛皮纸", "天鹅绒", "蜂蜜", "蜂窝", "蜂鸣", "鱼鳞", "鱼肚白", "鱼竿", "鱼线", "鱼眼",
           "鸟瞰", "鸟居", "象征", "现象", "景象", "印象", "对象", "形象", "想象", "气象", "抽象", "迹象", "万象", "意象",
           "熊熊", "虎口", "象牙", "象鼻虫", "鹅蛋", "鹅卵石", "马尾", "马力", "鸭舌", "雀斑", "蝶阀", "蝴蝶结", "鸽子灰", "鹰钩", "豹纹", "猫眼", "鼠标", "燕尾", "鸡尾酒", "龙虾", "蟹壳青", "蛾眉", "羊毛毡", "羊皮纸", "猪肝色"]
NOT_OPEN = ["AI4Animation", "MANN", "SMAL", "SMALR", "BITE", "Animal3D", "Animal Kingdom", "APT-36K",
            "Spring Bones", "Bird Generator", "Hair Groom to Feathers", "Mixamo"]
WORKSHEET = ["Froude", "gait_calc", "check_animal", "duty factor", "相位 0.", "Fr ="]


def has(pat, text):
    return re.search(pat, text) is not None


def section(text, title):
    m = re.search(title + r"[^：:\n]{0,15}[：:][ \t]*\n?(.*?)(?=\n#|\n[^\n：:\-]{2,12}[：:][ \t]*\n|\Z)", text, re.S)
    return m.group(1) if m else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--cartoon", action="store_true")
    ap.add_argument("--species")
    a = ap.parse_args()
    raw = open(a.path, encoding="utf-8-sig").read()
    text = re.sub(r"[ \t]+", " ", raw)

    errors, notes = [], []

    def err(msg):
        errors.append(msg)

    sections = ""
    for title in ("近景动物搭建", "角色设定", "角色搭建"):
        for m in re.finditer(title + r"[^：:\n]{0,15}[：:][ \t]*\n?\s*(.*?)(?=\n\s*\n|\Z)", text, re.S):
            sections += m.group(1) + "\n"

    def clean(t):
        for w in EXCLUDE:
            t = t.replace(w, " ")
        return t

    if a.species:
        names = [x.strip() for x in re.split(r"[,，、]", a.species) if x.strip()]
        det = " ".join(names)
    else:
        det = clean(sections)
    kinds = []
    for k, pat in (("软体", SOFT), ("爬行两栖", REPTILE)):
        if has(pat, det):
            kinds.append(k)
            det = re.sub(pat, " ", det)
    for k, pat in (("四足", QUAD), ("鸟", BIRD), ("鱼", FISH), ("虫", BUG)):
        if has(pat, det):
            kinds.append(k)
    if not kinds:
        print("没在\"近景动物搭建：\"\"角色设定：\"\"角色搭建：\"里找到动物；要查请用 --species 指定。")
        return 0
    names = sorted(set(re.findall("|".join((SOFT, REPTILE, QUAD, BIRD, FISH, BUG)),
                                  " ".join(a.species.split(",")) if a.species else clean(sections))))
    print("找到的动物类别：" + "、".join(kinds) + "（" + "、".join(names[:12]) + "）")
    # 只看提到这些动物或身体部位的句子，避开片子里别的东西
    sent = re.split(r"(?<=[。！？；\n])", text)
    key = "|".join(re.escape(n) for n in names) + "|" + BODY
    full = text
    text = "".join(x for x in sent if re.search(key, x))
    legged = "四足" in kinds or ("虫" in kinds and has(WALKBUG, " ".join(names)))
    moving = has(MOVE, text)

    if legged and moving:
        if not has(r"左后|左前|对角|三拍|四拍|依次落|三足交替|四足交替|一组.*交替|从后往前", text):
            err("有腿的动物在走或跑，没写落脚顺序（gaits.md 第二节）")
        if not has(r"着地占比|时间脚在地上|时间在地上|脚在地上的时间|成时间.*地上|一直撑着|始终.{1,3}只脚", text):
            err("没写着地占比或同时几只脚撑着（gaits.md 第二节）")
        if not has(r"锁住|锁脚|一点不动|不滑|地板约束", text):
            err("没写支撑脚锁住不滑（gaits.md 第四节第 1 条）")
        if "四足" in kinds and not has(r"往后扫|往尾巴方向|相对身体.{0,6}往后", text):
            err("没写支撑脚相对身体往尾巴方向扫、和身体前进一样快（gaits.md 第四节第 2 条）")
        if "四足" in kinds and not has(r"折起|折起来|弯起来|弯起|收起", text):
            err("没写摆动腿的腕或跗关节折起（gaits.md 第三节）")
        if "四足" in kinds and not has(r"抬离|抬脚|抬到|抬起约|抬高约", text):
            err("没写抬脚高度（gaits.md 第五节）")
        if not has(r"每秒.{0,6}(步|次|个周期)|一步.{0,4}秒|周期", text):
            err("没写每秒迈几步或一个周期多久（gaits.md 第一节）")
        if has(FAST, text) and "四足" in kinds and not has(r"腾空|离地|四只脚都|四脚", text):
            err("写了袭步或全速奔跑，没写四脚离地的腾空（gaits.md 第四节第 4 条）")
        if has(UNEVEN, text) and not has(r"缩裹约束|Shrinkwrap|贴着.{0,6}(地|雪|沙|石|表)面|跟着.{0,6}(高低|起伏)|落在.{0,8}表面", text):
            err("地面不平（坡、石、雪、沙、枝条），没写脚落在下方地表上、跟着高低（contact-secondary.md 第一节）")
        if "四足" in kinds and not has(r"两个弹跳|一沉一起|一起一伏|上下起伏|胸跟着|髋跟着|前后.{0,4}摇", text):
            notes.append("提醒：没写胸和髋跟着前后腿一沉一起（gaits.md 第三节）")

    if has(r"尾巴|尾羽|尾尖", text) and not has(r"晚.{0,3}[一二三四五六两0-9]+.{0,2}帧|余摆|晚几帧|滞后", text):
        err("有尾巴，没写比身体晚几帧或余摆（contact-secondary.md 第二节）")

    if not a.cartoon and ("四足" in kinds) and has(r"曲线毛发|毛发", text):
        if not has(r"Clump Hair Curves|成簇|成绺|聚成", text):
            err("毛发没写成簇（Clump Hair Curves）（fur-feathers.md 第一节）")
        if not has(r"Shrinkwrap Hair Curves|贴住皮肤|贴着皮肤|不穿进皮肤", text):
            err("毛发没写贴住皮肤、不穿进皮肤（Shrinkwrap Hair Curves）（fur-feathers.md 第一节）")
        if not has(r"引导曲线|梳理|梳出|Interpolate Hair Curves", text):
            err("毛发没写引导曲线和梳理方向（fur-feathers.md 第一节）")
    if not a.cartoon and "鸟" in kinds and has(r"羽", text):
        if not has(r"实例化|Instance on Points", text):
            err("羽毛没写按羽区一片片实例化（fur-feathers.md 第三节）")
        if not has(r"错开.{0,6}毫米|层间|叠在", text):
            notes.append("提醒：羽毛层没写层间错开多少（contact-secondary.md 第三节）")

    if "鱼" in kinds and not has(r"摆尾|尾巴.{0,6}摆|摆动", text):
        err("有鱼，没写摆尾（animals.md 第四节、species-motion.md 第一节）")
    if "鸟" in kinds and has(r"飞|扇", text) and not has(r"扇翅.{0,10}(每秒|次)|每秒.{0,6}扇|虚影", text):
        err("有鸟在飞，没写扇翅频率（animals.md 第三节）")

    found = [w for w in BEHAVIOR.split("|") if w in text]
    if len(set(found)) < 2:
        err("动物没有一段行为（至少三个原子动作串成），只是在走或游（behaviors.md）")

    contact = section(full, "接触和防穿模")
    if contact:
        if not has(r"(脚|爪|蹄|趾|鳍|尾|腕|吸盘|喙|翅|羽|毛|腹|身体).{0,40}\d+(\.\d+)?\s*(厘米|毫米|cm|mm)", contact):
            err("\"接触和防穿模：\"里动物的接触没写安全距离（contact-secondary.md 第三节）")
    else:
        notes.append("提醒：没找到\"接触和防穿模：\"一段，动物的接触要写进去")

    for w in NOT_OPEN:
        if re.search(r"(?<![A-Za-z])" + re.escape(w) + r"(?![A-Za-z])", text):
            err(f"提到了 {w}：不是开源或不允许用（sources.md 第三节）")
    if "spider_walker" in text or "Spider Walker" in text:
        err("提到了 spider_walker：它要 Blender 5.2，主文件按 5.0 写，只写效果和缩裹约束做法")
    for w in WORKSHEET:
        if w in text:
            err(f"出现了\"{w}\"：换算和检查只给写的人看，主文件里写取整后的结果")

    for e in errors:
        print("ERROR  " + e)
    for n in notes:
        print(n)
    print(f"共 {len(errors)} 个 ERROR")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
