"""Product stills rendered with Blender (Cycles), headless: out/renders/blender_<finish>_<view>.png.

    .venv/bin/python tools/render.py                    # black + white, three views each
    .venv/bin/python tools/render.py --finish black --views front --samples 64   # a quick check

What it does (the model's geometry is not touched)
  1. Builds the case and the stand with src/stand.py (build_display_case +
     build_stand) and takes every part in WORLD coordinates (to_world), as the
     viewer does: frame and back plate halves, board tray, board cover, the
     glass stack, the stand, the brass standoffs of the fitted board (tray ->
     board, board -> cover lid), the fitted board (params.BOARD; the
     TaishanPi 3M is the simplified model from tools/build_viewer.py) and its
     DSI / touch cables. The case feet are not fitted (the case stands).
  2. Exports one uncompressed GLB per part (build123d export_gltf; one named
     mesh each) to a temporary folder, with a scene.json: part -> material
     class, the screen's corners, cameras, materials, output paths.
  3. Draws the screen picture: drawDashboard() from tools/viewer_template.html
     (read only), run in headless Google Chrome through playwright with the
     clock fixed at 09:41, saved as a PNG.
  4. Runs Blender headless: blender -b -P tools/render_blender.py -- scene.json
     (Cycles, Metal GPU when there is one, else CPU; studio HDRI for light; a
     shadow-catcher floor; transparent film).
  5. Lays each frame over a plain vertical gradient (the camera never sees the
     HDRI) and writes the PNG. Render times go to out/renders/blender_times.json.

Needs: Blender (brew install --cask blender; or set BLENDER=/path/to/blender),
the Poly Haven HDRI "studio_small_08" (CC0) at HDRI below, kept OUTSIDE the repo.
"""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import numpy as np  # noqa: E402
from build123d import Compound, Solid, export_gltf  # noqa: E402

import boards as B  # noqa: E402
import build_viewer as V  # noqa: E402  (imported only: its helpers build the board model, the standoffs, the cables)
import params as P  # noqa: E402
import stand as S  # noqa: E402

OUT = ROOT / "out" / "renders"
SCENE_SCRIPT = Path(__file__).with_name("render_blender.py")
TEMPLATE = Path(__file__).with_name("viewer_template.html")
REF = Path.home() / "sbc-display-stand-ref"
# Poly Haven "Studio Small 08", 2k, CC0 (https://polyhaven.com/a/studio_small_08). Not in the repo.
HDRI = REF / "hdri" / "studio_small_08_2k.hdr"
# Rotation of the HDRI about Z for a camera at azimuth 0 (it turns with the camera). At 75 deg its
# brightest softbox is the key at front-left of the camera, two strips are rims behind the model, and
# the glass, seen square on, mirrors the dark part of the studio (no reflection band).
HDRI_ROTATION_DEG = 75.0
HDRI_STRENGTH = 1.0
BLENDER_CANDIDATES = ["/Applications/Blender.app/Contents/MacOS/Blender", "blender"]

SIZE = (2400, 1600)
SAMPLES = 256
LENS_MM = 50.0
FILL = 0.70  # the model's projected size / the frame (the larger of width and height)
LIN_DEFL, ANG_DEFL = 0.02, 0.15  # tessellation for the stills (mm, rad), finer than the viewer's

