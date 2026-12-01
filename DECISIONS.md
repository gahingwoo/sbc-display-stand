# Design decisions

Format: **original plan → problem → decision → reason**. Newest at the bottom
of each section. Numbers come from `export.py` output unless noted.

## Basis

1. **Dimensions** — original: fill in plausible values → problem: values
   that are invented can't be trusted → decision: each value comes from the
   brief, a cited drawing or standard, or is `None` / `ASSUMED` →
   reason: the build stops on `None`, and every `ASSUMED` value is listed
   in the README to-verify list.
2. **Display data** — original: spec PDF only, panel 2.6 mm → problem: the
   spec says the backlight is not included, but its p.11 shows one →
   decision: use the touch-module DWG (JD-10054-V1-6pin), LCM 2.5 mm →
   reason: the DWG's stack 1.1 + 0.2 + 0.55 + 0.175 + 2.5 = 4.525 matches its
   total-thickness callout.
3. **Display mounting** — original: screw holes in the display → problem:
   the module has none (DWG) → decision: glass recess, with the cover glass
   on back adhesive on a ledge → reason: that's how the module is designed
   to be held.

## Case structure

4. **Case architecture** — original: one tray (pocket + floor + board
   bosses) → problem: the board bosses face out and the display pocket
   faces in, so it can't print without supports → decision: frame (holds
   the glass, open back) + flat back plate → reason: both print flat with
   no overhangs.
5. **Bed size** — original: one-piece parts → problem: 246 mm > 220 mm bed
   → decision: split frame and back plate into halves at staggered X
   positions → reason: each half bridges the other part's joint, with no
   glue and no extra parts.
6. **Frame bosses** — original: inserts at the pocket corners → problem:
   in the worst case the LCM sits on the bosses (0 mm gap) → decision:
   bosses outside the LCM's worst-case projection, ≥ 1.0 mm, asserted →
   reason: no point load on the backlight.
7. **One screw size** — original: M3 for the TaishanPi (3.2 mm holes),
   M2.5 for the Pi → problem: two screw and insert kinds → decision:
   `SCREW = "M2.5"` everywhere → reason: M2.5 passes 3.2 mm holes, one kit.
8. **Board mounting** — original: printed bosses (Ø8.4) → problem: they
   overlap TaishanPi FPC2 by 0.85 mm (PCB keep-out Ø6.096) → decision: M2.5
   brass hex standoffs, 5 mm across flats (5.774 across corners), 10 mm →
   reason: fits the keep-out; 10 mm is the smallest common length ≥ the
   8.6 mm FFC-bend minimum.
9. **LCM FFC slot** — original: open the whole "LCM 座子" zone (57.9 ×
   27.3) → problem: weak plate and big collar → decision: 11.6 × 8 slot for
   the 9.6 mm FFC only → reason: the panel's 11.48 mm FPC tail can't leave
   the case, so the joint sits inside the zone; the section left at the
   slot went from 65 % to 93 %.
10. **FFC bend radius** — original: wait for the vendor spec → problem: not
    on the DWG or the spec → decision: `FPC_MIN_BEND_R` 3.0, ASSUMED → reason:
    about 10× the FFC thickness (0.2–0.3 mm, from the connector datasheets).
11. **Connector entry sides** — original: assumed towards the nearest board
    edge → problem: an unverified guess → decision: taken from the JS
    datasheets plus the PCB mirror rule (checked against the PCB tracks) →
    reason: FPC2 +y and FPC3 −x confirmed.
12. **FPC2 clearance** — original: ≥ 2 mm to standoffs → problem: the last
    stretch into FPC2 is 1.23 mm, set by the TaishanPi layout → decision:
    `FFC_STANDOFF_CLEARANCE` 1.0, confirm at assembly → reason: moving the
    board can't change a board-local distance.
13. **Touch FPC** — original: plug the touch FPC straight into the board →
    problem: route ~105 mm, tail 66.27 mm → decision: 6P adapter on the
    plate plus a 6P FFC extension (`TOUCH_EXT_LEN`, ASSUMED), both
    lengths asserted → reason: same approach as ThePiHut; the board
    layout doesn't have to move for it.
14. **Board bay** — original: board placed by its own connectors → problem:
    the case body changes with the board → decision: fixed bay (`BAY_*`);
    board-specific parts go through hooks in `boards.py` → reason: one
    case for every board, with per-board I/O panels later.
15. **Frame split joint** — original: straight cut → problem: the halves
    misalign by up to ~0.4 mm, and bending goes through the glass →
    decision: 45° stepped lap plus 2 dowels (ISO 2338 2 × 4, ASSUMED); pad
    in the thin bottom wall → reason: the halves align; the 45° ramp prints
    without support.
16. **Material** — original: unspecified (PLA assumed) → problem: PLA
    softens at ~55–60 °C, near the backlight → decision: PETG → reason:
    Tg ≈ 80 °C and less creep.
17. **Washers** — original: heads directly on the plastic → problem: creep
    under the clamp load → decision: ISO 7089 washers under every head;
    keep-outs and lengths include them → reason: lower contact pressure.
18. **Screw lengths** — original: unspecified → problem: a long frame
    screw can enter the cavity → decision: lengths are parameters, and
    engagement and tip position are asserted → reason: no tip in the
    cavity.
19. **Glass gap, long edges** — original: 0.25 mm all round → problem:
    PETG shrinks more than glass; −10 °C uses up 0.235 mm per side →
    decision: long-edge gap derived from the CTEs (0.285 mm), short edges
    checked → reason: no glass pinch when cold. (Done before this round;
    kept, and listed to verify.)
20. **FPC bend reliefs** — original: the pocket fits the parts with no
    extra room → problem: the touch FPC and the LCM FPC have no room to
    bend → decision: reliefs `FPC_MIN_BEND_R` deep, measured from the part
    edge → reason: the FPCs can fold; ledge lost over 40 mm and 56 mm.

## Stand and table

21. **VESA screws** — original: M2.5 (one-screw rule) → problem: the
    standard is M4 → decision: M4 is the one exception, and the stand uses
    M4 too → reason: standard arms fit; an M4 nut on the stand avoids
    inserts.
22. **Table contact** — original: the case stood on the touch-slot collar
    plus the stand → problem: a slot collar acted as a foot → decision:
    only the stand touches the table, the case is ≥ 2 mm above (asserted),
    and the stand's foot bar spans the centre of mass → reason: defined
    support; tip-over margin 14–16 mm.
