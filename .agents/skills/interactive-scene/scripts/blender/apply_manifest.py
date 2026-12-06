"""把交互清单写进 Blender 物体的自定义属性。

用法：
  blender -b scene.blend --python apply_manifest.py -- scene.manifest.json [--save]

每个清单物体写两个属性：
  ix       整条清单记录的 JSON 字符串（导出到 glTF extras，网页里是 userData.ix）
  ix_type  交互类型，方便在 Blender 里一眼看出来
每个碰撞体 <id>_col 写：
  ix_collider_of  它属于哪个物体
  ix_collider     碰撞体类型
"""
import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import finish, load_manifest, owner_of, script_args  # noqa: E402


def main():
    args = script_args()
    if not args:
        print(__doc__)
        finish(2)
        return
    save = "--save" in args
    manifest_path = [a for a in args if not a.startswith("--")][0]
    _, objects = load_manifest(manifest_path)

    missing, parent_mismatch, written = [], [], 0
    for oid, entry in objects.items():
        obj = bpy.data.objects.get(oid)
        if obj is None:
            missing.append(oid)
            continue
        obj["ix"] = json.dumps(entry, ensure_ascii=False)
        obj["ix_type"] = entry["interaction"]["type"]
        written += 1

        want_parent = entry.get("parent")
        have_parent = owner_of(obj.parent, set(objects)) if obj.parent else None
        if want_parent != have_parent:
            parent_mismatch.append(f"{oid}: 清单 parent={want_parent}，Blender 里是 {have_parent}")

        col = bpy.data.objects.get(f"{oid}_col")
        if col is not None:
            col["ix_collider_of"] = oid
            col["ix_collider"] = entry["collider"]["type"]
            col.display_type = "WIRE"
            col.hide_render = True

    print(f"写入 {written} 个物体")
    for m in missing:
        print(f"错误：Blender 里没有物体 {m}")
    for p in parent_mismatch:
        print(f"错误：父级不一致 {p}")

    if save and not missing:
        bpy.ops.wm.save_mainfile()
        print(f"已保存 {bpy.data.filepath}")
    elif save:
        print("有缺失的物体，没有保存")

    finish(1 if (missing or parent_mismatch) else 0)


main()
