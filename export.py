"""Build every part that can be built and write STEP + STL to out/.

Usage:
    .venv/bin/python export.py            # export what is buildable, list what is blocked
    .venv/bin/python export.py --strict   # exit non-zero if anything is blocked

Outputs:
  STEP, unsplit, for CNC / moulding:  frame, back_plate, display_case_assembly
  STL, split to fit the bed, for FDM: frame_left/right, back_plate_left/right
  back_plate_test (STEP + STL): small plate to test-print bosses and inserts
  corner_test_c015/c025/c035 (STEP + STL): 30 x 30 frame corner per clearance
  strip_test_c015/c025/c035 (STEP + STL): thin strip across the glass short edge
  poe_mount (STEP + STL, print orientation): optional PoE splitter cradle

Each file is checked: valid solid, STEP re-imports with the same volume,
STL has triangles; every STL part fits the bed and has no overhangs.
"""

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from build123d import Pos, export_step, export_stl, import_step  # noqa: E402

import boards as B  # noqa: E402
import params as P  # noqa: E402
import stand as S  # noqa: E402
import top_clip as TC  # noqa: E402
import sensor_pod as SP  # noqa: E402
import poe_mount as PM  # noqa: E402
import board_tray as BT  # noqa: E402
import case_feet as CF  # noqa: E402

OUT = Path(__file__).parent / "out"


def stl_triangles(path):
    with open(path, "rb") as f:
        f.seek(80)
        n = struct.unpack("<I", f.read(4))[0]
    expected = 84 + 50 * n
    actual = path.stat().st_size
    if actual != expected:
        raise RuntimeError(f"{path.name}: binary STL size {actual} != {expected}")
    return n


def _size(part):
    bb = part.bounding_box()
    return f"{bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm"


def single_solid(part):
    """A one-solid Part as a plain Solid (keeps the label).

    Some boolean results (the frame) fail in the STEP writer as a Part but
    export fine as their single Solid.
    """
    solids = part.solids()
    if len(solids) != 1:
        return part
    s = solids[0]
    s.label = part.label
    return s


def write_step(part, name):
    if not part.is_valid:
        raise RuntimeError(f"{name}: shape is not valid")
    part = single_solid(part)
    path = OUT / f"{name}.step"
    if not export_step(part, path):
        raise RuntimeError(f"{name}: STEP export failed")
    back = import_step(path)
    if abs(back.volume - part.volume) > 1e-3 * part.volume:
        raise RuntimeError(f"{name}: STEP round-trip volume {back.volume} != {part.volume}")
    print(f"  STEP {path.relative_to(OUT.parent)}  {_size(part)}, volume {part.volume:.1f} mm^3")


def write_stl(part, name):
    """STL for FDM: must fit the bed and have no overhangs."""
    if not part.is_valid:
        raise RuntimeError(f"{name}: shape is not valid")
    ok, _ = S.fits_bed(part)
    over = S.overhang_faces(part)
    path = OUT / f"{name}.stl"
    if not export_stl(part, path):
        raise RuntimeError(f"{name}: STL export failed")
    tris = stl_triangles(path)
    if tris == 0:
        raise RuntimeError(f"{name}: STL has no triangles")
    print(f"  STL  {path.relative_to(OUT.parent)}  {_size(part)}, {tris} triangles, "
          f"fits {P.BED_W:.0f}x{P.BED_D:.0f}: {'yes' if ok else 'NO'}, "
          f"overhangs > {P.MAX_OVERHANG_DEG:.0f} deg: {len(over)}")
    if not ok or over:
        raise RuntimeError(f"{name}: fails printability checks")


def export_test_plate():
    print("\n[back_plate_test]")
    plate, notes = S.build_test_plate()
    w, h = S.test_plate_size()
    clashes, shared = B.clash_report(B.ENABLED_BOARDS, w, h)
    print(f"  board align: {P.BOARD_ALIGN}, "
          f"{len(B.unique_holes(B.ENABLED_BOARDS, w, h))} mounts")
    print(f"  hole check (min {P.MIN_HOLE_SPACING} mm between boards): "
          + ("OK" if not clashes else f"{len(clashes)} problem(s)"))
    for c in clashes + shared:
        print("   ", c)
    for n in notes:
        print("  note:", n)
    write_step(plate, "back_plate_test")
    write_stl(plate, "back_plate_test")


