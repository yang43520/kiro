"""用 Cycles 给不动的物体烘光照贴图，给 three.js 的 lightMap 用。

用法：
  blender -b scene.blend --python bake_lightmaps.py -- scene.manifest.json web/public/lightmaps \\
      [--size 1024] [--samples 256] [--margin 4] [--gpu] [--open] [--keep-closed id1,id2] [--save]

烘什么（和网页的分工）：
  - 网页里太阳直射是实时方向光（有阴影，会跟着窗扇、抽屉动），所以贴图里**不含太阳直射**。
  - 贴图 = 天光（世界环境）的直接加间接 + 太阳光的反弹。分两次烘再相加：
      A：只开世界环境，关掉所有灯，烘 Diffuse 的 Direct + Indirect
      B：只开太阳（SUN 类型的灯），世界环境调黑，烘 Diffuse 的 Indirect
  - 能开关的灯（台灯、日光灯、电视）不进贴图，网页里是实时光；烘的时候所有材质的自发光临时关掉，
    否则按"打开时的亮度"设的灯泡、屏幕会把光烘进桌面。
  - 结果乘 π 存成 HDR：three.js 的 lightMap 是辐照度，Cycles 的 Diffuse 烘焙是白色漫反射面的出射亮度。

烘谁：
  - 清单里 inspect 类型、且自己和所有祖先都不会动的物体，以及它们下面不在清单里的子网格。
  - 会动的（hinge、slide、rotate、button、pickup、push）和它们的子物体不烘，网页里用光照探针照亮。
  - 碰撞体 <id>_col 不烘。

--open：烘之前把所有 hinge、slide 摆到离静止位置最远的一端（柜门全开、抽屉全拉出），烘完放回。
  柜子、抽屉的内壁是柜体的一部分，属于静物要烘；关着门烘，里面是全黑的，网页里一开门就露馅。
  门、抽屉本身会动，不烘，网页里由光照探针照亮，所以开着烘不会让门板多出不该有的光。
--keep-closed：配合 --open，这几个 id 保持关着（比如通向室外的门，开着烘会把外面的阳光烘进来）。

每个网格加一套叫 lightmap 的 UV（第二套，导出成 TEXCOORD_1），没有第一套 UV 的先补一套。
输出 <目录>/<网格名>.hdr 和 lightmaps.json（{"maps": {网格名: 文件名}}）。
加 --save 会把新 UV 和材质存回 .blend，导出 GLB 前要存，否则 GLB 里没有第二套 UV。
"""
import json
import math
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mathutils import Matrix, Vector  # noqa: E402

from _common import AXIS_VECTORS, finish, is_visible_mesh, load_manifest, owner_of, script_args  # noqa: E402

MOVING = {"hinge", "slide", "rotate", "button", "pickup", "push"}


def parse():
    args = script_args()
    if len(args) < 2:
        print(__doc__)
        finish(2)
    opts = {"size": 1024, "samples": 256, "margin": 4, "save": "--save" in args, "gpu": "--gpu" in args, "open": "--open" in args, "keep_closed": set()}
    pos, i = [], 0
    while i < len(args):
        a = args[i]
        if a == "--keep-closed":
            opts["keep_closed"] = {s.strip() for s in args[i + 1].split(",") if s.strip()}
            i += 2
            continue
        if a in ("--size", "--samples", "--margin"):
            opts[a[2:]] = int(args[i + 1])
            i += 2
            continue
        if not a.startswith("--"):
            pos.append(a)
        i += 1
    opts["manifest"], opts["out"] = pos[0], os.path.abspath(pos[1])
    return opts


def static_meshes(objects):
    ids = set(objects)

    def moves(name):
        cur = bpy.data.objects.get(name)
        while cur is not None:
            if cur.name in objects and objects[cur.name]["interaction"]["type"] in MOVING:
                return True
            cur = cur.parent
        return False

    out = []
    for obj in bpy.data.objects:
        if not is_visible_mesh(obj):
            continue
        owner = owner_of(obj, ids)
        if owner is None or moves(obj.name):
            continue
        out.append(obj)
    return out


def ensure_uvs(obj, margin):
    me = obj.data
    if len(me.uv_layers) == 0:
        me.uv_layers.new(name="UVMap")
        unwrap(obj, "UVMap", smart=True, margin=margin)
    if "lightmap" not in me.uv_layers:
        me.uv_layers.new(name="lightmap")
        unwrap(obj, "lightmap", smart=False, margin=margin)
    # 第一套 UV 照旧用来渲染贴图，第二套 lightmap 设成烘焙目标（烘焙写进"活动"的那套）
    me.uv_layers[0].active_render = True
    me.uv_layers.active = me.uv_layers["lightmap"]


def unwrap(obj, layer, smart, margin):
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    obj.data.uv_layers.active = obj.data.uv_layers[layer]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    if smart:
        bpy.ops.uv.smart_project(island_margin=0.02)
    else:
        # 光照贴图要每个面都有自己的位置，不能重叠
        bpy.ops.uv.lightmap_pack(PREF_CONTEXT="ALL_FACES", PREF_MARGIN_DIV=max(0.05, margin * 0.1))
    bpy.ops.object.mode_set(mode="OBJECT")


def ensure_material(obj):
    if not obj.data.materials:
        mat = bpy.data.materials.new(f"{obj.name}_mat")
        obj.data.materials.append(mat)
    for slot in obj.material_slots:
        if slot.material is None:
            slot.material = bpy.data.materials.new(f"{obj.name}_mat")


