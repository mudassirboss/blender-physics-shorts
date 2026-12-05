"""Outdoor scenes for the scale Shorts: physical sky with a matched sun, a paved plaza, a city around it and
mannequin people, all at real-world size. Built from the gold-cube pilot.
"""
import math
import os
import random

import bmesh
import bpy
import numpy as np
from mathutils import Vector

import mv3d
from mv3d import node, sock, new_material, finish_material


# ---------------------------------------------------------------- sky and sun

def sun_direction(elevation, rotation):
    """Toward the sun in the Sky Texture's convention (rotation 0 = +Y, positive turns toward +X),
    measured from a 360-degree render because the docs don't say."""
    return Vector((math.cos(elevation) * math.sin(rotation), math.cos(elevation) * math.cos(rotation),
                   math.sin(elevation)))


def sky(scene, elevation, rotation, aerosol=1.2):
    """Physical sky; camera rays see the sun disc, reflections get the sun from the lamp (cleaner)."""
    world = bpy.data.worlds.new("Daylight")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    link = nt.links.new

    def sky_node(disc):
        return node(nt, "ShaderNodeTexSky", sky_type='MULTIPLE_SCATTERING', sun_elevation=elevation,
                    sun_rotation=rotation, sun_disc=disc, sun_size=math.radians(0.545), altitude=50.0,
                    air_density=1.0, aerosol_density=aerosol, ozone_density=1.0)

    plain, with_disc = sky_node(False), sky_node(True)
    ray = node(nt, "ShaderNodeLightPath")
    pick = node(nt, "ShaderNodeMix", data_type='RGBA')
    link(ray.outputs["Is Camera Ray"], sock(pick.inputs, "Factor_Float"))
    link(plain.outputs["Color"], sock(pick.inputs, "A_Color"))
    link(with_disc.outputs["Color"], sock(pick.inputs, "B_Color"))
    bg = node(nt, "ShaderNodeBackground")
    link(sock(pick.outputs, "Result_Color"), bg.inputs["Color"])
    link(bg.outputs[0], node(nt, "ShaderNodeOutputWorld").inputs["Surface"])
    sun(scene, elevation, rotation)


def _measure_sun(scene, elevation, rotation):
    """Irradiance (per colour channel) of the sky's own sun disc: a tiny zoomed render aimed at it."""
    r, c, fmt = scene.render, scene.cycles, scene.render.image_settings
    saved = (r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath, c.samples,
             c.use_denoising, c.use_adaptive_sampling, scene.camera, r.use_motion_blur)
    cam = bpy.data.cameras.new("Sun probe")
    cam.lens, cam.sensor_width, cam.sensor_fit = 3000, 36, 'HORIZONTAL'
    probe = bpy.data.objects.new("Sun probe", cam)
    scene.collection.objects.link(probe)
    probe.location.z = 1000
    probe.rotation_euler = (-sun_direction(elevation, rotation)).to_track_quat('Z', 'Y').to_euler()
    scene.camera = probe
    r.resolution_x = r.resolution_y = 256
    r.resolution_percentage, r.use_motion_blur = 100, False
    r.filepath = os.path.join(bpy.app.tempdir, "sun_probe.exr")
    c.samples, c.use_denoising, c.use_adaptive_sampling = 4, False, False
    fmt.file_format, fmt.color_depth = 'OPEN_EXR', '32'
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(r.filepath)
    px = np.array(img.pixels[:]).reshape(-1, 4)[:, :3]
    bpy.data.images.remove(img)
    bpy.data.objects.remove(probe)
    bpy.data.cameras.remove(cam)
    (r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath, c.samples,
     c.use_denoising, c.use_adaptive_sampling, scene.camera, r.use_motion_blur) = saved
    fmt.file_format, fmt.color_depth = 'PNG', '8'
    pixel = 2 * math.atan(18 / 3000) / 256
    return px.sum(axis=0) * pixel * pixel


