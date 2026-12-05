"""Short 1: the pendulum wave. 15 pendulums, each a little shorter than the last, released together.
Over 30 s pendulum k makes exactly 20 + k swings, so they drift into snakes and waves and line up again at
30 s: the video loops seamlessly. Motion is the exact pendulum formula (no simulation); each ball plays a note
of a pentatonic scale as it swings through the middle, so the patterns are heard as well as seen.
  blender.exe -b --factory-startup -P pendulum_wave.py -- --build pendulum_wave.blend
  blender.exe -b pendulum_wave.blend -P ..\..\lib\gpu.py -a
"""
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import mv3d  # noqa: E402

G = 9.81
CYCLE = 30.0                     # seconds until they all line up again
N = 15
SWINGS = [20 + k for k in range(N)]                        # full swings per cycle
LENGTHS = [G * (CYCLE / n / (2 * math.pi)) ** 2 for n in SWINGS]   # 0.56 m down to 0.19 m
AMPLITUDE = 0.25                 # radians (14 degrees): small enough for the simple formula to hold
SPACING, BALL_R, HALF_V = 0.055, 0.022, 0.06
PIVOT_Z = 0.75
FRAMES = int(CYCLE * mv3d.FPS)   # 900; frame 901 would equal frame 1, so the video loops
PENTATONIC = [261.63, 293.66, 329.63, 392.0, 440.0]        # C D E G A


def build(scene):
    wood, brass = mv3d.walnut(), mv3d.brass()
    string = mv3d.principled("Line", Base_Color=(0.02, 0.02, 0.02, 1), Roughness=0.4)
    beads = mv3d.marble()
    length = (N - 1) * SPACING

    # the stand: a walnut base, two posts set behind the row (so they never block the view down it), short
    # arms out to a brass bar the strings hang from
    mv3d.box(scene, "Base", (length / 2, 0.05, -0.015), (length + 0.34, 0.46, 0.03), wood, bevel=0.004)
    for x in (-0.1, length + 0.1):
        mv3d.box(scene, "Post", (x, 0.22, PIVOT_Z / 2 + 0.02), (0.035, 0.035, PIVOT_Z + 0.04), wood, bevel=0.003)
        mv3d.box(scene, "Arm", (x, 0.11, PIVOT_Z + 0.02), (0.03, 0.24, 0.03), wood, bevel=0.003)
    bar = mv3d.rod(scene, "Bar", (-0.11, 0, PIVOT_Z), (length + 0.11, 0, PIVOT_Z), 0.008, brass)

    ball_mesh = mv3d.sphere_mesh("Ball", BALL_R, beads)
    for k, (n, L) in enumerate(zip(SWINGS, LENGTHS)):
        pivot = mv3d.link_object(scene, f"Pendulum {k:02d}", None, (k * SPACING, 0, PIVOT_Z))
        # it swings about the bar (x axis): theta = A cos(2 pi n t / cycle), t = 0 on frame 1
        mv3d.drive(pivot, "rotation_euler", f"{AMPLITUDE} * cos(2 * pi * {n} * (frame - 1) / {FRAMES})", 0)
        ball = mv3d.link_object(scene, f"Ball {k:02d}", ball_mesh, (0, 0, -L))
        ball.parent = pivot
        ball.color = (*mv3d.RAINBOW[int(k * len(mv3d.RAINBOW) / N)], 1)
        for side in (-1, 1):       # two strings in a V keep each ball swinging in one plane
            mv3d.rod(scene, "String", (side * HALF_V, 0, 0), (0, 0, -L + BALL_R * 0.6), 0.0006, string,
                     parent=pivot, segments=6)
    return bar


def build_look(scene):
    mv3d.dark_world(scene)
    table = mv3d.principled("Table", Base_Color=(0.006, 0.007, 0.012, 1), Roughness=0.3, Specular_IOR_Level=0.06)
    me = bpy.data.meshes.new("Table")
    me.from_pydata([(-20, -20, -0.03), (20, -20, -0.03), (20, 20, -0.03), (-20, 20, -0.03)], [], [(0, 1, 2, 3)])
    me.materials.append(table)
    mv3d.link_object(scene, "Table", me)
    centre = ((N - 1) * SPACING / 2, 0, 0.4)
    mv3d.area_light(scene, "Key", (-0.8, -1.2, 1.8), centre, 1.2, 120, (1, 0.95, 0.88))
    mv3d.area_light(scene, "Rim", (1.6, 1.0, 1.2), centre, 1.0, 90, (0.6, 0.75, 1.0))
    mv3d.area_light(scene, "Fill", (0.4, -1.4, 0.4), centre, 1.0, 25, (1, 0.85, 0.7))
    # looking along the row from its long end, at ball height: the long, low pendulums are near, the short, high
    # ones far, so the row climbs up the frame, the swings read as waves, and the stand stays above the shot
    mv3d.camera(scene, (-0.8, -0.05, 0.45), (0.4, 0.0, 0.42), lens=42, fstop=5.6)


def write_sound(path):
    """Each ball plays its note as it swings through the middle, moving left to right."""
    out = np.zeros((int(CYCLE * mv3d.RATE), 2), dtype=np.float64)
    notes = [PENTATONIC[k % 5] * 2 ** (k // 5) for k in range(N)]   # longest pendulum lowest
    for k, n in enumerate(SWINGS):
        tone = mv3d.note(notes[k], length=0.9, decay=0.3)
        period = CYCLE / n
        for m in range(n):
            # theta = A cos(w t) passes zero going one way at t = (m + 3/4) * period
            mv3d.place(out, tone, (m + 0.75) * period, level=0.5, pan=-0.6 + 1.2 * k / (N - 1), wrap=True)
    mv3d.write_wav(path, out)


def main():
    a = mv3d.args()
    scene = bpy.context.scene
    mv3d.clear_scene()
    mv3d.vertical_short(scene, FRAMES, a.samples, a.res)
    build(scene)
    build_look(scene)
    print(f"[pendulum] lengths {LENGTHS[0]:.3f} .. {LENGTHS[-1]:.3f} m, periods "
          f"{CYCLE / SWINGS[0]:.3f} .. {CYCLE / SWINGS[-1]:.3f} s")
    folder = os.path.dirname(os.path.abspath(a.build))
    write_sound(os.path.join(folder, "sound.wav"))
    mv3d.finish_build(scene, a)


if __name__ == "__main__":
    main()
