"""Package the design for download on the project page:

  out/viewer/downloads/sbc-display-stand-print.zip  FDM print pack: core STLs + PRINT.md
  out/viewer/downloads/sbc-display-stand-step.zip   STEP for every process (fdm / cnc / molded),
                                                    the BOMs, README, DECISIONS, LICENSE
  out/viewer/downloads/downloads.json               file names, sizes, date, commit (the page lists these)

Only this project's own design files. Reference data (vendor drawings, the
Raspberry Pi STEP, board projects) is never packaged.

Run after the exports AND after committing: downloads.json carries the
commit the page shows, so it is stamped from a clean tree (it stops if a
tracked file has uncommitted changes; --allow-dirty marks the stamp
"<hash>+dirty" instead):
    .venv/bin/python export.py
    SBC_MANUFACTURE=cnc .venv/bin/python export.py
    SBC_MANUFACTURE=molded .venv/bin/python export.py
    .venv/bin/python tools/print_pack.py
    git commit ...
    .venv/bin/python tools/build_downloads.py
"""

import json
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
DL = OUT / "viewer" / "downloads"

# STEP parts per process folder (the printed split halves are STL only: in the print pack)
CORE = ["frame", "back_plate", "board_cover_58x49", "board_cover_taishanpi_1m", "stand", "case_foot",
        "display_case_assembly", "full_assembly"]
DOCS = ["README.md", "DECISIONS.md", "LICENSE", "docs/BOM.md", "docs/BOM-cnc.md", "docs/BOM-molded.md",
        "docs/taishanpi-1m.md", "docs/driver-board-constraints.md"]


def commit(allow_dirty=False):
    """The HEAD commit; stops if a tracked file has uncommitted changes (the
    stamp would name a commit the files do not match)."""
    try:
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], text=True).strip()
        dirty = subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"],
                                        text=True).strip()
    except Exception:  # noqa: BLE001
        return ""
    if dirty and not allow_dirty:
        sys.exit("build_downloads: uncommitted changes in tracked files; commit first so the page shows the right "
                 "commit (or --allow-dirty):\n" + dirty)
    return head + ("+dirty" if dirty else "")


def main():
    stamp = commit("--allow-dirty" in sys.argv)  # first: stop before writing anything
    mf = OUT / "viewer" / "manifest.json"
    if mf.exists() and "--allow-dirty" not in sys.argv:  # the page and the downloads must name one commit
        built = json.loads(mf.read_text(encoding="utf-8")).get("build", {}).get("commit")
        if built != stamp:
            sys.exit(f"build_downloads: the viewer was built at {built}, HEAD is {stamp}: run tools/build_viewer.py "
                     "again (after the commit)")
    DL.mkdir(parents=True, exist_ok=True)
    missing = []
    # 1. print pack (built by tools/print_pack.py)
    pack = OUT / "print"
    if not (pack / "PRINT.md").exists():
        sys.exit("out/print/ missing: run tools/print_pack.py first")
    pz = DL / "sbc-display-stand-print.zip"
    with zipfile.ZipFile(pz, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(pack.iterdir()):
            z.write(f, f"sbc-display-stand-print/{f.name}")
    # 2. STEP for every process + docs
    sz = DL / "sbc-display-stand-step.zip"
    with zipfile.ZipFile(sz, "w", zipfile.ZIP_DEFLATED) as z:
        for proc, folder, names in (("fdm", OUT, CORE), ("cnc", OUT / "cnc", CORE),
                                    ("molded", OUT / "molded", CORE)):
            for n in names:
                f = folder / f"{n}.step"
                if f.exists():
                    z.write(f, f"sbc-display-stand-step/{proc}/{n}.step")
                else:
                    missing.append(f"{proc}/{n}.step")
        for d in DOCS:
            f = ROOT / d
            if f.exists():
                z.write(f, f"sbc-display-stand-step/{d}")
    info = {"date": date.today().isoformat(), "commit": stamp,
            "files": [{"name": p.name, "bytes": p.stat().st_size,
                       "what": what} for p, what in ((pz, "print"), (sz, "step"))],
            "missing": missing}
    (DL / "downloads.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
    for f in info["files"]:
        print(f"  {f['name']}: {f['bytes'] / 1e6:.1f} MB")
    if missing:
        print("  missing (run the export for that process): " + ", ".join(missing))


if __name__ == "__main__":
    main()
