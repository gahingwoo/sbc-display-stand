"""Build every part that can be built and write STEP + STL to out/.

Usage:
    .venv/bin/python export.py            # export what is buildable, list what is blocked
    .venv/bin/python export.py --strict   # exit non-zero if anything is blocked

Each written file is checked: the shape is valid, the STEP re-imports with the
same volume, and the STL has triangles.
"""

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from build123d import export_step, export_stl, import_step  # noqa: E402

import boards as B  # noqa: E402
import params as P  # noqa: E402
import stand as S  # noqa: E402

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


def write(part, name):
    if not part.is_valid:
        raise RuntimeError(f"{name}: shape is not valid")
    step, stl = OUT / f"{name}.step", OUT / f"{name}.stl"
    if not export_step(part, step):
        raise RuntimeError(f"{name}: STEP export failed")
    if not export_stl(part, stl):
        raise RuntimeError(f"{name}: STL export failed")

    back = import_step(step)
    if abs(back.volume - part.volume) > 1e-3 * part.volume:
        raise RuntimeError(f"{name}: STEP round-trip volume {back.volume} != {part.volume}")
    tris = stl_triangles(stl)
    if tris == 0:
        raise RuntimeError(f"{name}: STL has no triangles")

    ok, size = S.fits_bed(part)
    over = S.overhang_faces(part)
    print(f"  wrote {step.relative_to(OUT.parent)}  volume {part.volume:.1f} mm^3")
    print(f"  wrote {stl.relative_to(OUT.parent)}   {tris} triangles")
    print(f"  size {size[0]:.2f} x {size[1]:.2f} x {size[2]:.2f} mm, "
          f"fits {P.BED_W:.0f}x{P.BED_D:.0f} bed: {'yes' if ok else 'NO'}")
    print(f"  overhangs > {P.MAX_OVERHANG_DEG:.0f} deg: {len(over)}")
    if not ok or over:
        raise RuntimeError(f"{name}: fails printability checks")


def main():
    strict = "--strict" in sys.argv
    OUT.mkdir(exist_ok=True)
    blocked = []

    print("Enabled boards:", ", ".join(b.name for b in B.ENABLED_BOARDS))

    print("\n[back_plate_test]")
    plate, notes = S.build_test_plate()
    w, h = S.test_plate_size()
    clashes, shared = B.clash_report(B.ENABLED_BOARDS, w, h)
    print(f"  board align: {P.BOARD_ALIGN}, "
          f"{len(B.unique_holes(B.ENABLED_BOARDS, w, h))} holes cut")
    print(f"  hole check (min {P.MIN_HOLE_SPACING} mm between boards): "
          + ("OK" if not clashes else f"{len(clashes)} problem(s)"))
    for c in clashes + shared:
        print("   ", c)
    for n in notes:
        print("  note:", n)
    write(plate, "back_plate_test")

    for label, fn in (("stand", S.build_stand), ("tip-over check", S.tip_over_check)):
        print(f"\n[{label}]")
        try:
            fn()
        except (ValueError, NotImplementedError) as e:
            print(f"  BLOCKED: {e or 'not implemented yet'}")
            blocked.append(label)

    print("\nDone." + (f" Blocked: {', '.join(blocked)}" if blocked else ""))
    if strict and blocked:
        sys.exit(1)


if __name__ == "__main__":
    main()
