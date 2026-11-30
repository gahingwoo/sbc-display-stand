"""Board tray (owner decision, DECISIONS.md 63-66): a separate printed plate
that carries the board standoffs and is screwed to the FRAME bosses through
the back plate, so a press on the board goes into the frame, not into the
back plate.

Coordinates: display FRONT coords like the rest of the case (x right, y up).
The tray lies flat on the back plate's outer face: its plate-side face at
z = -PLATE_T, its top (board side) at z = -(PLATE_T + TRAY_T).

Mounting (see params "Board tray"):
  - M2.5 heat-set inserts in the tray at every standoff position of
    L["board_holes"] (any number of boards / hole patterns);
  - M2.5 male-female hex standoffs (TRAY_STANDOFF_H) screw into the inserts,
    so the board stays at STANDOFF_H above the back plate's outer face;
  - the frame screws at the tray's corners (TRAY_SCREW_L) go through the
    tray and the back plate into the frame inserts.
  No screw head sits in the cavity behind the LCM any more: the standoff
  stud ends inside the back plate's board hole.

Print orientation: plate-side face down; every opening is a through-opening,
so nothing overhangs.

Deflection: a grillage (beam lattice) model of the tray, see
tray_deflection().
"""

import math

import numpy as np
from build123d import Align, Cone, Cylinder, Pos, Rot
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

import params as P
import stand as S


def _mounts(L):
    """Unique standoff positions [(x, y)] and the board sets {board: [(x, y)]}
    (one set per board / hole pattern in L["board_holes"])."""
    pos, sets = [], {}
    for b, x, y in L["board_holes"]:
        key = (round(x, 3), round(y, 3))
        if key not in [(round(a, 3), round(c, 3)) for a, c in pos]:
            pos.append((x, y))
        sets.setdefault(getattr(b, "name", str(b)), []).append((x, y))
    return pos, sets


def collar_top():
    """FPC slot collar top above the back plate's outer face."""
    return max(P.PLATE_T, 2 * P.FPC_MIN_BEND_R) - P.PLATE_T


def clip_arm_low_y(L):
    """Lowest Y of the top clip's snap arm hook (top_clip.build_clip:
    y_c - T - H, with y_c = outline top - RAIL_W - CLIP_GAP)."""
    return L["outline"][3] - P.RAIL_W - P.CLIP_GAP - P.CLIP_ARM_T - P.CLIP_HOOK


def tray_layout(L):
    """Plan of the tray (front coords). Returns a dict; asserts nothing
    (check_tray does)."""
    g = P.TRAY_GAP
    hr = P.SCREW_HEAD_KEEP_D / 2
    br = P.INSERT_HOLE_D / 2 + P.WALL  # insert boss: hole + one WALL
    mounts, sets = _mounts(L)
    ox0, oy0, ox1, oy1 = L["outline"]
    bx0, by0, bx1, by1 = L["bay"]
    # X: from the bay's (or the leftmost insert boss's) left edge to the
    # right edge rib (TRAY_GAP clear), else to the outline's straight part.
    x0 = min(bx0, min(x - br for x, _ in mounts))
    right_ribs = [r[0] for r in L["ribs"] if r[0] > (ox0 + ox1) / 2]
    x1 = (min(right_ribs) if right_ribs else ox1 - L["outline_r"]) - g
    # Y: down to the bottom frame screws' washers, up to CLIP_GAP below the
    # top clip's snap arm (the top screws get pads in the arm gaps).
    supports = [(x, y) for x, y in L["frame_screws"] if x0 + hr <= x <= x1 - hr + 1e-9]
    ys = sorted({round(y, 6) for _, y in supports})
    if len(ys) < 2:
        raise AssertionError(f"board tray: needs frame screws in two rows inside X {x0:.2f}..{x1:.2f}, got {supports}")
    y0 = max(min(ys) - hr, oy0)
    y1 = clip_arm_low_y(L) - P.CLIP_GAP
    rail_y0 = oy1 - P.RAIL_W
    pad_y1 = rail_y0 - g  # pads stop TRAY_GAP below the clip catch rail
    box = (x0, y0, x1, y1)
    openings = []
    for k, c in L["collars"].items():
        openings.append((f"{k} slot collar", S._grow(c, g)))
    for v in L["vents"]:
        openings.append(("vent", v))
    kr = P.KEYHOLE_HEAD_D / 2
    for x, y in L["keyholes"]:
        openings.append(("keyhole", S._grow((x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + kr), g)))
    openings = [(n, r) for n, r in openings if S._overlap(r, (x0, y0, x1, pad_y1))]
    # an opening that would leave less than WALL to the tray edge runs out
    # through the edge (no thin strip)
    out = []
    for n, (a, b, c, d) in openings:
        if a - x0 < P.WALL:
            a = min(a, x0 - 1)
        if x1 - c < P.WALL:
            c = max(c, x1 + 1)
        if b - y0 < P.WALL:
            b = min(b, y0 - 1)
        if y1 - d < P.WALL:
            d = max(d, pad_y1 + 1)
        out.append((n, (a, b, c, d)))
    T = {"box": box, "supports": supports, "pad_r": hr, "pad_keep_r": hr - g, "pad_y1": pad_y1,
         "openings": out, "mounts": mounts, "sets": sets, "boss_r": br, "corner_r": P.WALL,
         "z0": -P.PLATE_T, "z1": -P.PLATE_T - P.TRAY_T}
    return T