23. **Back plate deflection** — original: no check → problem: 20 N on the
    board gives ~8.3 mm (free edge at the split) vs 1.75 allowed → decision:
    computed and warned, listed to verify, not fixed in this round →
    reason: needs an architecture choice (tray, thicker plate or stiff
    joint).

## Phase 2: layout

24. **VESA position** — original: VESA 75 left of the boards (x 55) →
    problem: the board sat to one side and the whole unit could tip
    sideways; the stand needed a 220 mm foot bar → decision: VESA 75 at the
    back plate's centre, stand centred → reason: side-to-side margin is now
    34–35 mm (≥ 15 asserted) with no extra foot bar; the stand prints 84 mm
    tall instead of 220.
25. **Board orientation** — original: landscape bay (85 wide) left of
    centre → problem: with VESA centred only ~77 mm is free on each side →
    decision: portrait bay (57 wide × 85 tall) one WALL right of the stand
    (`BOARD_SIDE = "right"`); the board's USB/Ethernet short edge (x = 85)
    faces down, its y = 0 long edge faces the outer edge → reason: fits; the
    downward cables and the side ports stay clear of the stand (asserted).
26. **`BOARD_SIDE = "left"`** — original: a mirror image of "right" →
    problem: a board can only be rotated, not mirrored; with USB down its
    long-edge ports then face the stand → decision: allowed as an option,
    but the check reports that the stand blocks the outer-edge plugs (and
    the touch extension gets too long) → reason: honest; use "right".
27. **180° rotation** — original: evaluate if a path failed → problem: none
    failed with the chosen orientation (DSI 64.8 mm, 1.23 mm to a standoff;
    touch extension 75.9 mm) → decision: keep it → reason: rotated 180°,
    a standoff lands 1.16 mm inside the touch FPC run, USB would point up and
    the side ports would face the stand.
28. **Back plate split** — original: one WALL left of the landscape bay →
    problem: the bay moved → decision: one WALL outside the stand on the side
    away from the board (x 75.94) → reason: stand and board share one half;
    staggered 44.6 mm from the frame split.
29. **Vents and the LCM slot** — original: vent slots across the whole
    standoff rectangle → problem: two slots crossed the LCM slot collar and
    left a ceiling (overhang) inside it → decision: slots within WALL of a
    collar are dropped and asserted → reason: printable; 5 slots remain.
30. **Driver board during phase 2** — original: enabled → problem: its
    USB-C / mini HDMI were on the edge that now faces the stand (flagged) →
    decision: disabled until phase 3 re-places its connectors → reason:
    each phase passes all checks before the next starts.

## Phase 3: driver board (portable monitor)

31. **Driver board DSI / touch connectors** — original: DSI moved to x 16 for
    more FFC clearance → problem: the brief makes "same place as TaishanPi
    FPC2 / FPC3" a constraint → decision: identical board coordinates, side
    and entry → reason: the same FFCs and routing serve both boards; the DSI
    FFC to standoff gap is 1.23 mm, confirm at assembly.
32. **USB-C / mini HDMI side** — original: bottom side (facing the plate) →
    problem: on the outer long edge the plugs would pass ~0.1 mm over the
    back plate's edge rib (blocked with the 2 mm keep-off) → decision: top
    side, centres x 30 / x 48 on the Y = 0 edge → reason: clear standing
    and flat (the sweep allows x 12–53 / 70–80). Trade-off: lying flat, the
    plugs reach ~5 mm past the board's top side, so the case needs feet to
    lie flat with cables in (warned).
33. **BL_EN** — original: none → problem: the sensor pod needs a hardware
    wake input in monitor mode → decision: a 3.3 V backlight-enable input pad
    on the driver board (ASSUMED position) → reason: the pod's WAKE line can
    turn the backlight on without any host.

## Phase 4: top module clip

34. **Camera position** — original: camera behind the glass → problem: the
    cover glass covers the whole front and its border is opaque ink →
    decision: an optional clip on the top edge, outside the glass → reason:
    the camera looks out directly; the clip comes off.
35. **Board height** — original: bay centred vertically → problem: with an
    80 mm camera FFC, TaishanPi FPC5 needed ~87 mm to the top edge →
    decision: bay as high as the keyholes allow (one WALL below the keyhole
    head travel), 8.3 mm higher → reason: FPC5 now needs 77.3 mm; the camera
    X range is 145.3–159.8. The touch extension grows to 84 mm (≤ 100).
36. **Snap arm** — original: one full-length arm → problem: the arm sits
    behind the back plate and would hit the top row of frame screw heads,
    and the "both" clip (88 mm) is longer than any gap between them →
    decision: arm segments only in the gaps, also skipping the camera FFC
    band; a catch rail on the back plate's outer face along the top edge
    → reason: snaps anywhere along the top; strain 1.5·2.4·1/12² = 2.5 %
    < 4 % (asserted).
37. **Rail always on the back plate** — original: only when the clip is
    enabled → problem: the case body would change with an option → decision:
    the rail (WALL × CLIP_HOOK) is always there → reason: one body; the rail
    is small.
38. **Printing the clip** — original: upright → problem: the C-channel and
    the pockets would overhang → decision: on its side (cross-section on the
    bed); pockets open at a clip end; ends facing −X cut at 45°; teardrop
    lens hole; in "both" the pod bay opens at −X with a 45° far wall →
    reason: no supports, no overhang (asserted).
39. **CSI connectors** — original: none → problem: needed for the camera
    reach → decision: TaishanPi FPC4 / FPC5 read from the PCB (bottom side,
    XUNPU FPC-05F-30PH20); entry +y by the same fitting-nail rule → reason:
    reproducible with `tools/lceda_board.py`; XUNPU datasheet not checked,
    so the entry is ASSUMED. Raspberry Pi CSI: TODO (warning). Driver board:
    no CSI, so only sensors_only or blank.

## Phase 5: sensor pod

40. **Pod size** — original: clip bay 42 × 30 × 10 (ASSUMED in phase 4) →
    problem: two 25.4 mm Qwiic modules, an mmWave and an MCU don't fit →
    decision: `POD_OUTLINE` derived from the slot layout (107.3 × 30.2 ×
    14.4 incl. lid); the clip bays follow → reason: one source of truth;
    the sensors_only clip is now 112 mm, both 153 mm, all re-checked.
