r"""Short 19: the best launch angle. Five balls leave one launcher at the same speed, at 15, 30, 45, 60 and 75 degrees.
Without air, range = v^2 sin(2 angle) / g: 45 degrees goes farthest, and each pair that adds up to 90 degrees
(15/75, 30/60) lands on exactly the same line, the steeper one much later. Shown at 0.16x speed.
  blender.exe -b --factory-startup -P angles.py -- --build angles.blend
  blender.exe -b angles.blend -P ..\..\lib\gpu.py -a
"""
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import city  # noqa: E402
import mv3d  # noqa: E402

FRAMES = 480                     # 16 s
SPEED = 0.16
G = 9.81
V0 = 7.0                         # m/s: 45 degrees lands 5.0 m away
ANGLES = [15, 30, 45, 60, 75]
COLOURS = [(0.9, 0.1, 0.06), (0.95, 0.45, 0.04), (0.95, 0.82, 0.12), (0.1, 0.65, 0.95), (0.62, 0.25, 0.92)]
LANE = 0.26                      # the balls fly side by side, low arcs nearest the camera
BALL = 0.045
T0 = 0.1                         # already in the air on the first frame
AZIMUTH = -60                    # degrees: the camera looks from in front and a little behind the launcher


def flight(angle):
    return 2 * V0 * math.sin(math.radians(angle)) / G


def reach(angle):
    return V0 ** 2 * math.sin(math.radians(2 * angle)) / G


def lane(i):
    return (i - (len(ANGLES) - 1) / 2) * LANE


def position(i, t):
    a = math.radians(ANGLES[i])
    t = min(t, flight(ANGLES[i]))
    return Vector((V0 * math.cos(a) * t, lane(i), V0 * math.sin(a) * t - 0.5 * G * t * t + BALL))


def land_frame(angle):
    return int(math.ceil((flight(angle) - T0) / SPEED * mv3d.FPS)) + 1


def trail(scene, name, i, mat, n=240):
    """The path as a glowing tube with its points evenly spaced in time, so revealing a fraction of the points
    reveals the path up to that moment."""
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth, curve.bevel_resolution = 0.007, 2
    curve.bevel_factor_mapping_end = 'RESOLUTION'
    spline = curve.splines.new('POLY')
    spline.points.add(n - 1)
    for k in range(n):
        p = position(i, flight(ANGLES[i]) * k / (n - 1))
        spline.points[k].co = (p.x, p.y, p.z, 1)
    curve.materials.append(mat)
    ob = mv3d.link_object(scene, name, curve)
    ob.visible_shadow = False
    return ob


def build(scene):
    mv3d.dark_world(scene)
    floor = mv3d.principled("Floor", Base_Color=(0.03, 0.03, 0.035, 1), Roughness=0.5)
    mv3d.box(scene, "Floor", (3, 0, -0.02), (60, 60, 0.04), floor)
    paint = mv3d.principled("Floor paint", Base_Color=(0.32, 0.32, 0.34, 1), Roughness=0.6)
    for m in range(1, 7):                                    # faint metre lines across the lanes
        mv3d.box(scene, f"Metre {m}", (m, 0, 0.0005), (0.012, 1.0, 0.001), paint)
    brass = mv3d.brass("Launcher brass")
    dark = mv3d.principled("Launcher", Base_Color=(0.02, 0.02, 0.025, 1), Roughness=0.7)
    mv3d.box(scene, "Launcher base", (-0.22, 0, 0.03), (0.32, LANE * len(ANGLES) + 0.1, 0.06), dark, bevel=0.01)
    marble = mv3d.marble()
    t = [T0 + (f - 1) / mv3d.FPS * SPEED for f in range(1, FRAMES + 1)]
    for i, a in enumerate(ANGLES):
        d = Vector((math.cos(math.radians(a)), 0, math.sin(math.radians(a))))
        mouth = Vector((0, lane(i), BALL))
        mv3d.rod(scene, f"Tube {a}", mouth - d * 0.28, mouth - d * 0.03, 0.03, brass)
        ball = mv3d.link_object(scene, f"Ball {a}", mv3d.sphere_mesh(f"Ball {a}", BALL, marble, 32))
        ball.color = (*COLOURS[i], 1)
        pts = [position(i, v) for v in t]
        for k in range(3):
            mv3d.fast_keys(ball, "location", k, [p[k] for p in pts])
        tr = trail(scene, f"Trail {a}", i, mv3d.emission(f"Trail {a}", COLOURS[i], 1.6))
        mv3d.fast_keys(tr.data, "bevel_factor_end", None, [min(1.0, v / flight(a)) for v in t])