# Views: camera direction from the model's centre (world, Z up; the screen faces -Y and is tilted
# back by params.TILT_DEG), as azimuth from -Y towards +X and elevation above the horizon, degrees.
VIEWS = {
    "three_quarter": dict(az=-35.0, el=18.0),
    "front": dict(az=0.0, el=90.0 - P.TILT_DEG),  # square on to the glass
    "back": dict(az=180.0 - 30.0, el=22.0),
}
# Printed parts (frame, back plate, tray, cover, stand), one colour per finish: sRGB 0..1.
FINISHES = {
    "black": dict(petg=(0.10, 0.102, 0.108), background=("#eef0f3", "#c9cdd3")),
    "white": dict(petg=(0.86, 0.86, 0.845), background=("#e3e6ea", "#a9afb8")),
}
# Material classes for Blender's Principled BSDF: base colour (sRGB), metallic, roughness, coat.
# PETG matte with a light coat; brass metal; green PCB; the cover glass a dark mask with a soft
# gloss (rough enough that the studio's softboxes do not show as a hard band).
MATERIALS = {
    "petg": dict(color=None, metallic=0.0, roughness=0.5, coat=0.12, coat_roughness=0.25),
    "glass": dict(color=(0.006, 0.006, 0.008), metallic=0.0, roughness=0.16, coat=0.25, coat_roughness=0.12,
                  specular=0.35),
    "screen": dict(color=(0.0, 0.0, 0.0), metallic=0.0, roughness=0.16, coat=0.25, coat_roughness=0.12,
                   specular=0.35, emission=1.6),
    "brass": dict(color=(0.88, 0.70, 0.36), metallic=1.0, roughness=0.26, coat=0.0),
    "pcb": dict(color=(0.04, 0.30, 0.12), metallic=0.0, roughness=0.42, coat=0.35, coat_roughness=0.2),
}
for _cat, _m in V.CATS.items():  # everything else: the viewer's colours
    if _cat.startswith("petg") or _cat in MATERIALS:
        continue
    MATERIALS[_cat] = dict(color=_m["color"], metallic=_m["metalness"], roughness=max(0.2, _m["roughness"]),
                           coat=0.3 * _m.get("clearcoat", 0.0), coat_roughness=0.15)


def find_blender():
    for c in ([os.environ["BLENDER"]] if os.environ.get("BLENDER") else []) + BLENDER_CANDIDATES:
        exe = shutil.which(c) or (c if Path(c).is_file() else None)
        if exe:
            return exe
    raise SystemExit("Blender not found: brew install --cask blender, or set BLENDER=/path/to/blender")