41. **Pod build** — original: one closed box → problem: can't print without
    supports → decision: tray printed front face down plus a flat lid (4 ×
    M2.5 inserts) → reason: no overhangs, and the lid posts hold the mmWave
    and MCU.
42. **Slot order** — original: any → problem: the MCU heats the temp/humidity
    sensor → decision: temp/humidity · light · mmWave · MCU → reason:
    54.6 mm between temp and MCU (not adjacent, asserted).
43. **mmWave mounting** — original: screws like the Qwiic modules → problem:
    metal in front of the radar → decision: no boss, insert or screw in its
    front projection (asserted); pressed against the front wall by lid
    posts → reason: clean RF path.
44. **Wake** — original: software wake over the network → problem: needs a
    running host → decision: 3-wire lead (5V, GND, WAKE). Dev board: 40-pin
    header (TaishanPi U13 from the PCB), with `WAKE_GPIO` TODO for the owner
    and gpio-keys + wakeup-source in the device tree. Driver board: BL_EN →
    reason: hardware wake works with the host asleep or absent. Routes are
    checked in both modes (89–180 mm ≤ 250).
45. **Standalone** — original: n/a → problem: the pod should work without
    the display → decision: `sensor_pod_standalone` (cradle, foot, keyhole),
    the same bay as the clip → reason: one pod body, three homes. Its
    keyhole is printed as teardrops, with the tip direction now a parameter
    of `_teardrop_cutter`.
46. **No speaker** — decision: not part of the case → reason: every board
    does audio differently; it would bloat the design.
47. **BOM from the model** — original: hand-written parts list → problem:
    counts drift when the layout changes (the frame now has 13 screws, not
    the 15 of an earlier round) → decision: `tools/bom.py` counts screws,
    inserts, standoffs, dowels and keyholes from `case_layout()` and
    `pod_layout()`, and checks the pod screw engagement → reason: one source
    of truth, like every dimension.
48. **One preview per installation mode** — original: one plan with every
    board overlaid → problem: the dev board and driver board connectors sit
    on top of each other and are hard to read → decision: a plan per mode
    (`preview_mode_devboard` / `preview_mode_driver`), with only that
    board's FFCs, plugs, camera FFC and wake lead, plus the combined plan →
    reason: each mode can be checked on its own.
49. **Raspberry Pi data from the Pi 5 drawing** — original: "Pi 3B+/4B/5
    official drawing", 2.75 mm holes, from memory → problem: no cited file
    → decision: the Raspberry Pi 5 mechanical drawing RP-008347-DS-1
    (sha256 recorded in boards.py): 85 × 56, Ø2.7 holes on 58 × 49, 40-pin
    header centre X 32.5. Header Y, the MIPI connectors and the hole
    keep-out are drawn but not dimensioned → TODO → reason: owner's rule,
    only what the official drawing dimensions.
50. **TaishanPi 1M on its own standoffs** — original: every board on the
    Pi 58 × 49 pattern, anything else "needs an adapter plate" → problem:
    the 1M is 45 × 70 with a 35.86 × 60.85 pattern; an adapter plate would
    lift the board and change every FFC length and check → decision:
    `boards.in_bay()` turns the 1M 90° into the bay frame at
    `TSPI1M_BAY_OFFSET` (5.5, 5.5); its four holes go into the plate next to
    the Pi pattern, and only the fitted board's standoffs are installed.
    Offset window: Pi-pattern clearance (asserted in boards.py) and the
    panel's touch FPC run (asserted in stand.touch_run) → reason: same board
    height, so all existing checks stay valid and run unchanged for the 1M.
51. **Vents cut, not dropped, around extra standoffs** — original: vents
    near a collar are dropped → problem: a 1M standoff sits on the end of
    one vent slot → decision: cut the slot around the standoff (mount
    radius + WALL), keep pieces ≥ 2 slot widths → reason: keeps the
    airflow.
52. **Per-board camera FFC length** — original: one `CAM_FPC_LEN` 80 for
    all → problem: the 1M's CSI connector is mid-board, it needs 92.7 mm →
    decision: `CAM_FPC_LEN_BOARD` {"taishanpi_1m": 100} (next stock length,
    ASSUMED); the shared camera X range is unchanged (145.3–159.8) →
    reason: the clip and the other boards stay as they are.
53. **1M wake lead via FPC5** — the 1M has no 40-pin header; GPIO0_A5 /
    GPIO0_C5 and 5 V are on the 39P expansion FPC5 → the lead goes to a
    39P breakout (TODO part); routes 122 / 172 mm ≤ 250, checked.
54. **WAKE on header pin 15** — original: `WAKE_GPIO` TODO → decision
    (owner): physical pin 15. Checked on the 3M PCB: GPIO0_C7, PMUIO1 block
    supplied by VCC_3V3_S3 (3.3 V, on in suspend), net used only by R486 and
    the SoC; Pi: GPIO22. The 1M has no header → FPC5 GPIO0_A5 / GPIO0_C5,
    owner picks → reason: plain GPIO on both 40-pin boards, wake capable.
55. **One panel for both TaishanPi boards** — question: does VDDIO differ?
    → finding: the panel spec allows VDDIO 1.7–3.6 V (one part number);
    3M and 1M both supply 3.3 V and drive RESET from 3.3 V I/O domains →
    decision: no second panel version, no level shifter → reason: read from
    the spec and both PCBs (I/O-domain mapping still to confirm in the SoC
    datasheets).

## PoE splitter mount (optional)

56. **PoE power** — original: none → problem: a wall or kiosk display wants
    one cable → decision: an optional cradle (`poe_mount`) for a small
    802.3af PoE → USB-C splitter on the back plate's outer face,
    `POE_MOUNT_ENABLED` off by default; the part is always exported and
    checked with the switch on for that section only → reason: like the top
    clip, the default case body does not change.
57. **Splitter outline** — original: n/a → problem: no drawing of a
    particular splitter → decision: `POE_SPLITTER` 30 × 86 × 25, the upper
    envelope of compact PoE → USB-C dongle listings (Adafruit 4552,
    a generic 80 × 27 × 22 unit, Waveshare POE-SPLITTER-TYPE-C), ASSUMED →
    reason: a cradle drawn for the largest one takes the smaller ones; the
    ties take up the difference.
58. **Holding it** — original: glue or a snap → problem: a snap needs the
    real outline, glue is not allowed → decision: a U cradle (floor, side
    walls half the body height, 3 mm end lips) and 2 cable ties through
    tunnels across the floor, open to the plate with a 45° roof → reason:
    no glue, tolerant of the ASSUMED outline, prints floor down without
    supports. The bottom lip takes the unplugging pull, the top lip the
    RJ45 insertion push; both stay below the centred plug openings
    (asserted).
