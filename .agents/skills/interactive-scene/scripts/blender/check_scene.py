"""按交互清单检查 Blender 场景。

用法：
  blender -b scene.blend --python check_scene.py -- scene.manifest.json [--report reports/check_scene.json] [--samples 9]

检查项：
  missing        清单里的物体在 Blender 里找不到
  unowned        可见网格不属于任何清单物体（违反"所见之物都可交互"）
  scale          清单物体的缩放没应用
  parent         父级和清单不一致
  collider       box/capsule/convex 碰撞体缺少 <id>_col，或没包住物体的可见网格
  effect_target  toggle 的 target 找不到或类型不对
  overlap        静止时两个物体互相穿插
  range_overlap  能动的物体在活动范围内穿过别的物体
  floating       supported_by 或 pickup/push 的物体离支撑面超过 3 毫米
  contact_gap    声明的接触间隙和实际差得多
  origin         铰链的原点像在物体中间（警告）
  motion_overlap toggle 控制的 spin（连续转动）或 oscillate（来回摆）转一圈或摆一遍时穿过别的东西
  budget         三角面超预算
退出码：0 没有错误，1 有错误。
"""
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (  # noqa: E402
    AXIS_VECTORS, descendants, finish, is_visible_mesh, load_manifest, owner_of, script_args,
)

FLOAT_TOLERANCE_M = 0.003
COLLIDER_TOLERANCE_M = 0.01
MOVING = {"hinge", "slide", "rotate", "button"}
DYNAMIC = {"pickup", "push"}


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, kind, obj, message, **extra):
        self.items.append({"level": level, "kind": kind, "object": obj, "message": message, **extra})

    def error(self, kind, obj, message, **extra):
        self.add("error", kind, obj, message, **extra)

    def warn(self, kind, obj, message, **extra):
        self.add("warning", kind, obj, message, **extra)

    @property
    def errors(self):
        return [i for i in self.items if i["level"] == "error"]


def parse_args():
    args = script_args()
    if not args:
        print(__doc__)
        finish(2)
    opts = {"report": None, "samples": 9}
    positional = []
    i = 0
    while i < len(args):
        if args[i] == "--report":
            opts["report"] = args[i + 1]
            i += 2
        elif args[i] == "--samples":
            opts["samples"] = max(2, int(args[i + 1]))
            i += 2
        else:
            positional.append(args[i])
            i += 1
    opts["manifest"] = positional[0]
    return opts


def world_geometry(mesh_objects, depsgraph):
    """把一组网格按世界坐标合成 (顶点, 面) 列表。"""
    verts, polys = [], []
    for obj in mesh_objects:
        eo = obj.evaluated_get(depsgraph)
        me = eo.to_mesh()
        mw = obj.matrix_world
        base = len(verts)
        verts.extend(mw @ v.co for v in me.vertices)
        polys.extend([base + i for i in p.vertices] for p in me.polygons)
        eo.to_mesh_clear()
    return verts, polys


def bbox(verts):
    xs, ys, zs = zip(*verts)
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def bbox_overlap(a, b, pad=0.0):
    return all(a[0][k] - pad <= b[1][k] and b[0][k] - pad <= a[1][k] for k in range(3))


class Group:
    """一个清单物体自己的网格（它本身加上不在清单里的子孙网格）。"""

    def __init__(self, oid, meshes):
        self.oid = oid
        self.meshes = meshes
        self.bvh = None
        self.box = None
        self.verts = []

    def build(self, depsgraph):
        self.verts, polys = world_geometry(self.meshes, depsgraph)
        if self.verts and polys:
            self.bvh = BVHTree.FromPolygons(self.verts, polys)
            self.box = bbox(self.verts)
        else:
            self.bvh = None
            self.box = None


