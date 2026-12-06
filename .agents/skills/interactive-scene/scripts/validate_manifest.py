#!/usr/bin/env python3
"""检查交互清单 scene.manifest.json。只依赖 Python 标准库。

用法：python validate_manifest.py scene.manifest.json
退出码：0 通过（可能有警告），1 有错误，2 文件读不了。
"""
import json
import re
import sys

ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
AXES = {"x", "y", "z", "-x", "-y", "-z"}
TYPES = {"inspect", "hinge", "slide", "rotate", "toggle", "button", "pickup", "push"}
LAYERS = {"near", "mid", "far"}
COLLIDERS = {"box", "capsule", "convex", "mesh", "none"}
EFFECT_PROPS = {"light_intensity", "emissive_intensity", "visible", "spin", "oscillate"}
MOTION_PROPS = {"spin", "oscillate"}
DYNAMIC = {"pickup", "push"}


def check_range(errors, where, value, name):
    if not (isinstance(value, list) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value)):
        errors.append(f"{where}: {name} 必须是两个数字 [最小, 最大]")
        return None
    if value[0] >= value[1]:
        errors.append(f"{where}: {name} 的最小值要小于最大值")
        return None
    return value


def validate(data):
    errors, warnings = [], []

    if data.get("version") not in {"0.1", "0.2"}:
        errors.append('version 必须是 "0.2"（"0.1" 的旧清单也能用）')

    scene = data.get("scene") or {}
    if not ID_RE.match(str(scene.get("name", ""))):
        errors.append("scene.name 只能用小写字母、数字和下划线，并以字母开头")
    if not scene.get("title"):
        errors.append("scene.title 不能为空")
    if scene.get("unit") != "m":
        errors.append('scene.unit 必须是 "m"')
    style = scene.get("style") or {}
    if style.get("route") not in {"photoreal", "stylized"}:
        errors.append("scene.style.route 必须是 photoreal 或 stylized")
    if style.get("tone_mapping") != "AgX":
        errors.append("scene.style.tone_mapping 必须是 AgX（Blender 和网页统一）")

    budget = data.get("budget") or {}
    for key in ("triangles", "texture_mb", "draw_calls"):
        if not isinstance(budget.get(key), (int, float)) or budget.get(key) <= 0:
            errors.append(f"budget.{key} 必须是正数")

    objects = data.get("objects")
    if not isinstance(objects, list) or not objects:
        errors.append("objects 至少要有一个物体")
        return errors, warnings

    ids = {}
    for i, obj in enumerate(objects):
        oid = obj.get("id")
        where = f"objects[{i}]" + (f"（{oid}）" if oid else "")
        if not isinstance(oid, str) or not ID_RE.match(oid):
            errors.append(f"{where}: id 只能用小写字母、数字和下划线，并以字母开头")
            continue
        if oid.endswith("_col"):
            errors.append(f"{where}: id 不能以 _col 结尾，这个后缀留给碰撞体")
        if oid in ids:
            errors.append(f"{where}: id 重复")
            continue
        ids[oid] = obj

    motion_targets = {}
    for oid, obj in ids.items():
        where = oid
        if not obj.get("label"):
            errors.append(f"{where}: 缺少 label（中文名）")
        if obj.get("layer") not in LAYERS:
            errors.append(f"{where}: layer 必须是 near、mid 或 far")

        parent = obj.get("parent")
        if parent is not None and parent not in ids:
            errors.append(f"{where}: parent {parent} 不在清单里")

        collider = (obj.get("collider") or {}).get("type")
        if collider not in COLLIDERS:
            errors.append(f"{where}: collider.type 必须是 {sorted(COLLIDERS)} 之一")

        ix = obj.get("interaction") or {}
        t = ix.get("type")
        if t not in TYPES:
            errors.append(f"{where}: interaction.type 必须是 {sorted(TYPES)} 之一")
            continue

        if t in {"hinge", "slide", "rotate", "button"} and ix.get("axis") not in AXES:
            errors.append(f"{where}: {t} 需要 axis，取 x/y/z/-x/-y/-z（Blender 局部轴）")

        if t == "hinge":
            r = check_range(errors, where, ix.get("range_deg"), "range_deg")
            rest = ix.get("rest_deg", 0)
            if r and not (r[0] <= rest <= r[1]):
                errors.append(f"{where}: rest_deg 要在 range_deg 范围内")
            if r and r[1] - r[0] > 360:
                errors.append(f"{where}: 铰链转角超过 360 度，连续旋转请用 rotate")
        elif t == "slide":
            r = check_range(errors, where, ix.get("range_m"), "range_m")
            rest = ix.get("rest_m", 0)
            if r and not (r[0] <= rest <= r[1]):
                errors.append(f"{where}: rest_m 要在 range_m 范围内")
            if r and r[1] - r[0] > 5:
                warnings.append(f"{where}: 滑动行程超过 5 米，确认单位是米")
        elif t == "rotate":
            if "range_deg" in ix:
                check_range(errors, where, ix.get("range_deg"), "range_deg")
        elif t == "toggle":
            states = ix.get("states")
            if not (isinstance(states, list) and len(states) >= 2 and all(isinstance(s, str) for s in states)):
                errors.append(f"{where}: toggle 的 states 至少要两个字符串")
                states = []
            elif len(set(states)) != len(states):
                errors.append(f"{where}: toggle 的 states 有重复")
            if states and ix.get("initial") not in states:
                errors.append(f"{where}: initial 必须是 states 里的一个")
            effects = ix.get("effects")
            if not isinstance(effects, list) or not effects:
                errors.append(f"{where}: toggle 至少要有一个 effect，写清开关改变了什么")
            else:
                for j, eff in enumerate(effects):
                    ew = f"{where}.effects[{j}]"
                    if not eff.get("target"):
                        errors.append(f"{ew}: 缺少 target")
                    if eff.get("property") in MOTION_PROPS:
                        key = (eff.get("target"), eff.get("property"))
                        if key in motion_targets and motion_targets[key] != oid:
                            errors.append(f"{ew}: {eff.get('target')} 的 {eff.get('property')} 已经被 {motion_targets[key]} 控制，同一种运动只能有一个开关")
                        motion_targets[key] = oid
                    if eff.get("property") not in EFFECT_PROPS:
                        errors.append(f"{ew}: property 必须是 {sorted(EFFECT_PROPS)} 之一")
                    values = eff.get("values")
                    if not isinstance(values, list) or (states and len(values) != len(states)):
                        errors.append(f"{ew}: values 的个数要和 states 一样")
                    elif eff.get("property") == "visible":
                        if not all(isinstance(v, bool) for v in values):
                            errors.append(f"{ew}: visible 的 values 只能是 true 或 false")
                    elif eff.get("property") in MOTION_PROPS:
                        prop = eff["property"]
                        if eff.get("axis") not in AXES:
                            errors.append(f"{ew}: {prop} 需要 axis（目标物体的 Blender 局部轴）")
                        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 for v in values):
                            errors.append(f"{ew}: {prop} 的 values 必须是不小于 0 的数字（spin 是转/秒，oscillate 是振幅度数）")
                        elif prop == "spin" and max(values) > 30:
                            warnings.append(f"{ew}: 转速超过 30 转/秒，画面上会出现倒转的错觉，高档位配合模糊盘")
                        elif prop == "oscillate" and max(values) > 90:
                            errors.append(f"{ew}: 摆动振幅不能超过 90 度")
                        if prop == "oscillate" and not (isinstance(eff.get("period_s"), (int, float)) and eff["period_s"] > 0):
                            errors.append(f"{ew}: oscillate 需要 period_s（来回一次几秒）")
                        ramp = eff.get("ramp_s", 1)
                        if not isinstance(ramp, (int, float)) or ramp < 0:
                            errors.append(f"{ew}: ramp_s 必须是不小于 0 的秒数")
                        tgt = eff.get("target")
                        if tgt in ids and (ids[tgt].get("interaction") or {}).get("type") in {"hinge", "slide", "rotate", "button", "pickup", "push"}:
                            errors.append(f"{ew}: {prop} 的目标 {tgt} 自己也有会动的交互，两种运动会打架；转动部分单独做成子网格")
                    elif not all(isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 for v in values):
                        errors.append(f"{ew}: 亮度的 values 是倍数（1 = Blender 里设的亮度），必须是不小于 0 的数字")
        elif t == "button":
            travel = ix.get("travel_m")
            if not isinstance(travel, (int, float)) or travel <= 0:
                errors.append(f"{where}: button 需要 travel_m（按下行程，米）")
            elif travel > 0.05:
                warnings.append(f"{where}: 按键行程超过 5 厘米，确认单位是米")
            target = ix.get("triggers")
            if target not in ids:
                errors.append(f"{where}: triggers {target} 不在清单里")
            elif (ids[target].get("interaction") or {}).get("type") != "toggle":
                errors.append(f"{where}: triggers 指向的 {target} 必须是 toggle")
        elif t in DYNAMIC:
            mass = ix.get("mass_kg")
            if not isinstance(mass, (int, float)) or mass <= 0:
                errors.append(f"{where}: {t} 需要 mass_kg（千克）")
            if collider in {"mesh", "none"}:
                errors.append(f"{where}: {t} 会参与物理，碰撞体要用 box、capsule 或 convex")
            if parent is not None:
                errors.append(f"{where}: {t} 的物体会被拿走，不能有 parent")
            if not obj.get("supported_by"):
                warnings.append(f"{where}: {t} 的物体建议写 supported_by，用于悬空检查")

        sup = obj.get("supported_by")
        if sup is not None and sup not in ids:
            errors.append(f"{where}: supported_by {sup} 不在清单里")
        elif sup is not None and t not in DYNAMIC and (ids[sup].get("interaction") or {}).get("type") in DYNAMIC:
            errors.append(
                f"{where}: 压在会被拿走或推走的 {sup} 上，但自己不受物理控制，{sup} 拿走后它会悬空；"
                f"把它改成 pickup/push，或挪到固定的支撑面上"
            )

        for j, c in enumerate(obj.get("contacts") or []):
            cw = f"{where}.contacts[{j}]"
            if c.get("with") not in ids:
                errors.append(f"{cw}: with {c.get('with')} 不在清单里")
            elif c.get("with") == oid:
                errors.append(f"{cw}: 不能和自己接触")
            gap = c.get("gap_mm")
            if not isinstance(gap, (int, float)) or gap < 0:
                errors.append(f"{cw}: gap_mm 必须是不小于 0 的数字")
            elif gap == 0:
                warnings.append(f"{cw}: gap_mm 为 0 容易在网页里闪烁（z-fighting），静止接触建议 0.5 毫米")

        if t != "inspect" and t not in DYNAMIC and not obj.get("contacts"):
            warnings.append(f"{where}: 能动的物体没写 contacts，活动范围内的防穿模没有依据")

    # 父子关系不能成环
    for oid in ids:
        seen, cur = set(), oid
        while cur is not None and cur in ids:
            if cur in seen:
                errors.append(f"{oid}: parent 关系成环")
                break
            seen.add(cur)
            cur = ids[cur].get("parent")

    return errors, warnings


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        with open(argv[1], encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"读不了清单：{e}")
        return 2

    errors, warnings = validate(data)
    for w in warnings:
        print(f"警告：{w}")
    for e in errors:
        print(f"错误：{e}")
    n = len(data.get("objects") or [])
    if errors:
        print(f"未通过：{len(errors)} 个错误，{len(warnings)} 个警告，共 {n} 个物体")
        return 1
    print(f"通过：{len(warnings)} 个警告，共 {n} 个物体")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
