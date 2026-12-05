"""Shared toolkit for physics Shorts made in Blender: materials, studio, camera, render settings and sound.
Written for the Made Visible 3D channel (youtube.com/@madevisible3d).

A Short's script starts with:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
    import mv3d
"""
import argparse
import math
import os
import sys
import wave

import bmesh
import bpy
import numpy as np
from mathutils import Vector

FPS = 30
RAINBOW = [(0.75, 0.04, 0.03), (0.9, 0.28, 0.02), (0.9, 0.68, 0.03), (0.06, 0.5, 0.1), (0.02, 0.18, 0.7),
           (0.32, 0.05, 0.6)]
GOLD = (1.0, 0.62, 0.2, 1.0)        # a touch deeper than real gold, which AgX renders pale
NAVY = (0.003, 0.004, 0.011, 1.0)   # the channel's dark background
# Cycles samples for a final render. 64 looked the same as 128 on Short 16 (SSIM 0.998) and saves about 20 % a
# frame; for fine detail (sand, crowds) compare a frame at both settings first, and build with --samples 128 if 64
# falls short.
SAMPLES = 64


# ---------------------------------------------------------------- command line

def args(extra=None):
    """--build x.blend (required), --stills 1,2,3, --res 100, --samples SAMPLES, plus a Short's own options."""
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--build", required=True, help="save the scene as this .blend")
    p.add_argument("--stills", default="", help="comma-separated frames to render as test PNGs")
    p.add_argument("--res", type=int, default=100)
    p.add_argument("--samples", type=int, default=SAMPLES)
    if extra:
        extra(p)
    return p.parse_args(argv)


def finish_build(scene, a, final_samples=SAMPLES):
    """Point the output at <build folder>/frames, save the .blend, render any test stills.
    The .blend is always saved at full size and at least final_samples: --res and --samples only set the stills
    (a final build once went out at 40 % because its preview stills had asked for that)."""
    base = os.path.splitext(os.path.abspath(a.build))[0]
    scene.render.filepath = os.path.join(os.path.dirname(base), "frames", "frame_####")
    preview = scene.render.resolution_percentage, scene.cycles.samples
    scene.render.resolution_percentage, scene.cycles.samples = 100, max(a.samples, final_samples)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.build))
    scene.render.resolution_percentage, scene.cycles.samples = preview
    for f in [int(s) for s in a.stills.split(",") if s]:
        scene.frame_set(f)
        scene.render.filepath = f"{base}_still_{f}.png"
        bpy.ops.render.render(write_still=True)
    return base


# ---------------------------------------------------------------- nodes and materials

def node(nt, kind, values=None, **props):
    n = nt.nodes.new(kind)
    for k, v in props.items():
        setattr(n, k, v)
    for k, v in (values or {}).items():
        n.inputs[k].default_value = v
    return n


def sock(sockets, key):
    # ShaderNodeMix has several sockets with the same name, so match the identifier first
    for s in sockets:
        if s.identifier == key:
            return s
    return sockets[key]


def new_material(name):
    mat = bpy.data.materials.new(name)
    mat.node_tree.nodes.clear()
    return mat, mat.node_tree, mat.node_tree.links.new


def finish_material(nt, shader):
    nt.links.new(shader, node(nt, "ShaderNodeOutputMaterial").inputs["Surface"])


def principled(name, **values):
    """Principled BSDF from keyword inputs: principled("Steel", Metallic=1.0, Roughness=0.2)."""
    mat, nt, _ = new_material(name)
    inputs = {k.replace("_", " "): v for k, v in values.items()}
    finish_material(nt, node(nt, "ShaderNodeBsdfPrincipled", inputs).outputs[0])
    return mat


def gold(name="Gold", roughness=0.22):
    return principled(name, Base_Color=GOLD, Metallic=1.0, Roughness=roughness)


def brass(name="Brass"):
    return principled(name, Base_Color=(0.85, 0.62, 0.3, 1), Metallic=1.0, Roughness=0.22)


def steel(name="Steel", roughness=0.15):
    return principled(name, Base_Color=(0.62, 0.62, 0.64, 1), Metallic=1.0, Roughness=roughness)


def marble():
    """Glossy lacquered beads; each object's colour (ob.color) sets the bead colour."""
    mat, nt, link = new_material("Marble")
    bsdf = node(nt, "ShaderNodeBsdfPrincipled", {"Roughness": 0.18, "Coat Weight": 0.6, "Coat Roughness": 0.04})
    link(node(nt, "ShaderNodeObjectInfo").outputs["Color"], bsdf.inputs["Base Color"])
    finish_material(nt, bsdf.outputs[0])
    return mat


