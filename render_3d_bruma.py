import os
import math
import bpy

MODEL_PATH = r"D:\Mascota\assets\3d\bruma.glb"
OUT_DIR = r"D:\Mascota\assets\3d\renders"
os.makedirs(OUT_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=MODEL_PATH)

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 32
scene.render.resolution_x = 160
scene.render.resolution_y = 160
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"

# Luz suave y cámara frontal/tres cuartos
bpy.ops.object.light_add(type="SUN", location=(3.0, -3.0, 4.0))
bpy.context.active_object.data.energy = 2.5

bpy.ops.object.camera_add(location=(0.0, -3.2, 0.8))
cam = bpy.context.active_object
scene.camera = cam

# Centrar cámara hacia el origen
constraint = cam.constraints.new(type="TRACK_TO")
empty = bpy.data.objects.new("Target", None)
scene.collection.objects.link(empty)
constraint.target = empty
constraint.track_axis = "TRACK_NEGATIVE_Z"
constraint.up_axis = "UP_Y"

vistas = {
    "guardia": 0.0,
    "escuchando": 0.22,
    "alerta": -0.25,
    "hablando": 0.12,
}

for nombre, yaw in vistas.items():
    cam.location.x = math.sin(yaw) * 3.2
    cam.location.y = -math.cos(yaw) * 3.2
    scene.render.filepath = os.path.join(OUT_DIR, f"bruma_{nombre}.png")
    bpy.ops.render.render(write_still=True)