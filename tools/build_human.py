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

BLUE = (0.05, 0.25, 0.85, 1.0)
CHARCOAL = (0.07, 0.07, 0.08, 1.0)
WHITE = (0.92, 0.92, 0.92, 1.0)
BLACK = (0.01, 0.01, 0.01, 1.0)
SKIN = (0.80, 0.56, 0.44, 1.0)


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
    print("PICK none", prefer, [p.name for p in files][:40])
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


def set_shape(body, must_any, value):
    if body.data.shape_keys is None:
        print("SHAPE none")
        return
    hits = []
    for kb in body.data.shape_keys.key_blocks:
        if any(m in kb.name.lower() for m in must_any):
            kb.value = value
            hits.append(kb.name)
    print("SHAPE", must_any[0], value, hits[:8])


def paint(keys, rgba, role, exclude=()):
    targets = [o for o in bpy.data.objects if o.type == "MESH"
               and any(k in o.name.lower() for k in keys)
               and not any(e in o.name.lower() for e in exclude)]
    for o in targets:
        for mat in o.data.materials:
            if not mat or not mat.use_nodes:
                continue
            tree = mat.node_tree
            bsdf = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not bsdf:
                continue
            sock = bsdf.inputs["Base Color"]
            for link in list(tree.links):
                if link.to_socket == sock:
                    tree.links.remove(link)
            sock.default_value = rgba
    print("PAINT", role, [o.name for o in targets])


def add_light(kind, loc, energy, size=None):
    bpy.ops.object.light_add(type=kind, location=loc)
    light = bpy.context.object
    light.data.energy = energy
    if size is not None and kind == "AREA":
        light.data.size = size
    return light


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
    body = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.lower() == "human")

    set_shape(body, ["shoulder"], 0.8)
    set_shape(body, ["chest"], 0.6)
    set_shape(body, ["muscle"], 0.6)

    skin = pick(system, ".mhmat", ["toon"])
    if skin:
        try:
            hs.HumanService.set_character_skin(str(skin), human, skin_type="MAKESKIN")
            print("SKIN", skin.name)
        except BaseException as e:
            print("ASSET ERR skin", str(e)[:200])

    attach(hs, human, pick(system, ".mhclo", ["short02", "short01", "short"],
                           avoid=["bob", "long"]), "hair", "hair")
    attach(hs, human, pick(system, ".mhclo", ["high-poly", "low-poly"],
                           avoid=["teeth", "tongue", "brow", "lash"]), "eyes", "eyes")
    attach(hs, human, pick(system, ".mhclo", ["eyebrow001"]), "eyebrows", "eyebrows")
    attach(hs, human, pick(system, ".mhclo", ["teeth_base"]), "teeth", "teeth")
    attach(hs, human, pick(ASSETS / "pants01", ".mhclo",
                           ["jeans", "cargo", "pants", "trouser"],
                           avoid=["short", "jogger", "floral", "skirt"]), "clothes", "pants")
    attach(hs, human, pick(ASSETS / "shirts01", ".mhclo",
                           ["t-shirt", "tshirt", "tee", "crew"],
                           avoid=["long", "hood", "tank", "v-neck", "polo"]), "clothes", "shirt")
    attach(hs, human, pick(ASSETS / "shoes01", ".mhclo",
                           ["sneaker", "canvas", "high", "trainer", "sport"],
                           avoid=["mj_", "mary", "floppy", "overknee", "heel", "mule"]),
           "clothes", "shoes")

    try:
        hs.HumanService.add_builtin_rig(human, "default_no_toes")
        print("RIG default_no_toes")
    except BaseException as e:
        print("RIG ERR", str(e)[:200])

    paint(["t-shirt", "tshirt", "tee"], BLUE, "shirt blue", exclude=["teeth"])
    paint(["jeans", "cargo", "pants", "trouser"], CHARCOAL, "pants charcoal", exclude=["short"])
    paint(["sneaker", "canvas", "high", "trainer", "sport"], WHITE, "shoes white",
          exclude=["mj_", "mary"])
    paint(["human"], SKIN, "skin")

    for mat in body.data.materials:
        if mat and mat.use_nodes:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf:
                for sock in ["Subsurface Weight", "Subsurface Scale"]:
                    if sock in bsdf.inputs:
                        bsdf.inputs[sock].default_value = 0.15 if "Weight" in sock else 0.02

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    print("OBJECTS", [o.name for o in meshes])
    pts = []
    for o in meshes:
        pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (mn + mx) / 2
    height = mx.z - mn.z

    watch_mat = bpy.data.materials.new("watch_black")
    watch_mat.use_nodes = True
    watch_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = BLACK
    wrist = Vector((mx.x * 0.97, center.y, mn.z + height * 0.57))
    bpy.ops.mesh.primitive_cube_add(size=0.035, location=wrist)
    watch = bpy.context.object
    watch.name = "watch_placeholder"
    watch.data.materials.append(watch_mat)
    print("WATCH at", tuple(round(v, 3) for v in wrist))

    add_light("SUN", (2, -3, 4), 3)
    add_light("AREA", (-3, -3, 2), 150, size=4)
    add_light("SPOT", (0, 4, 3), 600)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 48
    scene.render.resolution_x = 720
    scene.render.resolution_y = 1280
    scene.render.image_settings.file_format = "PNG"

    bpy.ops.object.camera_add(location=(center.x, center.y - height * 2.6, center.z + height * 0.05),
                              rotation=(math.radians(90), 0, 0))
    cam = bpy.context.object
    cam.data.lens = 85
    scene.camera = cam
    scene.render.filepath = str((OUT / "presenter_front_v5.png").resolve())
    bpy.ops.render.render(write_still=True)
    print("RENDERED presenter_front_v5.png")

except BaseException:
    print("FAILED")
    traceback.print_exc()
