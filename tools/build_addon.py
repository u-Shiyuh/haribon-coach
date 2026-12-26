"""Package Haribon for sharing: dist/haribon.ankiaddon.

A zip Anki installs with Tools > Add-ons > Install from file, and the file to
upload to AnkiWeb. It holds only the add-on's code, its default config.json /
config.md, the README and a manifest.json; never meta.json (your saved
settings), __pycache__ or user_files (your saved notes).

Usage:
  python3 tools/build_addon.py            # list what would go in
  python3 tools/build_addon.py --write    # build the file
"""

import json
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "haribon")
OUT = os.path.join(ROOT, "dist", "haribon.ankiaddon")
INCLUDE = ("__init__.py", "summary.py", "coach.py", "chooser.py", "config.json", "config.md")
MANIFEST = {"package": "haribon", "name": "Haribon: daily review coach"}


def main_(argv):
    missing = [f for f in INCLUDE if not os.path.exists(os.path.join(SRC, f))]
    if missing:
        sys.exit(f"missing from {SRC}: {', '.join(missing)}")
    for f in INCLUDE:
        print(f"  {f}")
    print("  README.md (from the repo)\n  manifest.json")
    if "--write" not in argv:
        print("Dry run; --write builds", os.path.relpath(OUT, ROOT))
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for f in INCLUDE:
            z.write(os.path.join(SRC, f), f)
        z.write(os.path.join(ROOT, "README.md"), "README.md")
        z.writestr("manifest.json", json.dumps(MANIFEST, indent=4) + "\n")
    print("Built", os.path.relpath(OUT, ROOT), f"({os.path.getsize(OUT)} bytes)")


if __name__ == "__main__":
    main_(sys.argv[1:])
