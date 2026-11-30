"""Sensor pod: a modular sensor box (ESP32-C3/C6 + ESPHome) that clips into
the top module clip or into its own standalone base.

Slots along X (POD_SLOTS): temp/humidity, ambient light, mmWave, MCU.
  - Qwiic modules (temp/humidity, ambient light): M2.5 heat-set bosses on
    the inside of the front wall, component side to the front.
  - ambient light: light-pipe hole in the front wall.
  - temp/humidity: vent slots in the front wall; at the far end from the
    MCU (heat).
  - mmWave (UART): no screws, inserts or bosses in front of it; held against
    the front wall by posts on the lid.
  - MCU: held by lid posts; USB-C notch for flashing in the end wall.
An empty slot changes nothing structurally: walls, bosses and posts are
always there.

Pod coords: x along the pod, y up, z towards the front; back (lid side) at
z = 0, front face at z = D_tray. Printed front face down (no overhangs: open
back, holes through the front wall are vertical); lid printed flat.
"""

import math

from build123d import Align, Cylinder, Pos, Rot, Vector

import params as P
import stand as S


def pod_layout():
    T = P.WALL
    W, H, D = P.POD_OUTLINE
    D_tray = D - P.POD_LID_T
    mcu = P.MCU_BOARDS[P.SENSOR_MCU]
    widths = {"temp_humidity": P.QWIIC_MODULE[0], "ambient_light": P.QWIIC_MODULE[0],
              "mmwave": P.MMWAVE_MODULE[0], "mcu": mcu[0]}
    slots, x = {}, T
    for name in P.POD_SLOTS:
        slots[name] = (x, x + widths[name])
        x += widths[name] + T
    if abs(x - W) > 1e-6:
        raise AssertionError(f"pod slots {x:.2f} != POD_OUTLINE width {W:.2f}")
    # Qwiic bosses (front wall inside, going back BOSS_H)
    bosses = []
    for name in ("temp_humidity", "ambient_light"):
        a, b = slots[name]
        i = P.QWIIC_HOLE_INSET
        y0 = T + (H - 2 * T - P.QWIIC_MODULE[1]) / 2
        for bx in (a + i, b - i):
            for by in (y0 + i, y0 + P.QWIIC_MODULE[1] - i):
                bosses.append((name, bx, by))
    # lid screws: 4 corners, outside the mmWave slot's front projection
    lid_screws = [(T + 3, T + 3), (T + 3, H - T - 3), (W - T - 3, T + 3), (W - T - 3, H - T - 3)]
    a, b = slots["ambient_light"]
    light = ((a + b) / 2, H / 2)
    # temp/humidity vents: in the band between the two boss columns (front
    # wall), and the same pattern in the lid (through-flow)
    ta, tb = slots["temp_humidity"]
    keep = P.QWIIC_HOLE_INSET + S.boss_d(P.INSERT_HOLE_D) / 2 + P.WALL
    va, vb = ta + keep, tb - keep
    n = max(1, int((vb - va + P.WALL) // P.VENT_PITCH))
    span = n * P.VENT_PITCH - P.WALL
    v0 = (va + vb) / 2 - span / 2
    vents = [(v0 + i * P.VENT_PITCH, T + 2, v0 + i * P.VENT_PITCH + P.VENT_SLOT_W, H - T - 2) for i in range(n)]
    L = {"W": W, "H": H, "D": D, "D_tray": D_tray, "slots": slots, "bosses": bosses,
         "lid_screws": lid_screws, "light": light, "vents": vents, "mcu": mcu}
    check_pod(L)
    return L


def check_pod(L):
    """Pod rules: temp/humidity far from the MCU (not adjacent, distance
    reported); nothing metal (boss, insert, screw) in front of the mmWave;
    vents clear of the Qwiic bosses; modules fit the depth."""
    bad = []
    order = list(P.POD_SLOTS)
    if abs(order.index("temp_humidity") - order.index("mcu")) < 2:
        bad.append("temp/humidity slot is next to the MCU")
    ma, mb = L["slots"]["mmwave"]
    r = S.boss_d(P.INSERT_HOLE_D) / 2
    for name, x, y in L["bosses"]:
        if ma - r < x < mb + r:
            bad.append(f"Qwiic boss at x {x:.1f} in front of the mmWave slot")
    for x, y in L["lid_screws"]:
        if ma - P.SCREW_HEAD_KEEP_D / 2 < x < mb + P.SCREW_HEAD_KEEP_D / 2:
            bad.append(f"lid screw at x {x:.1f} in front of the mmWave slot")
    for v in L["vents"]:
        for name, x, y in L["bosses"]:
            if S._rect_dist(x, y, v) < r + P.WALL - 1e-9:
                bad.append(f"vent {v} too close to a Qwiic boss")
    need = P.WALL + P.BOSS_H + P.PCB_T + P.QWIIC_BACK_H
    if L["D_tray"] < need - 1e-9 or L["D_tray"] < P.WALL + P.MMWAVE_MODULE[2]:
        bad.append("pod too shallow for the modules")
    ta, tb = L["slots"]["temp_humidity"]
    ca, cb = L["slots"]["mcu"]
    L["temp_mcu_dist"] = ca - tb
    if bad:
        raise AssertionError("Sensor pod:\n  " + "\n  ".join(bad))


def build_pod(L):
    """Pod tray (pod coords, back at z = 0)."""
    T, W, H, D = P.WALL, L["W"], L["H"], L["D_tray"]
    pod = S._box(0, 0, W, H, 0, D) - S._box(T, T, W - T, H - T, -1, D - T)
    for name, (a, b) in L["slots"].items():  # walls between slots
        if b + T < W - 1e-6:
            pod += S._box(b, T, b + T, H - T, 0, D - T)
    r = S.boss_d(P.INSERT_HOLE_D) / 2
    for name, x, y in L["bosses"]:  # Qwiic bosses with insert holes from the back
        pod += Pos(x, y, D - T - P.BOSS_H) * Cylinder(r, P.BOSS_H, align=(Align.CENTER, Align.CENTER, Align.MIN))
        pod -= Pos(x, y, D - T - P.BOSS_H - 1) * Cylinder(P.INSERT_HOLE_D / 2, P.BOSS_H + 1,
                                                           align=(Align.CENTER, Align.CENTER, Align.MIN))
    for x, y in L["lid_screws"]:  # lid screw bosses in the corners (inserts from the back)
        pod += Pos(x, y, 0) * Cylinder(r, D - T, align=(Align.CENTER, Align.CENTER, Align.MIN))
        pod -= Pos(x, y, -1) * Cylinder(P.INSERT_HOLE_D / 2, P.BOSS_H + 1, align=(Align.CENTER, Align.CENTER, Align.MIN))
    lx, ly = L["light"]
    pod -= Pos(lx, ly, D - T / 2) * Cylinder(P.LIGHT_PIPE_D / 2, T * 3)  # light pipe
    for a, b, c, d in L["vents"]:  # temp/humidity vents in the front wall
        pod -= S._rbox(a, b, c, d, P.VENT_SLOT_W / 2 - 0.01, D - T - 1, D + 1)
    # USB-C notch for the MCU (flashing), open to the back; wake-lead notch
    ca, cb = L["slots"]["mcu"]
    usb_w, usb_h = 9.0, 3.5  # ASSUMED: USB-C plug opening
    pod -= S._box(W - T - 1, H / 2 - usb_w / 2, W + 1, H / 2 + usb_w / 2, -1, usb_h + 1)
    pod -= S._box(cb - 6, -1, cb - 1, T + 1, -1, 3)  # 3-wire lead exit at the bottom, next to the MCU
    pod.label = "sensor_pod"
    return pod


def build_lid(L):
    """Back lid with posts that hold the mmWave and the MCU board against the
    front wall (no metal in front of the mmWave). Pod coords, z <= 0."""
    T, W, H = P.WALL, L["W"], L["H"]
    lt = P.POD_LID_T
    lid = S._box(0, 0, W, H, -lt, 0)
    for x, y in L["lid_screws"]:
        lid -= Pos(x, y, -lt / 2) * Cylinder(P.SCREW_CLEAR_D / 2, lt * 3)
    for a, b, c, d in L["vents"]:  # through-flow for the temp/humidity sensor
        lid -= S._rbox(a, b, c, d, P.VENT_SLOT_W / 2 - 0.01, -lt - 1, 1)
    D = L["D_tray"]
    for name, depth in (("mmwave", P.MMWAVE_MODULE[2]), ("mcu", L["mcu"][2])):
        a, b = L["slots"][name]
        post_h = D - T - depth  # from the lid to the module's back
        for px in (a + 3, b - 3):
            lid += Pos(px, H / 2, 0) * Cylinder(1.5, post_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
    lid.label = "sensor_pod_lid"
    return lid


def pod_to_print(pod, L):
    """Tray: front face down."""
    p = Rot(180, 0, 0) * pod
    bb = p.bounding_box()
    p = Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * p
    p.label = pod.label
    return p


def lid_to_print(lid):
    bb = lid.bounding_box()
    p = Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * lid
    p.label = lid.label
    return p


def build_standalone(L):
    """Standalone base for the pod: a cradle (same bay as the clip: pod +
    CLIP_GAP), open at the front and the top, on a foot plate, with a keyhole
    in the back wall for wall mounting. Coords: x along, y up, z front;
    printed foot down (standalone_to_print)."""
    T, g = P.WALL, P.CLIP_GAP
    W, H, D = P.POD_OUTLINE
    iw, idp = W + 2 * g, D + 2 * g
    foot_d = idp + 2 * T + 30.0  # ASSUMED: foot reaches 30 mm in front of the cradle
    base = S._box(-T, 0, iw + T, T, -T - 20.0, idp + T + 10.0)  # foot plate (ASSUMED 20 back / 10 front)
    base += S._box(-T, 0, iw + T, H * 0.6 + T, -T, idp + T)  # cradle box, lower 60 % of the pod
    base -= S._box(0, T, iw, H + T, 0, idp + 1)  # bay, open at the top and front
    base += S._box(-T, 0, iw + T, H + T, -T, 0)  # full-height back wall
    # keyhole in the back wall: head hole low, slot above (teardrops, horizontal holes)
    kx, ky = iw / 2, T + H * 0.35
    up = (0, 1, 0)  # printed foot down: +Y is up
    base -= S._teardrop_cutter(Vector(kx, ky, -T - 1), Vector(0, 0, 1), P.KEYHOLE_HEAD_D / 2, T + 2, tip=up)
    sw = P.KEYHOLE_SLOT_W / 2
    base -= S._box(kx - sw, ky, kx + sw, ky + P.KEYHOLE_SLOT_L, -T - 1, 1)  # shank slot
    base -= S._teardrop_cutter(Vector(kx, ky + P.KEYHOLE_SLOT_L, -T - 1), Vector(0, 0, 1), sw, T + 2, tip=up)
    base.label = "sensor_pod_standalone"
    return base


def standalone_to_print(base):
    """Built with Y up; print with the foot on the bed (Y -> Z)."""
    p = Rot(90, 0, 0) * base
    bb = p.bounding_box()
    p = Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * p
    p.label = base.label
    return p


def wake_routes(L_case, clip, boards=None):
    """3-wire lead (5V, GND, WAKE) from the pod in the clip to the board:
    dev boards -> 40-pin header (GPIO WAKE_GPIO, 5V, GND); driver board ->
    BL_EN pad. Route: along the top edge to above the target, then straight
    down the back plate; must not run over the stand footprint; length
    (incl. the drop from the clip to the plate and up onto the board) <=
    WAKE_LEAD_LEN."""
    import boards as B
    boards = boards if boards is not None else B.ENABLED_BOARDS
    y_top = L_case["outline"][3]
    problems, warnings, ok = [], [], []
    hop = P.CLIP_GAP + P.WALL + P.STANDOFF_H + P.PCB_T + 10.0  # ASSUMED 10: pod exit -> plate
    sr = L_case["stand_rect"]
    for variant in ("sensors_only", "both"):
        x0, x1 = clip["spans"][variant]
        pod_x0 = x1 - P.WALL - P.POD_OUTLINE[0] if variant == "sensors_only" else x0 + P.WALL
        exit_x = pod_x0 + pod_layout()["slots"]["mcu"][1] - 3.5
        for b in boards:
            if b.connectors is None:
                warnings.append(f"{b.name}: 40-pin header position unknown (TODO), wake lead not checked")
                continue
            tgt = [c for c in b.connectors if c.kind in ("header40", "bl_en", "exp39")]
            if not tgt:
                continue
            c = tgt[0]
            tx, ty = S.bay_map(L_case["board_origin"], (c.rect[0] + c.rect[2]) / 2, (c.rect[1] + c.rect[3]) / 2)
            length = abs(exit_x - tx) + (y_top - ty) + hop
            what = {"header40": "WAKE_GPIO/5V/GND", "bl_en": "BL_EN",
                    "exp39": "39P expansion FPC via a breakout: WAKE_GPIO/5V/GND"}[c.kind]
            tag = f"{variant} -> {b.name} {c.name} ({what})"
            if c.kind == "exp39" and variant == "sensors_only":
                warnings.append(f"{b.name}: no 40-pin header; the wake lead needs a 39P 0.3 FPC breakout on "
                                f"{c.name} (TODO: pick part)")
            issues = []
            if length > P.WAKE_LEAD_LEN:
                issues.append(f"{length:.0f} mm > WAKE_LEAD_LEN {P.WAKE_LEAD_LEN:g}")
            if sr and sr[0] < tx < sr[2] and ty < sr[3]:
                issues.append("drops over the stand footprint")
            if issues:
                problems.append(f"{tag}: " + "; ".join(issues))
            else:
                ok.append(f"{tag}: {length:.0f} mm (along the top edge, then down at X {tx:.1f})")
    for b in boards:
        if any(c.kind in ("header40", "exp39") for c in (b.connectors or ())) and P.WAKE_GPIO.get(b.name) is None:
            warnings.append(f"WAKE_GPIO for {b.name} is TODO (owner decides)")
    return problems, warnings, ok
