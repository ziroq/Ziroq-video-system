import pathlib
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.render.resolution_x = 720
scene.render.resolution_y = 1280
scene.render.image_settings.file_format = "PNG"

bpy.ops.mesh.primitive_cube_add(location=(0, 0, 1))
bpy.ops.object.light_add(type="SUN", location=(4, -4, 6))
bpy.ops.object.camera_add(location=(0, -6, 2), rotation=(1.25, 0, 0))
scene.camera = bpy.context.object

out = pathlib.Path("out")
out.mkdir(exist_ok=True)
scene.render.filepath = str(out / "engine_test.png")
bpy.ops.render.render(write_still=True)
print("RENDERED", scene.render.filepath)