def walnut():
    """Dark walnut veneer: long fibres up the grain under a clear varnish."""
    mat, nt, link = new_material("Walnut")
    coords = node(nt, "ShaderNodeTexCoord").outputs["Object"]
    stretch = node(nt, "ShaderNodeMapping", {"Scale": (1.0, 1.0, 0.12)})
    link(coords, stretch.inputs["Vector"])
    grain = node(nt, "ShaderNodeTexNoise", {"Scale": 14.0, "Detail": 8.0, "Roughness": 0.55, "Distortion": 0.6})
    link(stretch.outputs["Vector"], grain.inputs["Vector"])
    ramp = node(nt, "ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.3, 0.7
    ramp.color_ramp.elements[0].color = (0.03, 0.015, 0.008, 1)
    ramp.color_ramp.elements[1].color = (0.06, 0.031, 0.016, 1)
    link(grain.outputs["Fac"], ramp.inputs["Fac"])
    bsdf = node(nt, "ShaderNodeBsdfPrincipled", {"Roughness": 0.45, "Coat Weight": 0.5, "Coat Roughness": 0.12})
    link(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    finish_material(nt, bsdf.outputs[0])
    return mat


def emission(name, color=(1, 1, 1), strength=10.0):
    mat, nt, _ = new_material(name)
    finish_material(nt, node(nt, "ShaderNodeEmission", {"Color": (*color, 1), "Strength": strength}).outputs[0])
    return mat


# ---------------------------------------------------------------- geometry

def link_object(scene, name, data, location=(0, 0, 0)):
    ob = bpy.data.objects.new(name, data)
    ob.location = location
    scene.collection.objects.link(ob)
    return ob


def box(scene, name, center, size, mat, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if mat:
        me.materials.append(mat)
    ob = link_object(scene, name, me, center)
    if bevel:
        b = ob.modifiers.new("Bevel", 'BEVEL')
        b.width, b.segments, b.harden_normals = bevel, 3, True
        for p in me.polygons:
            p.use_smooth = True
    return ob


def sphere_mesh(name, radius, mat, segments=32):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=segments // 2, radius=radius)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    if mat:
        me.materials.append(mat)
    return me


def cylinder_mesh(name, radius, depth, mat, segments=24):
    """A cylinder along Z, centred on the origin."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius, depth=depth)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    if mat:
        me.materials.append(mat)
    return me


def rod(scene, name, start, end, radius, mat, parent=None, segments=12):
    """A thin cylinder from start to end (in the parent's space when a parent is given)."""
    start, end = Vector(start), Vector(end)
    ob = link_object(scene, name, cylinder_mesh(name, radius, (end - start).length, mat, segments), (start + end) / 2)
    ob.rotation_euler = (end - start).to_track_quat('Z', 'Y').to_euler()
    if parent:
        ob.parent = parent
    return ob


def clear_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)


# ---------------------------------------------------------------- studio, camera, render

def dark_world(scene, color=NAVY):
    world = bpy.data.worlds.new("Studio")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = node(nt, "ShaderNodeBackground", {"Color": color})
    nt.links.new(bg.outputs[0], node(nt, "ShaderNodeOutputWorld").inputs["Surface"])


def area_light(scene, name, location, target, size, energy, color=(1, 1, 1)):
    """A soft box aimed at target; it lights and shows in reflections, but is never seen as a shape."""
    light = bpy.data.lights.new(name, 'AREA')
    light.shape, light.size, light.energy, light.color = 'SQUARE', size, energy, color
    ob = link_object(scene, name, light, location)
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat('-Z', 'Y').to_euler()
    ob.visible_camera = False
    return ob


def camera(scene, location, target, lens=50, fstop=None):
    cam = bpy.data.cameras.new("Camera")
    cam.lens = lens
    ob = link_object(scene, "Camera", cam, location)
    ob.rotation_euler = (Vector(target) - Vector(location)).to_track_quat('-Z', 'Y').to_euler()
    if fstop:
        cam.dof.use_dof, cam.dof.aperture_fstop = True, fstop
        cam.dof.focus_distance = (Vector(target) - Vector(location)).length
    scene.camera = ob
    return ob


def use_gpu(scene):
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
            scene.cycles.device = 'GPU'
            return
    scene.cycles.device = 'CPU'
    print("[mv3d] WARNING: no NVIDIA GPU found, rendering on the CPU")


def vertical_short(scene, frames, samples=SAMPLES, res=100, motion_blur=True, look='AgX - Medium High Contrast'):
    """1080 x 1920 at 30 fps in Cycles on the GPU, frames 1..frames, PNG output."""
    r = scene.render
    r.engine = 'CYCLES'
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1080, 1920, res
    r.fps = FPS
    scene.frame_start, scene.frame_end = 1, frames
    r.use_motion_blur, r.motion_blur_shutter = motion_blur, 0.5
    r.use_persistent_data = True
    r.image_settings.file_format, r.image_settings.color_mode = 'PNG', 'RGB'
    r.image_settings.color_depth, r.image_settings.compression = '8', 15
    use_gpu(scene)
    c = scene.cycles
    c.samples, c.use_adaptive_sampling, c.adaptive_threshold = samples, True, 0.02
    c.use_denoising, c.denoiser, c.denoising_use_gpu = True, 'OPENIMAGEDENOISE', True
    c.max_bounces, c.glossy_bounces, c.diffuse_bounces = 6, 4, 3
    c.caustics_reflective = c.caustics_refractive = False
    c.blur_glossy, c.sample_clamp_indirect = 0.5, 10
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = look


def drive(owner, path, expression, index=None):
    fc = owner.driver_add(path) if index is None else owner.driver_add(path, index)
    fc.driver.type = 'SCRIPTED'
    fc.driver.expression = expression   # simple expressions run without Python auto-run
    return fc


def bake_keys(ob, path, values, index=None, start=1):
    """One keyframe per frame from a list of values (for motion computed in Python)."""
    for i, v in enumerate(values):
        if index is None:
            setattr(ob, path, v)
            ob.keyframe_insert(path, frame=start + i)
        else:
            getattr(ob, path)[index] = v
            ob.keyframe_insert(path, index=index, frame=start + i)


def fast_keys(ob, path, index, values, start=1):
    """One keyframe per frame from start, written straight into the F-curve (far faster than keyframe_insert).
    index None keys a single-value property."""
    if index is None:
        ob.keyframe_insert(path, frame=start)
    else:
        ob.keyframe_insert(path, index=index, frame=start)
    fc = ob.animation_data.action.fcurve_ensure_for_datablock(ob, path, index=index or 0)
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(values))
    co = np.empty(2 * len(values), dtype=np.float32)
    co[0::2] = np.arange(start, start + len(values))
    co[1::2] = values
    fc.keyframe_points.foreach_set("co", co)
    fc.update()


def clean_cut(frame, channels):
    """A hard cut at `frame` (a replay, a new angle) that motion blur can't smear: each (datablock, path, index)
    F-curve holds its old value to frame - 0.5, then starts the new one, so neither frame beside the cut blends in
    the other."""
    for idb, path, index in channels:
        fc = idb.animation_data.action.fcurve_ensure_for_datablock(idb, path, index=index)
        value = fc.evaluate(frame)
        for kp in fc.keyframe_points:
            if abs(kp.co.x - (frame - 1)) < 1e-3:
                kp.interpolation = 'CONSTANT'
        fc.keyframe_points.insert(frame - 0.5, value, options={'FAST'}).interpolation = 'CONSTANT'
        fc.update()


def camera_channels(cam):
    """The F-curves city.keyed_camera writes, for clean_cut."""
    channels = [(cam, "location", k) for k in range(3)] + [(cam, "rotation_euler", k) for k in range(3)]
    if cam.data.animation_data:
        channels.append((cam.data, "dof.focus_distance", 0))
    return channels


# ---------------------------------------------------------------- sound

RATE = 48000


def note(freq, length=0.6, decay=0.25, partials=((1, 1.0), (2.0, 0.35), (3.0, 0.12)), attack=0.004):
    """A soft struck tone (marimba / bell-like); partials are (frequency ratio, level)."""
    t = np.arange(int(length * RATE)) / RATE
    s = sum(level * np.sin(2 * np.pi * freq * ratio * t) * np.exp(-t * ratio / decay) for ratio, level in partials)
    s *= np.minimum(1, t / attack)
    return s.astype(np.float32)


def click(freq=2500, decay=0.003, noise=0.6, length=0.03, rng=None):
    rng = rng or np.random.default_rng()
    t = np.arange(int(length * RATE)) / RATE
    s = np.sin(2 * np.pi * freq * t) * np.exp(-t / decay) + noise * rng.standard_normal(len(t)) * np.exp(-t / 0.0007)
    s[:8] *= np.linspace(0, 1, 8)
    return s.astype(np.float32)


def place(out, sample, at, level=1.0, pan=0.0, wrap=False):
    """Add a mono sample into a stereo buffer at time `at` (s); pan -1 left .. 1 right; wrap for loops."""
    i = int(at * RATE)
    p = (np.clip(pan, -1, 1) + 1) / 2 * (math.pi / 2)
    gains = (math.cos(p) * level, math.sin(p) * level)
    n = len(out)
    for ch, g in enumerate(gains):
        if wrap:
            idx = (i + np.arange(len(sample))) % n
            np.add.at(out[:, ch], idx, sample * g)
        elif 0 <= i < n:
            end = min(n, i + len(sample))
            out[i:end, ch] += sample[:end - i] * g


def write_wav(path, out, peak=0.89):
    out = out / max(float(np.abs(out).max()), 1e-9) * peak
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((out * 32767).astype(np.int16).tobytes())