def export_display_case():
    print("\n[display case: frame + back plate]")
    C = S.build_display_case()
    L = C["layout"]

    # Recess depth vs the glass on the drawing
    print(f"  glass recess: {P.COVER_W:.2f} x {P.COVER_H:.2f} glass + "
          f"{P.GLASS_CLEARANCE} per side, depth {L['recess_depth']:.3f} mm "
          f"(drawing: cover glass T = {P.COVER_T} mm"
          + (f" + adhesive {P.ADHESIVE_T}" if P.ADHESIVE_T else ", adhesive not included") + ")")
    if abs(L["recess_depth"] - P.COVER_T - (P.ADHESIVE_T or 0)) > 1e-9:
        raise RuntimeError("recess depth does not match cover glass thickness")
    bc = L["boss_clearance"]
    print(f"  frame bosses: worst-case clearance LCM {bc['LCM']:.3f} mm, sensor {bc['sensor']:.3f} mm "
          f"(min {P.LCM_BOSS_CLEARANCE}, asserted)")
    for side, (kind, info) in L["short_edges"].items():
        print(f"  {side} short edge: " + (f"mid boss at x = {info:.2f}" if kind == "boss"
              else f"no boss fits ({info}); back plate rib {P.RIB_W} x {P.RIB_H} mm"))
    hmin, rows = S.standoff_h_min(L)
    print(f"  board standoffs: M2.5 brass hex {P.STANDOFF_HEX_AF} AF = {S.standoff_corner_d():.3f} across corners; "
          + ", ".join(f"{b.name} keep-out " + (f"{b.keepout_d:.3f} OK" if b.keepout_d else "unknown")
                      for b in B.ENABLED_BOARDS))
    print(f"  standoff length: FFC bend needs >= {hmin:.2f} ("
          + "; ".join(f"{bn} {cn}: {L['slot_t'] - P.PLATE_T:.1f} + {P.FPC_MIN_BEND_R} + connector = {v:.1f}"
                      for bn, cn, v in rows)
          + f") -> STANDOFF_H = {P.STANDOFF_H} (smallest common length)")
    if not P.TRAY_ENABLED:
        print(f"  board screws from inside: head {P.SCREW_HEAD_K} mm, {L['head_lcm_gap']:.2f} mm to the LCM worst case "
              f"(min {P.LCM_BOSS_CLEARANCE})")
    for w in L["standoff_warnings"]:
        print("  WARNING", w)
    bx0, by0, bx1, by1 = L["bay"]
    print(f"  board bay (fixed, independent of the board): {bx1 - bx0:g} x {by1 - by0:g} at ({bx0:.2f}, {by0:.2f}), "
          f"58 x 49 holes; vents: {len(L['vents'])} x {P.VENT_SLOT_W:g} x {L['vent_slot_l']:.1f} mm (width ASSUMED)")
    for w in L["bay_warnings"]:
        print("  WARNING", w)
    t = L["touch_run"]
    print(f"  touch FPC: tail {P.TOUCH_FPC_TAIL} = {t['offset']:.1f} offset + {t['drop']:.1f} drop + {t['run']:.1f} flat run "
          f"on the {'board tray' if P.TRAY_ENABLED else 'plate'}; 6P adapter at ({t['adapter'][0]:.1f}, {t['adapter'][1]:.1f}) (size TODO), "
          f"then a 6P FFC extension to the board")
    print(f"  keyholes: {len(L['keyholes'])} at " + ", ".join(f"({x:.1f}, {y:.1f})" for x, y in L["keyholes"])
          + f", head {P.KEYHOLE_HEAD_D:g} / slot {P.KEYHOLE_SLOT_W:g} x {P.KEYHOLE_SLOT_L:g} (ASSUMED)")
    lap = L["lap"]
    print(f"  frame split joint: 45-deg stepped lap +-{lap['a']:g} mm, 2 dowels {P.DOWEL_D:g} x {P.DOWEL_L:g} "
          f"(ASSUMED) at " + ", ".join(f"({x:.1f}, {y:.1f})" for x, y in lap["pins"]))
    for k, v in L["screws"].items():
        print(f"  screws, {k}: {v}")
    gx, gy = L["glass_gap"]
    th = L["thermal"]
    print(f"  glass gap per side: long edges {gx:.3f} (thermal shrink {th['shrink_x']:.3f} at {P.T_MIN:g} C + tol), "
          f"short edges {gy:.3f} (shrink {th['shrink_y']:.3f}); at {P.T_MAX:g} C the adhesive shears "
          f"{th['grow_x']:.2f} mm per side (use a compliant tape)")
    lg = L["ledge"]
    print("  glass ledge left (glass pushed away): " + ", ".join(f"{k} {lg[k]:.2f}" for k in ("bottom", "top", "left", "right"))
          + " mm; removed for FPC bends: " + ", ".join(f"{k} {v:.1f} mm" for k, v in lg["lost"].items()))
    for k, s in L["slots"].items():
        print(f"  {k} FPC slot: {s[2] - s[0]:.2f} x {s[3] - s[1]:.2f} mm at ({s[0]:.2f}, {s[1]:.2f}), "
              f"mouth/corner radius {P.FPC_MIN_BEND_R} (ASSUMED), collar to {L['slot_t']:.1f} mm")
    for edge, (pos, span) in L["edge_spans"].items():
        print(f"  back plate {edge} edge: screws at {', '.join(f'{p:.1f}' for p in pos)}; "
              f"max unsupported span {span:.1f} mm" + (" (rib)" if edge == "right" and L["ribs"] else ""))
    print(f"  stack: ledge at z = {L['z_ledge']:.3f}, gap behind LCM {P.GAP_BEHIND_LCM} mm, "
          f"frame height {L['z_top']:.3f} mm")

    # Splits (check_splits() already asserted inside case_layout)
    print(f"  split lines (front view X): frame {L['split_frame']:.2f}, "
          f"back plate {L['split_back']:.2f}; none crosses a hole, boss or vent "
          f"({len(L['split_features'])} features checked)")

    # Interference between frame, back plate and the nominal glass stack
    hits = S.interference([C["frame"], C["back_asm"]], C["dummy"])
    hits += S.interference([C["frame"]], [C["back_asm"]])
    if C["tray"] is not None:
        hits += S.interference([C["tray"]], [C["frame"], C["back_asm"]] + C["dummy"])
    print("  interference (frame, back plate, board tray, glass stack): "
          + ("none" if not hits else "; ".join(f"{a} x {b} {v:.2f} mm^3" for a, b, v in hits)))
    if hits:
        raise RuntimeError("parts interfere")
    for n in C["notes"]:
        print("  note:", n)

    C["export_layout"] = L
    write_step(C["frame"], "frame")
    write_step(C["back_plate"], "back_plate")
    write_step(C["assembly"], "display_case_assembly")
    for part in C["split"]:
        write_stl(part, part.label)
    if C["tray"] is not None:
        export_tray(C)
    return C