def sun(scene, elevation, rotation):
    """A sun lamp matched to the sky's sun disc, so direct and sky light keep their real ratio."""
    irradiance = _measure_sun(scene, elevation, rotation)
    light = bpy.data.lights.new("Sun", 'SUN')
    light.energy = float(irradiance.max())
    light.angle = math.radians(0.545)
    light.color = tuple(irradiance / irradiance.max())
    ob = mv3d.link_object(scene, "Sun", light)
    ob.rotation_euler = sun_direction(elevation, rotation).to_track_quat('Z', 'Y').to_euler()
    ob.visible_camera = False
    print(f"[city] sun lamp {light.energy:.1f} W/m2, colour {tuple(round(v, 3) for v in light.color)}")


# ---------------------------------------------------------------- materials

def paving():
    """Grey stone pavers, 60 x 30 cm, each a slightly different shade, with dark joints."""
    mat, nt, link = new_material("Paving")
    coords = node(nt, "ShaderNodeTexCoord").outputs["Object"]
    pavers = node(nt, "ShaderNodeTexBrick", {"Color1": (0.3, 0.29, 0.27, 1), "Color2": (0.22, 0.21, 0.2, 1),
                                             "Mortar": (0.06, 0.06, 0.06, 1), "Scale": 1.0, "Mortar Size": 0.008,
                                             "Bias": 0.0, "Brick Width": 0.6, "Row Height": 0.3})
    link(coords, pavers.inputs["Vector"])
    grain = node(nt, "ShaderNodeTexNoise", {"Scale": 30.0, "Detail": 6.0})
    link(coords, grain.inputs["Vector"])
    tone = node(nt, "ShaderNodeMix", data_type='RGBA', blend_type='MULTIPLY')
    sock(tone.inputs, "Factor_Float").default_value = 0.35
    link(pavers.outputs["Color"], sock(tone.inputs, "A_Color"))
    link(grain.outputs["Color"], sock(tone.inputs, "B_Color"))
    bsdf = node(nt, "ShaderNodeBsdfPrincipled", {"Roughness": 0.75})
    link(sock(tone.outputs, "Result_Color"), bsdf.inputs["Base Color"])
    bump = node(nt, "ShaderNodeBump", {"Strength": 0.4, "Distance": 0.005}, invert=True)
    link(pavers.outputs["Fac"], bump.inputs["Height"])
    link(bump.outputs["Normal"], bsdf.inputs["Normal"])
    finish_material(nt, bsdf.outputs[0])
    return mat


def facade(name, wall, floor_h, bay=3.0):
    """Walls with a grid of windows, one row per storey, laid out along whichever way each wall faces."""
    mat, nt, link = new_material(name)
    pos = node(nt, "ShaderNodeNewGeometry")
    xyz = node(nt, "ShaderNodeSeparateXYZ")
    link(pos.outputs["Position"], xyz.inputs[0])
    nxyz = node(nt, "ShaderNodeSeparateXYZ")
    link(pos.outputs["Normal"], nxyz.inputs[0])
    side = node(nt, "ShaderNodeMath", operation='ABSOLUTE')
    link(nxyz.outputs["X"], side.inputs[0])
    across = node(nt, "ShaderNodeMix", data_type='FLOAT')
    link(side.outputs[0], sock(across.inputs, "Factor_Float"))
    link(xyz.outputs["X"], sock(across.inputs, "A_Float"))
    link(xyz.outputs["Y"], sock(across.inputs, "B_Float"))
    uv = node(nt, "ShaderNodeCombineXYZ")
    link(sock(across.outputs, "Result_Float"), uv.inputs["X"])
    link(xyz.outputs["Z"], uv.inputs["Y"])
    windows = node(nt, "ShaderNodeTexBrick", {"Scale": 1.0, "Mortar Size": 0.45, "Mortar Smooth": 0.0,
                                              "Brick Width": bay, "Row Height": floor_h, "Bias": 0.0,
                                              "Color1": (0.06, 0.075, 0.09, 1), "Color2": (0.1, 0.12, 0.14, 1)},
                   offset=0.0, offset_frequency=1)
    link(uv.outputs[0], windows.inputs["Vector"])
    wall_bsdf = node(nt, "ShaderNodeBsdfPrincipled", {"Base Color": (*wall, 1), "Roughness": 0.8})
    glass = node(nt, "ShaderNodeBsdfPrincipled", {"Roughness": 0.03, "Specular IOR Level": 1.0})
    link(windows.outputs["Color"], glass.inputs["Base Color"])
    roof = node(nt, "ShaderNodeMath", operation='GREATER_THAN')
    roof.inputs[1].default_value = 0.5
    link(nxyz.outputs["Z"], roof.inputs[0])
    is_wall = node(nt, "ShaderNodeMath", operation='MAXIMUM')
    link(windows.outputs["Fac"], is_wall.inputs[0])
    link(roof.outputs[0], is_wall.inputs[1])
    mix = node(nt, "ShaderNodeMixShader")
    link(is_wall.outputs[0], mix.inputs["Fac"])
    link(glass.outputs[0], mix.inputs[1])
    link(wall_bsdf.outputs[0], mix.inputs[2])
    finish_material(nt, mix.outputs[0])
    return mat


