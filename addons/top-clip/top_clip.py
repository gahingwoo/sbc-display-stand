"""Top module clip (optional part): clips onto the top edge of the case,
outside the cover glass, and carries a camera and/or the sensor pod.

Why outside: the cover glass covers the whole front and its border is opaque
ink, so a camera behind the glass sees nothing.

Coordinates: display front coords (x right, y up, z towards the viewer).
Cross-section (y, z) over the case's top edge:
  front lip  - over the glass border (on the ink), WALL thick
  floor      - across the top edge, WALL thick
  body       - above the case: camera pocket / pod bay, open at a clip end
  snap arm   - down the back, behind the back plate; a hook catches under a
               rail on the back plate's outer face (CLIP_HOOK undercut)
The arm is a cantilever (root at the body, CLIP_ARM_L free length), split
into segments that skip the frame screw heads on the back and the camera FFC.

Printing: on its side (cross-section on the bed, X up). Every face is
vertical or follows the X extrusion; segment and hook ends facing -X are cut
at 45 degrees; pockets open at the clip ends; the lens hole is a teardrop.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _d in (os.path.join(_HERE, "..", "..", "src"), _HERE):
    _d = os.path.abspath(_d)
    if _d not in sys.path:
        sys.path.insert(0, _d)

import math

from build123d import Polyline, Pos, Rot, Vector, extrude, make_face

import boards as B  # noqa: E402
import clip_params as P  # noqa: E402  (core params + this add-on's)
import stand as S  # noqa: E402

LIMIT_DEG = 45.0


def _prism_yz(pts, x0, x1):
    """Polygon in the (y, z) plane, extruded along X from x0 to x1."""
    face = make_face(Polyline(*[(x0, y, z) for y, z in pts], close=True))
    return extrude(face, amount=x1 - x0, dir=(1, 0, 0))


def _prism_xz(pts, y0, y1):
    """Polygon in the (x, z) plane, extruded along Y from y0 to y1."""
    face = make_face(Polyline(*[(x, y0, z) for x, z in pts], close=True))
    return extrude(face, amount=y1 - y0, dir=(0, 1, 0))


def _bevel_block(x0, x1, z_lo, z_hi, y0, y1):
    """Box whose -X end is cut at 45 degrees across Z (printable on its side)."""
    d = z_hi - z_lo
    return _prism_xz([(x0 + d, z_lo), (x1, z_lo), (x1, z_hi), (x0, z_hi)], y0, y1)


def snap_strain():
    """Cantilever snap (constant rectangular section): strain at the root for
    a deflection equal to the hook undercut. eps = 1.5 * t * y / L^2."""
    t, y, length = P.CLIP_ARM_T, P.CLIP_HOOK, P.CLIP_ARM_L
    eps = 1.5 * t * y / length ** 2
    calc = (f"eps = 1.5 * t * y / L^2 = 1.5 * {t:g} * {y:g} / {length:g}^2 = {eps * 100:.2f} % "
            f"(allowed {P.PETG_ALLOW_STRAIN * 100:g} %, PETG)")
    return eps, calc


def _z_levels(L):
    """Z levels of the clip cross-section (display coords)."""
    zf, zb = L["z_top"], -P.PLATE_T
    g, T, H = P.CLIP_GAP, P.WALL, P.CLIP_HOOK
    z_arm_in = zb - H - g
    z_back = z_arm_in + P.CLIP_SLOT
    return {"zf": zf, "zb": zb, "arm_in": z_arm_in, "arm_out": z_arm_in - P.CLIP_ARM_T,
            "back": z_back, "front": zf + g + T, "bay_back": z_back + T, "bay_front": zf + g + T + 1}


def bay_ramp(L):
    """In 'both' the pod bay opens at the -X end (the camera takes +X), so its
    far end wall faces down when printed on its side: it is a 45-degree ramp
    across the bay depth, and the bay is longer by that depth."""
    z = _z_levels(L)
    return z["bay_front"] - z["bay_back"]


def variant_length(variant, L):
    cw, T = P.CAM_MODULE[0], P.WALL
    pw = P.POD_OUTLINE[0]
    return {"camera_only": cw + 2 * T, "sensors_only": pw + 2 * T,
            "both": cw + pw + 3 * T + bay_ramp(L), "blank": cw + 2 * T}[variant]


def arm_gaps(L):
    """X intervals on the top edge where a snap arm may sit: between the
    top-row frame screw heads (washer keep-out + CLIP_GAP), inside the plate."""
    y_top = max(y for _, y in L["frame_screws"])
    heads = sorted(x for x, y in L["frame_screws"] if abs(y - y_top) < 1e-6)
    keep = P.SCREW_HEAD_KEEP_D / 2 + P.CLIP_GAP
    x_lo, x_hi = L["outline"][0] + L["outline_r"], L["outline"][2] - L["outline_r"]
    edges = [x_lo] + [v for h in heads for v in (h - keep, h + keep)] + [x_hi]
    gaps = []
    for a, b in zip(edges[0::2], edges[1::2]):
        if b > a:
            gaps.append((a, b))
    return gaps


def _cut(intervals, a, b):
    out = []
    for x0, x1 in intervals:
        if b <= x0 or a >= x1:
            out.append((x0, x1))
            continue
        if a > x0:
            out.append((x0, a))
        if b < x1:
            out.append((b, x1))
    return out


def arm_segments(L, x0, x1, ffc=None):
    """Snap-arm segments for a clip spanning x0..x1 (minus an FFC band)."""
    segs = [(max(a, x0), min(b, x1)) for a, b in arm_gaps(L) if min(b, x1) > max(a, x0)]
    if ffc:
        segs = _cut(segs, ffc[0] - P.CLIP_GAP, ffc[1] + P.CLIP_GAP)
    return [(a, b) for a, b in segs if b - a >= P.CLIP_ARM_T * 2]


def camera_paths(L, boards=None):
    """For each enabled board with CSI connectors: the camera FFC length as a
    function of the camera's X on the top edge. Path: connector -> past the
    board edge on its entry side (FFC_STANDOFF_CLEARANCE) -> straight to the
    top edge at X -> into the clip (CLIP_GAP + floor + CAM_FPC_EXIT)."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    y_top = L["outline"][3]
    hop = P.CLIP_GAP + P.WALL + P.CAM_FPC_EXIT
    out, warnings = {}, []
    for b in boards:
        csi = [c for c in (b.connectors or ()) if c.kind == "csi"]
        if b.connectors is None:
            warnings.append(f"{b.name}: CSI connector position unknown (TODO in boards.py): camera reach not checked")
            continue
        if not csi:
            if any(c.kind.startswith("csi") for c in b.connectors):
                warnings.append(f"{b.name}: top-entry CSI connector (15P), camera FFC route not modelled: not checked")
            continue
        bw, bh = b.outline
        paths = []
        for con in csi:
            cx0, cy0, cx1, cy1 = con.rect
            ccx, ccy = (cx0 + cx1) / 2, (cy0 + cy1) / 2
            hw = con.ffc_w / 2
            c = P.FFC_STANDOFF_CLEARANCE
            dx, dy = S._ENTRY[con.entry]
            ax = ccx if dx == 0 else (bw + hw + c if dx > 0 else -hw - c)
            ay = ccy if dy == 0 else (bh + hw + c if dy > 0 else -hw - c)
            pc = S.bay_map(L["board_origin"], ccx, ccy)
            pa = S.bay_map(L["board_origin"], ax, ay)
            paths.append((con, pc, pa, hw, hop))
        out[b.name] = paths
    return out, warnings