59. **Fixing the cradle** — original: always-present holes → problem: the
    default back plate must not change → decision: 4 M2.5 × 8 screws from
    inside into heat-set inserts in through-holes in the 6 mm floor (insert
    flush with the floor top), holes in the back plate only when enabled →
    reason: the same screw head as the board screws (2.75 mm to the LCM),
    3.1 mm in the insert; asserted inside the LCM pocket, off frame bosses,
    VESA heads, keyhole travel and the split.
60. **Where** — original: left of the stand (x < 78) → problem: the RJ45
    plug (25 + 10 mm bend space) points at the table, and the cable above
    must cross the case in the 6 mm band between the keyholes and the top
    frame screw heads → decision: one WALL right of the left short-edge
    frame screw head (x 9.1–44.9) and as high as the left keyhole allows
    (top 130.4, one WALL below its head hole) → reason: the RJ45 space then
    ends 3.18 mm above the table (min 2, asserted standing), and the cradle
    keeps one WALL from every keep-out (asserted).
61. **USB-C exit** — original: a straight USB-C plug (`PLUGS["usb_c"]`,
    22 mm) → problem: with it the cradle must sit 12 mm lower and the RJ45
    space would end 8 mm below the table → decision: the cradle assumes a
    10 mm exit (an integral pigtail's strain relief or a right-angle plug
    head); export prints the straight-plug figure → reason: the plate is
    not tall enough for both plugs straight.
62. **USB-C route** — original: n/a → problem: the board's power input
    sits on the bay's outer edge (driver board J_USBC, plug facing +x) →
    decision: up out of the splitter (12.7 mm straight), along y 150.19
    (centre of the band above the keyholes and below the top screw heads,
    below the top clip's snap arm), past the case edge to the plug's
    bend-space end, down to it: 327 mm ≤ `POE_USBC_CABLE_LEN` 500 (ASSUMED),
    at least 1 mm (`FFC_STANDOFF_CLEARANCE`) from the stand, bay, plugs,
    slots, collars, the touch run, the bay's FFC bands, keyholes, vents,
    screw heads and the rail (asserted) → reason: the bay, its FFCs and the
    bottom touch collar leave no other way. TaishanPi 3M / Raspberry Pi
    power input: TODO (warning). On the driver board the splitter takes
    J_USBC (power only), so video comes in over mini HDMI. In dev-board mode
    the optional camera FFC also crosses this band (not checked: no target).

## Phase 7: board tray and feet

63. **Board tray** (owner decision, replaces the open item of 23) —
    original: standoffs on the back plate, deflection only warned (8.34 mm
    vs 1.75) → problem: the board load goes into the split back plate half
    with a free edge → decision: a separate 5 mm tray on the back plate's
    outer face, held by the 4 frame screws around the bay (M2.5 × 10
    through tray + plate into the frame inserts); deflection asserted with a
    grillage model (tray openings included, pinned at the 4 screws, back
    plate ignored, every board set in `L["board_holes"]` tried) → reason: the
    load goes into the frame; 1.39 mm ≤ 1.75 (0.44 clamped), so no ribs
    were added. The grillage gives 1.23× the Timoshenko plate value on a
    test plate, i.e. it errs high.
64. **Standoffs on the tray** — original: F-F 10 mm standoffs, screw from
    inside, head in the 2.75 mm gap in front of the LCM → problem: the tray
    adds 5 mm of grip; with F-F standoffs no standard screw pair meets the
    engagement rules (tray screw 1.5 or 3.5 in a 6 mm standoff, or the
    board screws meet in a 5 mm one) → decision: M2.5 heat-set inserts in
    the tray (`TRAY_T` = `BOSS_H`, the insert boss rule) and M-F standoffs
    `TRAY_STANDOFF_H` = 10 − 5 = 5 (stud 6, ASSUMED) → reason: the board
    stays at 10 mm, so FFC lengths, plug envelopes and stand checks hold;
    no screw head or tip in the cavity (stud tip 1.4 mm inside the plate),
    so "pressing pushes the heads into the LCM" is gone: a bent tray pushes
    the back plate, whose inner face is 5.0 mm from the LCM worst case. The
    assert keeps the stricter old limit 1.75.
65. **Tray openings, FFCs on top** — original: FFCs and touch FPC lie on
    the back plate → problem: a solid tray covers the collars, vents,
    keyhole and the touch FPC run → decision: through-openings for both
    collars and the keyhole head travel (+ `TRAY_GAP` 0.5, ASSUMED), the
    plate's vent slots repeated, and the touch FPC + adapter lie on the
    tray top; an opening less than WALL from the edge runs out through it
    → reason: printable with no overhang; the FFCs' flat run (collar top +
    R = 6.6) stays 1.6 mm above the tray (asserted ≥ 1.0); the touch FPC
    climbs 1.4 mm, run 47.0 ≥ 40.9, adapter at y 54.0. A window for the
    touch run instead would have cut 26 of 76 mm near the largest moment.
66. **Tray outline** — original: — → problem: stand, edge rib, clip rail
    and snap arm sit round the bay → decision: from the bay's left edge (a
    WALL right of the stand) to `TRAY_GAP` before the edge rib, up to
    `CLIP_GAP` below the snap arm (y 155.5); the screw pads stay in the arm
    gaps and `TRAY_GAP` below the rail → reason: no interference (checked
    against the case, stand, all clip variants and the pod); the tray adds
    61 g, side-to-side margin 35 → 30 mm (≥ 15).
67. **Case feet** (owner decision) — original: no feet, "plug reaches
    5.1 mm below the board top" only warned → problem: lying flat on its
    back the plugs, the board and the cable bend space would sit on the
    table → decision: 4 feet on the back, height derived: lowest thing behind
    the case + `FOOT_MARGIN` 3 (owner). The lowest thing is the bay envelope
    (board top + `BOARD_TOP_H` 17, ASSUMED), 28.6 mm past the plate, not the
    plugs (16.7 mm), so the feet reach 31.6 mm; asserted flat: bay envelope
    3.0 mm, plugs 15.1 / 14.9 mm above the table → reason: one rule covers
    every board in the bay; with only the plugs (19.7 mm feet) a Pi's USB
    stack would touch the table.
