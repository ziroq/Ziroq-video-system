import importlib
import math
import pathlib
import shutil
import sys
import traceback
import urllib.request
import zipfile

import addon_utils
import bpy
from mathutils import Vector

OUT = pathlib.Path("out")
OUT.mkdir(exist_ok=True)
ASSETS = pathlib.Path("mh_assets")
ASSETS.mkdir(exist_ok=True)
SRC = pathlib.Path("mpfb_src")
ZIP = pathlib.Path(sys.argv[sys.argv.index("--") + 1]).resolve()

PACKS = {
    "system": "https://files2.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip",
    "skins01": "https://files2.makehumancommunity.org/asset_packs/skins01/skins01_cc0.zip",
    "pants01": "https://files2.makehumancommunity.org/asset_packs/pants01/pants01_cc0.zip",
    "shirts01": "https://files2.makehumancommunity.org/asset_packs/shirts01/shirts01_cc0.zip",
    "shoes01": "https://files2.makehumancommunity.org/asset_packs/shoes01/shoes01_cc0.zip",
}


def make_zip(src_dir, out_zip, prefix=None):
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for f in src_dir.rglob("*"):
            if f.is_file():
                rel = f.relative_to(src_dir)
                arc = str(pathlib.Path(prefix) / rel) if prefix else str(rel)
                z.write(f, arc)
    return out_zip


def find_pkg():
    if SRC.exists():
        shutil.rmtree(SRC)
    SRC.mkdir()
    with zipfile.ZipFile(ZIP) as z:
        z.extractall(SRC)
    dirs = [p.parent for p in SRC.rglob("blender_manifest.toml")
            if p.parent.name.lower() == "mpfb"]
    if not dirs:
        dirs = [p.parent for p in SRC.rglob("__init__.py")
                if p.parent.name.lower() == "mpfb"]
    if not dirs:
        raise SystemExit("NO MPFB FOLDER IN ZIP")
    return min(dirs, key=lambda p: len(p.parts))


def mpfb_module_names():
    names = [m.__name__ for m in addon_utils.modules(refresh=True)]
    return [n for n in names if n.split(".")[-1].lower() == "mpfb"]


def fetch_packs():
    for name, url in PACKS.items():
        dest = ASSETS / name
        if not dest.exists():
            zpath = ASSETS / f"{name}.zip"
            try:
                urllib.request.urlretrieve(url, zpath)
                dest.mkdir()
                with zipfile.ZipFile(zpath) as z:
                    z.extractall(dest)
            except BaseException as e:
                print("PACK ERR", name, str(e)[:150])
                continue
        print("PACK", name, sum(1 for _ in dest.rglob("*")), "files")


def pick(folder, suffix, prefer, avoid=()):
    files = [p for p in folder.rglob(f"*{suffix}")
             if not any(a in p.name.lower() for a in avoid)]
    for key in prefer:
        for p in files:
            if key in p.name.lower():
                print("PICK", key, "->", p.name)
                return p
    print("PICK none", prefer, [p.name for p in files][:30])
    return None


def attach(hs, human, path, kind, label):
    if path is None:
        print("ASSET ERR", label, "no matching file")
        return
    try:
        hs.HumanService.add_mhclo_asset(str(path), human, asset_type=kind)
        print("ATTACHED", label, path.name)
    except BaseException as e:
        print("ASSET ERR", label, str(e)[:200])


try:
    print("BLENDER", bpy.app.version_string)
    pkg = find_pkg()
    ext_zip = make_zip(pkg, pathlib.Path("mpfb_ext.zip"))
    legacy_zip = make_zip(pkg, pathlib.Path("mpfb_legacy.zip"), prefix="mpfb")

    try:
        bpy.ops.extensions.package_install_files(
            filepath=str(ext_zip.resolve()), repo="user_default",
            enable_on_install=True)
    except BaseException as e:
        print("EXT INSTALL ERR", str(e)[:200])
    names = mpfb_module_names()
    if not names:
        bpy.ops.preferences.addon_install(filepath=str(legacy_zip.resolve()),
                                          overwrite=True)
        names = mpfb_module_names()
    if not names:
        raise SystemExit("MPFB NOT INSTALLED")
    mod_name = names[0]
    try:
        addon_utils.enable(mod_name, default_set=True, persistent=True)
    except BaseException as e:
        print("ENABLE WARNING", str(e)[:200])

    fetch_packs()
    system = ASSETS / "system"
    hs = importlib.import_module(mod_name + ".services.humanservice")

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    human = hs.HumanService.create_human()

    skin = pick(system, ".mhmat", ["toon"])
    if skin:
        try:
            hs.HumanService.set_character_skin(str(skin), human, skin_type="MAKESKIN")
            print("SKIN", skin.name)
        except BaseException as e:
            print("ASSET ERR skin", str(e)[:200])

    attach(hs, human, pick(system, ".mhclo", ["bob01"]), "hair", "hair")
    attach(hs, human, pick(system, ".mhclo", ["brown", "blue", "eye"],
                           avoid=["brow", "lash"]), "eyes", "eyes")
    attach(hs, human, pick(system, ".mhclo", ["eyebrow001"]), "eyebrows", "eyebrows")
    attach(hs, human, pick(system, ".mhclo", ["teeth_base"]), "teeth", "teeth")
    attach(hs, human, pick(ASSETS / "pants01", ".mhclo", ["pants"]), "clothes", "pants")
    attach(hs, human, pick(ASSETS / "shirts01", ".mhclo", ["long", "shirt", "tee"]),
           "clothes", "shirt")
    attach(hs, human, pick(ASSETS / "shoes01", ".mhclo", ["sneaker", "shoe", "boot"],
                           avoid=["overknee", "floppy", "high"]), "clothes", "shoes")

    try:
        hs.HumanService.add_builtin_rig(human, "default_no_toes")
        print("RIG default_no_toes")
    except BaseException as e:
        print("RIG ERR", str(e)[:200])

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    pts = []
    for o in meshes:
        pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (mn + mx) / 2
    height = mx.z - mn.z

    bpy.ops.object.light_add(type="SUN", location=(2, -3, 4))
    bpy.context.object.data.energy = 4
    bpy.ops.object.light_add(type="AREA", location=(-2, -3, 2))
    bpy.context.object.data.energy = 400
    bpy.context.object.data.size = 4

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.render.resolution_x = 720
    scene.render.resolution_y = 1280
    scene.render.image_settings.file_format = "PNG"

    bpy.ops.object.camera_add(location=(center.x, center.y - height * 2.6, center.z + height * 0.05),
                              rotation=(math.radians(90), 0, 0))
    cam = bpy.context.object
    cam.data.lens = 85
    scene.camera = cam
    scene.render.filepath = str((OUT / "presenter_front_v3.png").resolve())
    bpy.ops.render.render(write_still=True)
    print("RENDERED presenter_front_v3.png")

except BaseException:
    print("FAILED")
    traceback.print_exc()
