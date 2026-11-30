"""Interactive 3D preview: out/viewer/index.html + GLB models, from the real model.

    .venv/bin/python tools/build_viewer.py            # everything
    python3 -m http.server -d out/viewer              # then open http://localhost:8000/

What it does
  1. Builds the case with src/stand.py (build_display_case + build_stand) and
     takes every part in WORLD coordinates (build_stand()["to_world"]).
  2. Boards are placed with the project's own transform: board coords ->
     stand.bay_map() (board_origin) -> z = -(PLATE_T + STANDOFF_H) -> to_world.
     The TaishanPi 1M uses boards.TAISHANPI_1M (boards.in_bay) and its own
     standoff set from L["board_holes"]. All of it is asserted below.
  3. Writes one GLB per group with build123d's export_gltf (one named mesh
     per part), then packs it with gltfpack (meshopt compression, optional
     simplification).
  4. Writes index.html from tools/viewer_template.html with a manifest
     (labels, materials, explode vectors, sources).

Board models
  raspberry_pi_5
                REAL: Raspberry Pi Ltd's own STEP file (MIT licence, see
                PI5_STEP below). Kept OUTSIDE the repo; never commit it.
  raspberry_pi_4
                PLACEHOLDER (outline + holes): Raspberry Pi publishes no STEP
                for the Pi 4 (see PI4_STEP below).
  taishanpi_3m, taishanpi_1m
                SIMPLIFIED: the LCEDA Pro projects (.epru) hold no 3D bodies
                (only uuids into the online library), so: board outline and
                holes as in boards.py + one envelope box per PCB COMPONENT
                (position, layer, angle, footprint "component shape" outline).
                Heights: boards.py connector heights, the 3D model's size in
                the device attributes, "H1.1" in the package name, else an
                ASSUMED height per package class (counted in the manifest).
                Placement rule (place_rule): footprint coords relative to the
                footprint's CANVAS origin; top parts rotated by `angle`, bottom
                parts mirrored in y first. It is tested on the copper (every
                pad against the track ends / vias of its net) and drawn to
                out/viewer/screenshots/overlay_<board>.png.
  driver_board  PLACEHOLDER: not designed yet; boards.DRIVER_BOARD outline +
                connector envelopes.
  A board whose reference file is missing falls back to a placeholder.

Needs: build123d (requirements.txt), pygltflib (comes with build123d), and
gltfpack (on PATH, or through `npx -y gltfpack@GLTFPACK_VERSION`).
"""

import argparse
import base64
import collections
import dataclasses
import hashlib
import io
import importlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import numpy as np  # noqa: E402
import pygltflib  # noqa: E402
from build123d import (Box, Color, Compound, Cylinder, Location, Pos, RegularPolygon, Rot, Solid,  # noqa: E402
                       export_gltf, extrude)

import boards as B  # noqa: E402
import params as P  # noqa: E402
import stand as S  # noqa: E402
from lceda_board import records  # noqa: E402

OUT = ROOT / "out" / "viewer"
TEMPLATE = Path(__file__).with_name("viewer_template.html")
REF = Path.home() / "sbc-display-stand-ref"  # reference data, outside the repo

# Official Raspberry Pi 5 STEP ("STEP file" on the Pi 5 product information
# page, pip.raspberrypi.com). Downloaded 2026-11-30; MIT licence (LICENSE.txt
# in the zip, Copyright (c) 2026 Raspberry Pi Ltd). NOT in the repo.
# Raspberry Pi 4 Model B: Raspberry Pi publishes NO STEP file for it. Checked
# 2026-11-30: the product information page pip.raspberrypi.com/categories/545-raspberry-pi-4-model-b
# lists only the mechanical drawing (PDF, DXF), datasheet, product brief, reduced schematics and
# BCM2711 peripherals; datasheets.raspberrypi.com/rpi4/ has no STEP under the names the Pi 5 uses.
# Third-party STEP models exist (GrabCAD etc.) but are not official and were not downloaded.
# If one appears: put it in ~/sbc-display-stand-ref/rpi4/ and fill this in like PI5_STEP.
PI4_STEP = None

PI5_STEP = {
    "url": "https://datasheets.raspberrypi.com/rpi5/RaspberryPi5-step.zip",
    "redirects_to": "https://pip.raspberrypi.com/documents/RP-010083-CA-RaspberryPi5-step.zip",
    "zip": "RaspberryPi5-step.zip",
    "zip_sha256": "6841637b4cfa97637bf34b529bfe896f24d9634b2c40b57a156781f55d88f06f",
    "file": "rpi-5b_no_graphics.step",
    "sha256": "78164070c1cc7ab854382950d2e85926c6e35432f1e5a146b733397a7c6afb44",
    "path": REF / "rpi5" / "step" / "rpi-5b_no_graphics.step",
    "licence": "MIT, Copyright (c) 2026 Raspberry Pi Ltd",
}
LCEDA = {  # vendor PCB projects (see src/boards.py for their provenance)
    "taishanpi_3m": (REF / "taishanpi_3m", B.TAISHANPI_3M),
    "taishanpi_1m": (REF / "taishanpi_1m", B.TAISHANPI_1M_NATIVE),
}

GLTFPACK_VERSION = "1.3.0"
THREE_VERSION = "0.180.0"
PF_VERSION = "6.1.0"  # @patternfly/patternfly (CSS only)
LIN_DEFL, ANG_DEFL = 0.05, 0.3  # tessellation (mm, rad)
PI_TRIS = 140_000  # triangle budget of the Pi 5 model after simplification
FPC_T = 0.15  # ASSUMED: drawn thickness of the panel's FPC tails (visual only)
MIL = 0.0254

# Material classes: base colour (sRGB 0..1), metalness, roughness, extras.
CATS = {
    "petg": dict(color=(0.42, 0.44, 0.46), metalness=0.0, roughness=0.85, zh="PETG 打印件"),
    "petg_stand": dict(color=(0.33, 0.35, 0.37), metalness=0.0, roughness=0.85, zh="PETG 打印件"),
    "petg_addon": dict(color=(0.52, 0.50, 0.44), metalness=0.0, roughness=0.85, zh="PETG 可选件"),
    "glass": dict(color=(0.02, 0.02, 0.025), metalness=0.0, roughness=0.06, clearcoat=1.0, zh="玻璃"),
    "screen": dict(color=(0.03, 0.05, 0.09), metalness=0.0, roughness=0.04, clearcoat=1.0, zh="显示区"),
    "sensor": dict(color=(0.10, 0.12, 0.14), metalness=0.0, roughness=0.15, clearcoat=0.6, zh="触摸 sensor"),
    "lcm": dict(color=(0.62, 0.64, 0.66), metalness=0.85, roughness=0.4, zh="LCM 背板"),
    "fpc": dict(color=(0.80, 0.50, 0.12), metalness=0.1, roughness=0.5, zh="FPC"),
    "brass": dict(color=(0.83, 0.66, 0.28), metalness=1.0, roughness=0.3, zh="黄铜"),
    "pcb": dict(color=(0.05, 0.33, 0.14), metalness=0.0, roughness=0.55, zh="PCB"),
    "pcb_placeholder": dict(color=(0.16, 0.30, 0.42), metalness=0.0, roughness=0.6, zh="占位 PCB"),
    "conn_metal": dict(color=(0.75, 0.76, 0.78), metalness=0.95, roughness=0.3, zh="金属外壳连接器"),
    "conn_black": dict(color=(0.05, 0.05, 0.055), metalness=0.0, roughness=0.5, zh="塑料连接器"),
    "conn_fpc": dict(color=(0.82, 0.78, 0.68), metalness=0.0, roughness=0.6, zh="FPC 座"),
    "chip": dict(color=(0.04, 0.04, 0.045), metalness=0.0, roughness=0.4, zh="芯片"),
    "inductor": dict(color=(0.20, 0.20, 0.21), metalness=0.2, roughness=0.6, zh="电感"),
    "cap": dict(color=(0.62, 0.50, 0.36), metalness=0.0, roughness=0.6, zh="电容"),
    "res": dict(color=(0.08, 0.08, 0.09), metalness=0.0, roughness=0.6, zh="电阻"),
    "crystal": dict(color=(0.78, 0.76, 0.70), metalness=0.9, roughness=0.35, zh="晶振"),
    "led": dict(color=(0.90, 0.88, 0.70), metalness=0.0, roughness=0.4, zh="LED"),
    "splitter": dict(color=(0.86, 0.86, 0.84), metalness=0.0, roughness=0.5, zh="外购件（包络）"),
}


# ---------------------------------------------------------------------------
# Optional modules: ONE place that knows where they live. They are moving
# from src/ to addons/<name>/ (each with its own params file); the adapter
# tries the new place first, then src/. A module that fails to import or to
# build is skipped with one line.
# ---------------------------------------------------------------------------
ADDON_MODULES = {  # key: (directory under the repo root, module, its params module)
    "top_clip": ("addons/top-clip", "top_clip", "clip_params"),
    "sensor_pod": ("addons/sensor-pod", "sensor_pod", "pod_params"),
    "poe_mount": ("addons/poe-mount", "poe_mount", "poe_params"),
}


