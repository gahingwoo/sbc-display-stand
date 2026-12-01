"""Single-board computer mounting definitions.

Coordinates: (x, y) in mm from the board's lower-left corner, top view,
board lying with its long edge along X.
"""

from dataclasses import dataclass, field
from itertools import combinations
from math import hypot

import params as P


@dataclass(frozen=True)
class Connector:
    """A connector on a board, board coords (top view, mm)."""
    name: str
    kind: str  # "dsi", "touch", "usb_c", "mini_hdmi", "csi", "bl_en", "header40"
    rect: tuple  # (x0, y0, x1, y1) body footprint
    side: str  # "top" or "bottom" (bottom faces the back plate)
    source: str = ""
    height: float | None = None  # height above board (mm); for a receptacle: its housing height
    entry: str | None = None  # side the cable enters from, board coords: "+x" "-x" "+y" "-y"
    ffc_w: float | None = None  # mating FFC width (datasheet); None = use the body's long side


@dataclass(frozen=True)
class Board:
    name: str
    outline: tuple | None  # (w, h), None = not yet known
    holes: list | None = field(default=None)  # [(x, y), ...], None = not yet known
    pcb_hole_d: float | None = None  # the board's own mounting-hole diameter
    connectors: tuple | None = None  # (Connector, ...); None = not yet known
    keepout_d: float | None = None  # component keep-out circle around each mounting hole
    # Board-specific parts, generated here so the case body never changes
    # with the board. Each is a callable(board, layout) -> build123d Part, or
    # None (not made yet).
    adapter_plate: object = None  # hole plate for boards that don't match the bay
    io_panel: object = None  # I/O panel (connector cut-outs) for this board
    standoff_h: float | None = None
    source: str = ""
    # DSI / touch reached through adapter boards that aren't chosen yet: the
    # FFC route is not final, so its check reports WARNINGs, not failures.
    route_via_adapter: bool = False
    # Real board outline (x0, y0, x1, y1) when `outline` is a bay-frame extent
    # (boards placed into the bay with in_bay()); None = (0, 0) + outline.
    body: tuple | None = None

    def check(self):
        """Raise if this board has unknown dimensions or its holes can't take SCREW."""
        P.require(
            **{f"{self.name}.outline": self.outline, f"{self.name}.holes": self.holes,
               f"{self.name}.pcb_hole_d": self.pcb_hole_d}
        )
        if self.pcb_hole_d <= P.SCREW_D:
            raise ValueError(f"{self.name}: PCB hole {self.pcb_hole_d} mm is too small for {P.SCREW}")


# Raspberry Pi 5.
# Source [PI5-DRW]: "Raspberry Pi 5" mechanical drawing, Raspberry Pi Ltd,
#   RP-008347-DS-1 (1 page, A4 1:1), downloaded 2026-11-30 from
#   https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf
#   (redirects to pip-assets.raspberrypi.com/.../RP-008347-DS-1-raspberry-pi-5-mechanical-drawing.pdf),
#   sha256 5dd680d6c1f5e7aa9c7b020695e315d04aac862df82ff01d4e9041cd0668d7f2.
#   Kept outside the repo in ~/sbc-display-stand-ref/rpi5/.
# Read from it: board 85 x 56; holes Ø2.7 on a 58 x 49 rectangle, 3.5 in
# from the left and bottom edges.
_PI_EDGE = 3.5
_PI_HOLES = [
    (_PI_EDGE, _PI_EDGE),
    (_PI_EDGE + 58.0, _PI_EDGE),
    (_PI_EDGE, _PI_EDGE + 49.0),
    (_PI_EDGE + 58.0, _PI_EDGE + 49.0),
]
# 40-pin header: centre X = 3.5 + 29 = 32.5 [PI5-DRW]. Its Y is drawn on the
# top hole line but NOT dimensioned -> TODO.
PI5_HEADER40_X = 32.5
PI5_HEADER40_Y = 52.5  # [PI5-STEP] header body y 49.96..55.04 (not dimensioned on [PI5-DRW])
# Also on [PI5-DRW]: a Ø3 hole 6 below the top-right mounting hole, i.e.
# (61.5, 46.5) (fan / heatsink); a 4-pin header (PoE) centred 6 above the
# bottom-right hole. Not used by the case.
PI5_EXTRA_HOLE = (61.5, 46.5, 3.0)