# ---------------------------------------------------------------- the place

def plaza(scene, x=(-70, 70), y=(-90, 40)):
    mv3d.link_object(scene, "Plaza", _quad("Plaza", x, y, 0.0, paving()))
    mv3d.link_object(scene, "Ground", _quad("Ground", (-2000, 2000), (-2000, 2000), -0.02,
                                            mv3d.principled("Asphalt", Base_Color=(0.05, 0.05, 0.055, 1),
                                                            Roughness=0.85)))


def _quad(name, x, y, z, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(x[0], y[0], z), (x[1], y[0], z), (x[1], y[1], z), (x[0], y[1], z)], [], [(0, 1, 2, 3)])
    me.materials.append(mat)
    return me


def buildings(scene, keep_clear, low_zone=None, seed=7):
    """Blocks of mixed heights on a grid, except inside keep_clear = (xmin, xmax, ymin, ymax).
    Inside low_zone (same form) nothing is taller than 15 m, to keep an outline against the sky clean."""
    rnd = random.Random(seed)
    walls = [(0.4, 0.36, 0.31), (0.26, 0.25, 0.24), (0.42, 0.42, 0.44), (0.33, 0.24, 0.19), (0.48, 0.45, 0.4)]
    facades = [facade(f"Facade {i}", w, rnd.uniform(3.0, 3.6)) for i, w in enumerate(walls)]
    for gx in range(-7, 8):
        for gy in range(-4, 9):
            x, y = gx * 34 + rnd.uniform(-4, 4), gy * 34 + rnd.uniform(-4, 4)
            if keep_clear[0] < x < keep_clear[1] and keep_clear[2] < y < keep_clear[3]:
                continue
            w, d, h = rnd.uniform(14, 26), rnd.uniform(14, 26), rnd.choice([12, 15, 18, 24, 30, 40, 55, 70])
            if low_zone and low_zone[0] < x < low_zone[1] and low_zone[2] < y < low_zone[3]:
                h = min(h, 15)
            mv3d.box(scene, "Building", (x, y, h / 2), (w, d, h), rnd.choice(facades))


CLOTHES = [(0.05, 0.08, 0.2), (0.4, 0.06, 0.05), (0.25, 0.25, 0.27), (0.6, 0.58, 0.55), (0.35, 0.3, 0.1),
           (0.1, 0.2, 0.12)]


def clothes_materials():
    return [mv3d.principled(f"Clothes {i}", Base_Color=(*c, 1), Roughness=0.7) for i, c in enumerate(CLOTHES)]


