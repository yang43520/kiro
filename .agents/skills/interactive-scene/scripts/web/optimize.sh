#!/usr/bin/env bash
# 压缩 GLB，同时保住交互需要的结构。
#
# 用法：scripts/web/optimize.sh in.glb out.glb [webp|ktx2] [贴图最大边长]
#
# gltf-transform optimize 默认会合并网格（join）、拍平层级（flatten）、做实例化（instance）、
# 合并材质成色板（palette）、简化网格（simplify）。这些都会把能单独动的物体并成一块，
# 或者改掉看得见的细节，所以全部关掉。只做：去重、清理、焊接、meshopt 压缩、贴图压缩。
# --prune-attributes false：光照贴图用的第二套 UV（TEXCOORD_1）没有被任何材质引用，默认会被删掉。
# 贴图 ktx2 需要先装 KTX-Software（toktx），没装就用 webp。
set -euo pipefail

if [ $# -lt 2 ]; then
  sed -n '2,9p' "$0"
  exit 2
fi
in="$1"
out="$2"
tex="${3:-webp}"
size="${4:-4096}"
here="$(cd "$(dirname "$0")" && pwd)"

"$here/node_modules/.bin/gltf-transform" optimize "$in" "$out" \
  --join false \
  --flatten false \
  --instance false \
  --palette false \
  --simplify false \
  --prune-attributes false \
  --compress meshopt \
  --texture-compress "$tex" \
  --texture-size "$size"