# [PI5-STEP]: Raspberry Pi Ltd's official Pi 5 STEP (RaspberryPi5-step.zip,
#   pip.raspberrypi.com RP-010083-CA, sha256 6841637b4cfa97637bf34b529bfe896f24d9634b2c40b57a156781f55d88f06f;
#   rpi-5b_no_graphics.step sha256 78164070c1cc7ab854382950d2e85926c6e35432f1e5a146b733397a7c6afb44;
#   MIT licence), in ~/sbc-display-stand-ref/rpi5/step/. Its PCB solid is
#   x 0..85, y 0..56 (= board coords); connector bodies read as solid
#   bounding boxes (the solids are unnamed, identified by shape):
#   - two 22P 0.5 mm MIPI (CAM/DISP) connectors, vertical entry, 3.0 x 16.7,
#     3.98 above the PCB: x 47.10..50.16 and x 53.30..56.36, y 0.14..16.85;
#   - 40-pin header body x 7.10..57.90, y 49.96..55.04.
# Display: the panel is 31P, so a 31P -> 22P DSI adapter (TODO: pick part)
# sits on the LCM back in the "LCM 座子" zone, and a 22P 0.5 mm FFC
# ((22 + 1) x 0.5 = 11.5 wide) runs from it through the LCM slot, around the
# the board's x = 0 edge (the connector's long side runs along y, so the
# FFC leaves along x; towards x = 85 it would cross the RJ45), into the MIPI
# connector from above. Either MIPI port works; the one at x 53.30 is used.
# Both MIPI connectors span the y = 3.5 hole row, so the FFC passes the
# corner standoff: the route is a WARNING until the adapter is chosen.
# Touch: the Pi has no touch connector. The 6P touch FFC goes to a 6P FFC ->
# 2.54 mm breakout (TODO: pick part) on J8: 3V3 (1), SDA1 (3), SCL1 (5),
# GND (6) and two GPIOs for INT / RST (pins 11, 13); the target is J8 pins
# 1..14, cable from the y = 56 edge.
_PI5_DSI = (53.30, 0.14, 56.36, 16.85)
_PI5_J8_1_14 = (7.10, 49.96, 7.10 + 7 * 2.54, 55.04)
RASPBERRY_PI_5 = Board(
    name="raspberry_pi_5",
    outline=(85.0, 56.0),
    holes=_PI_HOLES,
    pcb_hole_d=2.7,  # [PI5-DRW] Ø2.7 -> M2.5 only
    keepout_d=None,  # TODO: measure from drawing  (the pad ring is drawn, not dimensioned on [PI5-DRW])
    connectors=(
        Connector("MIPI1", "dsi", _PI5_DSI, "top", "[PI5-STEP] 22P 0.5 vertical; via a 31P->22P adapter (TODO)",
                  height=3.98, entry="-x", ffc_w=(22 + 1) * 0.5),
        Connector("J8", "touch", _PI5_J8_1_14, "top",
                  "[PI5-STEP] header pins 1..14; via a 6P FFC -> 2.54 breakout (TODO)", entry="+y",
                  ffc_w=(6 + 1) * 0.5),
    ),
    standoff_h=P.STANDOFF_H,
    route_via_adapter=True,  # 31P -> 22P DSI adapter and touch breakout not chosen yet
    source="Raspberry Pi 5 mechanical drawing RP-008347-DS-1 [PI5-DRW] + official STEP [PI5-STEP]",
)