# ---------------------------------------------------------------------------
# The assembly as parts in world coordinates (mm, Z up)
# ---------------------------------------------------------------------------
def assembly_parts():
    """[(id, material class, shape in world coords)], the screen corners (world mm) and a short description."""
    C = S.build_display_case()
    R = S.build_stand(C)
    L, W = C["layout"], R["to_world"]
    Mw = V.mat(W(Solid.make_box(1, 1, 1)).location)
    parts = []

    frame_l, frame_r, back_l, back_r = C["split"]
    for pid, shape in (("frame_left", frame_l), ("frame_right", frame_r),
                       (back_l.label, S.back_plate_to_assembly(back_l)),
                       (back_r.label, S.back_plate_to_assembly(back_r))):
        parts.append((pid, "petg", W(shape)))
    if C.get("tray") is not None:
        parts.append(("board_tray", "petg", W(C["tray"])))
    if C.get("cover") is not None:
        parts.append(("board_cover", "petg", W(C["cover"])))
    for d in C["dummy"]:
        parts.append((d.label, {"cover_glass": "glass", "touch_sensor": "sensor", "lcm": "lcm"}[d.label], W(d)))
    for pid, _, cat, shape, _ in V.display_extras(L):
        if pid != "display_active_area":  # the lit picture is drawn by Blender instead
            parts.append((pid, cat, W(shape)))
    pid, _, cat, shape, _ = V.touch_adapter(L)
    parts.append((pid, cat, W(shape)))
    parts.append(("stand", "petg", R["stand"]))

    # the fitted board, its standoffs and cables
    board = B.selected() if hasattr(B, "selected") else B.ALL_BOARDS[P.BOARD]
    D = V.bay_to_display(L)
    V.check_board_holes(L, board, D)
    own = [(x, y) for bb, x, y in L["board_holes"] if bb.name == board.name]
    pos = own or [(x, y) for bb, x, y in L["board_holes"] if bb.name == "bay"]
    so, _ = V.standoffs(L, pos)
    parts.append(("standoffs", "brass", W(so)))
    names = {"taishanpi_3m": (V.bi("泰山派 3M (RK3576)", "TaishanPi 3M (RK3576)"), "t3m"),
             "taishanpi_1m": (V.bi("泰山派 1M (RK3566)", "TaishanPi 1M (RK3566)"), "t1m")}
    if board.name in names:
        zh, prefix = names[board.name]
        got = V.lceda_board(board.name, zh, prefix)
        if got is None:
            ps = [(a, c, s) for a, _, c, s in V.placeholder_board(board, prefix, zh, V.bi("占位", "placeholder"))]
            how = "placeholder (boards.py outline + connector envelopes)"
        else:
            ps = [(a, c, s) for a, _, c, s, *_ in got[0]]
            how = f"simplified from the vendor PCB project ({got[1]['components']} component envelopes)"
        place = D * V.native_1m_to_bay() if board.name == "taishanpi_1m" else D
        parts += [(a, c, W(place * s)) for a, c, s in ps]
    else:
        ps = V.placeholder_board(board, board.name, V.bi(board.name, board.name), V.bi("占位", "placeholder"))
        parts += [(a, c, W(D * s)) for a, _, c, s in ps]
        how = "placeholder (boards.py outline + connector envelopes)"
    parts += [(pid, cat, W(s)) for pid, _, cat, s in V.board_cables(L, board)]

    # the display's active area, just in front of the cover glass (as the viewer's screen_quad)
    z = L["z_ledge"] + (P.ADHESIVE_T or 0.0) + P.COVER_T + 0.03
    x0, x1 = P.DISPLAY_AA_CX - P.DISPLAY_AA_W / 2, P.DISPLAY_AA_CX + P.DISPLAY_AA_W / 2
    y0, y1 = P.COVER_H / 2 - P.DISPLAY_AA_H / 2, P.COVER_H / 2 + P.DISPLAY_AA_H / 2
    corners = [list((Mw @ np.array([x, y, z, 1.0]))[:3]) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return parts, corners, f"{board.name}: {how}"


def export_parts(parts, folder):
    """One uncompressed GLB per part (metres, glTF Y up; Blender's importer turns it back to Z up)."""
    rows = []
    for i, (pid, cat, shape) in enumerate(parts):
        f = folder / f"{i:03d}_{re.sub(r'[^A-Za-z0-9_]', '_', pid)}.glb"
        shape.label = pid
        if not export_gltf(Compound(label=pid, children=[shape]), str(f), binary=True,
                           linear_deflection=LIN_DEFL, angular_deflection=ANG_DEFL):
            raise RuntimeError(f"{pid}: export_gltf failed")
        rows.append(dict(id=pid, cat=cat, file=str(f)))
    return rows


# ---------------------------------------------------------------------------
# The screen picture: the viewer's own drawDashboard(), run in headless Chrome
# ---------------------------------------------------------------------------
def dashboard_png(path):
    from playwright.sync_api import sync_playwright
    src = TEMPLATE.read_text(encoding="utf-8")
    m = re.search(r"^function drawDashboard\(cv\) \{.*?^\}$", src, re.S | re.M)
    i18n = re.search(r"^  window\.I18N = \{.*?^  \};$", src, re.S | re.M)  # the page's texts (dashboard words)
    if not m or not i18n:
        raise SystemExit("drawDashboard(cv) / window.I18N not found in tools/viewer_template.html")
    js = """(() => {
      const LANG = "zh";
      const M = {screen: {width: %f, height: %f}};
      const THREE = {CanvasTexture: function (cv) { this.image = cv; }, SRGBColorSpace: "srgb"};
      const renderer = {capabilities: {getMaxAnisotropy: () => 1}};
      const RealDate = globalThis.Date;
      const Date = class extends RealDate { constructor() { super(2026, 10, 30, 9, 41); } };
      %s
      const t = (key) => window.I18N[LANG][key];
      %s
      return drawDashboard().image.toDataURL("image/png");
    })()""" % (P.DISPLAY_AA_W, P.DISPLAY_AA_H, i18n.group(0), m.group(0))
    import base64
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.set_content("<!doctype html><meta charset=utf-8><body></body>")
        data = page.evaluate(js)
        browser.close()
    path.write_bytes(base64.b64decode(data.split(",", 1)[1]))
    return path


# ---------------------------------------------------------------------------
# Background
# ---------------------------------------------------------------------------
def over_gradient(rgba_path, out_path, top, bottom):
    """The transparent render (model + shadow-catcher shadows) over a vertical gradient -> RGB PNG."""
    from PIL import Image
    im = np.asarray(Image.open(rgba_path).convert("RGBA")).astype(np.float32) / 255.0
    h, w = im.shape[:2]
    a, b = (np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255.0 for c in (top, bottom))
    t = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None] ** 1.3
    bg = np.broadcast_to(a * (1 - t) + b * t, (h, w, 3))
    al = im[..., 3:4]
    rgb = im[..., :3] * al + bg * (1 - al)
    Image.fromarray(np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)).save(out_path, optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--finish", choices=[*FINISHES, "both"], default="both")
    ap.add_argument("--views", nargs="+", choices=list(VIEWS), default=list(VIEWS))
    ap.add_argument("--samples", type=int, default=SAMPLES)
    ap.add_argument("--size", type=int, nargs=2, default=SIZE, metavar=("W", "H"))
    ap.add_argument("--cpu", action="store_true", help="render on the CPU even when a Metal GPU is there")
    ap.add_argument("--keep", action="store_true", help="keep the temporary meshes / scene folder")
    args = ap.parse_args()
    if not HDRI.is_file():
        raise SystemExit(f"HDRI missing: {HDRI} (Poly Haven studio_small_08, 2k .hdr, CC0)")
    blender = find_blender()
    ver = subprocess.run([blender, "-b", "--version"], capture_output=True, text=True).stdout.split("\n")[0].strip()
    finishes = list(FINISHES) if args.finish == "both" else [args.finish]
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tmp = Path(tempfile.mkdtemp(prefix="sbc_render_"))
    try:
        print(f"[model] {ver}")
        parts, corners, board_note = assembly_parts()
        rows = export_parts(parts, tmp)
        print(f"  {len(rows)} parts -> {tmp} ({time.time() - t0:.0f} s); board {board_note}")
        pic = dashboard_png(tmp / "dashboard.png")
        print(f"  screen picture: {pic.name}")
        renders = [dict(finish=f, view=v, raw=str(tmp / f"raw_{f}_{v}.png"),
                        out=str(OUT / f"blender_{f}_{v}.png")) for f in finishes for v in args.views]
        scene = dict(parts=rows, screen=dict(corners_mm=corners, image=str(pic)), hdri=str(HDRI),
                     hdri_rotation_deg=HDRI_ROTATION_DEG, hdri_strength=HDRI_STRENGTH,
                     materials=MATERIALS, finishes={f: FINISHES[f] for f in finishes},
                     views={v: VIEWS[v] for v in args.views}, renders=renders,
                     size=list(args.size), samples=args.samples, lens=LENS_MM, fill=FILL,
                     device="CPU" if args.cpu else "AUTO", times=str(tmp / "times.json"))
        (tmp / "scene.json").write_text(json.dumps(scene, indent=1), encoding="utf-8")
        print("[blender]")
        t_b = time.time()
        r = subprocess.run([blender, "-b", "--factory-startup", "-P", str(SCENE_SCRIPT), "--", str(tmp / "scene.json")],
                           capture_output=True, text=True)
        log = r.stdout + r.stderr
        for line in log.splitlines():
            if line.startswith("[render]"):
                print("  " + line[9:])
        if r.returncode != 0 or not Path(scene["times"]).is_file():
            print(log[-6000:])
            raise SystemExit(f"blender failed (exit {r.returncode})")
        info = json.loads(Path(scene["times"]).read_text())
        print("[out/renders]")
        for rd, tm in zip(renders, info["renders"]):
            over_gradient(rd["raw"], rd["out"], *FINISHES[rd["finish"]]["background"])
            p = Path(rd["out"])
            tm.update(file=str(p.relative_to(ROOT)), bytes=p.stat().st_size)
            print(f"  {tm['file']}: {args.size[0]} x {args.size[1]}, {p.stat().st_size / 1024:.0f} KiB, "
                  f"render {tm['seconds']:.1f} s")
        info.update(blender=ver, samples=args.samples, size=list(args.size), blender_process_seconds=round(time.time() - t_b, 1),
                    total_seconds=round(time.time() - t0, 1), board=board_note, hdri=HDRI.name)
        (OUT / "blender_times.json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"  device {info['device']}; renders {sum(x['seconds'] for x in info['renders']):.0f} s, "
              f"blender {info['blender_process_seconds']:.0f} s, total {info['total_seconds']:.0f} s")
    finally:
        if args.keep:
            print(f"  kept {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
