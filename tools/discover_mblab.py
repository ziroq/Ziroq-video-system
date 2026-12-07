import importlib
import pathlib
import sys
import traceback
import urllib.request
import zipfile

import bpy

url = "https://github.com/animate1978/MB-Lab/archive/refs/heads/master.zip"
zip_path = pathlib.Path("mblab.zip")
ext_dir = pathlib.Path("addons")

try:
    if not zip_path.exists():
        urllib.request.urlretrieve(url, zip_path)
    print("DOWNLOADED", zip_path.stat().st_size, "bytes")

    ext_dir.mkdir(exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(ext_dir)

    candidates = [
        p.parent for p in ext_dir.rglob("__init__.py")
        if "bl_info" in p.read_text(errors="ignore")
    ]
    print("ADDON DIRS:", [str(c) for c in candidates])
    if not candidates:
        raise SystemExit("NO ADDON FOUND")

    addon_dir = min(candidates, key=lambda p: len(p.parts))
    sys.path.insert(0, str(addon_dir.parent.resolve()))
    mod = importlib.import_module(addon_dir.name)
    print("IMPORTED", mod.__name__, getattr(mod, "bl_info", {}).get("version"))

    mod.register()
    print("REGISTERED")

    ops = sorted(o for o in dir(bpy.ops)
                 if "mb" in o.lower() or "human" in o.lower())
    print("OPERATOR GROUPS:", ops)
    for group in ops:
        members = sorted(m for m in dir(getattr(bpy.ops, group))
                         if not m.startswith("_"))
        print(group, "->", members)

except BaseException:
    print("FAILED")
    traceback.print_exc()
