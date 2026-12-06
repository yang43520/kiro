"""按示例清单搭一个灰模书桌场景，用来试跑整条流程。只有盒子，没有材质和细节。

用法：
  blender -b --python build_example_scene.py -- out/scene.blend assets/manifest.example.json
"""
import json
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import finish, script_args  # noqa: E402

args = script_args()
if len(args) < 2:
    print(__doc__)
    finish(2)
out_path, manifest_path = os.path.abspath(args[0]), args[1]
with open(manifest_path, encoding="utf-8") as f:
    MANIFEST = {o["id"] for o in json.load(f)["objects"]}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.view_settings.view_transform = "AgX"


def box(name, lo, hi, parent=None, origin=None):
    """建一个盒子，原点放在 origin（默认中心），挂到 parent 下面且保持世界位置。"""
    lo, hi = Vector(lo), Vector(hi)
    origin = Vector(origin) if origin is not None else (lo + hi) / 2
    me = bpy.data.meshes.new(name)
    a, b = lo - origin, hi - origin
    v = [(x, y, z) for x in (a.x, b.x) for y in (a.y, b.y) for z in (a.z, b.z)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me.from_pydata(v, [], f)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.location = origin
    bpy.context.view_layer.update()
    if parent is not None:
        ob.parent = parent
        ob.matrix_parent_inverse = parent.matrix_world.inverted()
        bpy.context.view_layer.update()
    return ob


def col(owner):
    """给物体建包围盒碰撞体 <id>_col，包住它自己和不在清单里的子网格。"""
    bpy.context.view_layer.update()
    parts = [owner] + [c for c in owner.children_recursive if c.type == "MESH" and c.name not in MANIFEST]
    ws = [p.matrix_world @ Vector(c) for p in parts for c in p.bound_box]
    lo = Vector((min(w.x for w in ws), min(w.y for w in ws), min(w.z for w in ws)))
    hi = Vector((max(w.x for w in ws), max(w.y for w in ws), max(w.z for w in ws)))
    c = box(owner.name + "_col", lo, hi, parent=owner)
    c.display_type = "WIRE"
    c.hide_render = True
    return c


floor = box("room_floor", (-2, -2, -0.02), (2, 2, 0)); col(floor)
wall = box("room_wall", (-2, 0.95, 0), (2, 1.05, 2.6)); col(wall)
frame = box("window_frame", (-0.5, 0.925, 1.0), (0.5, 0.945, 2.0), parent=wall)
sash = box("window_sash", (-0.48, 0.90, 1.02), (0.48, 0.92, 1.98), parent=frame, origin=(-0.48, 0.91, 1.5)); col(sash)

desk = box("desk", (-0.6, -0.3, 0.72), (0.6, 0.3, 0.75))
for i, (x, y) in enumerate([(-0.57, -0.27), (0.57, -0.27), (-0.57, 0.27), (0.57, 0.27)]):
    box(f"desk_leg_{i}", (x - 0.025, y - 0.025, 0.0005), (x + 0.025, y + 0.025, 0.7199), parent=desk)
box("desk_drawer_shelf", (-0.54, -0.3, 0.56), (0.54, 0.28, 0.575), parent=desk)
col(desk)
dl = box("desk_drawer_l", (-0.5, -0.3, 0.577), (-0.05, 0.25, 0.718), parent=desk); col(dl)
dr = box("desk_drawer_r", (0.05, -0.3, 0.577), (0.5, 0.25, 0.718), parent=desk); col(dr)

lamp = box("desk_lamp", (0.32, 0.02, 0.7505), (0.48, 0.18, 0.77)); col(lamp)
arm = box("desk_lamp_arm", (0.395, 0.095, 0.776), (0.405, 0.105, 1.09), parent=lamp, origin=(0.4, 0.1, 0.785))
bulb = box("desk_lamp_bulb", (0.39, 0.09, 1.10), (0.41, 0.11, 1.12), parent=arm); col(arm)
bulb_mat = bpy.data.materials.new("lamp_bulb")
if bpy.app.version < (5, 0, 0):
    bulb_mat.use_nodes = True  # 5.0 起材质默认就用节点
bsdf = bulb_mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Emission Color"].default_value = (1.0, 0.75, 0.45, 1.0)
bsdf.inputs["Emission Strength"].default_value = 5.0
bulb.data.materials.append(bulb_mat)
ld = bpy.data.lights.new("desk_lamp_light", "POINT")
ld.energy = 8
ld.color = (1.0, 0.8, 0.55)
lo = bpy.data.objects.new("desk_lamp_light", ld)
scene.collection.objects.link(lo)
lo.location = (0.4, 0.1, 1.09)
lo.parent = arm
lo.matrix_parent_inverse = arm.matrix_world.inverted()

mug = box("mug", (-0.25, -0.15, 0.7505), (-0.15, -0.05, 0.85)); col(mug)
book = box("book_red", (-0.1, 0.0, 0.7505), (0.1, 0.25, 0.7905)); col(book)
nb = box("notebook", (0.1, -0.25, 0.7505), (0.26, -0.1, 0.7565)); col(nb)
cover = box("notebook_cover", (0.1, -0.25, 0.757), (0.26, -0.1, 0.760), parent=nb, origin=(0.1, -0.175, 0.7585)); col(cover)
radio = box("radio", (-0.55, 0.05, 0.7505), (-0.35, 0.25, 0.95)); col(radio)
box("radio_knob", (-0.47, 0.03, 0.83), (-0.43, 0.0495, 0.87), parent=radio, origin=(-0.45, 0.04, 0.85))
chair = box("chair", (-0.22, -0.85, 0.42), (0.22, -0.45, 0.45))
for i, (x, y) in enumerate([(-0.2, -0.83), (0.2, -0.83), (-0.2, -0.47), (0.2, -0.47)]):
    box(f"chair_leg_{i}", (x - 0.015, y - 0.015, 0.0005), (x + 0.015, y + 0.015, 0.4199), parent=chair)
col(chair)

# 黄昏斜阳从左后方进来（不在清单里的灯光和相机不算可见网格）
sun_data = bpy.data.lights.new("sun_dusk", "SUN")
sun_data.energy = 2
sun_data.color = (1.0, 0.7, 0.45)
sun = bpy.data.objects.new("sun_dusk", sun_data)
scene.collection.objects.link(sun)
sun.rotation_euler = (1.1, 0.0, 2.6)

cam_data = bpy.data.cameras.new("cam_main")
cam_data.lens = 35
cam = bpy.data.objects.new("cam_main", cam_data)
scene.collection.objects.link(cam)
cam.location = (1.4, -1.8, 1.45)
direction = Vector((0, 0, 0.8)) - cam.location
cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
scene.camera = cam

os.makedirs(os.path.dirname(out_path), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=out_path)
print(f"已保存 {out_path}")
finish(0)
