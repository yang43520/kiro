#!/usr/bin/env python3
"""在本机用 Blender 把示例从头跑一遍：灰模 → 写清单 → 检查 → 导出 → 压缩 → 核对 → 网页验收。

用法（在 skill 目录 .agents/skills/interactive-scene 下运行）：
  python scripts/run_example.py [--blender Blender路径] [--out 输出目录] [--skip-web] [--no-verify] [--serve]

  --blender    Blender 可执行文件。不写时依次找环境变量 BLENDER、PATH、常见安装位置
  --out        输出目录，默认 ./example-run（已经在 .gitignore 里）
  --skip-web   只跑 Blender 部分，不需要 Node.js
  --no-verify  不跑浏览器验收（不需要装 Playwright 的 Chromium）
  --serve      跑完以后开着本地网页服务器，浏览器打开就能点
  --no-bake    不烘光照贴图（烘焙用 CPU 跑，低质量设置也要一两分钟）
  --verify-quality low|high|ultra  浏览器验收用哪档画质，默认 low（有显卡的机器可以用 high 或 ultra）

只依赖 Python 标准库，Windows、macOS、Linux 都能用。
"""
import argparse
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
MANIFEST = os.path.join(SKILL, "assets", "manifest.example.json")
WEB_TOOLS = os.path.join(HERE, "web")


def find_blender(given):
    if given:
        return given
    if os.environ.get("BLENDER"):
        return os.environ["BLENDER"]
    found = shutil.which("blender")
    if found:
        return found
    candidates = (
        glob.glob("/Applications/Blender*.app/Contents/MacOS/Blender")
        + glob.glob(os.path.expanduser("~/Applications/Blender*.app/Contents/MacOS/Blender"))
        + glob.glob(r"C:\Program Files\Blender Foundation\Blender*\blender.exe")
        + glob.glob("/opt/blender*/blender")
        + glob.glob("/snap/bin/blender")
    )
    candidates.sort(reverse=True)  # 版本号大的在前
    return candidates[0] if candidates else None


def step(title):
    print(f"\n=== {title} ===", flush=True)