def cam_fpc_len(board_name):
    """Camera FFC length for that board: CAM_FPC_LEN, or a board-specific
    one (CAM_FPC_LEN_BOARD) where the CSI connector sits far from the top."""
    return P.CAM_FPC_LEN_BOARD.get(board_name, P.CAM_FPC_LEN)


def camera_length(path, x, y_top):
    con, pc, pa, hw, hop = path
    return (math.hypot(pa[0] - pc[0], pa[1] - pc[1]) + math.hypot(x - pa[0], y_top - pa[1]) + hop)


def clip_layout(L, boards=None):
    """Positions of the four variants, the camera X range, the strain check."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    y_top = L["outline"][3]
    cw, T = P.CAM_MODULE[0], P.WALL
    paths, warnings = camera_paths(L, boards)
    mr = S.board_mount_r()
    bmap = {b.name: b for b in boards}
    path_board = {id(pth): bmap[bn] for bn, pl in paths.items() for pth in pl}
    ox0, ox1 = L["outline"][0], L["outline"][2]

    def cam_ok(x, path):
        if camera_length(path, x, y_top) > cam_fpc_len(path_board[id(path)].name):
            return False
        con, pc, pa, hw, hop = path
        mounts = S.mounts_for(L, path_board[id(path)])
        g1, _ = S._band_gap(pc, pa, hw, mounts, mr)
        g2, _ = S._band_gap(pa, (x, y_top), hw, mounts, mr)
        if min(g1, g2) < P.FFC_STANDOFF_CLEARANCE - 1e-9:
            return False
        x0, x1 = x - cw / 2 - T, x + cw / 2 + T
        if x0 < ox0 or x1 > ox1:
            return False
        ffc = (x - hw, x + hw)
        return sum(b - a for a, b in arm_segments(L, x0, x1, ffc)) >= P.CLIP_ARM_W
    res = {"warnings": warnings, "boards": {}}
    for bname, plist in paths.items():
        best = None
        for path in plist:
            xs = [ox0 + 0.5 * i for i in range(int((ox1 - ox0) / 0.5) + 1)]
            ok = [x for x in xs if cam_ok(x, path)]
            iv = []
            for x in ok:
                if iv and abs(x - iv[-1][1] - 0.5) < 1e-6:
                    iv[-1][1] = x
                else:
                    iv.append([x, x])
            if iv:
                widest = max(iv, key=lambda r: r[1] - r[0])
                if best is None or widest[1] - widest[0] > best[1][1] - best[1][0]:
                    best = (path, widest, iv)
        res["boards"][bname] = best
    # camera X: shared by all boards with a CSI (intersection of their best ranges)
    ranges = [b[1] for b in res["boards"].values() if b]
    if res["boards"] and not all(res["boards"].values()):
        none = [n for n, b in res["boards"].items() if not b]
        raise AssertionError("camera FFC can't reach the top edge for: "
                             + ", ".join(f"{n} ({cam_fpc_len(n):g} mm)" for n in none))
    if ranges:
        lo, hi = max(r[0] for r in ranges), min(r[1] for r in ranges)
        if lo > hi:
            raise AssertionError("no common camera X for all boards with a CSI connector")
        cam_x = (lo + hi) / 2
        res["cam_range"] = (lo, hi)
    else:
        cam_x = P.COVER_W / 2
        res["cam_range"] = None
    res["cam_x"] = cam_x
    hw_cam = max((b[0][3] for b in res["boards"].values() if b), default=0)
    res["ffc_band"] = (cam_x - hw_cam, cam_x + hw_cam) if hw_cam else None
    # variant X spans: camera at the +X end (open pocket) for camera variants;
    # the others centred on the cover
    spans = {}
    for v in P.TOP_CLIP_VARIANTS:
        n = variant_length(v, L)
        if v in ("camera_only", "both"):
            x1 = cam_x + cw / 2 + T
            spans[v] = (x1 - n, x1)
        else:
            spans[v] = (P.COVER_W / 2 - n / 2, P.COVER_W / 2 + n / 2)
    res["spans"] = spans
    bad = []
    for v, (x0, x1) in spans.items():
        ffc = res["ffc_band"] if v in ("camera_only", "both") else None
        segs = arm_segments(L, x0, x1, ffc)
        if sum(b - a for a, b in segs) < P.CLIP_ARM_W - 1e-9:
            bad.append(f"{v}: snap arm length {sum(b - a for a, b in segs):.1f} < CLIP_ARM_W {P.CLIP_ARM_W:g}")
        if x0 < ox0 or x1 > ox1:
            bad.append(f"{v}: clip {x0:.1f}..{x1:.1f} leaves the case width")
        res.setdefault("segments", {})[v] = segs
    eps, calc = snap_strain()
    res["strain"] = (eps, calc)
    if eps > P.PETG_ALLOW_STRAIN + 1e-12:
        bad.append(f"snap strain {calc}")
    # the front lip must stay on the glass's ink border (above the cover V.A)
    va_top = (P.COVER_H + P.COVER_VA_H) / 2
    res["lip_on_ink"] = (y_top - P.CLIP_FRONT_LIP) - va_top
    if res["lip_on_ink"] < 0:
        bad.append(f"front lip reaches {-res['lip_on_ink']:.2f} mm into the visible area")
    if bad:
        raise AssertionError("Top clip:\n  " + "\n  ".join(bad))
    return res


def build_clip(L, C, variant):
    """The clip for `variant`, in display coords (assembly position)."""
    x0, x1 = C["spans"][variant]
    y1, zf, zb = L["outline"][3], L["z_top"], -P.PLATE_T
    g, T, H = P.CLIP_GAP, P.WALL, P.CLIP_HOOK
    z_arm_in = zb - H - g
    z_arm_out = z_arm_in - P.CLIP_ARM_T
    z_back = z_arm_in + P.CLIP_SLOT  # body back face, CLIP_SLOT clear of the arm
    z_front = zf + g + T
    yf0, yf1 = y1 + g, y1 + g + T  # floor over the case edge
    cw, ch, cd = P.CAM_MODULE
    pw, ph, pd = P.POD_OUTLINE
    hmod = {"camera_only": ch, "sensors_only": ph, "both": max(ch, ph), "blank": 0.0}[variant]
    y_body1 = yf1 + hmod + (T if hmod else 0)
    y_c = y1 - P.RAIL_W - g  # hook catch face, just below the rail
    y_root = y_c + P.CLIP_ARM_L
    y_body1 = max(y_body1, y_root + T)
    # body (incl. floor) + front lip, full length
    part = _prism_yz([(yf0, z_back), (y_body1, z_back), (y_body1, z_front), (y1 - P.CLIP_FRONT_LIP, z_front),
                      (y1 - P.CLIP_FRONT_LIP, zf + g), (yf0, zf + g)], x0, x1)
    # snap arm segments, each with root block and hook, -X ends at 45 degrees
    ffc = C["ffc_band"] if variant in ("camera_only", "both") else None
    for a, b in arm_segments(L, x0, x1, ffc):
        part += _bevel_block(a, b, z_arm_out, z_arm_in, y_c - T, y_root)  # arm
        part += _bevel_block(a, b, z_arm_out, z_back + 0.5, y_root - T, y_root)  # root block
        lead = _prism_yz([(y_c - T - H, z_arm_in), (y_c - T, z_arm_in + H), (y_c, z_arm_in + H), (y_c, z_arm_in)],
                         a - 1, b + 1)
        part += lead & _bevel_block(a, b, z_arm_in, z_arm_in + H, y_c - T - H - 1, y_c + 1)  # hook
    # pockets: camera at the +X end, pod bay at the -X end, both open at the end
    if variant in ("camera_only", "both"):
        cx = C["cam_x"]
        part -= S._box(cx - cw / 2, yf1, x1 + 1, yf1 + ch, z_back + T, zf + g)  # module, slides in from +X
        ly = yf1 + ch / 2
        part -= S._teardrop_cutter(Vector(cx, ly, zf), Vector(0, 0, 1), P.CAM_LENS_D / 2, g + T + 2)  # lens
        hw = (C["ffc_band"][1] - C["ffc_band"][0]) / 2 if C["ffc_band"] else 8.0
        part -= S._box(cx - hw - g, yf0 - 1, x1 + 1, yf1 + 0.5, z_back - 0.01, z_back + T)  # FFC exit, open at +X
    zl = _z_levels(L)
    if variant == "sensors_only":  # pod bay open at the front and at +X (slides in from +X)
        part -= S._box(x1 - T - pw, yf1, x1 + 1, yf1 + ph, zl["bay_back"], zl["bay_front"])
    if variant == "both":  # pod bay open at the front and at -X, far wall a 45-degree ramp
        d = bay_ramp(L)
        xe = x0 + T + pw + d
        part -= _prism_xz([(x0 - 1, zl["bay_back"]), (xe - d, zl["bay_back"]), (xe, zl["bay_front"]),
                       (x0 - 1, zl["bay_front"])], yf1, yf1 + ph)
    part.label = f"top_clip_{variant}"
    return part


def clip_to_print(part):
    """Display coords -> print orientation: on its side, X up."""
    p = Rot(0, -90, 0) * part
    bb = p.bounding_box()
    p = Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * p
    p.label = part.label
    return p


def rail(L):
    """Catch rail on the back plate's outer face along the top edge (front
    coords; z from the outer face outwards = negative in assembly)."""
    x0, x1 = L["outline"][0] + L["outline_r"], L["outline"][2] - L["outline_r"]
    y1 = L["outline"][3]
    return (x0, y1 - P.RAIL_W, x1, y1)