def load_addons():
    """{key: module} for every optional module that imports."""
    mods = {}
    for key, (folder, name, _) in ADDON_MODULES.items():
        d = ROOT / folder
        if d.is_dir() and str(d) not in sys.path:
            sys.path.insert(0, str(d))
        try:
            mods[key] = importlib.import_module(name)
        except Exception as e:  # noqa: BLE001  (any failure = skip this addon)
            print(f"  addon {key}: skipped, import failed ({type(e).__name__}: {e})")
    return mods


def addon_param(name):
    """A parameter of an optional module: params.py, else the addon's own params file."""
    if hasattr(P, name):
        return getattr(P, name)
    for _, _, pmod in ADDON_MODULES.values():
        try:
            m = importlib.import_module(pmod)
        except Exception:  # noqa: BLE001
            continue
        if hasattr(m, name):
            return getattr(m, name)
    raise AttributeError(name)


def addon_parts(mods, C):
    """{key: [(id, zh label, cat, part in DISPLAY coords, explode)]}. Mirrors
    export.py (export_top_clip / export_sensor_pod / export_poe_mount)."""
    L = C["layout"]
    out = {}

    def attempt(key, fn):
        if key not in mods:
            return
        try:
            out[key] = fn()
        except Exception as e:  # noqa: BLE001
            print(f"  addon {key}: skipped, build failed ({type(e).__name__}: {e})")

    state = {}

    def clip():
        TC = mods["top_clip"]
        v = addon_param("TOP_CLIP_VARIANT")
        state["T"] = T = TC.clip_layout(L)
        state["variant"] = v
        return [("top_clip", f"顶部夹（{v} 变体，可选）", "petg_addon", TC.build_clip(L, T, v), (0, 45, 0))]

    def pod():
        SPm, TC = mods["sensor_pod"], mods["top_clip"]
        T, v = state["T"], state["variant"]
        if v not in ("sensors_only", "both"):
            raise RuntimeError(f"clip variant {v} has no pod bay")
        PL = SPm.pod_layout()
        W = addon_param("POD_OUTLINE")[0]
        x0, x1 = T["spans"][v]
        px = x1 - P.WALL - W if v == "sensors_only" else x0 + P.WALL
        yf1 = L["outline"][3] + addon_param("CLIP_GAP") + P.WALL
        place = Pos(px, yf1, TC._z_levels(L)["bay_back"] + addon_param("POD_LID_T"))
        return [("sensor_pod", "传感器舱（可选，装在顶部夹里）", "petg_addon", place * SPm.build_pod(PL), (0, 45, 45)),
                ("sensor_pod_lid", "传感器舱后盖", "petg_addon", place * SPm.build_lid(PL), (0, 45, -25))]

    def poe():
        PM = mods["poe_mount"]
        M = PM.mount_layout(L)
        return [("poe_mount", "PoE 分离器托架（可选）", "petg_addon", PM.build_mount(M), (0, 0, -55)),
                ("poe_splitter", "PoE 分离器（外购件包络，尺寸 ASSUMED）", "splitter", PM.splitter_dummy(M), (0, 0, -95))]

    attempt("top_clip", clip)
    if "top_clip" in out:
        attempt("sensor_pod", pod)
    elif "sensor_pod" in mods:
        print("  addon sensor_pod: skipped (it is shown inside the top clip, which is not available)")
    attempt("poe_mount", poe)
    return out


# ---------------------------------------------------------------------------
# Transforms
# ---------------------------------------------------------------------------
def loc(R, t):
    """build123d Location from a 3x3 rotation and a translation."""
    from OCP.gp import gp_Trsf
    tr = gp_Trsf()
    tr.SetValues(R[0][0], R[0][1], R[0][2], t[0], R[1][0], R[1][1], R[1][2], t[1],
                 R[2][0], R[2][1], R[2][2], t[2])
    return Location(tr)


def mat(location):
    """4x4 numpy matrix of a build123d Location."""
    tr = location.wrapped.Transformation()
    M = np.eye(4)
    for i in range(3):
        for j in range(4):
            M[i, j] = tr.Value(i + 1, j + 1)
    return M


def bay_to_display(L):
    """Board (bay) coords, z = 0 the board's bottom face, +z its top side ->
    display coords. X/Y are stand.bay_map(); the board's bottom is STANDOFF_H
    above the back plate's outer face. Asserted against bay_map."""
    o = L["board_origin"]
    R = [[0, -1, 0], [-1, 0, 0], [0, 0, -1]]
    t = (o["x0"] + P.BAY_H, o["y0"] + P.BAY_W, -(P.PLATE_T + P.STANDOFF_H))
    M = loc(R, t)
    A = mat(M)
    assert abs(np.linalg.det(A[:3, :3]) - 1) < 1e-9, "bay_to_display must be a proper rotation"
    for bx, by in ((0, 0), (P.BAY_W, 0), (12.3, 45.6)):
        fx, fy = S.bay_map(o, bx, by)
        q = A @ np.array([bx, by, 0, 1])
        assert abs(q[0] - fx) < 1e-9 and abs(q[1] - fy) < 1e-9, "bay_to_display != stand.bay_map"
        assert abs(q[2] + P.PLATE_T + P.STANDOFF_H) < 1e-9
    return M


def native_1m_to_bay():
    """TaishanPi 1M native board coords -> bay coords, = boards.in_bay():
    (u, v) -> (dx + Lv - v, dy + u). Asserted against boards.TAISHANPI_1M."""
    dx, dy = P.TSPI1M_BAY_OFFSET
    lv = B.TAISHANPI_1M_NATIVE.outline[1]
    M = loc([[0, -1, 0], [1, 0, 0], [0, 0, 1]], (dx + lv, dy, 0))
    A = mat(M)
    for (u, v), (x, y) in zip(B.TAISHANPI_1M_NATIVE.holes, B.TAISHANPI_1M.holes):
        q = A @ np.array([u, v, 0, 1])
        assert abs(q[0] - x) < 1e-9 and abs(q[1] - y) < 1e-9, "native_1m_to_bay != boards.in_bay"
    return M


def check_board_holes(L, board, D):
    """The board's holes, through D (bay -> display), land on the standoffs
    fitted for it (stand.mounts_for)."""
    A = mat(D)
    got = sorted((round(float((A @ np.array([x, y, 0, 1]))[0]), 6), round(float((A @ np.array([x, y, 0, 1]))[1]), 6))
                 for x, y in board.holes)
    want = sorted((round(x, 6), round(y, 6)) for x, y in S.mounts_for(L, board))
    assert np.allclose(got, want, atol=1e-6), f"{board.name}: holes {got} != standoffs {want}"


# ---------------------------------------------------------------------------
# Small geometry helpers (board coords, mm)
# ---------------------------------------------------------------------------
def tint(part, pid, cat):
    part.label = pid
    part.color = Color(*CATS[cat]["color"])
    return part


def pcb_solid(rect, r, holes, hole_d):
    x0, y0, x1, y1 = rect
    s = S._rbox(x0, y0, x1, y1, r, 0, P.PCB_T) if r > 0 else S._box(x0, y0, x1, y1, 0, P.PCB_T)
    for x, y in holes:
        s -= Pos(x, y, P.PCB_T / 2) * Cylinder(hole_d / 2, P.PCB_T * 3)
    return s


def comp_box(cx, cy, w, h, ang, height, side):
    """Envelope box on the board: centre, size, rotation, height above the
    board face of `side` ("top": +z from PCB_T, "bottom": -z from 0)."""
    z = P.PCB_T + height / 2 if side == "top" else -height / 2
    return Pos(cx, cy, z) * Rot(0, 0, ang) * Box(w, h, height)


def merged(solids):
    """Many solids as ONE shape (one mesh / one node in the GLB)."""
    return Compound([s for p in solids for s in p.solids()])


def standoffs(L, positions):
    """Hex standoffs of one board (display coords): from the tray top (or
    the back plate's outer face, without a tray) up to the board's bottom."""
    tray = bool(getattr(P, "TRAY_ENABLED", False)) and "tray" in L
    z_base = -(P.PLATE_T + (P.TRAY_T if tray else 0.0))
    z_top = -(P.PLATE_T + P.STANDOFF_H)
    hexagon = RegularPolygon(S.standoff_corner_d() / 2, 6)
    out = [Pos(x, y, z_top) * extrude(hexagon, amount=z_base - z_top) for x, y in positions]
    return merged(out), z_base - z_top