def export_tray(C):
    print("\n[board tray: standoffs on a tray screwed to the frame bosses]")
    L = C["layout"]
    T = L["tray"]
    x0, y0, x1, y1 = T["box"]
    print(f"  tray {x1 - x0:.1f} x {y1 - y0:.1f} x {P.TRAY_T:g} mm at ({x0:.2f}, {y0:.2f}) on the back plate's outer "
          f"face, {len(T['supports'])} frame screws at " + ", ".join(f"({x:.1f}, {y:.1f})" for x, y in T["supports"]))
    print(f"  {len(T['mounts'])} standoff seat(s) (M2.5 inserts) for " + ", ".join(
        f"{n}: {len(v)}" for n, v in T["sets"].items()) + f"; M-F standoffs {P.TRAY_STANDOFF_H:g} mm, board at "
          f"{P.STANDOFF_H:g} mm (unchanged)")
    print("  openings: " + ", ".join(sorted({n for n, _ in T["openings"]})) + f" (TRAY_GAP {P.TRAY_GAP:g}, ASSUMED)")
    for r in L["tray_report"]:
        print("  " + r)
    write_step(C["tray"], "board_tray")
    write_stl(BT.tray_to_print(C["tray"]), "board_tray")


def export_corner_tests():
    print("\n[corner test blocks: glass recess + one insert boss]")
    for c, part in S.build_corner_tests():
        print(f"  clearance {c:.2f} mm per side (FIT_CLEARANCE = GLASS_CLEARANCE = {c})")
        write_step(part, part.label)
        write_stl(part, part.label)


