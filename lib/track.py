"""Curved ramps for the rolling-ball Shorts (tautochrone, brachistochrone, rolling race): curves in the x-z plane,
balls rolling along them, and the wooden track geometry (lanes swept along the curve, plywood side panels).

A curve is a pair of arrays (x, z), dense enough to treat as a polyline. A ball's centre rides one ball radius
above the curve, along its normal, and turns by distance / radius (rolling without slipping).
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector

import mv3d

G = 9.81
ROLL = 5 / 7          # a solid ball rolling (I = 2/5 m r^2) accelerates at 5/7 of a sliding one


# ---------------------------------------------------------------- curves

def cycloid_valley(r, n=600):
    """The tautochrone: x = r(t + sin t), z = r(1 - cos t), t in [-pi, pi]. Bottom at the origin, 2r high
    at both ends, 2 pi r wide. Arc length from the bottom is s = 4 r sin(t / 2) and z = s^2 / (8 r)."""
    t = np.linspace(-math.pi, math.pi, n)
    return r * (t + np.sin(t)), r * (1 - np.cos(t))


def circle_bowl(radius, half_angle, n=600):
    """A round bowl of the given radius, bottom at the origin, out to half_angle either side."""
    a = np.linspace(-half_angle, half_angle, n)
    return radius * np.sin(a), radius * (1 - np.cos(a))


def arc_length(x, z):
    return np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))])


def frames_along(x, z):
    """Unit tangent and upward normal at every point of the curve."""
    tx, tz = np.gradient(x), np.gradient(z)
    norm = np.hypot(tx, tz)
    tx, tz = tx / norm, tz / norm
    return (tx, tz), (-tz, tx)          # the normal turned 90 degrees anticlockwise from the tangent: points up


def point_at(x, z, s_all, s, lift):
    """Position (x, z) a distance `lift` above the curve at arc length s (interpolated)."""
    (tx, tz), (nx, nz) = frames_along(x, z)
    px, pz = np.interp(s, s_all, x), np.interp(s, s_all, z)
    return px + lift * np.interp(s, s_all, nx), pz + lift * np.interp(s, s_all, nz)


def roll_along(x, z, s0, seconds, fps, g=G * ROLL, substeps=40, v0=0.0):
    """Arc length against time for a ball let go at s0 (RK4 on s'' = -g dz/ds), sampled once per frame."""
    s_all = arc_length(x, z)
    slope = np.gradient(z, s_all)
    s, v = s0, v0
    out = []
    dt = 1 / (fps * substeps)
    acc = lambda s_: -g * np.interp(s_, s_all, slope)
    for _ in range(int(seconds * fps) + 1):
        out.append(s)
        for _ in range(substeps):
            k1v, k1s = acc(s), v
            k2v, k2s = acc(s + 0.5 * dt * k1s), v + 0.5 * dt * k1v
            k3v, k3s = acc(s + 0.5 * dt * k2s), v + 0.5 * dt * k2v
            k4v, k4s = acc(s + dt * k3s), v + dt * k3v
            s += dt / 6 * (k1s + 2 * k2s + 2 * k3s + k4s)
            v += dt / 6 * (k1v + 2 * k2v + 2 * k3v + k4v)
    return np.array(out)


# ---------------------------------------------------------------- geometry

def sweep(scene, name, x, z, y0, y1, mat, thickness=0.0, rise=0.0, step=1):
    """A surface following the curve from y0 to y1 across. With thickness it becomes a slab below the curve;
    with rise it becomes a wall standing that high above the curve (a lane divider or a rim)."""
    (tx, tz), (nx, nz) = frames_along(x, z)
    idx = list(range(0, len(x), step))
    if idx[-1] != len(x) - 1:
        idx.append(len(x) - 1)
    bm = bmesh.new()
    rows = []
    for i in idx:
        lo = (x[i] - thickness * nx[i], z[i] - thickness * nz[i]) if thickness else (x[i], z[i])
        hi = (x[i] + rise * nx[i], z[i] + rise * nz[i]) if rise else (x[i], z[i])
        rows.append([bm.verts.new((hi[0], y0, hi[1])), bm.verts.new((hi[0], y1, hi[1])),
                     bm.verts.new((lo[0], y1, lo[1])), bm.verts.new((lo[0], y0, lo[1]))])
    for a, b in zip(rows, rows[1:]):
        faces = [(0, 1)] if not (thickness or rise) else [(0, 1), (1, 2), (2, 3), (3, 0)]
        for p, q in faces:
            bm.faces.new((a[p], a[q], b[q], b[p]))
    if thickness or rise:
        bm.faces.new(rows[0][::-1])
        bm.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    return mv3d.link_object(scene, name, me)


def side_panel(scene, name, x, z, y, width, base_z, mat, step=4, band=None):
    """A plywood profile: the region under the curve down to base_z, cut out of a board `width` thick at y.
    With band, only a strip that deep under the curve (a rail's side, not a whole board)."""
    # built from vertical strips (one quad per curve segment on each face), since the outline is concave
    bm = bmesh.new()
    idx = list(range(0, len(x), step))
    if idx[-1] != len(x) - 1:
        idx.append(len(x) - 1)
    low = (lambda i: z[i] - band) if band else (lambda i: base_z)
    cols = [[bm.verts.new((x[i], y, z[i])), bm.verts.new((x[i], y, low(i))),
             bm.verts.new((x[i], y + width, low(i))), bm.verts.new((x[i], y + width, z[i]))] for i in idx]
    for a, b in zip(cols, cols[1:]):
        for p, q in ((0, 1), (1, 2), (2, 3), (3, 0)):          # front, bottom, back, top
            bm.faces.new((a[p], b[p], b[q], a[q]))
    bm.faces.new(cols[0])
    bm.faces.new(cols[-1][::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    return mv3d.link_object(scene, name, me)


def birch():
    """Pale birch plywood under clear varnish, the grain running along x."""
    mat, nt, link = mv3d.new_material("Birch")
    coords = mv3d.node(nt, "ShaderNodeTexCoord").outputs["Object"]
    stretch = mv3d.node(nt, "ShaderNodeMapping", {"Scale": (0.15, 1.0, 1.0)})
    link(coords, stretch.inputs["Vector"])
    grain = mv3d.node(nt, "ShaderNodeTexNoise", {"Scale": 30.0, "Detail": 6.0, "Roughness": 0.55, "Distortion": 0.5})
    link(stretch.outputs["Vector"], grain.inputs["Vector"])
    ramp = mv3d.node(nt, "ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.35, 0.7
    ramp.color_ramp.elements[0].color = (0.42, 0.29, 0.16, 1)
    ramp.color_ramp.elements[1].color = (0.58, 0.43, 0.27, 1)
    link(grain.outputs["Fac"], ramp.inputs["Fac"])
    bsdf = mv3d.node(nt, "ShaderNodeBsdfPrincipled", {"Roughness": 0.4, "Coat Weight": 0.35, "Coat Roughness": 0.15})
    link(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    mv3d.finish_material(nt, bsdf.outputs[0])
    return mat


def ball(scene, name, radius, color, mat):
    ob = mv3d.link_object(scene, name, mv3d.sphere_mesh(name, radius, mat, 48))
    ob.color = (*color, 1)
    ob.rotation_mode = 'XYZ'
    return ob


def key_rolling(ob, x, z, s_all, s_track, radius, y, start=1):
    """Keyframe a ball rolling along the curve: centre one radius above it, turned by distance / radius."""
    px, pz = point_at(x, z, s_all, s_track, radius)
    for k, values in enumerate((px, np.full(len(px), y), pz)):
        mv3d.fast_keys(ob, "location", k, values, start)
    mv3d.fast_keys(ob, "rotation_euler", 1, s_track / radius, start)     # rolling toward +x turns it about +y