# ---------------------------------------------------------------------------
# Placeholder board: boards.py outline + connector envelopes (bay coords)
# ---------------------------------------------------------------------------
CON_KIND = {  # boards.Connector.kind -> (zh, cat, ASSUMED height when the connector has none)
    "dsi": ("DSI 屏线座 31P", "conn_fpc", 1.0), "touch": ("触摸座 6P", "conn_fpc", 2.0),
    "csi": ("CSI 摄像头座", "conn_fpc", 2.0), "exp39": ("扩展座 39P", "conn_fpc", 1.0),
    "usb_c": ("USB-C", "conn_metal", 3.2), "mini_hdmi": ("mini HDMI", "conn_metal", 3.4),
    "header40": ("40 针排针", "conn_black", 8.5), "bl_en": ("BL_EN 焊盘", "brass", 0.1),
}


def placeholder_board(board, prefix, zh, note):
    rect = board.body or (0, 0, *board.outline)
    parts = [(f"{prefix}_pcb", f"{zh} PCB（{note}，外形/孔位来自 boards.py）", "pcb_placeholder",
              pcb_solid(rect, 0, board.holes, board.pcb_hole_d))]
    for c in board.connectors or ():
        kzh, cat, h0 = CON_KIND.get(c.kind, (c.kind, "conn_black", 1.0))
        x0, y0, x1, y1 = c.rect
        h = c.height if c.height is not None else h0
        box = comp_box((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, 0, h, c.side)
        parts.append((f"{prefix}_{c.name}", f"{c.name} · {kzh}（{note}）", cat, box))
    return parts


# ---------------------------------------------------------------------------
# TaishanPi: envelope model from the LCEDA Pro PCB (native board coords)
# ---------------------------------------------------------------------------
def _path_points(path):
    """Points of an LCEDA POLY path: [x, y, "L", x, y, ..., "ARC", angle, x, y],
    ["R", x, y_top, w, h, rot, r], ["CIRCLE", cx, cy, r]."""
    if path and isinstance(path[0], list):
        return [q for p in path for q in _path_points(p)]
    if path and path[0] == "R":
        _, x, y, w, h = path[:5]
        return [(x, y - h), (x + w, y)]
    if path and path[0] == "CIRCLE":
        _, cx, cy, r = path[:4]
        return [(cx - r, cy - r), (cx + r, cy + r)]
    nums, skip = [], False
    for v in path:
        if isinstance(v, str):
            skip = v in ("ARC", "CARC")  # next number is the arc angle
        elif skip:
            skip = False
        else:
            nums.append(v)
    return list(zip(nums[0::2], nums[1::2]))


def _epru_text(folder):
    for f in sorted(folder.glob("*.epru")):
        return f, f.read_text(encoding="utf-8")
    for f in sorted(folder.glob("*.epro2")):
        z = zipfile.ZipFile(f)
        e = next(i for i in z.infolist() if i.filename.endswith(".epru"))
        return f, z.read(e).decode("utf-8")
    return None, None


# ASSUMED heights (mm) by package class, used only when neither boards.py,
# the device's 3D model size nor the package name gives one. First match wins.
ASSUMED_H = [
    (r"RJ45", 13.5), (r"USB-A", 7.0), (r"HDMI", 6.0), (r"USB-C|TYPE-C", 3.2), (r"AUDIO", 5.0),
    (r"^TF-|CARD", 1.9), (r"PCI-", 5.2), (r"HDR|排针", 8.5), (r"FPC|AFC", 2.0), (r"CONN", 4.0), (r"MIC", 2.0),
    (r"IPEX", 1.3), (r"SW-|^SW", 2.5), (r"CRYSTAL|OSC", 0.8), (r"IND", 2.0), (r"SOT|SOP|TSOT", 1.1),
    (r"QFN|DFN|MLP", 0.8), (r"BGA|CSP|LPDDR|RK3|rk8|FBGA", 1.2), (r"LQFP", 1.4), (r"LED", 0.6),
    (r"0201", 0.3), (r"0402", 0.5), (r"0603", 0.8), (r"0805", 1.25), (r"1206|1812", 1.6),
]


def _classify(des, title):
    t = (title or "").upper()
    if re.search(r"RJ45|USB|HDMI|^TF-|CARD|AUDIO|IPEX|SW-|^SW", t) or des.startswith("SW"):
        return "conn_metal"
    if re.search(r"FPC|AFC", t):
        return "conn_fpc"
    if re.search(r"HDR|CONN|PCI-|排针|MIC", t) or re.match(r"(CN|H)\d", des):
        return "conn_black"
    if re.search(r"CRYSTAL|OSC", t) or re.match(r"X\d", des):
        return "crystal"
    if "IND" in t or re.match(r"L\d", des):
        return "inductor"
    if "LED" in t:
        return "led"
    if re.match(r"C[X]?\d", des):
        return "cap"
    if re.match(r"(R|FB|F)\d", des):
        return "res"
    return "chip"


LAYER_NAME = {48: "component shape layer", 13: "document layer", 3: "top silkscreen", "pads": "pad extents"}
PAD_TOL = 8.0  # mil: a pad "lands" on its net when a track end / via is this close to its centre
ALT_RULES = {  # other conceivable rules, to show the check can tell them apart: (mirror, angle sign)
    "angle sign flipped": ("same", -1), "mirror in x instead": ("mirror_x", 1),
    "top mirrored / bottom not": ("swap", 1),
}


def place_rule(a, b, side, ang):
    """Footprint point (a, b) -> offset from the component's x/y (same unit).
    LCEDA Pro PCB, y up: top-layer parts are rotated by `angle`
    (counter-clockwise, degrees); bottom-layer parts are mirrored in y
    (b -> -b) first, then rotated the same way. `side` may also name one of
    the alternative rules of ALT_RULES (used only by the check)."""
    if side == "bottom":
        b = -b
    elif side == "mirror_x":
        a = -a
    th = math.radians(ang)
    return a * math.cos(th) - b * math.sin(th), a * math.sin(th) + b * math.cos(th)


def lceda_board(name, zh, prefix):
    """[(id, zh, cat, part)] in NATIVE board coords + a stats dict, or None
    when the project file is not there."""
    folder, board = LCEDA[name]
    f, text = _epru_text(folder) if folder.is_dir() else (None, None)
    if text is None:
        return None
    recs = list(records(text))
    comps, attrs, dev, titles = {}, collections.defaultdict(dict), {}, {}
    shapes = collections.defaultdict(lambda: collections.defaultdict(list))
    pads = collections.defaultdict(dict)  # footprint -> {pad id: (x, y)}
    pad_ext = collections.defaultdict(list)  # footprint -> corner points of its pads (fallback body)
    padnet, netpts, strings, blobs = {}, collections.defaultdict(list), [], []
    fp_origin = {}  # footprint -> its CANVAS origin: footprint coords are relative to THIS point
    outline = None
    for doc, m, p in recs:
        if not doc or not p:
            continue
        dt = doc.get("docType")
        if dt == "PCB":
            if m["type"] == "COMPONENT":
                comps[m["id"]] = p
            elif m["type"] == "ATTR" and p.get("parentId"):
                attrs[p["parentId"]][p.get("key")] = p.get("value")
            elif m["type"] == "POLY" and p.get("polyType") == "BOARD_OUTLINE":
                outline = p["path"]
            elif m["type"] == "PAD_NET":  # id = ["PAD_NET", component, pad number, footprint pad id]
                _, cid_, _, pid_ = json.loads(m["id"])
                padnet[(cid_, pid_)] = p.get("padNet")
            elif m["type"] in ("LINE", "ARC") and p.get("netName"):
                netpts[p["netName"]] += [(p["startX"], p["startY"]), (p["endX"], p["endY"])]
            elif m["type"] == "VIA" and p.get("netName"):
                netpts[p["netName"]].append((p["centerX"], p["centerY"]))
            elif m["type"] == "STRING" and p.get("layerId") in (3, 4):
                strings.append((p["x"], p["y"], p.get("text") or "", p["layerId"]))
        elif dt == "BLOB" and m["type"] == "BLOB":
            blobs.append(p.get("content") or "")
        elif dt == "DEVICE" and m["type"] == "META":
            dev[doc["uuid"]] = p.get("attributes") or {}
        elif dt == "FOOTPRINT":
            if m["type"] == "META":
                titles[doc["uuid"]] = p.get("title")
            elif m["type"] == "CANVAS":
                fp_origin[doc["uuid"]] = (p.get("originX") or 0.0, p.get("originY") or 0.0)
            elif m["type"] == "POLY":
                shapes[doc["uuid"]][p.get("layerId")] += _path_points(p.get("path") or [])
            elif m["type"] == "PAD":
                pads[doc["uuid"]][m["id"]] = (p["centerX"], p["centerY"])
                dp = p.get("defaultPad") or {}
                pw_, ph_ = dp.get("width") or 0.0, dp.get("height") or 0.0
                if round((p.get("padAngle") or 0) + (p.get("relativeAngle") or 0)) % 180 == 90:
                    pw_, ph_ = ph_, pw_
                pad_ext[doc["uuid"]] += [(p["centerX"] - pw_ / 2, p["centerY"] - ph_ / 2),
                                         (p["centerX"] + pw_ / 2, p["centerY"] + ph_ / 2)]
    # A footprint's primitives are stored in its canvas coordinates and its origin
    # (CANVAS originX/originY) is NOT always (0, 0): LPDDR5-315ball has it at
    # (-220.47, -275.59) mil, C0402/C0603 variants at (16.73, 0) / (27.56, 0), the 1M's
    # RK3566 at (8.62, 55.87). COMPONENT x/y places that origin, so shift everything to it.
    for fp_, (ox_, oy_) in fp_origin.items():
        if ox_ or oy_:
            pads[fp_] = {k: (x - ox_, y - oy_) for k, (x, y) in pads.get(fp_, {}).items()}
            pad_ext[fp_] = [(x - ox_, y - oy_) for x, y in pad_ext.get(fp_, [])]
            for lay in shapes.get(fp_, {}):
                shapes[fp_][lay] = [(x - ox_, y - oy_) for x, y in shapes[fp_][lay]]
    stats_origin = sum(1 for cid_ in comps if any(fp_origin.get(attrs[cid_].get("Footprint"), (0, 0))))
    # board frame: the outline's lower-left corner (EasyEDA Pro is y-up)
    pts = _path_points(outline)
    ox, oy = min(x for x, _ in pts), min(y for _, y in pts)
    w, h = (max(x for x, _ in pts) - ox) * MIL, (max(y for _, y in pts) - oy) * MIL
    assert abs(w - board.outline[0]) < 0.01 and abs(h - board.outline[1]) < 0.01, \
        f"{name}: outline {w:.3f} x {h:.3f} != boards.py {board.outline}"
    if outline[0] == "R":
        r = outline[6] * MIL
    else:
        r = (min(x for x, y in pts if abs(y - oy) < 1e-6) - ox) * MIL

    def native(x, y):
        return ((x - ox) * MIL, (y - oy) * MIL)

    # 3D model sizes in the device attributes: "sx,sy,sz,rx,ry,rz,ox,oy,oz" (mil).
    # A transform shared by many different footprints is a library default, not data.
    def model_of(cid):
        a = attrs[cid]
        for src in (comps[cid].get("attrs") or {}, dev.get(a.get("Device"), {})):
            tr = src.get("3D Model Transform")
            if tr:
                return tr, src.get("3D Model Title") or ""
        return None, ""
    users = collections.defaultdict(set)
    for cid in comps:
        tr, _ = model_of(cid)
        if tr:
            users[tr].add(attrs[cid].get("Footprint"))
    con_h = {c.name: (c.height, c.kind) for c in (board.connectors or ()) if c.height is not None}

    hole_des = set()
    rows, stats, alt_ok = [], collections.Counter(), collections.Counter()
    for cid, c in comps.items():
        a = attrs[cid]
        des = str(a.get("Designator") or "")
        fp = a.get("Footprint") or dev.get(a.get("Device"), {}).get("Footprint")
        title = titles.get(fp) or ""
        cx, cy = native(c["x"], c["y"])
        if any(abs(cx - hx) < 0.01 and abs(cy - hy) < 0.01 for hx, hy in board.holes):
            hole_des.add(des)
            continue
        if re.match(r"(TP|CS)\d", des) or "测试点" in title:
            continue
        sh = shapes.get(fp, {})
        # body: the footprint's component-shape layer, else its document / silk layer,
        # else the extent of its pads (415 passives of the 3M have no shape layer at
        # all). A source whose extent is a line (arc-only outlines) is passed over.
        fpts = None
        for key, src in ((48, sh.get(48)), (13, sh.get(13)), (3, sh.get(3)), ("pads", pad_ext.get(fp))):
            if src and max(q[0] for q in src) - min(q[0] for q in src) > 2 \
                    and max(q[1] for q in src) - min(q[1] for q in src) > 2:
                fpts = src
                stats[f"body from: {LAYER_NAME[key]}"] += 1
                break
        if not fpts:
            stats["no footprint outline (skipped)"] += 1
            continue
        fx0, fx1 = min(q[0] for q in fpts), max(q[0] for q in fpts)
        fy0, fy1 = min(q[1] for q in fpts), max(q[1] for q in fpts)
        bw, bh = (fx1 - fx0) * MIL, (fy1 - fy0) * MIL
        side = "top" if c["layerId"] == 1 else "bottom"
        ang = float(c.get("angle") or 0)
        # COMPONENT x/y is the footprint ORIGIN; the body is where the footprint draws it
        ax, ay = place_rule((fx0 + fx1) / 2, (fy0 + fy1) / 2, side, ang)
        px, py = cx + ax * MIL, cy + ay * MIL
        # the same rule, tested on the copper: each pad against the nearest track end / via of its net
        used, alt, pad_pts = [], collections.defaultdict(list), []
        for pid, (fx, fy) in pads.get(fp, {}).items():
            net = padnet.get((cid, pid))
            near = netpts.get(net) if net and net != "GND" else None
            a, b = place_rule(fx, fy, side, ang)
            if near:
                used.append(min(math.hypot(c["x"] + a - q[0], c["y"] + b - q[1]) for q in near))
                for key, (mir, sgn) in ALT_RULES.items():
                    eff = side if mir == "same" else mir if mir == "mirror_x" else \
                        ("bottom" if side == "top" else "top")
                    a2, b2 = place_rule(fx, fy, eff, sgn * ang)
                    alt[key].append(min(math.hypot(c["x"] + a2 - q[0], c["y"] + b2 - q[1]) for q in near))
            pad_pts.append((*native(c["x"] + a, c["y"] + b), used[-1] if near else None))
        err = float(np.median(used)) if used else None
        best_alt = min((float(np.median(v)) for v in alt.values()), default=None)
        if err is not None:
            if err < PAD_TOL:
                stats[f"placement check, {side}: pads on their net's track ends"] += 1
            elif best_alt is not None and best_alt < PAD_TOL:
                stats[f"placement check, {side}: ANOTHER rule fits better"] += 1
            else:
                stats[f"placement check, {side}: undecidable (pads on pours / via-in-pad)"] += 1
            for key, v in alt.items():
                if float(np.median(v)) < PAD_TOL:
                    alt_ok[(side, key)] += 1
        else:
            stats[f"placement check, {side}: no routed signal pad"] += 1
        tr, mtitle = model_of(cid)
        height, how = None, None
        if des in con_h:
            height, how = con_h[des][0], "boards.py"
        if height is None and tr and len(users[tr]) <= 3:
            sz = float(tr.split(",")[2])
            if sz > 0:
                height, how = sz * MIL, "3D model size"
        if height is None:
            mm = re.search(r"[-_]H(\d+(?:\.\d+)?)", mtitle if tr and len(users[tr]) <= 3 else "") or \
                re.search(r"[-_]H(\d+(?:\.\d+)?)", title)
            if mm:
                height, how = float(mm.group(1)), "package name"
        if height is None:
            key = f"{title} {des}"
            height = next((v for pat, v in ASSUMED_H if re.search(pat, key, re.I)), 1.0)
            how = "ASSUMED"
        stats[f"height: {how}"] += 1
        rows.append(dict(des=des, title=title, cat=_classify(des, title), side=side, area=bw * bh, how=how,
                         height=height, box=comp_box(px, py, bw, bh, ang, height, side),
                         rect=(px, py, bw, bh, ang), pads=pad_pts, err=err, best_alt=best_alt))
    assert len(hole_des) == len(board.holes), f"{name}: mounting-hole footprints {hole_des} != {len(board.holes)} holes"

    # cross-check against the connector rectangles in boards.py
    for con in board.connectors or ():
        row = next((q for q in rows if q["des"] == con.name), None)
        if row is None:
            continue
        px, py, bw, bh, ang = row["rect"]
        if round(ang) % 180:
            bw, bh = bh, bw
        got = (px - bw / 2, py - bh / 2, px + bw / 2, py + bh / 2)
        # boards.py rects are the footprint's drawn outline (silk + document +
        # shape layers) or its pad field; the body envelope must lie on it
        e = con.rect
        ov = max(0.0, min(got[2], e[2]) - max(got[0], e[0])) * max(0.0, min(got[3], e[3]) - max(got[1], e[1]))
        frac = ov / ((got[2] - got[0]) * (got[3] - got[1]))
        assert frac > 0.8, f"{name} {con.name}: envelope {got} only {frac:.0%} on boards.py {e}"
        stats["connector envelopes on their boards.py rect"] += 1

    parts = [(f"{prefix}_pcb", f"{zh} PCB（外形 {w:.1f} × {h:.1f}，R{r:.2f}，孔位来自厂商 PCB 工程）", "pcb",
              pcb_solid((0, 0, w, h), r, board.holes, board.pcb_hole_d))]
    small = collections.defaultdict(list)
    kinds = {c.name: CON_KIND[c.kind][0] for c in (board.connectors or ()) if c.kind in CON_KIND}
    for q in sorted(rows, key=lambda q: -q["area"]):
        big = q["cat"].startswith("conn") or q["area"] >= 9.0
        if not big:
            small[q["cat"]].append(q["box"])
            continue
        note = "高度 ASSUMED" if q["how"] == "ASSUMED" else f"高度来自 {q['how']}"
        extra = f" · {kinds[q['des']]}" if q["des"] in kinds else ""
        side = "顶面" if q["side"] == "top" else "底面"
        parts.append((f"{prefix}_{re.sub(r'[^A-Za-z0-9]', '_', q['des'])}",
                      f"{q['des']}{extra} · {q['title']}（包络盒，{side}，高 {q['height']:.2f} mm，{note}）",
                      q["cat"], q["box"]))
    for cat, boxes in small.items():
        parts.append((f"{prefix}_small_{cat}", f"{zh} 小元件：{CATS[cat]['zh']} × {len(boxes)}（包络盒）", cat,
                      merged(boxes)))
    stats["components"] = len(rows)
    stats["components whose footprint origin is not (0, 0)"] = stats_origin
    stats["file"] = f.name
    for (side, key), n in sorted(alt_ok.items()):
        stats[f"placement check, {side}: would also pass with [{key}]"] = n
    stats["placement suspects"] = sorted(q["des"] for q in rows if q["err"] is not None and q["err"] >= PAD_TOL
                                         and q["best_alt"] is not None and q["best_alt"] < PAD_TOL)
    geo = dict(w=w, h=h, r=r, holes=board.holes, hole_d=board.pcb_hole_d, rows=rows, blobs=blobs,
               strings=[(*native(x, y), t, lay) for x, y, t, lay in strings])
    return parts, dict(stats), geo


def board_overlay(name, zh, geo, stats, path):
    """Top view and bottom view (as seen from below) of the placed footprint
    bodies over the PCB outline and holes, in NATIVE board coords, with every
    pad coloured by the copper check, and the PCB's own silkscreen texts as
    an independent reference. The TaishanPi 1M project embeds the vendor's
    labelled photo of both sides: it is pasted next to the plots."""
    from PIL import Image, ImageDraw, ImageFont
    k = 22.0  # px per mm
    m = 40
    W, H = geo["w"], geo["h"]
    pw, ph = int(W * k) + 2 * m, int(H * k) + 2 * m + 60
    try:
        font, small = ImageFont.load_default(size=15), ImageFont.load_default(size=11)
    except TypeError:  # old Pillow
        font = small = ImageFont.load_default()

    def panel(view):
        img = Image.new("RGB", (pw, ph), "white")
        d = ImageDraw.Draw(img, "RGBA")

        def px(x, y):
            x = W - x if view == "bottom" else x  # seen from below: mirrored left-right
            return (m + x * k, 60 + m + (H - y) * k)
        tl, br = (px(0, H), px(W, 0)) if view == "top" else (px(W, H), px(0, 0))
        d.rounded_rectangle([*tl, *br], radius=geo["r"] * k, outline=(20, 90, 40), width=3, fill=(226, 240, 228))
        for hx, hy in geo["holes"]:
            cx, cy = px(hx, hy)
            rr = geo["hole_d"] / 2 * k
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(20, 90, 40), width=3, fill="white")
        for q in sorted(geo["rows"], key=lambda q: -q["area"]):
            x, y, bw, bh, ang = q["rect"]
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            poly = [px(x + a * ca - b * sa, y + a * sa + b * ca)
                    for a, b in ((-bw / 2, -bh / 2), (bw / 2, -bh / 2), (bw / 2, bh / 2), (-bw / 2, bh / 2))]
            here = q["side"] == view
            d.polygon(poly, fill=(40, 90, 200, 70) if here else None,
                      outline=(30, 60, 160, 255) if here else (200, 60, 40, 110))
            if here:
                for ux, uy, e in q["pads"]:
                    c = (150, 150, 150) if e is None else (0, 150, 60) if e < PAD_TOL else (220, 30, 30)
                    cx, cy = px(ux, uy)
                    d.ellipse([cx - 1.6, cy - 1.6, cx + 1.6, cy + 1.6], fill=c)
        for q in geo["rows"]:
            if q["side"] == view and (q["cat"].startswith("conn") or q["area"] >= 9.0):
                cx, cy = px(q["rect"][0], q["rect"][1])
                d.text((cx, cy), q["des"], fill=(0, 0, 0), font=font, anchor="mm", stroke_width=2,
                       stroke_fill=(255, 255, 255))
        for x, y, t, lay in geo["strings"]:  # silkscreen texts of the PCB document (layer 3 top, 4 bottom)
            if (lay == 3) == (view == "top") and t.strip():
                d.text(px(x, y), t[:14], fill=(150, 90, 0), font=small)
        n_ok = stats.get(f"placement check, {view}: pads on their net's track ends", 0)
        n_alt = stats.get(f"placement check, {view}: ANOTHER rule fits better", 0)
        n_und = stats.get(f"placement check, {view}: undecidable (pads on pours / via-in-pad)", 0)
        d.text((m, 8), f"{name}  {view} side" + (" (seen from below)" if view == "bottom" else " (top view)"),
               fill="black", font=font)
        d.text((m, 28), f"copper check: {n_ok} parts on their nets' track ends, {n_alt} fit another rule better, "
                        f"{n_und} undecidable", fill="black", font=small)
        d.text((m, 44), "blue = part on this side, red outline = other side; pads: green on its net, red off, "
                        "grey not routed by tracks; brown = PCB silkscreen text", fill="black", font=small)
        return img

    panels = [panel("top"), panel("bottom")]
    # vendor photo of both sides (TaishanPi 1M: the 1616 x 2160 "resource labels" image)
    for content in geo["blobs"]:
        if not content.startswith("data:image/png"):
            continue
        try:
            im = Image.open(io.BytesIO(base64.b64decode(content.split(",", 1)[1])))
        except Exception:  # noqa: BLE001
            continue
        if im.size == (1616, 2160):
            for box in ((572, 286, 808, 648), (810, 286, 1046, 648)):  # top side, bottom side
                c = im.convert("RGB").crop(box)
                c = c.resize((int(c.width * (ph - 60) / c.height), ph - 60))
                f = Image.new("RGB", (c.width + 20, ph), "white")
                f.paste(c, (10, 60))
                ImageDraw.Draw(f).text((10, 8), "vendor photo (embedded in the project)", fill="black", font=small)
                panels.insert(1 if len(panels) == 2 else 3, f)
    sheet = Image.new("RGB", (sum(i.width for i in panels), ph), "white")
    x = 0
    for i in panels:
        sheet.paste(i, (x, 0))
        x += i.width
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