# LCSC TaishanPi 1M (立创·泰山派1M, RK3566), sold as "LCSC TaishanPi Dev Board".
# Source [1M-PCB]: vendor LCEDA Pro project "ProPrj_LCSC TaishanPi Dev Board_2026-11-30.epro2",
#   exported 2026-11-30 from the EasyEDA Pro editor (project e8b5551841b84964b0de5de0347536f1,
#   page https://oshwlab.com/lckfb-team/taishanpi, GPL 3.0, project updated 2024-10-09,
#   editor V4.1.117), sha256 39f8db00c007215f441d30ac5f569ce7e6ba50fc864ddd2578b9753fe10b888b.
#   Kept outside the repo in ~/sbc-display-stand-ref/taishanpi_1m/. NOT caliper-measured.
# Re-derive: python3 tools/lceda_board.py <that .epro2> K1 K2 K3 K4 FPC1 FPC2 FPC3 FPC5
# PCB doc (canvas mil; the outline corner is at (5, -5) mil, subtracted by _p1m):
#   outline 1771.6535 x 2755.6062 mil = 45.000 x 69.992 mm, corner R 150 mil = 3.81 mm
#   K1..K4 footprint "125 X 300": plated hole 125 mil = 3.175 mm, pad 255.9 mil = 6.5 mm
#     (ring of stitching vias inside it). Canvas centres K4 (185, 180), K1 (1596.7, 180),
#     K2 (185, 2575.6), K3 (1596.7, 2575.6) mil.
#   Bottom-layer connectors, all angle 270 (bottom: mirror y, then rotate; the
#   cable opening is the footprint's -y side, as for TaishanPi 3M FPC2/FPC3):
#     FPC2 "FPC-SMD_P0.30-31P_FGS-XJ-H1.0" (1658.685, 2217.5) mil, shape x -216.6..357.1,
#       y -173.7..62.9 mil. Pins (net names): 1-3 LED+, 4 NC, 5-8 LED-, 9-10 GND,
#       11/12 D2P/N, 14/15 D1P/N, 17/18 CLKP/N, 20/21 D0P/N, 23/24 D3P/N, 27 RESET,
#       29-31 VCC_3V3 = pin-for-pin the panel's 31P pinout (checked against the panel spec) and the 3M's FPC2.
#     FPC3 "FPC-SMD_AFC01-S06FCC-00" (6P 0.5, touch) (1600.1175, 1827.5) mil, shape
#       x +/-145.7, y -173.6..59.1. Pins: TP_RST, VCC_3V3, GND, TP_INT, I2C1_SDA, I2C1_SCL (= 3M order).
#     FPC1 "FPC-SMD_30P-P0.50_XUNPU_FPC-05F-30PH20" (CSI 4-lane camera) (1612.3295, 1265) mil,
#       shape x +/-381.9, y -161.9..65.0.
#     FPC5 "FPC-SMD_P0.30-39P_FGS-XJ-H1.0" (expansion: 5V, RGMII, USB3, UART0,
#       GPIO0_A5, GPIO0_C5; no 40-pin header on this board) (1655, 591.149) mil,
#       shape x -264.0..263.8, y -88.2..61.0.
#   Top side: USB1 USB-C, USB3 HDMI, CN1..3 on the u = 0 long edge.
_MIL_1M = 0.0254
_O1M = (5.0, -5.0)  # outline corner, mil
_K1M = [(185.0, 180.0), (1596.7, 180.0), (185.0, 2575.6), (1596.7, 2575.6)]  # canvas mil


def _p1m(x, y):
    return ((x - _O1M[0]) * _MIL_1M, (y - _O1M[1]) * _MIL_1M)


def _fpc270_bottom(x, y, fx0, fx1, fy0, fy1):
    """Footprint centred at canvas (x, y) mil, bottom layer, angle 270:
    footprint point (a, b) -> mirror (a, -b) -> rotate 270 -> (u, v) = (-b, -a).
    Returns the board-coords rect in mm and the cable entry (+x: the
    footprint's -y opening side maps to +u)."""
    cx, cy = _p1m(x, y)
    us = (-fy1 * _MIL_1M, -fy0 * _MIL_1M)
    vs = (-fx1 * _MIL_1M, -fx0 * _MIL_1M)
    return (cx + us[0], cy + vs[0], cx + us[1], cy + vs[1])


