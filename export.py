"""Build the CORE parts and write STEP + STL to out/.

Core: frame, back plate (printed board bosses + ribs), board cover (lid with posts), stand, removable case feet
(keyholes on the plate),
test pieces. The optional PoE mount is NOT built here: it has its own script,
addons/poe-mount/export.py.

Usage:
    .venv/bin/python export.py            # export what is buildable, list what is blocked
    .venv/bin/python export.py --strict   # exit non-zero if anything is blocked

Outputs:
  STEP, unsplit, for CNC / moulding:  frame, back_plate, display_case_assembly
  STL, split to fit the bed, for FDM: frame_left/right, back_plate_left/right
  back_plate_test (STEP + STL): small plate to test-print bosses and inserts
  corner_test_c015/c025/c035 (STEP + STL): 30 x 30 frame corner per clearance
  strip_test_c015/c025/c035 (STEP + STL): thin strip across the glass short edge
  test_selftap_bosses (STEP + STL): one boss per SELF_TAP_TEST_HOLES pilot, to pick SELF_TAP_HOLE
  board_cover_58x49 / board_cover_taishanpi_1m (lid per hole set), stand (STEP + STL)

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
import board_mounts as BM  # noqa: E402
import case_feet as CF  # noqa: E402

OUT = Path(__file__).parent / "out"
if not P.FDM:  # keep the printed set in out/, the other processes beside it
    OUT = OUT / P.MANUFACTURE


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
    """STL for FDM: must fit the bed and have no overhangs. Other processes
    (MANUFACTURE cnc / molded) get STEP only: nothing is written."""
    if not P.FDM:
        return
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
    print(f"  board bosses: printed, {P.BOSS_PRINT_D:g} across (R{P.BOSS_ROOT_R:g} root fillet), "
          f"{'M2.5 tapped' if P.MANUFACTURE == 'cnc' else f'self-tap pilot {P.SELF_TAP_HOLE:g}'}; "
          + ", ".join(f"{b.name} keep-out " + (f"{b.keepout_d:.3f} OK" if b.keepout_d else "unknown")
                      for b in B.ENABLED_BOARDS))
    print(f"  board height: FFC bend needs >= {hmin:.2f} ("
          + "; ".join(f"{bn} {cn}: {L['slot_t'] - P.PLATE_T:.1f} + {P.FPC_MIN_BEND_R} + connector = {v:.1f}"
                      for bn, cn, v in rows)
          + f") -> bosses STANDOFF_H = {P.STANDOFF_H:g}")
    if P.HOLE_MODE == "through":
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
          f"on the plate; 6P adapter at ({t['adapter'][0]:.1f}, {t['adapter'][1]:.1f}) (size TODO), "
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
    print("  interference (frame, back plate, glass stack): "
          + ("none" if not hits else "; ".join(f"{a} x {b} {v:.2f} mm^3" for a, b, v in hits)))
    if hits:
        raise RuntimeError("parts interfere")
    for n in C["notes"]:
        print("  note:", n)

    C["export_layout"] = L
    write_step(C["frame"], "frame")
    write_step(C["back_plate"], "back_plate")
    write_step(C["assembly"], "display_case_assembly")
    if P.FDM:  # split to the bed, printed
        for part in C["split"]:
            write_stl(part, part.label)
    else:
        print(f"  MANUFACTURE = {P.MANUFACTURE}: frame and back plate are one piece each (STEP above), no STL")
    if "mounts" in L:
        export_mounts(C)
    return C


def export_mounts(C):
    print("\n[board mounts: printed bosses + ribs on the back plate (no tray, no standoffs)]")
    L = C["layout"]
    M = L["mounts"]
    print(f"  {len(M['bosses'])} bosses {P.BOSS_PRINT_D:g} x {P.STANDOFF_H:g} for " + ", ".join(
        f"{n}: {len(v)}" for n, v in M["sets"].items()) + f"; pilot {BM.hole_d():g} blind (the plate's inner "
          f"face stays closed), root fillet R{P.BOSS_ROOT_R:g}")
    full = sum(1 for h in M["rib_h"] if h >= P.BOARD_RIB_H - 1e-9)
    print(f"  ribs {P.BOARD_RIB_T:g} x {P.BOARD_RIB_H:g}: {len(M['ribs'])} pieces ({full} full height; the rest "
          f"notched under FFC paths and bottom-side connectors, lowest "
          f"{min(M['rib_h']):.1f}): " + "; ".join(sorted({n[0] for n in M["rib_lines"]})))
    for r in L["mounts_report"]:
        print("  " + r)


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


def export_selftap_test():
    print("\n[self-tap test: one boss per pilot size, to pick SELF_TAP_HOLE]")
    part = BM.build_selftap_test()
    print("  pilots " + ", ".join(f"{d:g}" for d in P.SELF_TAP_TEST_HOLES) + f" mm (notches 1..{len(P.SELF_TAP_TEST_HOLES)}"
          f" from the left), bosses {P.BOSS_PRINT_D:g} x {P.STANDOFF_H:g} with a rib, as on the back plate; drive an "
          f"M2.5 self-tapping screw into each, keep the one that bites without splitting (now {P.SELF_TAP_HOLE:g})")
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
    if r.get("feet_note"):
        print("  " + r["feet_note"])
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


def main():
    strict = "--strict" in sys.argv
    OUT.mkdir(parents=True, exist_ok=True)
    blocked = []

    print(f"Manufacture: {P.MANUFACTURE} ({P.MATERIAL}: {P.PRINT_DENSITY:g} g/cm3, E {P.PRINT_E:g} MPa, "
          f"CTE {P.PRINT_CTE * 1e6:g}e-6/K)")
    print("Enabled boards:", ", ".join(b.name for b in B.ENABLED_BOARDS), f"(selected: {B.selected().name})")
    if P.FDM:
        export_test_plate()
    C = export_display_case()
    L = C["layout"]
    if P.FDM:  # print fit tests
        export_corner_tests()
        export_strip_tests()
        if "mounts" in L:
            export_selftap_test()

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

    print(f"\n[DSI FFC: 31P 0.3 mm, {P.LCM_FFC_W:g} x {P.LCM_FFC_T:g}, {P.LCM_FFC_LEN:g} mm supplied, "
          f"{'same' if P.LCM_FFC_SAME_SIDE else 'opposite'}-side contacts (ASSUMED, confirm)]")
    for bn, (lo, hi, plan) in S.dsi_ffc_length(L).items():
        line = (f"{bn}: path {lo:.0f}..{hi:.0f} mm (plan {plan:.1f} + vertical + 2 x {P.FFC_INSERT_L:g} insertion; "
                f"range = LCM-side joint position, part TODO), {P.LCM_FFC_LEN:g} mm leaves {P.LCM_FFC_LEN - hi:.0f}.."
                f"{P.LCM_FFC_LEN - lo:.0f} mm spare")
        if hi > P.LCM_FFC_LEN:
            print("  FAILED ", line + ": too short")
            problems.append(f"DSI FFC too short for {bn}")
        else:
            print("  OK     ", line)

    R = export_stand(C)

    print("\n[deflection: board pressed with BOARD_PRESS_N]")
    d = S.plate_deflection(L)
    print(f"  load {P.BOARD_PRESS_N:g} N (ASSUMED) on one board's bosses, E {P.PRINT_E:g} MPa (ASSUMED)")
    if "plate_ribbed" in L:
        pd = L["plate_ribbed"]
        print(f"  back plate with the board ribs (grillage as the earlier tray, grid {P.PLATE_GRID:g}, pinned at the "
              f"{len(pd['supports'])} frame screws of the bay half, free edge at the split): {pd['max']:.2f} mm, "
              f"hole set {pd['worst']} (at the bosses " + ", ".join(f"{v:.2f}" for v in pd["sets"][pd["worst"]]["bosses"])
              + "); " + ", ".join(f"{k} {v['max']:.2f}" for k, v in pd["sets"].items()))
        print(f"  allowed {pd['allowed']:.2f} mm (owner target, the old inside-head limit), asserted; geometric limit "
              f"{pd['geometric']:.2f} mm (plate inner face to the LCM worst case - {P.LCM_BOSS_CLEARANCE:g})")
        print(f"  for comparison, same model without the board ribs: {pd['no_ribs']:.2f} mm; the plate alone, "
              f"old one-way strip model A: {d['A']:.2f} mm")
        if P.FDM:
            f = P.PRINT_E_FDM_FACTOR
            fd = pd["max"] / f
            print(f"  {'WARNING' if fd > pd['allowed'] else 'OK     '} printed at 100 % infill (PRINT.md), E x {f:g} "
                  f"(ASSUMED, owner 0.6..0.7): {fd:.2f} mm (0.6: {pd['max'] / 0.6:.2f}, 0.7: {pd['max'] / 0.7:.2f}) vs "
                  f"the {pd['allowed']:.2f} target; geometric limit {pd['geometric']:.2f} (reported, not asserted: "
                  "owner decision pending)")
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
        L, [C["frame"], C["back_asm"]], R["stand"], R["to_world"])
    for line in plug_ok:
        print("  OK     ", line)
    for line in plug_problems:
        print("  FAILED ", line)
    for line in plug_warnings:
        print("  WARNING", line)
    problems = problems + plug_problems

    if C.get("cover") is not None:
        import board_cover as BCV
        print("\n[board cover: lid with printed posts on the board]")
        for line in L["cover_report"]:
            print("  " + line)
        hits = S.interference([C["cover"]], [C["frame"], C["back_asm"]] + C["feet"])
        lso = [p for b in B.ENABLED_BOARDS for p in BCV.lid_standoffs(L, b)]
        hits += S.interference(lso, [C["frame"], C["back_asm"]] + C["feet"])
        print("  lid and its posts vs case: " + ("no interference" if not hits else str(hits)))
        if hits:
            problems.append("board cover interferes with the case")
        write_step(C["cover"], "board_cover")  # the selected board's lid, in the assembly position
        done = set()
        for b in B.ENABLED_BOARDS:  # one lid per hole set, print orientation
            name = BCV.variant_for(L, b)
            if name in done:
                continue
            done.add(name)
            lid = BCV.build_cover(L, b)
            write_step(BCV.cover_to_assembly(lid, L), name)
            write_stl(lid, name)
        print(f"  {B.selected().name}: print {BCV.variant_for(L, B.selected())}")

    if L.get("feet"):
        F = L["feet"]
        print(f"\n[case feet ({P.FEET_STYLE}): lying flat on the back, stand removed]")
        what, zl = min(F["low"], key=lambda t: t[1])
        print(f"  lowest behind the case: {what}, {-P.PLATE_T - zl:.1f} mm past the back plate; feet reach "
              f"{F['height']:.1f} mm (= that + FOOT_MARGIN {P.FOOT_MARGIN:g}), foot D {P.FOOT_D:.2f}"
              + (f", post {F['height'] - F['pad']:.1f} + bumper pad {P.BUMPER_D:g} x {P.BUMPER_H:g} (ASSUMED) in a "
                 f"{P.BUMPER_SEAT_DEPTH:g} mm seat" if F["pad"] else ""))
        print("  feet at " + ", ".join(f"({f['x']:.1f}, {f['y']:.1f}) on the {f['host']}" for f in F["feet"]))
        eng = CF.check_foot_screw(L)
        print(f"  removable: seats = M2.5 inserts in {P.FOOT_SEAT_H:g} mm bosses on the back plate; "
              f"foot {CF.foot_length(L):.1f} mm long x4, M2.5x{P.FOOT_SCREW_L} + washer from the free end, "
              f"{eng:.1f} mm into the insert, head in a d{P.FOOT_CB_D:.1f} counterbore; with the feet off the "
              f"seats stand {P.FOOT_SEAT_H:g} mm off the back plate")
        foot = CF.build_foot(L)
        hits = S.interference(C["feet"], [C["frame"], C["back_asm"]])
        print("  fitted feet vs case: " + ("no interference" if not hits else str(hits)))
        if hits:
            problems.append("case feet interfere with the case")
        write_step(foot, "case_foot")
        write_stl(foot, "case_foot")
        feet_problems, feet_ok = CF.check_feet_flat(L)
        for line in feet_ok:
            print("  OK     ", line)
        for line in feet_problems:
            print("  FAILED ", line)
        problems = problems + feet_problems

    if not P.FDM:
        import dfm
        print(f"\n[DFM: {P.MANUFACTURE}, {P.MATERIAL}]")
        for lvl, line in dfm.report(C, R):
            print(f"  {lvl:<7}", line)

    print("\nDone." + (f" Blocked: {', '.join(blocked)}" if blocked else ""))
    if problems:
        print(f"FAILED: {len(problems)} problem(s), see the FAILED lines above.")
        sys.exit(1)
    if strict and blocked:  # warnings (e.g. Raspberry Pi connector TODO) never fail
        sys.exit(1)


if __name__ == "__main__":
    main()