def recess_width_y(part, z_min):
    """Measured glass-recess width across Y: distance between the two inner
    Y-facing walls that sit above z_min (the base). Geometry, not params."""
    from build123d import GeomType
    walls = sorted(f.center().Y for f in part.faces()
                   if f.geom_type == GeomType.PLANE and abs(abs(f.normal_at().Y) - 1) < 1e-6
                   and f.bounding_box().min.Z >= z_min - 1e-6)
    if len(walls) != 2:
        raise RuntimeError(f"{part.label}: expected 2 recess walls above z={z_min}, found {len(walls)}")
    return walls[1] - walls[0]


def export_strip_tests():
    print("\n[strip test: glass short edge, recess layer + base]")
    for c, part in S.build_strip_tests():
        width = recess_width_y(part, P.STRIP_TEST_BASE_T)
        gap = (width - P.COVER_H) / 2
        if abs(gap - c) > 1e-6:
            raise RuntimeError(f"{part.label}: measured gap {gap:.4f} != GLASS_CLEARANCE {c}")
        print(f"  GLASS_CLEARANCE {c:.2f}: measured recess {width:.3f} mm across, {gap:.3f} per side "
              f"for {P.COVER_H} mm glass (max {P.COVER_H + P.COVER_TOL:.2f}); "
              f"base {P.STRIP_TEST_BASE_T} + recess {P.COVER_T}")
        write_step(part, part.label)
        write_stl(part, part.label)


def export_stand(C):
    print("\n[stand: separate part on the VESA 75 pattern, tip-over check]")
    R = S.build_stand(C)
    L, r = C["layout"], R["report"]
    vx, vy = L["vesa_centre"]
    print(f"  VESA {P.VESA_PITCH:g} x {P.VESA_PITCH:g} pattern, centre ({vx:.2f}, {vy:.2f}) front coords, "
          f"M4 x {P.VESA_SCREW_L} from inside, M4 nut on the stand (the one exception to {P.SCREW})")
    print(f"  tilt {P.TILT_DEG:g} deg; front table contact Y = {r['y_front']:.1f}, rear foot Y = {r['y_foot']:.1f} "
          f"(world Y = backwards)")
    print(f"  only the stand touches the table; every case feature is >= {P.TABLE_CLEARANCE:g} mm above it "
          f"(lowest: {r['case_low']:.2f} mm)")
    print(f"  masses: payload {r['payload_mass']:.0f} g (display {P.MASS_DISPLAY:.0f} g and board "
          f"{P.MASS_BOARD:.0f} g incl. x{P.MASS_SAFETY}, printed parts solid {P.MATERIAL}), stand {r['stand_mass']:.0f} g")
    for name, m, com, margin, ahead, behind in r["cases"]:
        print(f"  {name}: {m:.0f} g, CoM ({com[0]:.1f}, {com[1]:.1f}, {com[2]:.1f}); "
              f"{margin:.1f} mm inside the support area; {ahead:.1f} mm behind the front contact, "
              f"{behind:.1f} mm ahead of the rear foot")
    print("  side-to-side: " + ", ".join(f"{n} {v:.1f} mm" for n, v in r["lateral"])
          + f" from the base's ends X {r['foot_x'][0]:.1f}..{r['foot_x'][1]:.1f} (min {P.LATERAL_MARGIN:g})")
    print("  stand clear of: " + ", ".join(f"{k} ({'ok' if v <= 1e-3 else 'BLOCKED'})" for k, v in r["zones"].items()))
    bx0, by0, bx1, by1 = L["bay"]
    print(f"  board bay: portrait {bx1 - bx0:g} x {by1 - by0:g} at ({bx0:.2f}, {by0:.2f}), BOARD_SIDE {P.BOARD_SIDE}; "
          f"VESA centred at ({L['vesa_centre'][0]:.2f}, {L['vesa_centre'][1]:.2f})")
    hits = S.interference([R["stand"]], [p for p in R["assembly"].children if p.label != "stand"])
    print("  interference (stand vs case, glass): " + ("none" if not hits else
          "; ".join(f"{a} x {b} {v:.2f} mm^3" for a, b, v in hits)))
    if hits:
        raise RuntimeError("stand interferes with the case")
    write_step(R["stand"], "stand")
    write_stl(R["stand_print"], "stand")
    write_step(R["assembly"], "full_assembly")
    return R