TAISHANPI_1M_NATIVE = Board(
    name="taishanpi_1m",
    outline=(1771.6535 * _MIL_1M, 2755.6062 * _MIL_1M),
    holes=[_p1m(x, y) for x, y in _K1M],
    pcb_hole_d=125.0 * _MIL_1M,  # [1M-PCB] plated 3.175 mm; M2.5 screw
    keepout_d=255.9055 * _MIL_1M,  # [1M-PCB] mounting pad Ø6.5 (stitching vias inside it)
    connectors=(
        Connector("FPC2", "dsi", _fpc270_bottom(1658.685, 2217.5, -216.6, 357.1, -173.7, 62.9), "bottom",
                  "[1M-PCB] FPC2 31P 0.3 H1.0", height=1.0, entry="+x", ffc_w=31 * 0.3 + 0.3),
        Connector("FPC3", "touch", _fpc270_bottom(1600.1175, 1827.5, -145.7, 145.7, -173.6, 59.1), "bottom",
                  "[1M-PCB] FPC3 6P 0.5 AFC01-S06FCC", height=2.0, entry="+x", ffc_w=(6 + 1) * 0.5),
        Connector("FPC1", "csi", _fpc270_bottom(1612.3295, 1265.0, -381.9, 381.9, -161.9, 65.0), "bottom",
                  "[1M-PCB] FPC1 30P 0.5 H2.0 (MIPI CSI)", height=2.0, entry="+x", ffc_w=(30 + 1) * 0.5),
        Connector("FPC5", "exp39", _fpc270_bottom(1655.0, 591.149, -264.0, 263.8, -88.2, 61.0), "bottom",
                  "[1M-PCB] FPC5 39P 0.3 expansion (5V, GND, GPIO0_A5, GPIO0_C5); needs a breakout",
                  height=1.0, entry="+x", ffc_w=39 * 0.3 + 0.3),
        # Tall bottom-side parts (the back plate's ribs stay clear under them).
        # Footprint boxes from the same PCB (tools/build_viewer.lceda_board,
        # native coords); heights ASSUMED from the package (no datasheet read).
        Connector("CARD1", "bottom_part", (17.036, 55.728, 31.786, 70.228), "bottom",
                  "[1M-PCB] CARD1 TF-SMD_TF-15-15, footprint; height ASSUMED", height=1.9),
        Connector("H1", "bottom_part", (0.235, 23.050, 2.775, 52.260), "bottom",
                  "[1M-PCB] H1 RK debug header, footprint; height ASSUMED (2.54 header)", height=8.5),
    ),
    standoff_h=P.STANDOFF_H,
    source="[1M-PCB] LCEDA Pro project LCSC TaishanPi Dev Board, exported 2026-11-30",
)

_ENTRY_ROT90 = {"+x": "+y", "-x": "-y", "+y": "-x", "-y": "+x"}


def in_bay(board, dx, dy):
    """Place a board that is NOT in the Pi format into the bay frame (85 x 56,
    board coords of the bay), rotated 90 degrees (a proper rotation, so the
    bottom side stays the bottom side): native (u, v) -> (dx + Lv - v, dy + u).
    The returned board's `outline` is the extent from the bay-frame origin to
    the board's far corner, so the FFC approach points (board edge on the
    entry side) stay right for +x / +y entries, which is asserted; `body` is
    the real outline."""
    lu, lv = board.outline

    def pt(u, v):
        return (dx + lv - v, dy + u)

    def rect(r):
        (ax, ay), (bx, by) = pt(r[0], r[1]), pt(r[2], r[3])
        return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))

    cons = []
    for c in board.connectors or ():
        e = _ENTRY_ROT90[c.entry] if c.entry else None
        if e not in (None, "+x", "+y"):
            raise AssertionError(f"{board.name} {c.name}: entry {e} in the bay frame; in_bay() only keeps "
                                 "+x / +y board edges on the extent")
        cons.append(Connector(c.name, c.kind, rect(c.rect), c.side, c.source, c.height, e, c.ffc_w))
    return Board(name=board.name, outline=(dx + lv, dy + lu), holes=[pt(u, v) for u, v in board.holes],
                 pcb_hole_d=board.pcb_hole_d, connectors=tuple(cons), keepout_d=board.keepout_d,
                 standoff_h=board.standoff_h, source=board.source + f"; in the bay at ({dx:g}, {dy:g}), turned 90°",
                 body=(dx, dy, dx + lv, dy + lu))


