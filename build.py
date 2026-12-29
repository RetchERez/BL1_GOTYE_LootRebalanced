"""Build dist/LootRebalanced.sdkmod and the release zip.

  python -I build.py            build both
  python -I build.py --install  also copy the .sdkmod into the BL1E sdk_mods folder
"""
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src" / "LootRebalanced"
DIST = ROOT / "dist"
GAME_MODS = Path(r"C:\Program Files (x86)\Steam\steamapps\common\BorderlandsGOTYEnhanced\sdk_mods")

version = re.search(r'^version = "([^"]+)"', (SRC / "pyproject.toml").read_text(), re.M).group(1)
DIST.mkdir(exist_ok=True)

sdkmod = DIST / "LootRebalanced.sdkmod"
with zipfile.ZipFile(sdkmod, "w", zipfile.ZIP_DEFLATED) as z:
    for name in ("__init__.py", "pyproject.toml"):
        z.write(SRC / name, f"LootRebalanced/{name}")
print("built", sdkmod, sdkmod.stat().st_size, "bytes")

release = DIST / f"LootRebalanced-{version}.zip"
with zipfile.ZipFile(release, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(sdkmod, "sdk_mods/LootRebalanced.sdkmod")
    z.write(ROOT / "readme.txt", "readme.txt")
    z.write(ROOT / "LICENSE", "LICENSE.txt")
print("built", release, release.stat().st_size, "bytes")

if "--install" in sys.argv:
    dest = GAME_MODS / sdkmod.name
    dest.write_bytes(sdkmod.read_bytes())
    print("installed", dest)
