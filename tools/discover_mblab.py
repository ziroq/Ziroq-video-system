import urllib.request
import pathlib
import bpy
import addon_utils

url = "https://github.com/animate1978/MB-Lab/archive/refs/heads/master.zip"
zip_path = pathlib.Path("mblab.zip")
urllib.request.urlretrieve(url, zip_path)
print("DOWNLOADED", zip_path.stat().st_size, "bytes")

bpy.ops.preferences.addon_install(filepath=str(zip_path), overwrite=True)

addon_utils.modules(refresh=True)
names = [m.__name__ for m in addon_utils.modules()]
print("ADDONS WITH 'lab' OR 'human':",
      [n for n in names if "lab" in n.lower() or "human" in n.lower()])

for name in names:
    if "lab" in name.lower() or "human" in name.lower():
        ok, _ = addon_utils.enable(name, default_set=True, persistent=True)
        print("ENABLED", name, ok)

ops = sorted(o for o in dir(bpy.ops) if "mb" in o.lower() or "human" in o.lower())
print("OPERATOR GROUPS:", ops)
for group in ops:
    members = sorted(m for m in dir(getattr(bpy.ops, group)) if not m.startswith("_"))
    print(group, "->", members)