def check_offset_1m(dx, dy):
    """Assert the 1M's standoffs keep >= 2 mount radii + WALL from the
    Pi-format standoffs: both hole sets are in the plate; only the board's
    own four standoffs are fitted."""
    import math
    r = max(P.SCREW_CLEAR_D, P.STANDOFF_HEX_AF / math.cos(math.radians(30))) / 2
    need = 2 * r + P.WALL
    lu, lv = TAISHANPI_1M_NATIVE.outline
    if not (0 <= dx <= P.BAY_W - lv and 0 <= dy <= P.BAY_H - lu):
        raise AssertionError(f"TSPI1M_BAY_OFFSET ({dx}, {dy}) puts the 1M outside the bay")
    for u, v in TAISHANPI_1M_NATIVE.holes:
        x, y = dx + lv - v, dy + u
        for a, b in P.BAY_HOLES:
            if math.hypot(x - a, y - b) < need - 1e-9:
                raise AssertionError(f"TaishanPi 1M standoff ({x:.2f}, {y:.2f}) {math.hypot(x - a, y - b):.2f} mm "
                                     f"from the Pi-pattern standoff ({a}, {b}) < {need:.2f}")
    return dx, dy


TAISHANPI_1M = in_bay(TAISHANPI_1M_NATIVE, *check_offset_1m(*P.TSPI1M_BAY_OFFSET))