68. **Foot style** — original: — → problem: the owner wants printed feet
    or silicone pads → decision: `FEET_STYLE` "printed" (default) or
    "bumper": the post is shorter by the pad's protrusion (`BUMPER_H` 3 −
    `BUMPER_SEAT_DEPTH` 1, ASSUMED Ø10 pad) and has a shallow seat at its end;
    one post size `FOOT_D` = pad + gap + 2 WALL = 15.3 for both → reason: the
    same foot positions and asserts for both; the seat opens upwards in
    print.
69. **Foot placement** — original: — → problem: feet 31.6 mm long must miss
    the stand, the board and its plug / cable zones, collars, vents,
    keyholes, screw heads, the touch FPC, the clip arm and the plate split,
    and must not become the lowest point when standing → decision: one foot
    per quarter, the free spot nearest the outline corner on a 0.5 mm grid;
    the right two grow from the board tray (it covers that area), the left
    two from the back plate's left half → reason: (9.5, 15.6), (231.5, 25.1),
    (231.0, 146.1), (9.5, 145.1); display centre 59 mm and bay centre 38 mm
    inside the feet; standing, the feet stay above the case's lowest point
    (asserted), so the stand is unchanged.

## Core and add-ons (scope cut)

70. **Core vs add-ons** — original: the top clip, sensor pod, standalone
    base and PoE mount lived in src/ and were built and checked by
    `export.py` with the case → problem: the core got bloated; the first
    sample only needs to verify the core → decision: the core is the frame,
    back plate, board tray (3M / 1M / Pi / driver board), stand, keyholes and
    case feet. `export.py` builds only these and `docs/BOM.md` lists only
    these. Add-ons moved to `addons/<name>/`, each with its own parameter
    file, export script, checks and `BOM.md`. Their checks run only when
    their script runs → reason: owner — "the core got bloated; the first
    version only verifies the core".
    Moved:
    - `src/top_clip.py` → `addons/top-clip/` (params `TOP_CLIP_*`,
      `CLIP_*`, `CAM_*`, `CAM_FPC_LEN_BOARD` → `clip_params.py`; checks: snap
      strain, camera FFC reach, clip/case interference);
    - `src/sensor_pod.py` → `addons/sensor-pod/` (`SENSOR_MCU`,
      `MCU_BOARDS`, `QWIIC_*`, `MMWAVE_*`, `LIGHT_PIPE_D`, `POD_*` →
      `pod_params.py`; checks: pod fit in clip and base);
    - `src/poe_mount.py` → `addons/poe-mount/` (`POE_*` → `poe_params.py`;
      all its checks).

    Removed from the core:
    - the PoE hooks in `build_back_plate` / `build_stand`, replaced by the
      generic `extra_holes` / `extra_masses` arguments;
    - the clip-variant previews and the camera / wake drawing in
      `tools/previews.py`;
    - the pod / clip / PoE rows in the core BOM.

    `docs/sensor-module.md` → `addons/sensor-pod/README.md`;
    `docs/wake-gpio.md` → `addons/sensor-pod/wake-gpio.md`.
71. **Top-edge band** — original: the board tray and the feet kept clear of
    the top clip's snap arm using clip parameters → problem: core code
    would depend on an add-on → decision: the core keeps only the rail
    (`TOP_RAIL_W`, `TOP_RAIL_H`) and a free band below it, `TOP_EDGE_KEEP` =
    rail + `TOP_EDGE_GAP` + WALL + rail height, which is the same geometry as
    before. `clip_params.py` asserts that the snap arm fits the band. No
    holes → reason: "keep only what the clip needs to hook on".
72. **PoE back plate as an add-on variant** — original: `POE_MOUNT_ENABLED`
    added four holes to the core back plate → problem: an add-on reservation
    in the core → decision: the core back plate never has them; the PoE
    add-on exports its own `back_plate_left_poe` (the core half built with
    `extra_holes`) and checks tipping with `extra_masses` → reason: the core
    stays the same whether or not the add-on is used.
73. **Sensor pod: one USB-C cable** — original: a 3-wire wake lead (5V, GND,
    WAKE) to the 40-pin header / BL_EN, WiFi / BLE for data (44, 53, 54) →
    problem: too many wires, too fiddly; the pod needs a power cable anyway
    → decision: one USB-C cable from the MCU to a USB host port on the
    board, carrying power and USB CDC serial (default). BLE is the
    alternative (same cable, power only). WiFi / ESPHome is a third,
    optional mode, not the default → reason: a USB cable is the fewest
    wires. Removed:
    - `WAKE_LEAD_LEN`, `WAKE_GPIO`, `WAKE_HEADER_PIN`;
    - `sensor_pod.wake_routes()` and its checks;
    - the pod's 3-wire notch;
    - the wake lead in the previews.

    Added: `addons/sensor-pod/usb_route.py`, which checks the cable from the
    clip to each board's USB host port (length, stand, plug spaces). The USB
    host ports were read from the 3M and 1M PCBs and the Pi 5 drawing. GPIO
    wake (3M pin 15) stays only as an advanced note in `wake-gpio.md`. The
    driver board has no USB host, so in that mode the pod uses its own 5 V
    and BLE / WiFi.
74. **Previews and BOM split** — the core previews show one board per file
    (`preview_mode_<board>.svg`) and no add-ons; each add-on writes its
    own previews and BOM → reason: same as 70.
75. **Raspberry Pi 4 added; Pi 5 renamed** — original: one `RASPBERRY_PI`
    (Pi 5 drawing) → problem: the owner wants the Pi 4 too → decision:
    `RASPBERRY_PI_5` ("raspberry_pi_5") and `RASPBERRY_PI_4`
    ("raspberry_pi_4"), both on the 58 × 49 bay pattern. The Pi 4 data comes
    from its official drawing RP-008343-DS-1:
    - mounting pad Ø6;
    - DISPLAY (4, 28) and CAMERA (46.5, 11.5), both 15P top-entry, body
      extents scaled from the drawing;
    - J8 at (32.5, 52.5);
    - USB-A at y 9 and 27, used for the sensor pod's cable.

    The core warns for any board without a 31P DSI connector (adapter TODO);
    the clip warns for top-entry CSI (not checked) → reason: only what the
    official drawing gives; the 15P → 31P adapter is still to be chosen.
