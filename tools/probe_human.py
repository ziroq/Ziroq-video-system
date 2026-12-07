import importlib
import pathlib
import sys
import traceback
import urllib.request
import zipfile

import bpy
import addon_utils

ZIP = pathlib.Path("mblab.zip")
EXT = pathlib.Path("addons")
OUT = pathlib.Path("out")
OUT.mkdir(exist_ok=True)


def load_mblab():
    if not ZIP.exists():
        urllib.request.urlretrieve(
            "https://github.com/animate1978/MB-Lab/archive/refs/heads/master.zip", ZIP)
    EXT.mkdir(exist_ok=True)
    with zipfile.ZipFile(ZIP) as z:
        z.extractall(EXT)
    dirs = [p.parent for p in EXT.rglob("__init__.py")
            if "bl_info" in p.read_text(errors="ignore")]
    addon_dir = min(dirs, key=lambda p: len(p.parts))
    sys.path.insert(0, str(addon_dir.parent.resolve()))
    mod = importlib.import_module(addon_dir.name)
    mod.register()
    return mod


def attempt(label, fn):
    try:
        result = fn()
        print("OK", label, result)
        return True
    except BaseException as e:
        print("ERR", label, type(e).__name__, str(e)[:300])
        return False


try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    load_mblab()
    print("MBLAB READY")

    scene_props = [p for p in dir(bpy.context.scene) if "mb" in p.lower()]
    print("SCENE MB PROPERTIES:", scene_props[:60])

    for group, name in [("mbast", "auto_modelling"),
                        ("mbast", "button_random_on"),
                        ("mbast", "button_random_off"),
                        ("mbast", "button_rest_pose_on")]:
        op = getattr(getattr(bpy.ops, group), name, None)
        attempt(f"{group}.{name}", (lambda o=op: o()) if op else (lambda: "missing"))

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    print("MESH OBJECTS:", [(o.name, len(o.data.vertices)) for o in meshes])

    if meshes:
        addon_utils.enable("io_scene_gltf2", default_set=True, persistent=True)
        bpy.ops.object.select_all(action="SELECT")
        glb = OUT / "human_probe.glb"
        attempt("export glb",
                lambda: bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB"))
        if glb.exists():
            print("GLB BYTES", glb.stat().st_size)

except BaseException:
    print("FAILED")
    traceback.print_exc()