def min_distance(group_a, group_b, max_samples=4000):
    if not group_a.verts or group_b.bvh is None:
        return None
    step = max(1, len(group_a.verts) // max_samples)
    best = None
    for v in group_a.verts[::step]:
        hit = group_b.bvh.find_nearest(v)
        if hit[0] is not None and (best is None or hit[3] < best):
            best = hit[3]
    return best


def build_groups(objects, manifest_ids):
    groups = {oid: [] for oid in manifest_ids}
    for obj in bpy.data.objects:
        if not is_visible_mesh(obj):
            continue
        owner = owner_of(obj, manifest_ids)
        if owner is not None:
            groups[owner].append(obj)
    return {oid: Group(oid, meshes) for oid, meshes in groups.items() if oid in objects}


def range_samples(ix, n):
    t = ix["type"]
    if t == "hinge":
        lo, hi = ix["range_deg"]
        rest = ix.get("rest_deg", 0)
    elif t == "slide":
        lo, hi = ix["range_m"]
        rest = ix.get("rest_m", 0)
    elif t == "rotate":
        if "range_deg" not in ix:
            lo, hi, rest = 0, 360, 0
        else:
            lo, hi = ix["range_deg"]
            rest = lo
    elif t == "button":
        lo, hi, rest = 0, ix["travel_m"], 0
    else:
        return 0, []
    return rest, [lo + (hi - lo) * i / (n - 1) for i in range(n)]


def delta_matrix(ix, value, rest):
    axis = Vector(AXIS_VECTORS[ix["axis"]])
    if ix["type"] in {"hinge", "rotate"}:
        return Matrix.Rotation(math.radians(value - rest), 4, axis)
    return Matrix.Translation(axis * (value - rest))


def main():
    opts = parse_args()
    data, objects = load_manifest(opts["manifest"])
    manifest_ids = set(objects)
    report = Report()

    # 1. 缺失、父级、缩放、碰撞体、toggle 目标
    for oid, entry in objects.items():
        obj = bpy.data.objects.get(oid)
        if obj is None:
            report.error("missing", oid, "Blender 里没有这个物体")
            continue
        want = entry.get("parent")
        # 父级按"最近的清单物体祖先"比，中间可以隔着不在清单里的转轴空物体或网格（比如风扇的摇头颈）
        have = owner_of(obj.parent, manifest_ids) if obj.parent else None
        if want != have:
            report.error("parent", oid, f"清单 parent={want}，Blender 里最近的清单祖先是 {have}")
        if any(abs(s - 1.0) > 1e-4 for s in obj.scale):
            report.error("scale", oid, f"缩放没应用：{tuple(round(s, 4) for s in obj.scale)}，先 Apply Scale")
        ctype = entry["collider"]["type"]
        if ctype in {"box", "capsule", "convex"}:
            col = bpy.data.objects.get(f"{oid}_col")
            if col is None or col.type != "MESH":
                report.error("collider", oid, f"碰撞体类型是 {ctype}，但没有网格物体 {oid}_col")
            elif col.parent is not obj:
                report.error("collider", oid, f"{oid}_col 要作为 {oid} 的子物体")
        ix = entry["interaction"]
        if ix["type"] == "toggle":
            for eff in ix.get("effects", []):
                target = bpy.data.objects.get(eff["target"])
                if target is None:
                    report.error("effect_target", oid, f"开关目标 {eff['target']} 不存在")
                elif eff["property"] == "light_intensity" and target.type != "LIGHT":
                    report.error("effect_target", oid, f"{eff['target']} 不是灯光，不能改 light_intensity")
                elif eff["property"] == "emissive_intensity" and target.type != "MESH":
                    report.error("effect_target", oid, f"{eff['target']} 不是网格，不能改 emissive_intensity")

    present = {oid: e for oid, e in objects.items() if oid in bpy.data.objects}

    # 2. 所见之物都可交互
    for obj in bpy.data.objects:
        if is_visible_mesh(obj) and owner_of(obj, manifest_ids) is None:
            report.error("unowned", obj.name, "可见网格不属于任何清单物体：加进清单，或挂到某个清单物体下面")
        elif is_visible_mesh(obj) and obj.name not in manifest_ids and any(abs(s - 1.0) > 1e-4 for s in obj.scale):
            report.warn("scale", obj.name, "子网格的缩放没应用")

    depsgraph = bpy.context.evaluated_depsgraph_get()
    groups = build_groups(present, manifest_ids)
    for g in groups.values():
        g.build(depsgraph)

    # 2b. 碰撞体要包住可见网格（比如椅子的碰撞体只包了椅面，椅子会掉到椅腿那么低）
    for oid, entry in present.items():
        if entry["collider"]["type"] not in {"box", "capsule", "convex"}:
            continue
        col = bpy.data.objects.get(f"{oid}_col")
        g = groups.get(oid)
        if col is None or col.type != "MESH" or g is None or g.box is None:
            continue
        cverts, _ = world_geometry([col], depsgraph)
        if not cverts:
            continue
        clo, chi = bbox(cverts)
        glo, ghi = g.box
        out = max(max(clo[k] - glo[k], ghi[k] - chi[k]) for k in range(3))
        if out > COLLIDER_TOLERANCE_M:
            report.error("collider", oid, f"{oid}_col 没包住可见网格，最多差 {out * 100:.1f} 厘米")

    # 3. 三角面预算
    tris = 0
    for obj in bpy.data.objects:
        if is_visible_mesh(obj):
            eo = obj.evaluated_get(depsgraph)
            me = eo.to_mesh()
            me.calc_loop_triangles()
            tris += len(me.loop_triangles)
            eo.to_mesh_clear()
    limit = data["budget"]["triangles"]
    if tris > limit:
        report.error("budget", None, f"三角面 {tris} 超过预算 {limit}")

    # 4. 静止穿模
    ids = [oid for oid in groups if groups[oid].bvh is not None]
    rest_pairs = set()
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            ga, gb = groups[a], groups[b]
            if not bbox_overlap(ga.box, gb.box):
                continue
            hits = ga.bvh.overlap(gb.bvh)
            if hits:
                rest_pairs.add(frozenset((a, b)))
                report.error("overlap", a, f"静止时和 {b} 穿插（{len(hits)} 对面相交）", other=b)

    # 5. 声明的接触间隙
    for oid, entry in present.items():
        for c in entry.get("contacts") or []:
            other = c["with"]
            if other not in groups or frozenset((oid, other)) in rest_pairs:
                continue
            d = min_distance(groups[oid], groups[other])
            if d is None:
                continue
            gap = c["gap_mm"] / 1000.0
            if d > gap + 0.003:
                report.warn("contact_gap", oid, f"声明和 {other} 间隙 {c['gap_mm']} 毫米，实际最近 {d * 1000:.1f} 毫米，可能没贴上", other=other)
            elif gap > 0 and d < gap * 0.5:
                report.warn("contact_gap", oid, f"声明和 {other} 间隙 {c['gap_mm']} 毫米，实际只有 {d * 1000:.2f} 毫米", other=other)

    # 6. 悬空
    for oid, entry in present.items():
        if not (entry.get("supported_by") or entry["interaction"]["type"] in DYNAMIC):
            continue
        g = groups.get(oid)
        if g is None or g.box is None:
            continue
        lo, hi = g.box
        origin = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z + 0.002))
        targets = [entry["supported_by"]] if entry.get("supported_by") else [k for k in ids if k != oid]
        best = None
        for t in targets:
            tg = groups.get(t)
            if tg is None or tg.bvh is None:
                continue
            hit = tg.bvh.ray_cast(origin, Vector((0, 0, -1)), 10.0)
            if hit[0] is not None and (best is None or hit[3] < best):
                best = hit[3]
        if best is None:
            report.error("floating", oid, f"正下方找不到支撑物 {entry.get('supported_by') or ''}".strip())
        elif best - 0.002 > FLOAT_TOLERANCE_M:
            report.error("floating", oid, f"离支撑面 {(best - 0.002) * 1000:.1f} 毫米，悬空了")

    # 7. 活动范围内的穿模和铰链原点
    for oid, entry in present.items():
        ix = entry["interaction"]
        if ix["type"] not in MOVING:
            continue
        obj = bpy.data.objects[oid]
        moving_objs = [obj] + descendants(obj)
        moving_names = {o.name for o in moving_objs}
        moving_meshes = [o for o in moving_objs if is_visible_mesh(o)]
        static = [k for k in ids if k not in moving_names]

        if ix["type"] == "hinge" and groups.get(oid) and groups[oid].box is not None:
            inv = obj.matrix_world.inverted()
            local = [inv @ v for v in groups[oid].verts]
            llo, lhi = bbox(local)
            axis_index = "xyz".index(ix["axis"][-1])
            central = True
            for k in range(3):
                if k == axis_index or lhi[k] - llo[k] < 1e-6:
                    continue
                rel = (0 - llo[k]) / (lhi[k] - llo[k])
                if rel < 0.2 or rel > 0.8:
                    central = False
            if central:
                report.warn("origin", oid, "铰链的原点在物体中间，确认原点放在合页或转轴上")

        rest, samples = range_samples(ix, opts["samples"])
        basis = obj.matrix_basis.copy()
        mover = Group(oid, moving_meshes)
        try:
            for value in samples:
                obj.matrix_basis = basis @ delta_matrix(ix, value, rest)
                bpy.context.view_layer.update()
                mover.build(bpy.context.evaluated_depsgraph_get())
                if mover.bvh is None:
                    break
                for other in static:
                    og = groups[other]
                    if frozenset((oid, other)) in rest_pairs:
                        continue
                    if not bbox_overlap(mover.box, og.box):
                        continue
                    hits = mover.bvh.overlap(og.bvh)
                    if hits:
                        unit = "度" if ix["type"] in {"hinge", "rotate"} else "米"
                        report.error("range_overlap", oid, f"动到 {value:.3g} {unit} 时穿过 {other}", other=other, value=value)
                        static = [s for s in static if s != other]
        finally:
            obj.matrix_basis = basis
            bpy.context.view_layer.update()

    # 8. 连续转动（spin）和摆动（oscillate）扫过的空间：扇叶不能碰网罩，摇头不能碰墙
    for oid, entry in present.items():
        ix = entry["interaction"]
        if ix["type"] != "toggle":
            continue
        for eff in ix.get("effects", []):
            prop = eff.get("property")
            if prop not in {"spin", "oscillate"}:
                continue
            target = bpy.data.objects.get(eff["target"])
            if target is None:
                continue
            if max(eff["values"]) <= 0:
                continue
            moving_objs = [target] + descendants(target)
            moving_names = {o.name for o in moving_objs}
            mover = Group(eff["target"], [o for o in moving_objs if is_visible_mesh(o)])
            if not mover.meshes:
                report.warn("motion", oid, f"{eff['target']} 下面没有可见网格，{prop} 转了也看不见")
                continue
            # 别的物体去掉跟着一起动的网格（同一个风扇头里，网罩不动、扇叶动）
            others = []
            for k, g in groups.items():
                if k in moving_names:
                    continue
                rest_meshes = [m for m in g.meshes if m.name not in moving_names]
                if not rest_meshes:
                    continue
                og = g if len(rest_meshes) == len(g.meshes) else Group(k, rest_meshes)
                if og is not g:
                    og.build(depsgraph)
                if og.bvh is not None:
                    others.append(og)
            if prop == "spin":
                samples = [i * 30 for i in range(12)]
            else:
                amp = max(eff["values"])
                samples = [-amp + 2 * amp * i / (opts["samples"] - 1) for i in range(opts["samples"])]
            axis = Vector(AXIS_VECTORS[eff["axis"]])
            basis = target.matrix_basis.copy()
            hit_names = set()
            try:
                for deg in samples:
                    target.matrix_basis = basis @ Matrix.Rotation(math.radians(deg), 4, axis)
                    bpy.context.view_layer.update()
                    mover.build(bpy.context.evaluated_depsgraph_get())
                    for og in others:
                        if og.oid in hit_names or not bbox_overlap(mover.box, og.box):
                            continue
                        if mover.bvh.overlap(og.bvh):
                            hit_names.add(og.oid)
                            what = "转" if prop == "spin" else "摆"
                            report.error(
                                "motion_overlap", oid,
                                f"{eff['target']} {what}到 {deg:.0f} 度时穿过 {og.oid}"
                                + ("（同一个物体里不动的部分，比如网罩或轴，留 0.5 毫米以上间隙）" if og.oid == owner_of(target, manifest_ids) else ""),
                                other=og.oid, value=deg,
                            )
            finally:
                target.matrix_basis = basis
                bpy.context.view_layer.update()

    result = {
        "manifest": os.path.abspath(opts["manifest"]),
        "blend": bpy.data.filepath,
        "objects": len(objects),
        "triangles": tris,
        "errors": len(report.errors),
        "warnings": len(report.items) - len(report.errors),
        "items": report.items,
    }
    if opts["report"]:
        os.makedirs(os.path.dirname(os.path.abspath(opts["report"])), exist_ok=True)
        with open(opts["report"], "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

    for item in report.items:
        tag = "错误" if item["level"] == "error" else "警告"
        print(f"{tag}[{item['kind']}] {item['object'] or '-'}: {item['message']}")
    status = "未通过" if report.errors else "通过"
    print(f"{status}：{result['errors']} 个错误，{result['warnings']} 个警告，三角面 {tris}/{limit}")
    finish(1 if report.errors else 0)


main()
