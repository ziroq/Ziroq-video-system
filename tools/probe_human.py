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
    return addon_dir


try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_dir = load_mblab()
    print("MBLAB READY", addon_dir)

    assets = sorted(p for p in addon_dir.rglob("*")
                    if p.suffix.lower() in {".blend", ".obj", ".fbx", ".glb", ".gltf"})
    print("ASSET FILES:", [str(p.relative_to(addon_dir)) for p in assets][:80])

    for p in [a for a in assets if a.suffix.lower() == ".blend"]:
        try:
            with bpy.data.libraries.load(str(p), link=False) as (src, dst):
                dst.objects = list(src.objects)
            for obj in dst.objects:
                if obj is not None:
                    bpy.context.scene.collection.objects.link(obj)
            meshes = [o for o in dst.objects if o is not None and o.type == "MESH"]
            print("IMPORTED BLEND", p.name,
                  [(m.name, len(m.data.vertices)) for m in meshes])
            if meshes:
                break
        except BaseException as e:
            print("ERR blend", p.name, str(e)[:200])

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    print("MESH OBJECTS:", [(o.name, len(o.data.vertices)) for o in meshes])

    if meshes:
        addon_utils.enable("io_scene_gltf2", default_set=True, persistent=True)
        bpy.ops.object.select_all(action="SELECT")
        glb = OUT / "human_probe.glb"
        bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB")
        print("GLB BYTES", glb.stat().st_size)
    else:
        print("NO MESH FOUND")

except BaseException:
    print("FAILED")
    traceback.print_exc()