# LCSC TaishanPi 3M (立创·泰山派3M, RK3576).
# Source: vendor PCB design file, LCEDA Pro project
# "ProPrj_立创·泰山派3M-RK3576开发板_v1.4.epro2" (LCKFB TaishanPi 3 docs pack, also
# at oshwhub.com/li-chuang-kai-fa-ban/project_gzzvrwqn). NOT caliper-measured.
# Re-derive with: python3 tools/lceda_board.py <that .epro2>
# PCB doc:
#   board outline (layer 11): rectangle 3346.4567 x 2244.0945 mil = 85.0 x 57.0 mm,
#                             corner radius 118.1102 mil = 3.0 mm
#   M1..M4 (footprint named "m3 125x300" in the file): via drill 125.9842 mil = 3.2 mm,
#   centres at 137.7953 / 2421.2598 mil (x) and 137.7953 / 2066.9291 mil (y)
#   = 3.5 / 61.5 mm and 3.5 / 52.5 mm. Same 58 x 49 pattern as the Raspberry Pi,
#   but the board is 1 mm taller (57 vs 56), so the top holes sit 4.5 mm from the edge.
# EasyEDA Pro is y-up, so y = 0 is the bottom edge in top view.
_MIL = 0.0254
TAISHANPI_3M = Board(
    name="taishanpi_3m",
    outline=(3346.4567 * _MIL, 2244.0945 * _MIL),
    holes=[
        (137.7953 * _MIL, 137.7953 * _MIL),
        (2421.2598 * _MIL, 137.7953 * _MIL),
        (137.7953 * _MIL, 2066.9291 * _MIL),
        (2421.2598 * _MIL, 2066.9291 * _MIL),
    ],
    pcb_hole_d=125.9842 * _MIL,  # 3.2 mm drill; mounted with SCREW (M2.5) like every board
    # Mounting-hole footprint has a REGION circle r = 120 mil, prohibiting
    # COMPONENT/TRACK/COPPER -> keep-out diameter 6.096 mm.
    keepout_d=2 * 120 * _MIL,
    # Same PCB file (python3 tools/lceda_board.py <.epro2> FPC2 FPC3):
    #   FPC2 "FPC-SMD_P0.30-31P_FGS-XJ-H1.0", bottom layer, angle 0, centre
    #     (486.38, 2100.24) mil = (12.354, 53.346) mm; shape outline x +/-216.6,
    #     y -76.9..62.9 mil. Pins: MIPI_DPHY_DSI_TX_D0..D3/CLK, LED+/-, RESET,
    #     VCC_3V3 = pin-for-pin the display's 31-pin FPC (checked against the panel spec).
    #   FPC3 "FPC-SMD_AFC01-S06FCC-00" (6P), bottom layer, angle 90, centre
    #     (4.541, 28.379) mm; shape x +/-145.7, y -173.6..59.1 mil.
    # Bottom-side placement in this file = footprint mirrored in Y (y -> -y),
    # then rotated by the angle. Verified: with that rule every signal pad of
    # FPC2 (18) and FPC3 (4) lands on its net's track end (median error 0.0
    # mil; mirror-in-X or no mirror: 60-150 mil).
    # Entry side from the vendor datasheets (JS 钜硕 customer drawings): the
    # FFC goes in on the side of the fitting nails / latch, opposite the
    # terminal tails. Fitting nails on the board: FPC2 y = 54.45 (> centre,
    # -> +y, towards the board edge); FPC3 x = 3.20 (< centre, -> -x, edge).
    connectors=(
        # AFE03-S31FMA-1H (LCSC C262545, "0.3 Pitch H=1.0 FPC Easy-on R/A
        # Type2"): height above board 1 mm, FFC 0.2 mm, lower contact.
        Connector("FPC2", "dsi", (12.354 - 5.502, 53.346 - 1.598, 12.354 + 5.502, 53.346 + 1.953),
                  "bottom", "LCEDA PCB v1.4 FPC2 + datasheet C262545", height=1.0, entry="+y",
                  ffc_w=31 * 0.3 + 0.3),  # datasheet FFC width (N*0.3)+0.3 = 9.6
        # AFC01-S06FCC-00 (LCSC C262262, "0.5 Pitch H=2.0 FPC Easy-on R/A
        # Type1"): height above board 2 mm, FFC 0.3 mm.
        Connector("FPC3", "touch", (4.541 - 4.409, 28.379 - 3.701, 4.541 + 1.501, 28.379 + 3.701),
                  "bottom", "LCEDA PCB v1.4 FPC3 + datasheet C262262", height=2.0, entry="-x",
                  ffc_w=(6 + 1) * 0.5),  # datasheet FFC width (N+1)*0.5 = 3.5
        # CSI cameras: FPC4 (MIPI_DPHY_CSI1) and FPC5 (CSI2/CSI3), XUNPU
        # FPC-05F-30PH20 (LCSC C2856808), 30P 0.5 mm, H 2 mm, bottom layer,
        # angle 0 (tools/lceda_board.py <.epro2> FPC4 FPC5). Shape outline
        # x +/-381.9, y -161.9..65.0 mil, mirrored in Y on the bottom side.
        # Fitting nails at y 53.9 (> centre), signal pads at 51.3: by the
        # same nail-side rule as FPC2 the FFC enters from +y. The XUNPU
        # datasheet is not checked: entry ASSUMED. FFC width (N+1)*0.5 = 15.5
        # (standard for 0.5 mm FFC, ASSUMED).
        Connector("FPC4", "csi", (48.441 - 9.700, 52.579 - 1.651, 48.441 + 9.700, 52.579 + 4.112),
                  "bottom", "LCEDA PCB v1.4 FPC4", height=2.0, entry="+y", ffc_w=(30 + 1) * 0.5),
        Connector("FPC5", "csi", (28.229 - 9.700, 52.622 - 1.651, 28.229 + 9.700, 52.622 + 4.112),
                  "bottom", "LCEDA PCB v1.4 FPC5", height=2.0, entry="+y", ffc_w=(30 + 1) * 0.5),
        # 40-pin header U13 "HDR-SMD_40P-P2.54-V-M-R2-C20-S7.4", top layer,
        # centre (32.489, 52.500), pads x +/-950, y +/-110.2 mil; pin 1 at
        # (8.36, 49.70): VCC_3V3, pin 2/4 VCC5V0_SYS, pin 6 GND (Pi layout).
        Connector("U13", "header40", (32.489 - 24.130, 52.5 - 2.800, 32.489 + 24.130, 52.5 + 2.800),
                  "top", "LCEDA PCB v1.4 U13"),
        # Tall bottom-side parts (the back plate's ribs stay clear under them).
        # Footprint boxes from the same PCB (tools/build_viewer.lceda_board);
        # heights ASSUMED from the package (no datasheet read).
        Connector("CN1", "bottom_part", (57.911, 13.229, 66.111, 43.129), "bottom",
                  "LCEDA PCB v1.4 CN1 PCI-SMD_52P-P0.80_1759547-1 (mini PCIe socket), footprint; height ASSUMED",
                  height=5.2),
        Connector("CARD3", "bottom_part", (0.764, 10.143, 19.064, 23.143), "bottom",
                  "LCEDA PCB v1.4 CARD3 TF-SMD_MCS-204, footprint; height ASSUMED", height=1.9),
    ),
    standoff_h=P.STANDOFF_H,
    source="LCEDA Pro PCB v1.4 (board outline layer + M1..M4)",
)