def flash(socket, frames_and_values):
    for f, v in frames_and_values:
        socket.default_value = v
        socket.keyframe_insert("default_value", frame=max(1, f))


def landing_lines(scene, font):
    """A glowing line across the lanes where each pair lands, flashing on every landing, and its angles beside it."""
    white = mv3d.emission("Line text", strength=16.0)
    spots = {}
    for a in ANGLES:
        spots.setdefault(round(reach(a), 4), []).append(a)
    for x, angles in spots.items():
        hits = sorted(land_frame(a) for a in angles)
        mat = mv3d.emission(f"Line {x}", (1.0, 0.92, 0.7), 0.0)
        mv3d.box(scene, f"Line {x}", (x, 0, 0.001), (0.022, LANE * len(ANGLES) + 0.12, 0.002), mat)
        keys = [(1, 0.0), (hits[0] - 1, 0.0)]
        for h in hits:
            keys += [(h, 14.0), (h + 18, 3.0)]
        flash(mat.node_tree.nodes["Emission"].inputs["Strength"], keys)
        text = "\n".join(f"{a}°" for a in sorted(angles))
        # pairs are named at the far end of their line and 45 at the near end, so the close 4.33 m and 5 m tags
        # never overlap; facing the camera, the far end is on screen left
        pair = len(angles) > 1
        edge = (LANE * len(ANGLES) / 2 + 0.1) * (1 if pair else -1)
        tag = city.label(scene, text, (x, edge, 0.0), 0.3, white, facing=math.radians(AZIMUTH + 6),
                         align='RIGHT' if pair else 'LEFT')
        tag.data.font = font
        tag.data.space_line = 0.9
        flash_scale = [(hits[0] - 1, 0.001), (hits[0] + 6, 1.0)]
        for f, s in flash_scale:
            tag.scale = (s, s, s)
            tag.keyframe_insert("scale", frame=max(1, f))
    return spots


def camera(scene):
    def pose(f):
        u = city.smoothstep(1, FRAMES, f)
        target = Vector((2.1, 0.0, 0.9))
        a, e = math.radians(AZIMUTH + 6 * u), math.radians(22 - 3 * u)
        dist = 6.0 + 0.5 * u
        return target + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist, target

    return city.keyed_camera(scene, FRAMES, pose, lens=24)


def lights(scene):
    mv3d.area_light(scene, "Key", (0.5, -5.0, 6.0), (2.5, 0, 0.5), 4.0, 1500)
    mv3d.area_light(scene, "Rim", (4.0, 5.0, 4.0), (2.5, 0, 0.5), 3.0, 600, (0.9, 0.9, 1.0))


def write_sound(path):
    seconds = FRAMES / mv3d.FPS
    out = np.zeros((int((seconds + 0.5) * mv3d.RATE), 2))
    rng = np.random.default_rng(7)
    t = np.arange(int(0.5 * mv3d.RATE)) / mv3d.RATE
    pop = (np.sin(2 * np.pi * (90 * t - 40 * t * t)) * np.exp(-t / 0.08)).astype(np.float32)
    mv3d.place(out, pop, 0.0, level=0.7)
    pitch = {15: 392.0, 75: 392.0, 30: 523.25, 60: 523.25, 45: 659.25}
    for a in ANGLES:
        at = (land_frame(a) - 1) / mv3d.FPS
        mv3d.place(out, mv3d.click(freq=500, decay=0.015, noise=0.7, length=0.2, rng=rng), at, level=0.5)
        mv3d.place(out, mv3d.note(pitch[a], 1.8, 0.6), at, level=0.5 if a == 45 else 0.32)
    mv3d.write_wav(path, out)


def main():
    a = mv3d.args()
    scene = bpy.context.scene
    mv3d.clear_scene()
    mv3d.vertical_short(scene, FRAMES, a.samples, a.res, look='AgX - Punchy')
    build(scene)
    landing_lines(scene, bpy.data.fonts.load(r"C:\Windows\Fonts\segoeuib.ttf", check_existing=True))
    lights(scene)
    camera(scene)
    for ang in ANGLES:
        print(f"[angles] {ang:2d} deg lands {reach(ang):.2f} m at video frame {land_frame(ang)}")
    write_sound(os.path.join(os.path.dirname(os.path.abspath(a.build)), "sound.wav"))
    mv3d.finish_build(scene, a)


if __name__ == "__main__":
    main()