76. **Removable screw-on feet** — original: four 31.6 mm posts printed onto
    the back plate and the tray (67–69) → problem: they are in the way when
    the case stands on the stand or hangs on the wall (31.6 mm off the
    wall), and they look odd → decision (owner): screw-on feet. The case
    keeps a seat per foot: an M2.5 insert in a `FOOT_SEAT_H` (5) boss on the
    back plate, or straight in the 5 mm tray. Each foot is a separate
    26.6 mm post (`case_foot`, ×4, one STL), with an M2.5 × 8 through its
    `FOOT_FLOOR` into the insert (2.7 mm engagement, asserted 2–4). The head
    sits in a counterbore; the bumper style's pad covers it. The positions,
    height and flat-posture checks are unchanged (feet fitted); the feet are
    in the assembly for the interference check → reason: flat use keeps
    working, and the feet cost nothing when they're off.
77. **Raspberry Pi 4 removed** — original: `RASPBERRY_PI_4` from its drawing
    (75) → problem: the owner doesn't want it: no official STEP, a 15P
    2-lane DSI that needs an adapter for this 31P panel, and nothing it adds
    over the Pi 5 → decision: removed from boards.py, the sensor pod's USB
    ports, the previews, the viewer and the README. `RASPBERRY_PI_5` stays.
    The generic warning for boards without a 31P DSI connector stays →
    reason: owner.
78. **Board cover on the board's standoffs** — original: option A as
    proposed, a lid on four posts screwed into the board tray → problem:
    placed by rule around the bay, only three posts fit. The stand takes
    the left side and the cables going down take the bottom-left, and the
    bay centre fell outside the three → decision: the lid stands on the
    board's own standoffs, like most SBC cases. A second M-F standoff
    (20 mm, the shortest common length ≥ `BOARD_TOP_H` + `LID_GAP_MIN`) goes
    on top of the board, its stud through the board's hole into the lower
    standoff, replacing the board screw. The lid (`LID_T` 4.8) screws onto
    it with M2.5 × 8 (2.7 mm in).
    - The lid has holes for every board's set, 16 vent slots and a cut-out
      at the right keyhole. The left and port sides are open.
    - The feet now clear the lid: 39.4 mm, each foot 34.4 mm.
    - With the feet left on, the case standing on the stand would rest on
      a foot (1.8 mm), so the standing check now only reports it: take the
      feet off to stand.
    - Reason: four supports, one lid for every board, and the load path
      lid → standoffs → tray → frame.
79. **DSI FFC: keep the supplied 150 mm** — original: BOM said "path ~66
    mm, buy 100 mm" (plan run only) → problem: the real path also has the
    run inside the case from the LCM-side joint to the slot (0–23 mm,
    joint part TODO), the climb through the gap, plate and collar to the
    flat run, the rise to the connector, and the length inside each
    connector → owner's proposal was to buy 60 mm, or path + 15 rounded up.
    Finding: the full path is 3M 87–110, 1M 77–100, driver board 85–108 mm
    (`stand.dsi_ffc_length`, square corners). That makes 60 mm too short,
    and path + 15 = 92–125 mm, i.e. 150 (or 120 where sold) → decision: keep
    the supplied 150 mm (40–73 mm spare). The owner confirmed: the spare
    keeps the FFC from being pulled out or torn during assembly. Export reports the length and
    fails if a path is longer than `LCM_FFC_LEN`. Spec: 9.6 × 0.15,
    same-side contacts (ASSUMED, confirm). The spare can't be folded inside
    with `FPC_MIN_BEND_R` 3 (an S-fold needs about 6.3 mm, and there are
    5 mm under the board and 5 mm behind the LCM). If the real FFC allows
    R ≤ 1.5 mm, an S-fold under the board fits (about 3.3 mm).
80. **Top clip, camera, sensor pod and standalone base out of the main
    line** — original: add-ons in `addons/top-clip` and `addons/sensor-pod`
    (70–74) → problem:
    - the camera route worked only for the TaishanPi 3M; the 1M needs a
      longer FFC, the Pi a different connector, and the driver board has no
      CSI;
    - the clip, pod and checks cost upkeep on every core change;
    - a standard USB webcam with a monitor clip does the job →
    decision:
    - tag `archive/top-clip-sensor` (pushed) keeps everything;
    - main drops both add-ons, the top-edge rail and its free band
      (`TOP_RAIL_*`, `TOP_EDGE_*`), and the tray, feet and PoE rules that
      kept clear of them;
    - the board tray now reaches up to one WALL inside the plate's top edge;
    - the sensor pod will come back later as a separate accessory, designed
      on its own;
    - README: "camera: use a USB webcam with a monitor clip";
    - the PoE mount stays in `addons/`.

    The boards' CSI connector data stays in boards.py (board facts; still
    used for the standoff-under-connector check). Reason: owner.