def export_top_clip(C):
    """Optional top module clip: all four variants are exported (separate,
    optional parts); TOP_CLIP_ENABLED only puts one into the full assembly."""
    print(f"\n[top module clip (optional, TOP_CLIP_ENABLED = {P.TOP_CLIP_ENABLED})]")
    L = C["layout"]
    T = TC.clip_layout(L)
    eps, calc = T["strain"]
    print(f"  snap arm: cantilever, t {P.CLIP_ARM_T:g}, undercut {P.CLIP_HOOK:g}, free length {P.CLIP_ARM_L:g}: {calc}")
    if T["cam_range"]:
        lo, hi = T["cam_range"]
        for bname, b in T["boards"].items():
            path = b[0]
            print(f"  camera FFC ({TC.cam_fpc_len(bname):g} mm) from {bname} {path[0].name}: camera X allowed "
                  f"{lo:.1f}..{hi:.1f}, chosen {T['cam_x']:.1f} ({TC.camera_length(path, T['cam_x'], L['outline'][3]):.1f} mm)")
    for w in T["warnings"]:
        print("  WARNING", w)
    print("  driver board mode has no CSI: use sensors_only or blank")
    print(f"  front lip stays {T['lip_on_ink']:.1f} mm above the visible area (on the ink border)")
    case = [C["frame"], C["back_asm"]] + C["dummy"] + ([C["tray"]] if C["tray"] is not None else [])
    for v in P.TOP_CLIP_VARIANTS:
        part = TC.build_clip(L, T, v)
        hits = S.interference([part], case)
        x0, x1 = T["spans"][v]
        print(f"  {v}: X {x0:.1f}..{x1:.1f}, snap arm segments "
              + ", ".join(f"{a:.1f}..{b:.1f}" for a, b in T["segments"][v])
              + "; interference: " + ("none" if not hits else "; ".join(f"{a} x {b} {vv:.2f}" for a, b, vv in hits)))
        if hits:
            raise RuntimeError(f"top clip {v} interferes with the case")
        write_step(part, part.label)
        write_stl(TC.clip_to_print(part), part.label)
    return T


def export_sensor_pod(C, T):
    """Sensor pod (tray + lid) and its standalone base; fit checks in the
    clip bays and the base; hardware-wake lead routes in both modes."""
    print(f"\n[sensor pod (ESP32-{P.SENSOR_MCU}, ESPHome; data over WiFi/BLE to Home Assistant)]")
    PL = SP.pod_layout()
    W, H, D = P.POD_OUTLINE
    print(f"  pod {W:.1f} x {H:.1f} x {D:.1f} (incl. lid); slots: "
          + ", ".join(f"{k} x {a:.1f}..{b:.1f}" for k, (a, b) in PL["slots"].items()))
    print(f"  temp/humidity {PL['temp_mcu_dist']:.1f} mm from the MCU; no metal in front of the mmWave (asserted); "
          f"light pipe d{P.LIGHT_PIPE_D:g}; {len(PL['vents'])} vent slot(s) front + lid")
    pod, lid, base = SP.build_pod(PL), SP.build_lid(PL), SP.build_standalone(PL)
    L = C["layout"]
    for v in ("sensors_only", "both"):  # pod placed in the clip bay
        clip = TC.build_clip(L, T, v)
        zl = TC._z_levels(L)
        x0, x1 = T["spans"][v]
        px = x1 - P.WALL - W if v == "sensors_only" else x0 + P.WALL
        yf1 = L["outline"][3] + P.CLIP_GAP + P.WALL
        place = Pos(px, yf1, zl["bay_back"] + P.POD_LID_T)
        hits = S.interference([place * pod, place * lid], [clip, C["frame"], C["back_asm"]]
                              + ([C["tray"]] if C["tray"] is not None else []))
        print(f"  in top_clip_{v}: " + ("fits, no interference" if not hits else
              "; ".join(f"{a} x {b} {vv:.2f}" for a, b, vv in hits)))
        if hits:
            raise RuntimeError(f"sensor pod does not fit top_clip_{v}")
    place = Pos(P.CLIP_GAP, P.WALL, P.CLIP_GAP + P.POD_LID_T)
    hits = S.interference([place * pod, place * lid], [base])
    print("  in sensor_pod_standalone: " + ("fits, no interference" if not hits else str(hits)))
    if hits:
        raise RuntimeError("sensor pod does not fit the standalone base")
    write_step(pod, pod.label)
    write_stl(SP.pod_to_print(pod, PL), pod.label)
    write_step(lid, lid.label)
    write_stl(SP.lid_to_print(lid), lid.label)
    write_step(base, base.label)
    write_stl(SP.standalone_to_print(base), base.label)
    print("  hardware wake lead (5V, GND, WAKE):")
    problems, warnings, ok = SP.wake_routes(L, T)
    for line in ok:
        print("  OK     ", line)
    for line in problems:
        print("  FAILED ", line)
    for line in sorted(set(warnings)):
        print("  WARNING", line)
    return problems


