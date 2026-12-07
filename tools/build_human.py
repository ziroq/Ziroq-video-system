import importlib
import pathlib
import shutil
import sys
import traceback
import zipfile

import addon_utils
import bpy

OUT = pathlib.Path("out")
OUT.mkdir(exist_ok=True)
SRC = pathlib.Path("mpfb_src")
ZIP = pathlib.Path(sys.argv[sys.argv.index("--") + 1]).resolve()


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


try:
    print("BLENDER", bpy.app.version_string)
    print("ZIP BYTES", ZIP.stat().st_size)

    pkg = find_pkg()
    print("PKG", pkg)

    ext_zip = make_zip(pkg, pathlib.Path("mpfb_ext.zip"))
    legacy_zip = make_zip(pkg, pathlib.Path("mpfb_legacy.zip"), prefix="mpfb")

    try:
        bpy.ops.extensions.package_install_files(
            filepath=str(ext_zip.resolve()), repo="user_default",
            enable_on_install=True)
        print("EXT INSTALL OK")
    except BaseException as e:
        print("EXT INSTALL ERR", str(e)[:300])

    names = mpfb_module_names()
    if not names:
        try:
            bpy.ops.preferences.addon_install(filepath=str(legacy_zip.resolve()),
                                              overwrite=True)
            print("LEGACY INSTALL OK")
        except BaseException as e:
            print("LEGACY INSTALL ERR", str(e)[:300])
        names = mpfb_module_names()

    print("MPFB MODULES", names)
    if not names:
        raise SystemExit("MPFB NOT INSTALLED")

    mod_name = names[0]
    try:
        addon_utils.enable(mod_name, default_set=True, persistent=True)
    except BaseException as e:
        print("ENABLE WARNING", str(e)[:300])
    print("ENABLED", mod_name)

    hs = importlib.import_module(mod_name + ".services.humanservice")
    human = hs.HumanService.create_human()
    print("CREATED", getattr(human, "name", human))

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    print("HUMAN MESHES", [(o.name, len(o.data.vertices)) for o in meshes])

    if meshes:
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        glb = OUT / "human_probe.glb"
        bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB",
                                  use_selection=True)
        print("GLB BYTES", glb.stat().st_size)
    else:
        print("NO HUMAN MESH")

except BaseException:
    print("FAILED")
    traceback.print_exc()
