import importlib
import pathlib
import shutil
import sys
import traceback
import urllib.request
import zipfile

import addon_utils
import bpy

OUT = pathlib.Path("out")
OUT.mkdir(exist_ok=True)
ASSETS = pathlib.Path("mh_assets")
ASSETS.mkdir(exist_ok=True)
SRC = pathlib.Path("mpfb_src")
ZIP = pathlib.Path(sys.argv[sys.argv.index("--") + 1]).resolve()

PACKS = {
    "system": "https://files2.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip",
    "skins01": "https://files2.makehumancommunity.org/asset_packs/skins01/skins01_cc0.zip",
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
        zpath = ASSETS / f"{name}.zip"
        if not dest.exists():
            urllib.request.urlretrieve(url, zpath)
            dest.mkdir()
            with zipfile.ZipFile(zpath) as z:
                z.extractall(dest)
        print("PACK", name, sum(1 for _ in dest.rglob("*")), "files")


def first(pattern, suffix):
    hits = sorted(p for p in ASSETS.rglob(f"*{suffix}") if pattern in p.name.lower())
    return hits[0] if hits else None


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
    skin = first("toon", ".mhmat") or first("", ".mhmat")
    hair = first("bob01", ".mhclo") or first("short01", ".mhclo")
    print("SKIN", skin)
    print("HAIR", hair)

    hs = importlib.import_module(mod_name + ".services.humanservice")
    human = hs.HumanService.create_human()
    print("CREATED", getattr(human, "name", human))

    if skin:
        try:
            hs.HumanService.set_character_skin(str(skin), human, skin_type="MAKESKIN")
            print("SKIN APPLIED")
        except BaseException as e:
            print("ASSET ERR skin", str(e)[:300])
    if hair:
        try:
            hs.HumanService.add_mhclo_asset(str(hair), human, asset_type="hair")
            print("HAIR APPLIED")
        except BaseException as e:
            print("ASSET ERR hair", str(e)[:300])

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    print("HUMAN MESHES", [(o.name, len(o.data.vertices)) for o in meshes])

    if meshes:
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        glb = OUT / "human_full.glb"
        bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB",
                                  use_selection=True)
        print("GLB BYTES", glb.stat().st_size)

except BaseException:
    print("FAILED")
    traceback.print_exc()