def run(cmd, cwd=None, allow_fail=False):
    print("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd), flush=True)
    code = subprocess.call(cmd, cwd=cwd)
    if code != 0 and not allow_fail:
        print(f"\n失败（退出码 {code}），后面的步骤没有跑。")
        sys.exit(code)
    return code


def blender(exe, script, args, blend=None):
    cmd = [exe, "-b"]
    if blend:
        cmd.append(blend)
    cmd += ["--factory-startup", "--python-exit-code", "1", "--python", os.path.join(HERE, "blender", script), "--"] + args
    return cmd


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--blender")
    ap.add_argument("--out", default=os.path.join(SKILL, "example-run"))
    ap.add_argument("--skip-web", action="store_true")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--no-bake", action="store_true")
    ap.add_argument("--verify-quality", default="low", choices=["low", "high", "ultra"])
    opts = ap.parse_args()

    exe = find_blender(opts.blender)
    if not exe:
        print("找不到 Blender。用 --blender 写完整路径，例如：")
        print('  macOS:   --blender /Applications/Blender.app/Contents/MacOS/Blender')
        print(r'  Windows: --blender "C:\Program Files\Blender Foundation\Blender 5.0\blender.exe"')
        sys.exit(2)

    out = os.path.abspath(opts.out)
    blend = os.path.join(out, "blender", "scene.blend")
    web = os.path.join(out, "web")
    reports = os.path.join(out, "reports")
    raw_glb = os.path.join(web, "public", "scene.raw.glb")
    glb = os.path.join(web, "public", "scene.glb")
    os.makedirs(reports, exist_ok=True)

    step("0. Blender 版本")
    run([exe, "-b", "--factory-startup", "--version"])

    step("1. 校验清单")
    run([sys.executable, os.path.join(HERE, "validate_manifest.py"), MANIFEST])

    step("2. 搭灰模")
    run(blender(exe, "build_example_scene.py", [blend, MANIFEST]))

    step("3. 把清单写进自定义属性")
    run(blender(exe, "apply_manifest.py", [MANIFEST, "--save"], blend))

    step("4. 检查场景（穿模、悬空、碰撞体、活动范围）")
    run(blender(exe, "check_scene.py", [MANIFEST, "--report", os.path.join(reports, "check_scene.json")], blend))

    lightmaps = os.path.join(web, "public", "lightmaps")
    if not opts.no_bake:
        step("4b. 烘光照贴图（示例用低质量：256 像素、32 采样）")
        run(blender(exe, "bake_lightmaps.py", [MANIFEST, lightmaps, "--size", "256", "--samples", "32", "--save"], blend))

    step("5. 导出 GLB")
    run(blender(exe, "export_glb.py", [raw_glb], blend))

    if opts.skip_web:
        print(f"\nBlender 部分全部通过。结果在 {out}")
        return

    node = shutil.which("node")
    npm = shutil.which("npm")
    if not node or not npm:
        print("\n没找到 Node.js（需要 20 以上）。装好后重跑，或者加 --skip-web 只跑 Blender 部分。")
        sys.exit(2)

    step("6. 安装网页工具依赖（只在第一次）")
    if not os.path.isdir(os.path.join(WEB_TOOLS, "node_modules", "@gltf-transform")):
        run([npm, "install"], cwd=WEB_TOOLS)
    else:
        print("已经装过，跳过")

    step("7. 压缩（保住交互结构）")
    cli = os.path.join(WEB_TOOLS, "node_modules", "@gltf-transform", "cli", "bin", "cli.js")
    run([node, cli, "optimize", raw_glb, glb,
         "--join", "false", "--flatten", "false", "--instance", "false", "--palette", "false",
         "--simplify", "false", "--prune-attributes", "false", "--compress", "meshopt", "--texture-compress", "webp", "--texture-size", "4096"])

    step("8. 核对 GLB 和清单")
    lm_args = [] if opts.no_bake else ["--lightmaps", os.path.join(lightmaps, "lightmaps.json")]
    run([node, os.path.join(WEB_TOOLS, "check_glb.mjs"), glb, MANIFEST, "--report", os.path.join(reports, "check_glb.json")] + lm_args)

    step("9. 复制网页模板")
    template = os.path.join(SKILL, "assets", "web-template")
    shutil.copytree(template, web, dirs_exist_ok=True)
    shutil.copy(MANIFEST, os.path.join(web, "public", "scene.manifest.json"))
    # 示例的真实感设置：光柱和浮尘罩住书桌，杯口冒热气（three.js 坐标，Y 朝上）
    overrides = {"realism": {
        "quality": "high",
        "lightmaps": {"manifest": None if opts.no_bake else "./public/lightmaps/lightmaps.json"},
        "sunVolume": {"enabled": True, "center": [0, 1.0, 0], "size": [1.4, 0.6, 1.0], "density": 0.05, "steps": 12},
        "dust": {"enabled": True, "center": [0, 1.0, 0], "size": [1.4, 0.6, 1.0], "count": 300},
        "emitters": [{"attach": "mug", "offset": [0, 0.05, 0], "count": 24, "height": 0.15, "spread": 0.015,
                      "sizeRange": [0.02, 0.07], "speed": 0.25, "opacity": 0.12, "softDistance": 0.05, "color": [1, 1, 1]}],
    }}
    with open(os.path.join(web, "public", "scene.config.json"), "w", encoding="utf-8") as f:
        json.dump(overrides, f, ensure_ascii=False, indent=2)
    print(f"网页在 {web}")

    server = None
    port = free_port()
    if not opts.no_verify or opts.serve:
        server = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                                  cwd=web, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
    url = f"http://127.0.0.1:{port}/"

    try:
        if not opts.no_verify:
            step("10. 浏览器验收（逐个触发交互并截图）")
            check = "require('fs').accessSync(require('playwright').chromium.executablePath())"
            chromium_ok = run([node, "-e", check], cwd=WEB_TOOLS, allow_fail=True) == 0
            if not chromium_ok:
                print("先装 Playwright 的浏览器：")
                run([node, os.path.join(WEB_TOOLS, "node_modules", "playwright", "cli.js"), "install", "chromium"], cwd=WEB_TOOLS)
            # 交互验收用 low 档跑得快；画面效果看 --serve 打开的页面（默认 high 档）
            code = run([node, os.path.join(WEB_TOOLS, "verify_page.mjs"), url, MANIFEST, os.path.join(reports, "web"),
                        "--quality", opts.verify_quality], allow_fail=True)
            report_path = os.path.join(reports, "web", "verify.json")
            if os.path.exists(report_path):
                with open(report_path, encoding="utf-8") as f:
                    r = json.load(f)
                print(f"渲染器：{r.get('renderer')}")
                print(f"静置帧率：{(r.get('idle_stats') or {}).get('fps')}")
            if code != 0:
                sys.exit(code)

        print(f"\n全部通过。报告和截图在 {reports}")
        if opts.serve:
            print(f"\n网页开着：{url}  （Ctrl+C 结束）")
            server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if server:
            server.terminate()


if __name__ == "__main__":
    main()