ESP32_P4 = Board(
    name="esp32_p4",
    outline=None,  # TODO: measure from drawing
    holes=None,  # TODO: measure from drawing
    standoff_h=P.STANDOFF_H,
)

# Portable display driver board (USB-C DP-Alt / mini HDMI in -> MIPI DSI out).
# NOT DESIGNED YET: everything below except the outline and holes is an
# ASSUMED placement = a constraint proposal for whoever designs the board
# (docs/driver-board-constraints.md, generated by tools/driver_constraints.py).
# It is mounted and checked exactly like the dev boards.
#  - outline 85 x 56 and the 58 x 49 holes: brief (Raspberry Pi format)
#  - DSI 31P 0.3 and touch 6P 0.5: CONSTRAINT = same board coordinates, side
#    and entry as TaishanPi 3M FPC2 / FPC3, so the same FFCs and routing work.
#  - USB-C and mini HDMI on the Y = 0 long edge, which faces the case's
#    outer edge (front view right). Top side (away from the back plate): on
#    the bottom side the plugs would pass 0.1 mm over the back plate's edge
#    rib. Housings ASSUMED: USB-C 8.94 x 7.35 x 3.26, mini HDMI 11.2 x 7.5 x 3.4.
#  - BL_EN: backlight-enable input pad (3.3 V logic), for an optional external
#    backlight switch; position ASSUMED.
_TSPI_FPC2 = (12.354 - 5.502, 53.346 - 1.598, 12.354 + 5.502, 53.346 + 1.953)
_TSPI_FPC3 = (4.541 - 4.409, 28.379 - 3.701, 4.541 + 1.501, 28.379 + 3.701)
DRIVER_BOARD = Board(
    name="driver_board",
    outline=(85.0, 56.0),
    holes=list(_PI_HOLES),
    pcb_hole_d=3.2,  # ASSUMED: M2.5 clearance
    keepout_d=6.1,  # ASSUMED: same keep-out as the TaishanPi 3M (fits the 5.774 standoff)
    connectors=(
        Connector("J_DSI", "dsi", _TSPI_FPC2, "bottom", "constraint: = TaishanPi FPC2", height=1.0, entry="+y",
                  ffc_w=31 * 0.3 + 0.3),
        Connector("J_TOUCH", "touch", _TSPI_FPC3, "bottom", "constraint: = TaishanPi FPC3", height=2.0,
                  entry="-x", ffc_w=(6 + 1) * 0.5),
        Connector("J_USBC", "usb_c", (30.0 - 4.47, 0.0, 30.0 + 4.47, 7.35), "top", "ASSUMED (constraint proposal)",
                  height=3.26, entry="-y"),
        Connector("J_HDMI", "mini_hdmi", (48.0 - 5.6, 0.0, 48.0 + 5.6, 7.5), "top", "ASSUMED (constraint proposal)",
                  height=3.4, entry="-y"),
        Connector("TP_BL_EN", "bl_en", (40.0 - 1.0, 20.0 - 1.0, 40.0 + 1.0, 20.0 + 1.0), "bottom",
                  "ASSUMED (constraint proposal): backlight enable input, 3.3 V logic"),
    ),
    standoff_h=P.STANDOFF_H,
    source="ASSUMED: driver board not designed yet; constraints for the board designer",
)

ALL_BOARDS = {b.name: b for b in (RASPBERRY_PI_5, TAISHANPI_3M, TAISHANPI_1M, ESP32_P4, DRIVER_BOARD)}

# Boards whose hole patterns go on the back plate.
# Boards the case must support (one is installed at a time: dev board OR driver board).
ENABLED_BOARDS = [RASPBERRY_PI_5, TAISHANPI_3M, TAISHANPI_1M, DRIVER_BOARD]  # one is fitted at a time


def selected():
    """The board this build is for (params.BOARD): BOM cables, previews and
    the viewer's default. Every enabled board is still checked."""
    by = {b.name: b for b in ENABLED_BOARDS}
    if P.BOARD not in by:
        raise ValueError(f"params.BOARD {P.BOARD!r} is not an enabled board: {sorted(by)}")
    return by[P.BOARD]


