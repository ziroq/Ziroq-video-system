import json
import pathlib
import sys
import traceback
import urllib.request
import zipfile

import bpy
import bpy.utils as bpy_utils
import addon_utils

EXT = pathlib.Path("addons")
OUT = pathlib.Path("out")
ZIP = pathlib.Path("mpfb.zip")
DATA = pathlib.Path("mpfb_data")
OUT.mkdir(exist_ok=True)


def _user_path(package, path="", create=True):
    p = DATA / path
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


bpy_utils.extension_path_user = _user_path


def fetch_mpfb():
    api = "https://api.github.com/repos/makehumancommunity/mpfb2/releases/latest"
    req = urllib.request.Request(api, headers={"User-Agent": "ziroq-engine"})
    rel = json.loads(urllib.request.urlopen(req).read())
    print("RELEASE", rel.get("tag_name"))
    zips = [a for a in rel.get("assets", []) if a["name"].lower().endswith(".zip")]
    url = zips[0]["browser_download_url"] if zips else rel["zipball_url"]
    print("URL", url)
    urllib.request.urlretrieve(url, ZIP)
    EXT.mkdir(exist_ok=True)
    with zipfile.ZipFile(ZIP) as z:
        z.extractall(EXT)


def load_mpfb():
    fetch_mpfb()
    candidates = [p.parent for p in EXT.rglob("__init__.py")
                  if p.parent.name.lower() == "mpfb"]
    if not candidates:
        raise SystemExit("NO MPFB PACKAGE FOUND")
    pkg = min(candidates, key=lambda p: len(p.parts))
    sys.path.insert(0, str(pkg.parent.resolve()))
    mod = __import__("mpfb")
    mod.register()


try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("io_scene_gltf2", default_set=True, persistent=True)
    load_mpfb()
    print("MPFB READY")

    from mpfb.services.humanservice import HumanService
    human = HumanService.create_human()
    print("CREATED", getattr(human, "name", human))

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    print("HUMAN MESHES:", [(o.name, len(o.data.vertices)) for o in meshes])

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