81. **Routes per board, selected board** — original: DSI / touch routes
    were checked for every board whose connectors were known; the Pi 5 had
    none → decision:
    - every board gives its own DSI and touch positions in boards.py;
    - the routes and checks are generated from those, for every enabled
      board;
    - `params.BOARD` picks the board the build is for (BOM cables and
      adapters, previews, the viewer's default);
    - the LCM slot is as wide as the widest DSI FFC of the enabled boards
      (11.5 for the Pi's 22P, was 9.6).

    Raspberry Pi 5, from its official STEP (solid bounding boxes):
    - MIPI 22P connectors at x 47.1–50.2 and 53.3–56.4, y 0.1–16.9,
      vertical entry; the 22P FFC leaves along x and wraps the x = 0 edge;
    - touch to J8 pins 1–14 through a 6P → header breakout;
    - the MIPI connectors span the y = 3.5 hole row, so the 22P FFC passes
      a corner standoff.

    Boards with `route_via_adapter` (the Pi: 31P → 22P adapter and breakout
    not chosen) report route hits as WARNINGs. All four boards run: the
    3M, 1M and driver board pass; the Pi 5 warns.
82. **Manufacturing process switch** — original: FDM only (PETG, split
    parts, print-only features); STEP was "for CNC or moulding" without
    changes → problem: the owner wants the case machined or moulded too, and
    a printed design isn't machinable or mouldable as is → decision:
    `MANUFACTURE` "fdm" | "cnc" | "molded" (env `SBC_MANUFACTURE` per run).
    - **Material table** `MATERIALS`, defaults per process (ASSUMED):
      PETG / 6061-T6 / PC/ABS. The `PRINT_*` constants now come from the
      selected material, so mass, deflection and the thermal glass gap
      follow it.
    - **fdm only**: elephant-foot chamfers, teardrops, the frame lap joint +
      dowels, split STLs, test prints, the print pack.
    - **cnc**: tapped M2.5 holes (tap drill 2.05) instead of inserts.
    - **cnc and molded**: one-piece STEP in `out/<process>/`.
    - **DFM checks** (`src/dfm.py`, reported, not failed):
      - cnc: sharp inside corners along Z, and inside rounds below
        `CNC_TOOL_R`;
      - molded: rib and boss wall ratios; draft is not modelled (TODO).

    The geometry fixes they call for (corner radii, draft) come next →
    reason: one model, three processes, honest about what each still
    needs.
83. **CNC inside corners** — original: square pockets and openings (the DFM
    check found 10 + 10 sharp corners; with a corrected detector that also
    sees boss-to-wall corners, 33 + 2) → decision, cnc only:
    - pockets that take a square part (LCM, sensor glass, FPC reliefs) get
      dog-bone reliefs (a `CNC_TOOL_R` cylinder out along each corner's
      diagonal), cut after the bosses so a boss can't fill them again;
    - next to a tapped hole the relief starts at the boss top (the LCM back);
      the thread ends below it;
    - tray openings get corners rounded to `CNC_TOOL_R`;
    - every remaining sharp inside edge along Z gets a `CNC_TOOL_R` fillet,
      unless that fillet would put material into the glass stack (checked);
    - the detector was verified on known shapes (sharp pocket, small-radius
      pocket, plain box, L shape, boss on a wall).

    Result: back plate, tray and lid 0; frame 2, at the LCM pocket's right
    corners below the LCM, where a boss meets the wall. A relief there
    would cut the tapped hole and a round would reach the LCM; finish them
    with a smaller cutter or by hand. FDM and molded geometry unchanged →
    reason: machinable without changing what fits.
84. **Datasheet checks** — the open TODOs from 55 and the 1M notes,
    checked against the vendor datasheets and the TaishanPi 3M SDK
    (sources in `~/sbc-display-stand-ref/datasheets/SOURCES.txt`):
    - backlight: both TaishanPi boards set the LED current to 111 mA
      (SY7201 V_FB 0.2 V / 3.6 Ω ‖ 3.6 Ω); the panel is rated 140 mA, so it
      runs about 20 % below rated. Safe, and not a case change; noted;
    - RESET I/O domains: 1M GPIO3_C1 in VCCIO5 (3.3 V via 0 Ω R30), 3M
      GPIO2_B4 in VCCIO4 (VCC_3V3_S0). Confirmed, so one 3.3 V panel works
      for both boards;
    - 3M header pin 15 (GPIO0_C7): PMUIO1 (VCC_3V3_S3), plain GPIO in the
      official Linux device tree. Only relevant to the archived sensor pod
      wake.
85. **TaishanPi component models stay envelope boxes** — the vendor PCB
    projects name an LCEDA library 3D model per part, but the EasyEDA terms
    (easyeda.com/legal, VII) forbid scripted bulk download and any
    redistribution of library content, which a public page would be. Owner
    decision: keep the envelope boxes from the PCB projects. The page's
    flex cables are one blue (FPC_BLUE) so they don't read as the brass
    standoffs.
86. **No board tray, no brass standoffs: printed bosses + ribs** (owner
    feedback, 2026-12-01) — original: a printed board tray screwed to four
    frame bosses, M2.5 M-F brass standoffs in its inserts, and a second set
    of 20 mm M-F standoffs carrying the board cover (63–66, 78). Changed to
    cut a printed part and the standoff sorting at assembly:
    - Bosses printed with the back plate, Ø6 (`BOSS_PRINT_D`) × 10
      (`STANDOFF_H`, the board does not move), R0.8 root fillet, blind
      `SELF_TAP_HOLE` 2.2 pilot (cnc: tapped), one per hole of both sets
      (58 × 49 and TaishanPi 1M). M2.5 self-tapping screws.
    - Cost: a thread cut in PETG wears after about ten screw-ins. Repair: drill
      to Ø3.6 and heat-set an M2.5 insert (the boss leaves 1.2 mm around it).
      `test_selftap_bosses` (pilots 2.0 / 2.1 / 2.2 / 2.3, same boss and rib)
      is printed first to fix `SELF_TAP_HOLE`.
    - Ribs 1.6 × 8 (`board_mounts.rib_layout`): a ring through the 58 × 49
      bosses, spokes from the 1M bosses to it, the ring's lines on to the
      stand footprint, the edge rib and the plate edges, and one full-height
      rib midway between the LCM slot collar and the right frame screws.
      Notched 1 mm under every FFC path (DSI flat at ≥ 6.6 mm; the touch
      extension rising from the adapter), under bottom-side parts (small
      parts ≤ 2 mm ASSUMED anywhere under a board; 3M CN1 5.2, TF slots 1.9,
      1M H1 8.5, heights ASSUMED, now in boards.py) and under cable plugs
      (+ TABLE_CLEARANCE); cut where the touch extension is lower than 3 mm.
      Where a rib meets a foot seat it stops one FOOT_GAP short of the foot
      and passes under it at seat height.
    - Deflection, the tray's load case and grillage method on the bay half of
      the back plate (20 N on one board's bosses, pinned at the 8 frame
      screws of that half, free edge at the split): 1.66 mm (TaishanPi 1M
      set; 58 × 49 set 1.55), allowed 1.75. Same model without ribs 5.46;
      old strip model of the plate alone 8.34. Rib height 6 / 7 gave 2.0 /
      1.82 with the notches; the full-height rib beside the slot collar was
      what brought it under the limit (the half bends as a strip between the
      top and bottom screw rows).
    - Board cover: the lid gets its four posts printed on (Ø6 × 18, on the
      board's hole keep-outs); one M2.5 × 30 self-tapping screw per hole goes
      through lid, post and board 5.1 mm into the boss and holds both. One lid
      per hole set (`board_cover_58x49`, `board_cover_taishanpi_1m`).
    - Counts (one build): printed pieces 11 → 10 (tray gone; frame 2, back
      plate 2, stand, lid, 4 feet); brass standoffs 8 → 0; heat-set inserts
      25 → 17 (frame 13, foot seats 4; the tray's 8 seats gone). Screws:
      M2.5 × 6 machine (13, frame), M2.5 × 30 self-tapping (4, lid + board),
      M2.5 × 8 machine (4, feet), M4 × 16 (4, VESA).
87. **Frame and foot-seat inserts stay heat-set** (owner decision,
    2026-12-01) — the 17 M2.5 heat-set inserts (frame 13, foot seats 4) are
    kept; only the board standoffs went (86). Reasons: the sorting problem was
    the standoffs' different lengths, the inserts are one part number; the
    frame is the way into the case for repairs and a plastic thread would not
    last; self-tapping there needs >= 2 d of engagement, so thicker frame
    bosses, which moves the glass recess and the outline.
88. **Back plate printed solid; fasteners trimmed** (owner, 2026-12-01)
    - Print: both back plate halves at 100 % infill, or 4 walls (0.45 line)
      + 6 top / 6 bottom layers at 0.2, which comes out the same (2.4 mm
      plate all solid layers, 1.6 mm ribs two walls a side, Ø6 bosses 1.9 mm
      wall). Written in PRINT.md. The deflection check assumes solid PETG.
    - FDM stiffness: at `PRINT_E_FDM_FACTOR` 0.65 (owner range 0.6..0.7,
      ASSUMED) on top of PRINT_E 1700 the plate deflects 2.55 mm (2.37..2.76),
      0.6..1.0 mm over the 1.75 target; reported, not asserted, geometry not
      changed. Options for the owner: the 1.75 came from inside screw heads,
      which no longer exist (blind pilots), the geometric limit is 4.0;
      counting the stand's VESA clamp (on the stand / an arm) gives 1.20;
      PLATE_T 3.0 gives 1.66 (3.2: 1.46); a taller outer rib barely helps
      (16 mm: 2.39).
    - No loose washers: every M2.5 is a combination screw with a captive
      Ø6 × 0.5 washer (same geometry as the washer before). The M4 washers stay.
    - One machine screw length: the feet's floor goes from 2 WALL to WALL +
      0.6 = 3.0 mm, so the frame's M2.5 × 6 reaches 2.5 mm into the foot-seat
      insert (was M2.5 × 8, 2.7 mm). The frame screws cannot be 8: 5.1 mm
      would leave the 4 mm insert towards the glass.
89. **Back plate deflection: hard limit 4.0, 1.75 a soft target** (owner,
    2026-12-01) — the 1.75 came in with the first deflection check (23,
    commit 79b8723): `plate_deflection` allowed `head_lcm_gap -
    LCM_BOSS_CLEARANCE` = 2.75 - 1.0, "the inside board screw heads must keep
    LCM_BOSS_CLEARANCE to the LCM worst case"; 64 kept it as "the stricter
    old limit" once no head was inside. With blind pilots (86) there is no
    head inside, so the hard limit is the plate's inner face to the LCM worst
    case minus LCM_BOSS_CLEARANCE = 4.0, asserted with the owner's low
    stiffness bound (E x `PRINT_E_FDM_MIN` 0.6: 2.76 mm). 1.75 stays as a
    soft target for feel (estimate at E x `PRINT_E_FDM_FACTOR` 0.85, ASSUMED:
    1.95). PRINT.md asks for a hand check on the real part before deciding on
    a thicker plate; no geometry change.
90. **Board cover on its own pillars, short screws (option B)** (owner,
    2026-12-01) — original: one M2.5 x 30 self-tapping screw per hole
    through lid, post and board into the boss (86) → problem: the x 30 may
    not be on sale; and the cover is optional, so with option A the board
    would need a different screw length with and without the cover: sorting
    again → decision: the board is screwed to its bosses on its own (M2.5 x
    8 self-tapping, always); the lid is screwed with three M2.5 x 8
    self-tapping screws to three pillars printed with the back plate (Ø8,
    32 mm to the top of a 2.4 mm pocket under the lid, R1 root fillet, four
    triangular gussets, blind pilot, printed along Z with the back plate);
    four short posts under the lid rest on the board screws' heads. Pillars
    placed by rule (board_cover.pillar_spots): the free spot nearest each
    bay corner except the stand side, clear of the stand, the cables going
    down, plugs, collars, the touch FPC, keyholes, frame screw heads, FFC
    paths and the feet (the feet are now placed before the cover; the lid is
    the bay rectangle plus a tab to each pillar, so it stays off the feet).
    The self-tap test print got one pillar to test at the root. Self-tapping
    screws: one length, 7 off.
91. **Raspberry Pi in v1: through the driver board; native DSI is a later
    add-on** (owner, 2026-12-01). Constraints, from the panel spec
    CC10128007-31C (the file stays out of the repo); 12 V / 140 mA and the
    31P pin table were already cited here as [SPEC] p.6–7, the other values
    are the owner's reading of the spec and of the panel's init code:
    - the panel is a bare OLB module with no backlight driver: the 31P tail
      brings out LED+ / LED- directly, about 12 V at 140 mA, constant current;
    - 800 x 1280, native portrait: landscape use needs a software rotation;
    - MIPI DSI, 4 lanes, driver IC ILI9881C, about 430 Mbps per lane by the
      timing in the init code;
    - VDD 3.3 V, 160 mA max; VDDIO comes in 1.8 V and 3.3 V versions, and
      RESET follows VDDIO;
    - the Raspberry Pi 5's DSI ports are 22P 0.5 mm with DSI, I2C and 3.3 V
      only: no backlight supply and no reset, so this panel cannot plug into
      a Pi directly.
    Why not another panel: one panel for every board. Why the driver board
    for v1: it does not hold up the first print. Only the constraints are
    recorded here, not an adapter circuit.
92. **No DSI adapter mount on the v1 back plate** (owner, 2026-12-01) —
    proposal: a ~35 x 25 mount with two printed bosses near the display's
    FFC exits, a 22P FFC channel to the Pi's DSI port and a channel for
    jumper wires to the 40-pin header → problem: the adapter circuit is not
    designed, so its size and mounting are open; the only free ~35 x 25 spot
    near the exits, x 187..222, y 20..45 (front coords, under the bay, above
    the touch slot), is where the board's USB / Ethernet cables go down and
    where the touch FPC lies on the plate (a spot clear of both, above the
    stand at x 128..163, y 125..150, is ~77 mm from the LCM slot and its 22P
    exit would pass the cover's top-left pillar and post) → decision: no
    mount and no channels in v1; already-fixed routing is not given up for
    an undecided part. Another direction for later: mount the adapter on the
    LCM's back next to its FFC exit (as Luckfox does on its panels); choose
    once the circuit exists.