def person(scene, name, location, facing, mat, height=1.75):
    """A smooth mannequin, like the scale figures in architects' models: a stick skeleton skinned and rounded."""
    k = height / 1.75
    joints = {
        "pelvis": ((0, 0, 0.95), (0.15, 0.1)), "waist": ((0, 0, 1.12), (0.13, 0.09)),
        "chest": ((0, 0, 1.36), (0.17, 0.11)), "neck": ((0, 0, 1.52), (0.05, 0.05)),
        "head": ((0, 0, 1.63), (0.095, 0.105)), "crown": ((0, 0, 1.72), (0.08, 0.09)),
        "hip_l": ((0.09, 0, 0.9), (0.08, 0.08)), "knee_l": ((0.1, 0.01, 0.5), (0.06, 0.06)),
        "ankle_l": ((0.1, 0, 0.08), (0.045, 0.045)), "toe_l": ((0.1, -0.13, 0.03), (0.04, 0.03)),
        "hip_r": ((-0.09, 0, 0.9), (0.08, 0.08)), "knee_r": ((-0.1, 0.01, 0.5), (0.06, 0.06)),
        "ankle_r": ((-0.1, 0, 0.08), (0.045, 0.045)), "toe_r": ((-0.1, -0.13, 0.03), (0.04, 0.03)),
        "shoulder_l": ((0.2, 0, 1.43), (0.055, 0.055)), "elbow_l": ((0.25, 0.02, 1.15), (0.045, 0.045)),
        "wrist_l": ((0.27, 0, 0.9), (0.035, 0.035)), "hand_l": ((0.275, 0, 0.82), (0.04, 0.025)),
        "shoulder_r": ((-0.2, 0, 1.43), (0.055, 0.055)), "elbow_r": ((-0.25, 0.02, 1.15), (0.045, 0.045)),
        "wrist_r": ((-0.27, 0, 0.9), (0.035, 0.035)), "hand_r": ((-0.275, 0, 0.82), (0.04, 0.025)),
    }
    bones = [("pelvis", "waist"), ("waist", "chest"), ("chest", "neck"), ("neck", "head"), ("head", "crown"),
             ("pelvis", "hip_l"), ("hip_l", "knee_l"), ("knee_l", "ankle_l"), ("ankle_l", "toe_l"),
             ("pelvis", "hip_r"), ("hip_r", "knee_r"), ("knee_r", "ankle_r"), ("ankle_r", "toe_r"),
             ("chest", "shoulder_l"), ("shoulder_l", "elbow_l"), ("elbow_l", "wrist_l"), ("wrist_l", "hand_l"),
             ("chest", "shoulder_r"), ("shoulder_r", "elbow_r"), ("elbow_r", "wrist_r"), ("wrist_r", "hand_r")]
    names = list(joints)
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(c * k for c in joints[n][0]) for n in names],
                   [(names.index(a), names.index(b)) for a, b in bones], [])
    me.materials.append(mat)
    ob = mv3d.link_object(scene, name, me, location)
    ob.rotation_euler.z = facing
    ob.modifiers.new("Skin", 'SKIN').use_smooth_shade = True
    for i, n in enumerate(names):
        v = me.skin_vertices[0].data[i]
        v.radius = tuple(r * k for r in joints[n][1])
        v.use_root = n == "pelvis"
    smooth = ob.modifiers.new("Smooth", 'SUBSURF')
    smooth.levels = smooth.render_levels = 2
    return ob


def label(scene, text, location, size, mat, facing=0.0, align='CENTER'):
    """Upright text in the scene (reads from -Y; turn it with facing, radians about Z)."""
    curve = bpy.data.curves.new(text, 'FONT')
    curve.body = text
    curve.size, curve.align_x, curve.align_y = size, align, 'BOTTOM'
    curve.materials.append(mat)
    ob = mv3d.link_object(scene, text, curve, location)
    ob.rotation_euler = (math.pi / 2, 0, facing)
    ob.visible_shadow = False
    return ob