def material(T, x, y):
    """Is (x, y) tray material (plan view)? Small holes (inserts, screws) are
    filled with metal and count as material for the stiffness model."""
    x0, y0, x1, y1 = T["box"]
    pad = any(math.hypot(x - sx, y - sy) <= T["pad_r"] for sx, sy in T["supports"]) and y <= T["pad_y1"]
    inside = (x0 <= x <= x1 and y0 <= y <= y1) or pad
    if not inside:
        return False
    if any(math.hypot(x - sx, y - sy) <= T["pad_keep_r"] for sx, sy in T["supports"]):
        return True
    return not any(a <= x <= c and b <= y <= d for _, (a, b, c, d) in T["openings"])


def _grillage(T, supports, loads, h):
    """Grillage (beam lattice) plate model on an h grid. Each grid beam
    stands for a strip h wide (times the material fraction across it):
    bending I = b t^3 / 12, torsion J = b t^3 / 6 (Hambly), E and
    G = E / 2(1 + nu). Node dofs: w, dw/dx, dw/dy. supports: [(x, y, r)]
    w = 0 within r; loads: [(x, y, r, F)] spread over the nodes within r.
    Checked against Timoshenko (simply supported square, centre load):
    1.23x the plate value, i.e. conservative."""
    t, E = P.TRAY_T, P.PRINT_E
    G = E / (2 * (1 + P.PRINT_NU))
    x0, y0, x1, y1 = T["box"]
    pads = [(sx - T["pad_r"], sy - T["pad_r"], sx + T["pad_r"], sy + T["pad_r"]) for sx, sy in T["supports"]]
    gx0 = min([x0] + [p[0] for p in pads])
    gy0 = min([y0] + [p[1] for p in pads])
    gx1 = max([x1] + [p[2] for p in pads])
    gy1 = max([y1] + [p[3] for p in pads])
    nx, ny = int(math.ceil((gx1 - gx0) / h)) + 1, int(math.ceil((gy1 - gy0) / h)) + 1
    rows, cols, vals = [], [], []
    active = np.zeros(nx * ny, bool)
    samp = (-0.4, -0.2, 0.0, 0.2, 0.4)
    kb0 = np.array([[12, 6 * h, -12, 6 * h], [6 * h, 4 * h * h, -6 * h, 2 * h * h],
                    [-12, -6 * h, 12, -6 * h], [6 * h, 2 * h * h, -6 * h, 4 * h * h]]) / h ** 3
    kt0 = np.array([[1.0, -1.0], [-1.0, 1.0]]) / h

    def add(d, k):
        for a in range(len(d)):
            for b in range(len(d)):
                rows.append(d[a])
                cols.append(d[b])
                vals.append(k[a, b])

    for j in range(ny):
        for i in range(nx):
            x, y = gx0 + i * h, gy0 + j * h
            for along_x in (True, False):
                if (along_x and i + 1 >= nx) or (not along_x and j + 1 >= ny):
                    continue
                if along_x:
                    xm, ym, n2, bd, td = x + h / 2, y, j * nx + i + 1, 1, 2
                    fr = sum(material(T, xm, ym + s * h) for s in samp) / len(samp)
                else:
                    xm, ym, n2, bd, td = x, y + h / 2, (j + 1) * nx + i, 2, 1
                    fr = sum(material(T, xm + s * h, ym) for s in samp) / len(samp)
                if fr <= 0:
                    continue
                b = h * fr
                I = b * t ** 3 / 12
                J = b * t ** 3 / 6
                n1 = j * nx + i
                active[n1] = active[n2] = True
                add([3 * n1, 3 * n1 + bd, 3 * n2, 3 * n2 + bd], E * I * kb0)
                add([3 * n1 + td, 3 * n2 + td], G * J * kt0)
    N = 3 * nx * ny
    K = coo_matrix((vals, (rows, cols)), shape=(N, N)).tocsr()
    xy = np.array([(gx0 + (n % nx) * h, gy0 + (n // nx) * h) for n in range(nx * ny)])
    F = np.zeros(N)
    fixed = set()
    for sx, sy, r in supports:
        d = np.hypot(xy[:, 0] - sx, xy[:, 1] - sy)
        ns = np.nonzero(active & (d <= r + 1e-9))[0]
        if len(ns) == 0:  # point support: the nearest tray node
            ns = [int(np.argmin(np.where(active, d, np.inf)))]
        fixed.update(3 * int(n) for n in ns)
    for lx, ly, r, f in loads:
        d = np.hypot(xy[:, 0] - lx, xy[:, 1] - ly)
        ns = np.nonzero(active & (d <= r + 1e-9))[0]
        if len(ns) == 0:
            raise AssertionError(f"board tray model: no tray under the standoff at ({lx:.2f}, {ly:.2f})")
        F[3 * ns] += f / len(ns)
    free = np.array([dd for dd in range(N) if active[dd // 3] and dd not in fixed])
    u = np.zeros(N)
    u[free] = spsolve(K[free][:, free].tocsc(), F[free])
    w = u[0::3]
    return w, xy, active


def tray_deflection(L, T=None):
    """Tray deflection under BOARD_PRESS_N on one board's standoffs, for
    every board set in L["board_holes"]; the worst set governs.
    Supports: a point (pinned, w = 0 at the nearest node) at each corner
    frame screw. The washer and the frame boss clamp the tray there, which
    would be stiffer (w = 0 under the whole washer: about 3x less
    deflection), so pinned is the conservative bound. The back plate behind
    the tray is ignored (it only adds stiffness). Returns a dict."""
    T = T or L["tray"]
    sup = [(x, y, 0.0) for x, y in T["supports"]]
    res = {"sets": {}}
    for name, pts in T["sets"].items():
        loads = [(x, y, S.standoff_corner_d() / 2, P.BOARD_PRESS_N / len(pts)) for x, y in pts]
        w, xy, act = _grillage(T, sup, loads, P.TRAY_GRID)
        at = []
        for x, y in pts:
            d = np.hypot(xy[:, 0] - x, xy[:, 1] - y)
            at.append(float(w[act & (d <= S.standoff_corner_d() / 2 + 1e-9)].max()))
        res["sets"][name] = {"max": float(w[act].max()), "standoffs": at}
    worst = max(res["sets"], key=lambda k: res["sets"][k]["max"])
    res["worst"] = worst
    res["max"] = res["sets"][worst]["max"]
    # for comparison: clamped under the washers (the stiff bound)
    pts = T["sets"][worst]
    loads = [(x, y, S.standoff_corner_d() / 2, P.BOARD_PRESS_N / len(pts)) for x, y in pts]
    w, xy, act = _grillage(T, [(x, y, P.WASHER_D / 2) for x, y in T["supports"]], loads, P.TRAY_GRID)
    res["clamped"] = float(w[act].max())
    # Limit: the owner's value, as for the back plate: inside board screw
    # heads keep LCM_BOSS_CLEARANCE to the LCM worst case. With the tray no
    # head is inside any more (see check_tray), so this is conservative; the
    # real limit (back plate inner face to the LCM) is reported as "geometric".
    res["allowed"] = L["head_lcm_gap"] - P.LCM_BOSS_CLEARANCE
    res["geometric"] = lcm_low(L) - P.LCM_BOSS_CLEARANCE
    return res


def lcm_low(L):
    """LCM worst-case underside above the back plate's inner face."""
    return L["z_ledge"] + P.COVER_T - (P.STACK_T + P.STACK_TOL)


def check_tray(L, boards=None):
    """Assert the tray fits, mounts and is stiff enough. Fills L["tray"],
    L["tray_deflection"], L["tray_report"] and adds the tray screws to
    L["screws"]."""
    import boards as B
    boards = boards if boards is not None else B.ENABLED_BOARDS
    T = L["tray"]
    bad, rep = [], []
    x0, y0, x1, y1 = T["box"]
    hr = P.SCREW_HEAD_KEEP_D / 2
    # heights: the board stays where it was
    if P.TRAY_STANDOFF_H not in P.STANDOFF_COMMON_H:
        bad.append(f"TRAY_STANDOFF_H {P.TRAY_STANDOFF_H} is not a common standoff length {P.STANDOFF_COMMON_H}")
    if abs(P.TRAY_T + P.TRAY_STANDOFF_H - P.STANDOFF_H) > 1e-9:
        bad.append("TRAY_T + TRAY_STANDOFF_H != STANDOFF_H (the board height would change)")
    if P.TRAY_T < max(P.WALL, P.INSERT_LENGTH + 1.0) - 1e-9:
        bad.append(f"TRAY_T {P.TRAY_T} < WALL / insert boss height")
    # FFCs over the tray: they leave a collar top and bend with FPC_MIN_BEND_R,
    # so their flat run is at least collar top + R above the outer face
    ffc_low = collar_top() + P.FPC_MIN_BEND_R
    c = ffc_low - P.TRAY_T
    rep.append(f"FFC flat run >= {ffc_low:.1f} above the back plate, {c:.1f} above the tray top")
    if c < P.FFC_STANDOFF_CLEARANCE - 1e-9:
        bad.append(f"FFCs run only {c:.2f} mm above the tray (< FFC_STANDOFF_CLEARANCE)")
    # parts on the board's bottom side (known: bottom-side connectors)
    hb = max([con.height for b in boards for con in (b.connectors or ())
              if con.side == "bottom" and con.height is not None] or [0.0])
    room = P.STANDOFF_H - P.TRAY_T - hb
    rep.append(f"board bottom {P.STANDOFF_H - P.TRAY_T:.1f} above the tray top; tallest known bottom-side "
               f"connector {hb:g} -> {room:.1f} mm left")
    if room < P.LCM_BOSS_CLEARANCE - 1e-9:
        bad.append(f"bottom-side connectors {hb} leave {room:.2f} mm to the tray")
    # standoff seats: insert boss inside the tray, clear of every opening
    for x, y in T["mounts"]:
        br = T["boss_r"]
        if x - br < x0 - 1e-9 or x + br > x1 + 1e-9 or y - br < y0 - 1e-9 or y + br > y1 + 1e-9:
            bad.append(f"standoff ({x:.2f}, {y:.2f}): insert boss leaves the tray")
        for n, r in T["openings"]:
            if S._rect_dist(x, y, r) < br - 1e-9:
                bad.append(f"standoff ({x:.2f}, {y:.2f}): insert boss cut by the {n} opening")
    # the stud of the M-F standoff: full engagement in the insert, tip stays
    # inside the back plate's board hole (out of the cavity)
    tip = P.TRAY_T + P.PLATE_T - P.TRAY_STUD_L  # tip above the plate's inner face (towards the tray)
    rep.append(f"M-F standoff stud {P.TRAY_STUD_L:g} (ASSUMED): {P.INSERT_LENGTH:g} mm in the insert, tip "
               f"{tip:.1f} mm short of the back plate's inner face (no screw head or tip in the cavity)")
    if P.TRAY_STUD_L < P.INSERT_LENGTH - 1e-9:
        bad.append(f"stud {P.TRAY_STUD_L} shorter than the insert {P.INSERT_LENGTH}")
    if tip < 0:
        bad.append(f"stud tip {-tip:.2f} mm into the cavity behind the LCM")
    if P.SCREW_CLEAR_D < P.SCREW_D:
        bad.append("back plate board hole too small for the stud")
    # tray screws: washer + tray + plate, tip inside the frame insert
    eng = P.TRAY_SCREW_L - P.WASHER_T - P.TRAY_T - P.PLATE_T
    L["screws"]["tray"] = (f"M2.5x{P.TRAY_SCREW_L} + washer at the {len(T['supports'])} tray corners: "
                           f"{eng:.1f} mm into the {P.INSERT_LENGTH:g} mm frame insert")
    if P.TRAY_SCREW_L not in P.SCREW_LENGTHS:
        bad.append(f"TRAY_SCREW_L {P.TRAY_SCREW_L} not a standard length")
    if not (P.INSERT_LENGTH / 2 <= eng <= P.INSERT_LENGTH):
        bad.append(f"tray screw engagement {eng:.1f} outside {P.INSERT_LENGTH / 2}..{P.INSERT_LENGTH} "
                   "(longer would leave the insert and enter the cavity)")
    eb = P.TRAY_BOARD_SCREW_L - P.WASHER_T - P.PCB_T
    L["screws"]["board"] = (f"board -> M-F standoff: M2.5x{P.TRAY_BOARD_SCREW_L} + washer through the "
                            f"{P.PCB_T:g} board, {eb:.1f} mm into the {P.TRAY_STANDOFF_H:g} mm standoff")
    if P.TRAY_BOARD_SCREW_L not in P.SCREW_LENGTHS:
        bad.append(f"TRAY_BOARD_SCREW_L {P.TRAY_BOARD_SCREW_L} not a standard length")
    if not (P.INSERT_LENGTH / 2 <= eb <= P.TRAY_STANDOFF_H):
        bad.append(f"board screw engagement {eb:.1f} outside {P.INSERT_LENGTH / 2}..{P.TRAY_STANDOFF_H}")
    # supports: two rows, each screw's washer fully on the tray
    rows = sorted({round(y, 6) for _, y in T["supports"]})
    if len(T["supports"]) < 4 or len(rows) != 2:
        bad.append(f"tray supports {T['supports']}: want 2 rows of frame screws")
    # nothing else on the back plate under or in the way of the tray
    ox0, oy0, ox1, oy1 = L["outline"]
    for fx, fy in L["frame_screws"]:
        if (fx, fy) not in T["supports"] and S._rect_dist(fx, fy, T["box"]) < hr + P.TRAY_GAP:
            bad.append(f"frame screw head ({fx:.2f}, {fy:.2f}) under the tray")
    for r in L["ribs"]:
        if S._overlap(S._grow(r, P.TRAY_GAP - 1e-6), T["box"]):
            bad.append(f"tray overlaps the edge rib {r}")
    if T["pad_y1"] > oy1 - P.RAIL_W - P.TRAY_GAP + 1e-9 or y1 > clip_arm_low_y(L) - P.CLIP_GAP + 1e-9:
        bad.append("tray reaches the clip rail / snap arm")
    sr = L["stand_rect"]
    if sr and S._overlap(S._grow(sr, P.TRAY_GAP - 1e-6), T["box"]):
        bad.append(f"tray overlaps the stand footprint {sr}")
    holes = dict()
    for n, r in T["openings"]:
        holes.setdefault(n, []).append(r)

    def covered(rect, name):
        return any(a <= rect[0] + 1e-9 and b <= rect[1] + 1e-9 and c >= rect[2] - 1e-9 and d >= rect[3] - 1e-9
                   for a, b, c, d in holes.get(name, []))
    for k, cr in L["collars"].items():
        if S._overlap(cr, T["box"]) and not covered(S._grow(cr, P.TRAY_GAP), f"{k} slot collar"):
            bad.append(f"{k} slot collar not fully inside a tray opening")
    for v in L["vents"]:
        if S._overlap(v, T["box"]) and not covered(v, "vent"):
            bad.append(f"vent {v} covered by the tray")
    kr = P.KEYHOLE_HEAD_D / 2
    for x, y in L["keyholes"]:
        tr = (x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + kr)
        if S._overlap(tr, T["box"]) and not covered(tr, "keyhole"):
            bad.append(f"keyhole ({x:.2f}, {y:.2f}) covered by the tray")
    # the touch FPC and its adapter lie on the tray top: not under a pad hole etc.
    band = L["touch_run"]["band"]
    for x, y in T["supports"]:
        if S._rect_dist(x, y, band) < hr:
            bad.append(f"tray screw head ({x:.2f}, {y:.2f}) on the touch FPC run")
    # deflection: the owner's assert
    d = tray_deflection(L, T)
    L["tray_deflection"] = d
    if d["max"] > d["allowed"] + 1e-9:
        bad.append(f"tray deflects {d['max']:.2f} mm (board set {d['worst']}) > {d['allowed']:.2f} allowed")
    L["tray_report"] = rep
    if bad:
        raise AssertionError("Board tray:\n  " + "\n  ".join(bad))


def build_tray(L):
    """The tray in ASSEMBLY position (display coords): plate-side face on the
    back plate's outer face (z = -PLATE_T), board side at -(PLATE_T + TRAY_T)."""
    T = L["tray"]
    t = P.TRAY_T
    z0, z1 = T["z1"], T["z0"]  # z0 < z1
    x0, y0, x1, y1 = T["box"]
    tray = S._rbox(x0, y0, x1, y1, T["corner_r"], z0, z1)
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    clip = S._box(x0 - 10, y0 - 10, x1 + 10, T["pad_y1"], z0 - 1, z1 + 1)
    for sx, sy in T["supports"]:
        tray += Pos(sx, sy, z0) * Cylinder(T["pad_r"], t, align=up) & clip
    for n, (a, b, c, d) in T["openings"]:
        if n == "vent":
            tray -= S._rbox(a, b, c, d, P.VENT_SLOT_W / 2 - 0.01, z0 - 1, z1 + 1)
        else:
            tray -= S._box(a, b, c, d, z0 - 1, z1 + 1)
    for sx, sy in T["supports"]:  # pad kept round the screw inside an opening (collar cut-outs)
        tray += Pos(sx, sy, z0) * Cylinder(T["pad_keep_r"], t, align=up) & clip
    c = P.EF_CHAMFER
    down = (Align.CENTER, Align.CENTER, Align.MAX)
    for (x, y), r in [(p, P.SCREW_CLEAR_D / 2) for p in T["supports"]] + \
                     [(p, P.INSERT_HOLE_D / 2) for p in T["mounts"]]:
        tray -= Pos(x, y, z0 - 1) * Cylinder(r, t + 2, align=up)
        # elephant-foot chamfer on the bed side (plate-side face, z1)
        tray -= Pos(x, y, z1 + 0.01) * Cone(r, r + c + 0.01, c + 0.01, align=down)
    if L.get("feet"):
        import case_feet
        tray = case_feet.add_feet(tray, L, "tray")
    tray.label = "board_tray"
    return tray


def tray_to_print(tray):
    """Assembly -> print orientation: plate-side face down on the bed."""
    p = Rot(0, 180, 0) * tray
    bb = p.bounding_box()
    p = Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * p
    p.label = "board_tray"
    return p