def export_poe_mount(C):
    """Optional PoE splitter cradle. Built and checked with POE_MOUNT_ENABLED
    switched on for this section only (back plate holes, tip check with the
    splitter mass, table, stand, cable route); the default parts written
    above are built with the switch as set in params.py."""
    print(f"\n[PoE splitter mount (optional, POE_MOUNT_ENABLED = {P.POE_MOUNT_ENABLED})]")
    saved = P.POE_MOUNT_ENABLED
    problems = []
    try:
        P.POE_MOUNT_ENABLED = True
        C2 = S.build_display_case()
        L = C2["layout"]
        S.board_connector_report(L)  # FFC bands for the route check
        M = PM.mount_layout(L)
        sw, sl, sh = P.POE_SPLITTER
        x0, y0, x1, y1 = M["footprint"]
        print(f"  splitter {sw:g} x {sl:g} x {sh:g} (ASSUMED, 802.3af PoE -> USB-C dongle class), RJ45 down; "
              f"cradle {x1 - x0:.1f} x {y1 - y0:.1f} at ({x0:.2f}, {y0:.2f}), floor {M['floor']:.1f}, "
              f"2 cable ties ({P.POE_TIE[0]:g} mm, ASSUMED), {len(M['screws'])} x M2.5x{P.POE_SCREW_L} from inside "
              "into inserts at " + ", ".join(f"({x:.1f}, {y:.1f})" for x, y in M["screws"]))
        for line in M["plan_checks"]:
            print("  ", line)
        R2 = S.build_stand(C2)  # tip-over and lateral check with the splitter + cradle masses
        r = R2["report"]
        for name, m, com, margin, ahead, behind in r["cases"]:
            print(f"  tip, {name}: {m:.0f} g, CoM ({com[0]:.1f}, {com[1]:.1f}, {com[2]:.1f}), {margin:.1f} mm inside "
                  "the support area")
        print("  side-to-side: " + ", ".join(f"{n} {v:.1f} mm" for n, v in r["lateral"])
              + f" (min {P.LATERAL_MARGIN:g}, asserted)")
        wp, wo = PM.world_checks(M, R2, C2)
        for line in wo:
            print("  OK     ", line)
        for line in wp:
            print("  FAILED ", line)
        print(f"  (a straight USB-C plug instead of the short exit would put the RJ45 plug space at "
              f"{M['table_straight_plug']:.2f} mm: below the table, so it is not supported)")
        rp, rw, ro = PM.usbc_routes(L, M)
        print(f"  USB-C cable (d {P.POE_USBC_CABLE_D:g}, {P.POE_USBC_CABLE_LEN:g} mm, ASSUMED):")
        for line in ro:
            print("  OK     ", line)
        for line in rp:
            print("  FAILED ", line)
        for line in rw:
            print("  WARNING", line)
        print("  WARNING driver board: the splitter takes J_USBC (power only), so video comes in over mini HDMI")
        print("  WARNING with the splitter on the back the case no longer hangs flat on the keyholes")
        problems = wp + rp
        if not saved:
            dv = C["back_plate"].volume - C2["back_plate"].volume
            print(f"  back plate gets the {len(M['screws'])} M2.5 holes only when enabled ({dv:.1f} mm^3); "
                  "the default parts above are built without them")
        part = PM.build_mount(M)
        pp = PM.mount_to_print(part)
        write_step(pp, part.label)
        write_stl(pp, part.label)
    finally:
        P.POE_MOUNT_ENABLED = saved
    return problems


