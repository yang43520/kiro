"""按固定设置导出 GLB，给 three.js 用。压缩交给 gltf-transform（见 references/export-optimize.md）。

用法：
  blender -b scene.blend --python export_glb.py -- out/scene.raw.glb

设置：
  - 导出自定义属性（extras），网页里是 userData.ix
  - 应用修改器（倒角修改器、加权法线等在导出时烘进网格）
  - +Y 朝上（Blender 的 x, y, z 变成 glTF 的 x, z, -y）
  - 导出灯光（KHR_lights_punctual）和相机。灯光用 Unitless 模式：太阳 3 W/m² 导出成 3，
    和 three.js 环境光的量级一致；Standard 模式会导出成 2049 勒克斯，不调曝光整个画面都是白的
  - 导出全部物体，包括隐藏的碰撞体 <id>_col，网页里再隐藏
  - 不在这里做 Draco 压缩，统一用 gltf-transform 处理
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import finish, script_args  # noqa: E402


def main():
    args = script_args()
    if not args:
        print(__doc__)
        finish(2)
        return
    out = os.path.abspath(args[0])
    os.makedirs(os.path.dirname(out), exist_ok=True)

    # 碰撞体在 Blender 里可能关了渲染，导出前临时打开，保证它们进 GLB
    hidden = [o for o in bpy.data.objects if o.name.endswith("_col") and o.hide_render]
    for o in hidden:
        o.hide_render = False
    try:
        bpy.ops.export_scene.gltf(
            filepath=out,
            export_format="GLB",
            export_extras=True,
            export_apply=True,
            export_yup=True,
            export_lights=True,
            export_cameras=True,
            export_import_convert_lighting_mode="COMPAT",
            export_tangents=True,
            export_attributes=True,
            use_visible=False,
            export_draco_mesh_compression_enable=False,
        )
    finally:
        for o in hidden:
            o.hide_render = True

    size = os.path.getsize(out) / (1024 * 1024)
    print(f"已导出 {out}（{size:.1f} MB）")
    finish(0)


main()