def pi_boards():
    """(Pi 5, Pi 4) boards. main is splitting boards.RASPBERRY_PI into
    RASPBERRY_PI_5 / RASPBERRY_PI_4 (same 85 x 56 outline, same 58 x 49
    holes); until that lands both come from RASPBERRY_PI."""
    p5 = getattr(B, "RASPBERRY_PI_5", None) or B.RASPBERRY_PI
    p4 = getattr(B, "RASPBERRY_PI_4", None) or dataclasses.replace(p5, name="raspberry_pi_4", connectors=None)
    return p5, p4


# ---------------------------------------------------------------------------
# Raspberry Pi 5: the official STEP -> GLB (colours kept), placed by a root matrix
# ---------------------------------------------------------------------------
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pi5_step_to_glb(raw_glb, board):
    """Writes the STEP as a raw GLB (OCCT writer: metres, Z up, STEP frame)
    and returns the STEP -> board-coords Location. Raises if the file is
    missing, changed, or not in the frame boards.RASPBERRY_PI expects."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.collections import IndexedDataMap_TCollection_AsciiString_TCollection_AsciiString, Sequence_TDF_Label
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Message import Message_ProgressRange
    from OCP.RWGltf import RWGltf_CafWriter
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_DocumentTool

    path = PI5_STEP["path"]
    if not path.is_file():
        raise FileNotFoundError(f"{path} (download {PI5_STEP['url']} and unzip it there)")
    got = sha256(path)
    if got != PI5_STEP["sha256"]:
        raise ValueError(f"{path.name}: sha256 {got} != recorded {PI5_STEP['sha256']}")
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    XCAFApp_Application.GetApplication_s().NewDocument(TCollection_ExtendedString("MDTV-XCAF"), doc)
    reader = STEPCAFControl_Reader()
    reader.SetColorMode(True)
    reader.SetNameMode(True)
    if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.Transfer(doc):
        raise RuntimeError(f"cannot read {path}")
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    labels = Sequence_TDF_Label()
    st.GetFreeShapes(labels)
    shape = st.GetShape_s(labels.Value(1))

    # the PCB = the solid with the board's outline; its lower-left-bottom corner is the origin
    bw, bh = board.outline
    pcb, lo, hi = None, None, None
    zmin, zmax = 1e9, -1e9
    ex = TopExp_Explorer(shape, TopAbs_SOLID)
    while ex.More():
        box = Bnd_Box()
        BRepBndLib.Add_s(ex.Current(), box)
        c0, c1 = box.CornerMin(), box.CornerMax()
        x0, y0, z0, x1, y1, z1 = c0.X(), c0.Y(), c0.Z(), c1.X(), c1.Y(), c1.Z()
        zmin, zmax = min(zmin, z0), max(zmax, z1)
        if abs(x1 - x0 - bw) < 0.2 and abs(y1 - y0 - bh) < 0.2 and z1 - z0 < 2.5:
            pcb, lo, hi = ex.Current(), (x0, y0, z0), (x1, y1, z1)
        ex.Next()
    assert pcb is not None, "Pi 5 STEP: no 85 x 56 PCB solid found"
    vs = [(v.X, v.Y, v.Z) for v in Solid(pcb).vertices()]  # exact (Bnd_Box adds the tolerance)
    lo, hi = tuple(min(v[i] for v in vs) for i in range(3)), tuple(max(v[i] for v in vs) for i in range(3))
    origin = tuple(round(v, 4) for v in lo)
    holes = []
    for face in Solid(pcb).faces():
        sf = BRepAdaptor_Surface(face.wrapped)
        if sf.GetType() == GeomAbs_Cylinder and abs(sf.Cylinder().Radius() - board.pcb_hole_d / 2) < 0.06:
            p = sf.Cylinder().Location()
            holes.append((round(p.X() - origin[0], 2), round(p.Y() - origin[1], 2)))
    for hx, hy in board.holes:
        assert any(abs(hx - x) < 0.06 and abs(hy - y) < 0.06 for x, y in holes), \
            f"Pi 5 STEP: no Ø{board.pcb_hole_d} hole at ({hx}, {hy}); found {sorted(set(holes))}"
    assert zmax - hi[2] > lo[2] - zmin, "Pi 5 STEP: the tall parts are not on +z (top side)"
    info = {"pcb_t": round(hi[2] - lo[2], 3), "top_h": round(zmax - hi[2], 2),
            "bottom_h": round(lo[2] - zmin, 2), "origin": origin}

    BRepMesh_IncrementalMesh(shape, LIN_DEFL, False, 0.5, True)
    writer = RWGltf_CafWriter(TCollection_AsciiString(str(raw_glb)), True)
    writer.SetParallel(True)
    if not writer.Perform(doc, IndexedDataMap_TCollection_AsciiString_TCollection_AsciiString(),
                          Message_ProgressRange()):
        raise RuntimeError("glTF writer failed on the Pi 5 STEP")
    return Pos(-origin[0], -origin[1], -origin[2]), info


# ---------------------------------------------------------------------------
# GLB plumbing
# ---------------------------------------------------------------------------
YUP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float)  # Z-up -> glTF Y-up


def gl_vec(v_world_mm):
    """World direction/offset (mm, Z up) -> glTF (m, Y up)."""
    x, y, z = v_world_mm
    return [round(x / 1000, 6), round(z / 1000, 6), round(-y / 1000, 6)]


def wrap_root(glb, M_mm):
    """Put the whole GLB (metres, Z up) under one root node: M_mm (a rigid
    transform in mm, Z up), then Z-up -> Y-up."""
    M = M_mm.copy()
    M[:3, 3] /= 1000.0
    M = YUP @ M
    g = pygltflib.GLTF2().load(str(glb))
    scene = g.scenes[g.scene or 0]
    g.nodes.append(pygltflib.Node(name="placed", children=list(scene.nodes), matrix=[float(v) for v in M.T.flatten()]))
    scene.nodes = [len(g.nodes) - 1]
    g.save(str(glb))


def glb_stats(glb):
    g = pygltflib.GLTF2().load(str(glb))
    tris = sum(g.accessors[p.indices].count // 3 for m in g.meshes for p in m.primitives if p.indices is not None)
    return tris, sorted(n.name for n in g.nodes if n.name)


def gltfpack_cmd():
    exe = shutil.which("gltfpack")
    if exe:
        return [exe]
    if shutil.which("npx"):
        return ["npx", "-y", f"gltfpack@{GLTFPACK_VERSION}"]
    raise RuntimeError("gltfpack not found: install it (https://github.com/zeux/meshoptimizer) or Node.js for npx")


def pack(raw, out, keep_names=True, tri_budget=None):
    """gltfpack: meshopt compression; named nodes kept; simplify to a budget."""
    tris, _ = glb_stats(raw)
    cmd = gltfpack_cmd() + ["-i", str(raw), "-o", str(out), "-cc"]
    cmd.append("-kn" if keep_names else "-mm")  # named nodes kept, or instances merged per material
    if tri_budget and tris > tri_budget:
        cmd += ["-si", f"{tri_budget / tris:.3f}", "-sa"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not out.is_file():
        raise RuntimeError(f"gltfpack failed: {' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    tris2, _ = glb_stats(out)
    return tris, tris2


def write_group(name, parts, tmp, manifest, to_world=None, tri_budget=None):
    """parts: [(id, zh, cat, shape)] -> out/viewer/<name>.glb, one named mesh each."""
    kids = []
    for pid, zh, cat, shape in parts:
        shape = to_world(shape) if to_world else shape
        kids.append(tint(shape, pid, cat))
        manifest["nodes"][pid] = {"label": zh, "cat": cat}
    raw = tmp / f"{name}.raw.glb"
    if not export_gltf(Compound(label=name, children=kids), str(raw), binary=True,
                       linear_deflection=LIN_DEFL, angular_deflection=ANG_DEFL):
        raise RuntimeError(f"{name}: export_gltf failed")
    _, names = glb_stats(raw)
    missing = [pid for pid, *_ in parts if pid not in names]
    assert not missing, f"{name}: parts without a named node in the GLB: {missing}"
    out = OUT / f"{name}.glb"
    t0, t1 = pack(raw, out, keep_names=True, tri_budget=tri_budget)
    manifest["files"][name] = {"file": out.name, "bytes": out.stat().st_size, "triangles": t1,
                               "triangles_raw": t0, "parts": len(parts)}
    print(f"  {out.relative_to(ROOT)}: {len(parts)} parts, {t0} -> {t1} triangles, {out.stat().st_size / 1024:.0f} KiB")


# ---------------------------------------------------------------------------
# Display extras (display coords), from params.py / the layout only
# ---------------------------------------------------------------------------
def display_extras(L):
    out = []
    z_front = L["z_ledge"] + (P.ADHESIVE_T or 0.0) + P.COVER_T
    aa = S._box(P.DISPLAY_AA_CX - P.DISPLAY_AA_W / 2, P.COVER_H / 2 - P.DISPLAY_AA_H / 2,
                P.DISPLAY_AA_CX + P.DISPLAY_AA_W / 2, P.COVER_H / 2 + P.DISPLAY_AA_H / 2, z_front, z_front + 0.05)
    out.append(("display_active_area", f"显示区 AA {P.DISPLAY_AA_W} × {P.DISPLAY_AA_H}（[SPEC]，画在盖板正面）",
                "screen", aa, (0, 0, 75)))
    z_lcm_back = L["z_ledge"] - P.SCA_T - P.SENSOR_T - P.OCA_T - P.LCM_T
    a, b, c, d = P.LCM_FPC_ZONE
    out.append(("lcm_fpc_zone", f"LCM FPC / 座子区（[DWG]「LCM 座子」{c - a:.1f} × {d - b:.1f}，厚度为示意）", "fpc",
                S._box(a, b, c, d, z_lcm_back - 0.5, z_lcm_back), (0, 0, 25)))
    # touch FPC as routed by stand.touch_run: sensor edge -> slot -> flat run on the back
    tr = L["touch_run"]
    x0, sy, x1, y_end = tr["band"]
    z_s = L["z_ledge"] - P.SCA_T - P.SENSOR_T
    z_out = z_s - tr["drop"]
    t = FPC_T
    tail = S._box(x0, min(P.SENSOR_Y, sy), x1, max(P.SENSOR_Y, sy) + t, z_s - t, z_s)
    tail += S._box(x0, sy, x1, sy + t, z_out - t, z_s)
    tail += S._box(x0, sy, x1, y_end, z_out - t, z_out)
    out.append(("touch_fpc", f"触摸 FPC 尾巴（[DWG] 宽 {P.TOUCH_FPC_W:g}、长 {P.TOUCH_FPC_TAIL:g}；走线按 stand.touch_run，"
                             "折弯画成直角）", "fpc", tail, (0, 0, -18)))
    return out


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--screenshots", action="store_true",
                    help="also render out/viewer/screenshots/*.png (needs `pip install playwright` and Google Chrome)")
    ap.add_argument("--screenshots-only", action="store_true", help="only the screenshots, from the existing page")
    args = ap.parse_args()
    t_start = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    if not args.screenshots_only:
        with tempfile.TemporaryDirectory(prefix="sbc-viewer-") as d:  # uncompressed GLBs
            build(Path(d), t_start)
    if args.screenshots or args.screenshots_only:
        screenshots()


VIEWPORTS = {"desktop": (1440, 900), "phone": (375, 812)}
SHOTS = [  # (name, state for window.viewer.set); each is taken per theme and per viewport
    ("iso", dict(view="iso", board="taishanpi_3m", addons=[], explode=0)),
    ("back", dict(view="back", board="raspberry_pi_5", addons=[], explode=0)),
    ("exploded", dict(view="rear", board="taishanpi_3m", addons=[], explode=1)),
    ("back_1m", dict(view="back", board="taishanpi_1m", addons=[], explode=0)),
    ("addons", dict(view="rear", board="driver_board", addons=["top_clip", "sensor_pod", "poe_mount"], explode=0)),
]


def screenshots():
    """Headless Google Chrome (through playwright) on a local http.server:
    light and dark, desktop and phone width. Also checks, per theme and
    width: no console errors, no horizontal overflow, the theme class, the
    switch (clicked on its label) and the hover tooltip."""
    import functools
    import http.server
    import threading
    from playwright.sync_api import sync_playwright

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(OUT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
    shots = OUT / "screenshots"
    shots.mkdir(exist_ok=True)
    print("[screenshots]")
    problems = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True,
                                         args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                                               "--ignore-gpu-blocklist"])
            for theme in ("light", "dark"):
                for vp, (w, h) in VIEWPORTS.items():
                    tag = f"{vp}-{theme}"
                    ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme=theme,
                                              device_scale_factor=2 if w < 600 else 1)
                    # the page takes its theme from localStorage.theme, then from the system setting
                    ctx.add_init_script(f"try {{ localStorage.setItem('theme', '{theme}') }} catch (e) {{}}")
                    page = ctx.new_page()
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                    page.goto(url)
                    page.wait_for_function("window.viewer && window.viewer.ready", timeout=120_000)
                    page.screenshot(path=str(shots / f"{tag}-00_page_top.png"))
                    for i, (name, st) in enumerate(SHOTS, 1):
                        page.evaluate("s => window.viewer.set(s)", st)
                        page.evaluate("document.getElementById('model-card').scrollIntoView({block: 'start'})")
                        page.wait_for_timeout(700)
                        page.screenshot(path=str(shots / f"{tag}-{i:02d}_{name}.png"))
                    page.evaluate("document.getElementById('sources').scrollIntoView({block: 'end'})")
                    page.wait_for_timeout(300)
                    page.screenshot(path=str(shots / f"{tag}-{len(SHOTS) + 1:02d}_sources.png"))
                    # checks
                    facts = page.evaluate("""() => {
                        const m = document.getElementById('main-content'), de = document.documentElement;
                        return {dark: de.classList.contains('pf-v6-theme-dark'),
                                overflow: Math.max(de.scrollWidth - de.clientWidth, m.scrollWidth - m.clientWidth),
                                card: getComputedStyle(document.querySelector('.pf-v6-c-card')).backgroundColor,
                                sw: getComputedStyle(document.querySelector('.pf-v6-c-switch__toggle')).width}; }""")
                    if facts["dark"] != (theme == "dark"):
                        problems.append(f"{tag}: theme class wrong")
                    if facts["overflow"] > 0:
                        problems.append(f"{tag}: horizontal overflow {facts['overflow']} px")
                    page.evaluate("s => window.viewer.set(s)", dict(board="taishanpi_3m", addons=[], explode=0,
                                                                   view="rear"))
                    page.evaluate("document.getElementById('controls').scrollIntoView({block: 'end'})")
                    page.click("label[for=addon-poe_mount]")  # a switch is clicked on its label
                    page.wait_for_timeout(400)
                    if not page.evaluate("window.viewer.state.addons.has('poe_mount')"):
                        problems.append(f"{tag}: clicking the PoE switch label did nothing")
                    page.click("label[for=addon-poe_mount]")
                    tips = set()
                    if vp == "desktop":  # hover needs a mouse
                        page.evaluate("document.getElementById('model-card').scrollIntoView({block: 'start'})")
                        box = page.locator("#stage").bounding_box()
                        for fx in (0.3, 0.4, 0.5, 0.6, 0.7):
                            for fy in (0.3, 0.45, 0.6, 0.75):
                                page.mouse.move(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
                                page.wait_for_timeout(60)
                                t = page.evaluate("document.getElementById('tip').hidden ? '' : "
                                                  "document.getElementById('tip-text').textContent")
                                if t:
                                    tips.add(t)
                                    if len(tips) == 3:
                                        page.screenshot(path=str(shots / f"{tag}-{len(SHOTS) + 2:02d}_tooltip.png"))
                        if not tips:
                            problems.append(f"{tag}: no hover tooltip")
                    if errors:
                        problems.append(f"{tag}: console errors {errors}")
                    print(f"  {tag}: {len(SHOTS) + 2} shots, card background {facts['card']}, switch track "
                          f"{facts['sw']}, overflow {facts['overflow']} px, {len(tips)} tooltips")
                    ctx.close()
            browser.close()
    finally:
        srv.shutdown()
    for line in problems:
        print("  PROBLEM", line)
    if problems:
        raise SystemExit("screenshot checks failed")


def build(tmp, t_start):
    print("[case + stand]")
    C = S.build_display_case()
    R = S.build_stand(C)
    L, W = C["layout"], R["to_world"]
    Mw = mat(W(Solid.make_box(1, 1, 1)).location)  # display -> world (tilt + lift)
    Rw = Mw[:3, :3]

    def explode(d):  # display-coords offset (mm) -> glTF offset (m)
        return gl_vec(Rw @ np.array(d, float))

    manifest = {"nodes": {}, "files": {}, "explode": {}, "boards": [], "addons": [], "cats": CATS}

    # --- core ---------------------------------------------------------------
    frame_l, frame_r, back_l, back_r = C["split"]
    zh_dummy = {"cover_glass": (f"盖板玻璃 {P.COVER_W} × {P.COVER_H} × {P.COVER_T}（[DWG]）", "glass", (0, 0, 75)),
                "touch_sensor": (f"触摸 sensor {P.SENSOR_W} × {P.SENSOR_H} × {P.SENSOR_T}（[DWG]）", "sensor", (0, 0, 50)),
                "lcm": (f"LCM {P.LCM_W} × {P.LCM_H} × {P.LCM_T}（[DWG]/[SPEC]）", "lcm", (0, 0, 25))}
    core = [("frame_left", "边框 左半（PETG）", "petg", frame_l, (-30, 0, 0)),
            ("frame_right", "边框 右半（PETG）", "petg", frame_r, (30, 0, 0)),
            (back_l.label, "背板 左半（PETG）", "petg", S.back_plate_to_assembly(back_l), (-30, 0, -40)),
            (back_r.label, "背板 右半（PETG）", "petg", S.back_plate_to_assembly(back_r), (30, 0, -40))]
    if C.get("tray") is not None:
        core.append(("board_tray", "板托（PETG，拧在边框铜螺母上）", "petg", C["tray"], (0, 0, -75)))
    for d in C["dummy"]:
        zh, cat, ex = zh_dummy[d.label]
        core.append((d.label, zh, cat, d, ex))
    core += display_extras(L)
    for pid, _, _, _, ex in core:
        manifest["explode"][pid] = explode(ex)
    parts = [(pid, zh, cat, W(shape)) for pid, zh, cat, shape, _ in core]
    parts.append(("stand", "支架（PETG，VESA 75 / M4）", "petg_stand", R["stand"]))
    manifest["explode"]["stand"] = explode((0, 0, -190))
    write_group("core", parts, tmp, manifest)

    # --- standoffs: one set per hole pattern --------------------------------
    D = bay_to_display(L)
    sets = {"bay": [(x, y) for b, x, y in L["board_holes"] if b.name == "bay"]}
    for b in B.ENABLED_BOARDS:
        own = [(x, y) for bb, x, y in L["board_holes"] if bb.name == b.name]
        if own:
            sets[b.name] = own
    parts, so_h = [], None
    for key, pos in sets.items():
        shape, so_h = standoffs(L, pos)
        zh = f"M2.5 黄铜六角铜柱 × {len(pos)}（{so_h:g} mm，{'Pi 孔位' if key == 'bay' else key + ' 自己的孔位'}）"
        parts.append((f"standoffs_{key}", zh, "brass", W(shape)))
        manifest["explode"][f"standoffs_{key}"] = explode((0, 0, -100))
    write_group("standoffs", parts, tmp, manifest)

    # --- boards -------------------------------------------------------------
    print("[boards]")
    board_ex = explode((0, 0, -135))

    def add_board(board, zh, kind, source, file_key, note="", bid=None):
        check_board_holes(L, board, D)
        manifest["boards"].append({
            "id": bid or board.name, "label": zh, "kind": kind, "source": source, "file": file_key, "note": note,
            "standoffs": f"standoffs_{board.name}" if board.name in sets else "standoffs_bay",
            "explode": board_ex})

    def placeholder(board, prefix, zh, why, bid=None):
        ps = placeholder_board(board, prefix, zh, "占位")
        key = f"board_{bid or board.name}"
        write_group(key, [(a, b_, c, D * s) for a, b_, c, s in ps], tmp, manifest, to_world=W)
        add_board(board, zh, "占位", why, key, bid=bid)

    for name, zh, prefix in (("taishanpi_3m", "泰山派 3M (RK3576)", "t3m"), ("taishanpi_1m", "泰山派 1M (RK3566)", "t1m")):
        board = B.ALL_BOARDS[name]
        try:
            got = lceda_board(name, zh, prefix)
        except Exception as e:  # noqa: BLE001
            print(f"  {name}: LCEDA project unusable ({type(e).__name__}: {e})")
            got = None
        if got is None:
            placeholder(board, prefix, zh, f"未找到 {LCEDA[name][0]} 下的 LCEDA 工程：只画 boards.py 的外形和接口")
            continue
        ps, stats, geo = got
        board_overlay(name, zh, geo, stats, OUT / "screenshots" / f"overlay_{name}.png")
        manifest.setdefault("placement", {})[name] = {k: v for k, v in stats.items() if k.startswith("placement")}
        place = D * native_1m_to_bay() if name == "taishanpi_1m" else D
        write_group(f"board_{name}", [(a, b_, c, place * s) for a, b_, c, s in ps], tmp, manifest, to_world=W)
        n_ass = stats.get("height: ASSUMED", 0)
        src = (f"厂商 LCEDA Pro PCB 工程（{stats['file']}，仓库外）：板外形、孔位、{stats['components']} 个元件的位置/层/"
               f"角度/封装外形 → 包络盒。工程内不含 3D 实体（只有在线库 uuid）。高度：{stats['components'] - n_ass} 个有依据"
               f"（boards.py 数据手册 / 3D 模型尺寸 / 封装名），{n_ass} 个按封装类别 ASSUMED。"
               "摆放规则（顶层只旋转，底层先 Y 镜像再旋转）已用铜皮核对：见 screenshots/overlay_" + name + ".png。")
        add_board(board, zh, "简化", src, f"board_{name}")
        print(f"    {name}: {stats}")

    pi, pi4 = pi_boards()
    try:
        raw = tmp / "board_raspberry_pi_5.raw.glb"
        A, info = pi5_step_to_glb(raw, pi)
        wrap_root(raw, Mw @ mat(D) @ mat(A))
        out = OUT / "board_raspberry_pi_5.glb"
        t0, t1 = pack(raw, out, keep_names=False, tri_budget=PI_TRIS)
        manifest["files"]["board_raspberry_pi_5"] = {"file": out.name, "bytes": out.stat().st_size, "triangles": t1,
                                                     "triangles_raw": t0, "parts": 1}
        print(f"  {out.relative_to(ROOT)}: official STEP {info}, {t0} -> {t1} triangles, "
              f"{out.stat().st_size / 1024:.0f} KiB")
        add_board(pi, "树莓派 5", "真实",
                  f"Raspberry Pi Ltd 官方 STEP：{PI5_STEP['file']}（{PI5_STEP['url']}，sha256 {PI5_STEP['sha256'][:16]}…，"
                  f"{PI5_STEP['licence']}）。网格由 {t0} 简化到 {t1} 个三角形；颜色来自 STEP。",
                  "board_raspberry_pi_5", note="官方模型仅供外观和装配参考，不保证精度（MIT 许可，见同目录 LICENSE-raspberry-pi-5-step.txt）",
                  bid="raspberry_pi_5")
        manifest["pi5_step"] = {k: str(v) for k, v in PI5_STEP.items() if k != "path"}
    except Exception as e:  # noqa: BLE001
        print(f"  raspberry_pi_5: official STEP unusable ({type(e).__name__}: {e})")
        placeholder(pi, "rpi5", "树莓派 5", f"官方 STEP 不可用（{e}）：只画 boards.py 的外形", bid="raspberry_pi_5")

    # Pi 4: no official STEP exists (see PI4_STEP) -> outline and holes only
    placeholder(pi4, "rpi4", "树莓派 4",
                "Raspberry Pi 官方没有发布 Pi 4 的 STEP（产品资料页只有机械图 PDF/DXF）。这里只画 85 × 56 的板外形和 "
                "58 × 49 的孔位（与 Pi 5 相同，来自 boards.py），没有元件。", bid="raspberry_pi_4")

    placeholder(B.DRIVER_BOARD, "drv", "驱动板（未设计）",
                "驱动板还没设计：boards.DRIVER_BOARD 的外形、孔位和接口约束位置（docs/driver-board-constraints.md），"
                "接口尺寸均为 ASSUMED")

    # --- removable case feet (core part, fitted only to lie the case flat) ---
    if C.get("feet"):
        fp = [(f.label, f"外壳脚 {i + 1}（可拆，PETG；平放时装上）", "petg", f, (0, 0, -60))
              for i, f in enumerate(C["feet"])]
        for pid, _, _, _, ex in fp:
            manifest["explode"][pid] = explode(ex)
        write_group("case_feet", [(a, b_, c, s_) for a, b_, c, s_, _ in fp], tmp, manifest, to_world=W)
        manifest["addons"].append({"id": "case_feet", "label": "外壳脚（可拆，平放用）", "file": "case_feet",
                                   "needs": None})

    # --- optional modules ---------------------------------------------------
    print("[optional modules]")
    zh_addon = {"top_clip": "顶部夹", "sensor_pod": "传感器舱", "poe_mount": "PoE 位"}
    built = addon_parts(load_addons(), C)
    for key in ADDON_MODULES:
        if key not in built:
            continue
        ps = built[key]
        for pid, _, _, _, ex in ps:
            manifest["explode"][pid] = explode(ex)
        write_group(f"addon_{key}", [(a, b_, c, s) for a, b_, c, s, _ in ps], tmp, manifest, to_world=W)
        manifest["addons"].append({"id": key, "label": zh_addon[key], "file": f"addon_{key}",
                                   "needs": "top_clip" if key == "sensor_pod" else None})

    # --- page ---------------------------------------------------------------
    bb = R["assembly"].bounding_box()
    lo, hi = gl_vec((bb.min.X, bb.min.Y, bb.min.Z)), gl_vec((bb.max.X, bb.max.Y, bb.max.Z))
    manifest["scene"] = {
        "min": [min(a, b) for a, b in zip(lo, hi)], "max": [max(a, b) for a, b in zip(lo, hi)],
        "front": gl_vec(Rw @ np.array([0, 0, 1000.0])),  # unit vector out of the glass
        "up": gl_vec(Rw @ np.array([0, 1000.0, 0])),  # the display's own +Y
        "tilt_deg": P.TILT_DEG}
    manifest["build"] = {"three": THREE_VERSION, "gltfpack": GLTFPACK_VERSION, "patternfly": PF_VERSION,
                         "date": time.strftime("%Y-%m-%d"), "standoff_h": so_h,
                         "tray": C.get("tray") is not None}
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("__THREE_VERSION__", THREE_VERSION).replace("__PF_VERSION__", PF_VERSION)
    html = html.replace("__MANIFEST__", json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))
                        .replace("</", "<\\/"))
    (OUT / "index.html").write_text(html, encoding="utf-8")
    lic = REF / "rpi5" / "step" / "LICENSE.txt"  # the Pi 5 STEP's MIT licence ships next to its model
    if lic.exists():
        shutil.copy2(lic, OUT / "LICENSE-raspberry-pi-5-step.txt")
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "README.md").write_text(README_SNIPPET, encoding="utf-8")

    total = 0
    print("[out/viewer]")
    for f in sorted(OUT.iterdir()):
        if f.is_file() and f.suffix in (".html", ".glb"):
            total += f.stat().st_size
            print(f"  {f.name:32s} {f.stat().st_size / 1024:8.1f} KiB")
    print(f"  page + models: {total / 1024 / 1024:.2f} MiB (limit 10), built in {time.time() - t_start:.0f} s")
    if total > 10 * 1024 * 1024:
        raise SystemExit("page + models exceed 10 MiB")


README_SNIPPET = """# 3D 预览 (out/viewer)

由 `tools/build_viewer.py` 生成，模型直接来自 build123d 装配体。

```
.venv/bin/python tools/build_viewer.py      # 重新生成 index.html + *.glb
python3 -m http.server -d out/viewer        # 然后打开 http://localhost:8000/
```

直接双击 `index.html`（file://）时浏览器会拦截模型的 fetch，所以要用上面的本地服务器。
three.js 和 PatternFly 6 的 CSS 从 cdn.jsdelivr.net 加载（版本写死），打开时需要联网。
加 `--screenshots` 会用无头 Chrome 截图到 `out/viewer/screenshots/`（浅色/深色 × 桌面/手机宽度）。

树莓派 5 的模型来自 Raspberry Pi Ltd 官方 STEP（MIT 许可，见 manifest.json 里的 pi5_step）；
树莓派 4 没有官方 STEP，只画板外形和孔位；泰山派 3M / 1M 是按厂商 PCB 工程生成的简化包络模型
（摆放核对图见 `screenshots/overlay_*.png`）；驱动板是占位模型。
"""

if __name__ == "__main__":
    main()
