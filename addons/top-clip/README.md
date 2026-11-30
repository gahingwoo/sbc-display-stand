# Top clip (add-on)

A separate PETG part clips onto the case's top edge, outside the glass:
the cover glass covers the whole front and its border is opaque, so a
camera can't sit behind it. There are four variants, exported as
`top_clip_camera_only`, `_sensors_only`, `_both` and `_blank`.

- A cantilever snap arm catches under the core's rail along the back plate's top
  edge (`TOP_RAIL_W` × `TOP_RAIL_H`, in the core's top-edge band `TOP_EDGE_KEEP`). Its strain is computed and asserted: 2.5 % < 4 %.
- The arm segments skip the frame screw heads and the camera FFC.
- The camera FFC (`CAM_FPC_LEN` 80 mm) from TaishanPi FPC5 sets where the
  camera may sit: X 145.3–159.8 (asserted).
- Raspberry Pi CSI: TODO. **Driver board mode has no CSI: use
  `sensors_only` or `blank`.**
- The module outlines (`CAM_MODULE`, `POD_OUTLINE`) are ASSUMED.
- TaishanPi 1M: its CSI connector is mid-board, so it needs a **≥ 92.7 mm**
  camera FFC. `CAM_FPC_LEN_BOARD` is 100 mm, which is ASSUMED: no camera or
  FFC spec has been chosen.

The core has no camera routing and no holes for the clip. It keeps only the
rail and a free band below it (`TOP_EDGE_KEEP`). `clip_params.py` asserts
that the snap arm fits that band.

| File | What |
|---|---|
| `clip_params.py` | clip and camera parameters (core + pod outline + its own) |
| `top_clip.py` | geometry and layout (variants, snap arm, camera range) |
| `export.py` | builds, checks, exports; writes `BOM.md` and `preview_clip_<variant>.svg` |

    .venv/bin/python addons/top-clip/export.py

Output goes to `out/addons/top-clip/`.

## Checks

- Snap strain is 2.5 %, against 4 % allowed for PETG.
- The snap arm fits the core's top-edge band.
- Camera FFC reach per board; the camera X range is shared by all boards.
- The front lip stays on the glass's ink border.
- No interference with the frame, the back plate, the board tray or the
  glass stack, for every variant.

## To verify

- Print one clip and check the snap by hand.
- `CAM_MODULE`, `CAM_FPC_LEN` (80 mm) and the 1M's 100 mm FFC are ASSUMED.
- Raspberry Pi CSI position: TODO, so camera reach isn't checked (warning).
