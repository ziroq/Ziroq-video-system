import importlib
import pathlib
import sys
import traceback

import addon_utils
import bpy

OUT = pathlib.Path("out")
OUT.mkdir(exist_ok=True)
ZIP = pathlib.Path(sys.argv[sys.argv.index("--") + 1]).resolve()

try:
    print("BLENDER", bpy.app.version_string)
    print("ZIP BYTES", ZIP.stat().st_size)

    bpy.ops.preferences.addon_install(filepath=str(ZIP), overwrite=True)
    print("INSTALLED")

    names = [m.__name__ for m in addon_utils.modules(refresh=True)]
    mpfb = [n for n in names if n.split(".")[-1].lower() == "mpfb"]
    print("MPFB MODULES", mpfb)
    if not mpfb:
        raise SystemExit("MPFB NOT FOUND AFTER INSTALL")

    mod_name = mpfb[0]
    ok, loaded = addon_utils.enable(mod_name, default_set=True, persistent=True)
    print("ENABLED", mod_name, ok, loaded)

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
