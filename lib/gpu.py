r"""Render on the NVIDIA GPU (OptiX, else CUDA) for this run only; Blender's saved preferences stay as they are.
Run it before rendering: blender -b scene.blend -P lib\gpu.py -a
(Without it, a saved .blend renders on the CPU, several times slower.) With no NVIDIA GPU it stays on the CPU.
"""
import bpy

prefs = bpy.context.preferences.addons["cycles"].preferences
for kind in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = kind
    except TypeError:
        continue
    prefs.refresh_devices()
    if any(d.type == kind for d in prefs.devices):
        for d in prefs.devices:
            d.use = d.type == kind
        bpy.context.scene.cycles.device = 'GPU'
        print("[gpu] rendering on", [d.name for d in prefs.devices if d.use])
        break
else:
    bpy.context.scene.cycles.device = 'CPU'
    print("[gpu] no NVIDIA GPU found, rendering on the CPU")