def main():
    strict = "--strict" in sys.argv
    OUT.mkdir(exist_ok=True)
    blocked = []

    print("Enabled boards:", ", ".join(b.name for b in B.ENABLED_BOARDS))
    export_test_plate()
    C = export_display_case()
    L = C["layout"]
    export_corner_tests()
    export_strip_tests()

    # Board connectors: checked after the files are written so the parts can
    # be inspected, but a failure makes the whole run fail (exit 1).
    print("\n[board connectors: standoffs under connectors, FFC path from the slot]")
    problems, warnings, ok = S.board_connector_report(L)
    for line in ok:
        print("  OK     ", line)
    for line in problems:
        print("  FAILED ", line)
    for line in warnings:
        print("  WARNING", line)

    R = export_stand(C)
    T = export_top_clip(C)
    problems = problems + export_sensor_pod(C, T)
    problems = problems + export_poe_mount(C)

    print("\n[deflection: board pressed with BOARD_PRESS_N]")
    d = S.plate_deflection(L)
    print(f"  load {P.BOARD_PRESS_N:g} N (ASSUMED) on one board's standoffs, E {P.PRINT_E:g} MPa (ASSUMED)")
    if P.TRAY_ENABLED:
        td = L["tray_deflection"]
        print(f"  board tray {P.TRAY_T:g} mm (grillage, grid {P.TRAY_GRID:g}, pinned at the {len(L['tray']['supports'])} "
              f"frame screws): {td['max']:.2f} mm, board set {td['worst']} "
              f"(at the standoffs " + ", ".join(f"{v:.2f}" for v in td["sets"][td["worst"]]["standoffs"]) + ")"
              f"; clamped under the washers instead: {td['clamped']:.2f} mm")
        print(f"  allowed {td['allowed']:.2f} mm (owner: the old inside-head limit), asserted; the real limit with "
              f"the tray is {td['geometric']:.2f} mm (back plate inner face to the LCM worst case "
              f"- {P.LCM_BOSS_CLEARANCE:g})")
        print(f"  for comparison, the back plate alone (as before the tray, plate {d['t']:g} mm): model A {d['A']:.2f} mm, "
              f"model B {d['B']:.2f} mm; the board load no longer goes into the back plate")
    else:
        print(f"  model A (as built: bay half has a free edge at the split, one-way strip): {d['A']:.2f} mm; "
              f"plate needed {d['t_needed_A']:.2f} mm")
        print(f"  model B (if the back plate were one continuous plate): {d['B']:.2f} mm; "
              f"plate needed {d['t_needed_B']:.2f} mm")
        print(f"  allowed (inside screw heads keep {P.LCM_BOSS_CLEARANCE:g} mm to the LCM): {d['allowed']:.2f} mm")
        if d["A"] > d["allowed"]:
            print(f"  WARNING back plate deflects {d['A']:.2f} mm (model A) > {d['allowed']:.2f} mm allowed")

    print("\n[cable plugs (USB-C, mini HDMI): flat and standing]")
    plug_problems, plug_warnings, plug_ok = S.plug_report(
        L, [C["frame"], C["back_asm"]] + ([C["tray"]] if C["tray"] is not None else []), R["stand"], R["to_world"])
    for line in plug_ok:
        print("  OK     ", line)
    for line in plug_problems:
        print("  FAILED ", line)
    for line in plug_warnings:
        print("  WARNING", line)
    problems = problems + plug_problems

    if L.get("feet"):
        F = L["feet"]
        print(f"\n[case feet ({P.FEET_STYLE}): lying flat on the back, stand removed]")
        what, zl = min(F["low"], key=lambda t: t[1])
        print(f"  lowest behind the case: {what}, {-P.PLATE_T - zl:.1f} mm past the back plate; feet reach "
              f"{F['height']:.1f} mm (= that + FOOT_MARGIN {P.FOOT_MARGIN:g}), foot D {P.FOOT_D:.2f}"
              + (f", post {F['height'] - F['pad']:.1f} + bumper pad {P.BUMPER_D:g} x {P.BUMPER_H:g} (ASSUMED) in a "
                 f"{P.BUMPER_SEAT_DEPTH:g} mm seat" if F["pad"] else ""))
        print("  feet at " + ", ".join(f"({f['x']:.1f}, {f['y']:.1f}) on the {f['host']}" for f in F["feet"]))
        feet_problems, feet_ok = CF.check_feet_flat(L)
        for line in feet_ok:
            print("  OK     ", line)
        for line in feet_problems:
            print("  FAILED ", line)
        problems = problems + feet_problems

    print("\nDone." + (f" Blocked: {', '.join(blocked)}" if blocked else ""))
    if problems:
        print(f"FAILED: {len(problems)} problem(s), see the FAILED lines above.")
        sys.exit(1)
    if strict and blocked:  # warnings (e.g. Raspberry Pi connector TODO) never fail
        sys.exit(1)


if __name__ == "__main__":
    main()