# ---------------------------------------------------------------- camera moves and sound

def smoothstep(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * t * (t * (t * 6 - 15) + 10)


def keyed_camera(scene, frames, pose, lens=35, fstop=None):
    """pose(frame) -> (location, target): keyframes location, rotation and focus on every frame.
    Returns the per-frame distance to the target (for the whoosh)."""
    cam = bpy.data.cameras.new("Camera")
    cam.lens = lens
    cam.clip_start, cam.clip_end = 0.005, 5000.0     # close-ups near the ground: the 10 cm default cuts it away
    if fstop:
        cam.dof.use_dof, cam.dof.aperture_fstop = True, fstop
    ob = mv3d.link_object(scene, "Camera", cam)
    scene.camera = ob
    prev, dist = None, []
    for f in range(1, frames + 1):
        loc, target = pose(f)
        loc, target = Vector(loc), Vector(target)
        quat = (target - loc).to_track_quat('-Z', 'Y')
        rot = quat.to_euler('XYZ', prev) if prev else quat.to_euler('XYZ')
        prev = rot
        ob.location, ob.rotation_euler = loc, rot
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("rotation_euler", frame=f)
        if fstop:
            cam.dof.focus_distance = (target - loc).length
            cam.dof.keyframe_insert("focus_distance", frame=f)
        dist.append((target - loc).length)
    return np.array(dist)


def score(path, seconds, motion, hits=(), chimes=()):
    """Ambient soundtrack: a swelling A-minor pad, a whoosh that follows motion (any per-frame curve,
    for example camera distance), deep hits and soft chimes at given times (s)."""
    rate = mv3d.RATE
    n = int(seconds * rate) + rate // 2
    t = np.arange(n) / rate
    rnd = np.random.default_rng(5)
    out = np.zeros((n, 2))
    swell = np.interp(t, [0, 1.5, seconds * 0.6, seconds * 0.85, seconds], [0.0, 0.35, 0.6, 1.0, 0.7])
    for f0 in (110.0, 164.81, 220.0, 261.63, 329.63, 493.88):
        for ch, detune in ((0, 0.997), (1, 1.003)):
            voice = np.sin(2 * np.pi * f0 * detune * t + rnd.uniform(0, 6.3)) + 0.3 * np.sin(4 * np.pi * f0 * detune * t)
            out[:, ch] += voice * swell * (0.08 if f0 < 200 else 0.05)
    motion = np.asarray(motion, dtype=float)
    speed = np.abs(np.gradient(motion)) * mv3d.FPS
    env = np.interp(t, np.arange(len(motion)) / mv3d.FPS, speed / max(speed.max(), 1e-9))
    noise = rnd.standard_normal((n, 2))
    smooth = np.zeros_like(noise)
    alpha = np.clip(0.02 + 0.25 * env, 0, 1)
    acc = np.zeros(2)
    for i in range(n):
        acc += alpha[i] * (noise[i] - acc)
        smooth[i] = acc
    out += smooth * env[:, None] ** 1.5 * 0.9
    for at in hits:
        k = t >= at
        tt = t[k] - at
        boom = np.sin(2 * np.pi * (55 * tt - 10 * tt * tt)) * np.exp(-tt / 1.4) * 0.9 + \
            np.sin(2 * np.pi * 110 * tt) * np.exp(-tt / 0.6) * 0.3
        out[k] += boom[:, None]
    for at in chimes:
        for f0, lvl in ((1318.5, 0.12), (1975.5, 0.07), (2637.0, 0.04)):
            k = t >= at
            tt = t[k] - at
            out[k] += (np.sin(2 * np.pi * f0 * tt) * np.exp(-tt / 1.2) * lvl)[:, None]
    out *= np.interp(t, [0, 0.05, seconds - 1.0, seconds], [0, 1, 1, 0])[:, None]
    mv3d.write_wav(path, out)
