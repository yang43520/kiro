"""Blender 脚本共用的小工具：读参数、读清单、算物体归属。"""
import json
import sys

import bpy

AXIS_VECTORS = {
    "x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1),
    "-x": (-1, 0, 0), "-y": (0, -1, 0), "-z": (0, 0, -1),
}


def script_args():
    """返回 Blender 命令行里 `--` 后面的参数。"""
    if "--" in sys.argv:
        return sys.argv[sys.argv.index("--") + 1:]
    return []


def load_manifest(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    objects = {o["id"]: o for o in data.get("objects", [])}
    return data, objects


def is_collider(obj):
    return obj.name.endswith("_col")


def is_visible_mesh(obj):
    if obj.type != "MESH" or is_collider(obj) or obj.hide_viewport or obj.hide_render:
        return False
    try:
        return not obj.hide_get()
    except RuntimeError:
        # 不在当前视图层里的物体
        return False


def owner_of(obj, manifest_ids):
    """沿父级往上找，返回第一个在清单里的物体名；找不到返回 None。"""
    cur = obj
    while cur is not None:
        if cur.name in manifest_ids:
            return cur.name
        cur = cur.parent
    return None


def descendants(obj):
    out = []
    stack = list(obj.children)
    while stack:
        cur = stack.pop()
        out.append(cur)
        stack.extend(cur.children)
    return out


def finish(code):
    """后台模式下用退出码告诉调用方结果。"""
    sys.stdout.flush()
    if bpy.app.background:
        sys.exit(code)
