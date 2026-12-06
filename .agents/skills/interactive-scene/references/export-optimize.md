# 导出和压缩

## 一、导出

用 `scripts/blender/export_glb.py`，不要手动在导出面板里点，设置才不会每次不一样：

```
blender -b blender/scene.blend --python scripts/blender/export_glb.py -- web/public/scene.raw.glb
```

脚本固定的设置：

| 设置 | 值 | 为什么 |
|---|---|---|
| 格式 | GLB | 一个文件，加载简单 |
| Custom Properties（`export_extras`） | 开 | 清单写进的 `ix` 属性要带到网页 |
| Apply Modifiers（`export_apply`） | 开 | 倒角修改器、加权法线等烘进网格 |
| +Y Up | 开 | glTF 标准；Blender 的 (x, y, z) 变成 (x, z, -y)，模板会换算清单里的轴 |
| Punctual Lights、Cameras | 开 | 灯光和 `cam_main` 带到网页 |
| Lighting Mode | Unitless（`COMPAT`） | 太阳 3 W/m² 导出成 3，和 three.js 环境光量级一致。Standard 会导出成 2049 勒克斯，实测示例整个画面过曝成白色 |
| Tangents | 开 | 法线贴图在网页里方向正确 |
| 只导出可见物体 | 关 | 碰撞体 `<id>_col` 要一起导出，网页里再隐藏 |
| Draco | 关 | 统一交给 gltf-transform |

导出前确认：所有清单物体都跑过 `apply_manifest.py`，`check_scene.py` 没有错误；要用光照贴图的，先跑 `bake_lightmaps.py --save`，第二套 UV 存进 .blend 以后再导出。

## 二、压缩

用 `scripts/web/optimize.sh`：

```
scripts/web/optimize.sh web/public/scene.raw.glb web/public/scene.glb webp 4096
```

**不要直接用 `gltf-transform optimize` 的默认设置。** 默认会合并网格（join）、拍平层级（flatten）、做实例化（instance）、合并材质（palette）、简化网格（simplify）。实测示例场景用默认设置压缩后，16 个清单物体全没了，变成一整块网格。脚本把这些全部关掉，只做去重、清理、焊接、meshopt 压缩和贴图压缩。

贴图格式：

- `webp`：不用装别的，文件小，但上传到显卡后还是未压缩的 RGBA，显存占用大。
- `ktx2`：显存占用小很多，适合贴图多的写实场景，要先装 KTX-Software（命令行工具 `toktx`）。贴图预算紧时用它。

脚本还加了 `--prune-attributes false`：光照贴图用的第二套 UV（TEXCOORD_1）没有被任何材质引用，默认会被当成没用的属性删掉。

压缩时的量化会把"有子物体的节点"的网格挪到一个没名字的子节点上，名字和 `userData.ix` 还在原来的节点上。模板和检查脚本都处理了这种情况，自己写代码按名字找网格时要记得往下找一层。

压缩后跑 `node scripts/web/check_glb.mjs web/public/scene.glb scene.manifest.json --lightmaps web/public/lightmaps/lightmaps.json`，确认每个清单物体都还在、都带 `ix` 数据、预算没超、烘焙的网格都有第二套 UV。

## 三、贴图尺寸

- near 层的主体 2K–4K，mid 层 1K–2K，far 层 512–1K（见 `blender-modeling.md`）。
- 贴图边长用 2 的幂（512、1024、2048、4096），超过 4096 的 `check_glb.mjs` 会警告。
- 一张贴图只给一个物体用时，UV 要铺满，别留大片空白。