def fits_bay(board):
    """True if `board` mounts straight onto the back plate's board bay:
    outline within BAY_W x BAY_H and the same holes as BAY_HOLES."""
    if board.outline is None or board.holes is None:
        return False
    w, h = board.outline
    same = sorted((round(x, 3), round(y, 3)) for x, y in board.holes) == \
        sorted((round(x, 3), round(y, 3)) for x, y in P.BAY_HOLES)
    return w <= P.BAY_W + 1e-3 and h <= P.BAY_H + 1e-3 and same


def board_parts(board, layout):
    """Board-specific printed parts: {name: Part}. Empty until the hooks
    (adapter_plate, io_panel) are filled in for that board."""
    out = {}
    for name in ("adapter_plate", "io_panel"):
        fn = getattr(board, name)
        if fn is not None:
            part = fn(board, layout)
            part.label = f"{board.name}_{name}"
            out[part.label] = part
    return out


def placement(board, plate_w, plate_h):
    """Lower-left corner of `board` on a plate of the given size."""
    if board.name in P.BOARD_PLACEMENT:
        return P.BOARD_PLACEMENT[board.name]
    w, h = board.outline
    return ((plate_w - w) / 2, (plate_h - h) / 2)


def group_placement(board, boards, plate_w, plate_h, origin=None):
    """Lower-left corner of `board` when placed together with `boards`.

    BOARD_ALIGN = "lower_left": all boards not in BOARD_PLACEMENT share one
    lower-left corner; the group's bounding box (largest w x largest h) is
    centred on the plate. Boards with the same hole pattern then share holes.
    BOARD_ALIGN = "center": each board is centred on its own.
    origin: explicit shared lower-left corner for the "lower_left" group
    (the display case computes it from the FFC routing); None = centred.
    """
    if board.name in P.BOARD_PLACEMENT or P.BOARD_ALIGN == "center":
        return placement(board, plate_w, plate_h)
    if P.BOARD_ALIGN != "lower_left":
        raise ValueError(f"params.BOARD_ALIGN must be 'lower_left' or 'center', got {P.BOARD_ALIGN!r}")
    if origin is not None:
        return origin
    free = [b for b in boards if b.name not in P.BOARD_PLACEMENT]
    gw = max(b.outline[0] for b in free)
    gh = max(b.outline[1] for b in free)
    return ((plate_w - gw) / 2, (plate_h - gh) / 2)


def placed_holes(boards, plate_w, plate_h, origin=None):
    """[(board, x, y)] for every hole, in plate coordinates."""
    for b in boards:
        b.check()
    out = []
    for b in boards:
        ox, oy = group_placement(b, boards, plate_w, plate_h, origin)
        out += [(b, ox + x, oy + y) for x, y in b.holes]
    return out


SHARED_TOL = 0.01  # holes closer than this are one shared hole (all boards use SCREW)


def clash_report(boards, plate_w, plate_h, min_spacing=P.MIN_HOLE_SPACING):
    """Check holes from different boards. Holes are never moved.

    Returns (problems, shared):
      shared   - holes that coincide (< SHARED_TOL);
                 cut once and used by both boards.
      problems - any other pair closer than `min_spacing`.
    """
    holes = placed_holes(boards, plate_w, plate_h)
    problems, shared = [], []
    for (ba, xa, ya), (bb, xb, yb) in combinations(holes, 2):
        if ba.name == bb.name:
            continue
        d = hypot(xa - xb, ya - yb)
        pair = f"{ba.name} ({xa:.2f}, {ya:.2f}) vs {bb.name} ({xb:.2f}, {yb:.2f})"
        if d < SHARED_TOL:
            shared.append(f"SHARED: {pair}, {P.SCREW}")
        elif d < min_spacing:
            kind = "CLASH" if d < SHARED_TOL else "TOO CLOSE"
            problems.append(f"{kind}: {pair} -> {d:.2f} mm < {min_spacing} mm")
    return problems, shared


def unique_holes(boards, plate_w, plate_h, origin=None):
    """[(board, x, y)] with shared holes listed once."""
    out = []
    for b, x, y in placed_holes(boards, plate_w, plate_h, origin):
        if not any(
            hypot(x - ox, y - oy) < SHARED_TOL
            for ob, ox, oy in out
        ):
            out.append((b, x, y))
    return out