def set_target(obj, image):
    """在这个物体的每个材质里放一个选中的图像节点，烘焙就写进它。"""
    for slot in obj.material_slots:
        mat = slot.material
        if mat.node_tree is None and bpy.app.version < (5, 0, 0):
            mat.use_nodes = True
        nodes = mat.node_tree.nodes
        node = nodes.get("__lightmap_target") or nodes.new("ShaderNodeTexImage")
        node.name = "__lightmap_target"
        node.label = "lightmap bake target（不接线，网页不用）"
        node.image = image
        for n in nodes:
            n.select = False
        node.select = True
        nodes.active = node


def open_all(objects, keep_closed=()):
    """把 hinge、slide 摆到最远的一端，返回恢复用的列表。"""
    saved = []
    for oid, entry in objects.items():
        if oid in keep_closed:
            continue
        ix = entry["interaction"]
        obj = bpy.data.objects.get(oid)
        if obj is None or ix["type"] not in {"hinge", "slide"}:
            continue
        lo, hi = ix["range_deg"] if ix["type"] == "hinge" else ix["range_m"]
        rest = ix.get("rest_deg" if ix["type"] == "hinge" else "rest_m", 0)
        far = hi if abs(hi - rest) >= abs(lo - rest) else lo
        axis = Vector(AXIS_VECTORS[ix["axis"]])
        delta = Matrix.Rotation(math.radians(far - rest), 4, axis) if ix["type"] == "hinge" else Matrix.Translation(axis * (far - rest))
        saved.append((obj, obj.matrix_basis.copy()))
        obj.matrix_basis = obj.matrix_basis @ delta
    bpy.context.view_layer.update()
    return saved


def mute_emission():
    """把所有材质的自发光临时调成 0，返回恢复用的列表。"""
    saved = []
    for mat in bpy.data.materials:
        if not mat.node_tree:
            continue
        for node in mat.node_tree.nodes:
            key = "Emission Strength" if node.type == "BSDF_PRINCIPLED" else ("Strength" if node.type == "EMISSION" else None)
            if key and key in node.inputs:
                saved.append((node.inputs[key], node.inputs[key].default_value))
                node.inputs[key].default_value = 0.0
    return saved


def bake(obj, pass_filter):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.bake(type="DIFFUSE", pass_filter=pass_filter, margin=4, use_clear=True, target="IMAGE_TEXTURES")


def main():
    opts = parse()
    _, objects = load_manifest(opts["manifest"])
    os.makedirs(opts["out"], exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU" if opts["gpu"] else "CPU"
    scene.cycles.samples = opts["samples"]
    scene.render.bake.margin = opts["margin"]

    meshes = static_meshes(objects)
    if not meshes:
        print("没有要烘的静物")
        finish(1)
        return

    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    if world.node_tree is None and bpy.app.version < (5, 0, 0):
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background") if world.node_tree else None
    world_strength = bg.inputs["Strength"].default_value if bg else None
    lights = [o for o in bpy.data.objects if o.type == "LIGHT"]
    saved = {o.name: o.hide_render for o in lights}
    suns = [o for o in lights if o.data.type == "SUN" and not o.hide_render]

    maps = {}
    posed = open_all(objects, opts["keep_closed"]) if opts["open"] else []
    emission = mute_emission()
    try:
        for i, obj in enumerate(meshes):
            ensure_material(obj)
            ensure_uvs(obj, opts["margin"])
            size = opts["size"]
            img_a = bpy.data.images.new(f"{obj.name}_lmA", size, size, float_buffer=True, alpha=False)
            img_b = bpy.data.images.new(f"{obj.name}_lmB", size, size, float_buffer=True, alpha=False)

            # A：天光的直接加间接
            for o in lights:
                o.hide_render = True
            if bg is not None:
                bg.inputs["Strength"].default_value = world_strength
            set_target(obj, img_a)
            bake(obj, {"DIRECT", "INDIRECT"})

            # B：太阳的反弹
            if suns:
                for o in suns:
                    o.hide_render = False
                if bg is not None:
                    bg.inputs["Strength"].default_value = 0.0
                set_target(obj, img_b)
                bake(obj, {"INDIRECT"})

            a = np.empty(size * size * 4, dtype=np.float32)
            img_a.pixels.foreach_get(a)
            b = np.zeros_like(a)
            if suns:
                img_b.pixels.foreach_get(b)
            px = (a + b) * math.pi
            px[3::4] = 1.0
            out = bpy.data.images.new(f"{obj.name}_lm", size, size, float_buffer=True, alpha=False)
            out.pixels.foreach_set(px)
            fname = f"{obj.name}.hdr"
            out.filepath_raw = os.path.join(opts["out"], fname)
            out.file_format = "HDR"
            out.save()
            maps[obj.name] = fname
            for img in (img_a, img_b):
                bpy.data.images.remove(img)
            print(f"[{i + 1}/{len(meshes)}] {obj.name} -> {fname}")
    finally:
        for obj, basis in posed:
            obj.matrix_basis = basis
        bpy.context.view_layer.update()
        for sock, value in emission:
            sock.default_value = value
        for o in lights:
            o.hide_render = saved[o.name]
        if bg is not None and world_strength is not None:
            bg.inputs["Strength"].default_value = world_strength

    with open(os.path.join(opts["out"], "lightmaps.json"), "w", encoding="utf-8") as f:
        json.dump({"maps": maps, "size": opts["size"], "samples": opts["samples"],
                   "note": "天光直接+间接，加太阳反弹，乘过 π；不含太阳直射和能开关的灯"}, f, ensure_ascii=False, indent=2)
    print(f"烘了 {len(maps)} 个网格，写入 {opts['out']}")
    if opts["save"]:
        bpy.ops.wm.save_mainfile()
        print(f"已保存 {bpy.data.filepath}（含第二套 UV）")
    finish(0)


main()
