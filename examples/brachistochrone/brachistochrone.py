r"""Short 16: the brachistochrone. Four balls race from the same start to the same finish on four ramps: a straight
line, a gentle curve, a cycloid and a deep dip below the finish. The cycloid wins, though it's longer than the
straight line: it's the curve of fastest descent (Johann Bernoulli's challenge, 1696).

Each ball rolls along its curve (track.roll_along, g' = 5/7 g for a solid ball, which slows every lane by the same
factor and so can't change the order). Shown at one fifth of real speed (the real race takes 1.2-1.4 s), then
again at one sixth with the camera close beside the rails, travelling with the balls.
  blender.exe -b --factory-startup -P brachistochrone.py -- --build brachistochrone.blend
  blender.exe -b brachistochrone.blend -P ..\..\lib\gpu.py -a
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
import track  # noqa: E402

FRAMES = 555                       # 18.5 s
SPEED = 0.2                        # one fifth of real speed
SLOW = 1 / 6                       # the replay
REPLAY = 223                       # video frame where the replay cuts in (7.4 s)
T0 = 0.03                          # just after the release: moving on frame 1
R = 1.0                            # the cycloid's rolling circle: start 2 m above the finish, pi m before it
W, H = math.pi * R, 2 * R
BALL = 0.06
BOARD, GAP = 0.15, 0.05
N = 1500


def curves():
    """Front to back, lowest first, so from above the front every lane shows over the one before it.
    Each runs from (0, H) to (W, 0)."""
    u = np.linspace(0, 1, N)
    th = np.linspace(0, math.pi, N)
    return [("DEEP DIP", W * u, H * (1 - u) - 1.6 * np.sin(math.pi * u)),
            ("CYCLOID", R * (th - np.sin(th)), H - R * (1 - np.cos(th))),
            ("GENTLE CURVE", W * u, H * (1 - u) - 0.35 * np.sin(math.pi * u)),
            ("STRAIGHT", W * u, H * (1 - u))]


def lane_y(i, n):
    return (i - (n - 1) / 2) * (BOARD + 2 * 0.018 + GAP)


def sim_time(f):
    """Real seconds into the race on video frame f: the race, then the replay from the start."""
    if f < REPLAY:
        return T0 + (f - 1) / mv3d.FPS * SPEED
    return T0 + (f - REPLAY) / mv3d.FPS * SLOW


def race_frame(run, t):
    """The video frame where real race time t falls, in the race (0) or the replay (1)."""
    if run == 0:
        return int(round((t - T0) / SPEED * mv3d.FPS)) + 1
    return int(round((t - T0) / SLOW * mv3d.FPS)) + REPLAY


def build(scene):
    mv3d.dark_world(scene)
    floor = mv3d.principled("Floor", Base_Color=(0.04, 0.04, 0.045, 1), Roughness=0.5)
    mv3d.box(scene, "Floor", (0, 0, -0.02), (30, 30, 0.04), floor)
    wood, rail, marble = track.birch(), mv3d.walnut(), mv3d.marble()
    white = mv3d.emission("Place", strength=25.0)
    dark = mv3d.principled("Place outline", Base_Color=(0, 0, 0, 1), Roughness=1.0)
    ink = mv3d.principled("Burnt ink", Base_Color=(0.05, 0.025, 0.012, 1), Roughness=0.7)
    font = bpy.data.fonts.load(r"C:\Windows\Fonts\segoeuib.ttf", check_existing=True)
    lanes = curves()
    lowest = min(float(z.min()) for _, _, z in lanes)
    lift = Vector((0, 0, -lowest + 0.12))                   # every board stands on the floor
    t = np.array([sim_time(f) for f in range(1, FRAMES + 1)])
    finishes, balls, moving = [], [], []
    for i, (name, x, z) in enumerate(lanes):
        y = lane_y(i, len(lanes))
        # a slim rail: the bed, a 9 cm plywood band down each side, low rims, and thin legs to the floor
        parts = [track.sweep(scene, f"{name} bed", x, z, y - BOARD / 2, y + BOARD / 2, wood, thickness=0.02)]
        for side in (y - BOARD / 2 - 0.018, y + BOARD / 2):
            parts.append(track.side_panel(scene, f"{name} side", x, z, side, 0.018, 0.0, wood, band=0.09))
        for side in (y - BOARD / 2, y + BOARD / 2):
            parts.append(track.sweep(scene, f"{name} rim", x, z, side - 0.003, side + 0.003, rail, rise=0.025, step=3))
        for p in parts:
            p.location = lift
        for xl in np.linspace(0.12, W - 0.12, 5):
            zl = float(np.interp(xl, x, z)) - 0.09 + lift.z
            mv3d.box(scene, f"{name} leg", (xl, y, zl / 2), (0.03, 0.03, zl), rail)
        mv3d.box(scene, f"{name} stop", lift + Vector((W + 0.05, y, 0.06)), (0.04, BOARD, 0.12), rail, bevel=0.004)
        # its name at the start, standing just above the top end of the lane
        for mat, push in ((white, 0.0), (dark, 0.012)):
            label = city.label(scene, name, lift + Vector((-0.1, y + push, H + 0.02)), 0.12, mat, align='RIGHT')
            label.data.font = font
            if mat is dark:
                label.data.offset = 0.006
        # the race: roll from the top, stop against the block at the end
        s_all = track.arc_length(x, z)
        sim = track.roll_along(x, z, 0.0, 2.0, mv3d.FPS / SPEED, v0=0.0)
        sim_t = np.arange(len(sim)) * SPEED / mv3d.FPS
        end = s_all[-1] - BALL * 0.5
        done = np.nonzero(sim >= end)[0]
        t_finish = sim_t[done[0]] if len(done) else float("inf")
        s_frames = np.minimum(np.interp(t, sim_t, sim), end)
        b = track.ball(scene, f"{name} ball", BALL, mv3d.RAINBOW[[0, 4, 2, 5][i]], marble)
        track.key_rolling(b, x, z, s_all, s_frames, BALL, y)
        offset_keys(b, lift)
        moving += [(b, "location", k) for k in range(3)] + [(b, "rotation_euler", 1)]
        px, pz = track.point_at(x, z, s_all, s_frames, BALL)
        balls.append((px + lift.x, pz + lift.z))
        finishes.append((t_finish, name, y))
    finishes.sort()
    places = []
    for place, (t_finish, name, y) in enumerate(finishes, 1):
        first, again = race_frame(0, t_finish), race_frame(1, t_finish)
        places += [(first, name, place), (again, name, place)]
        at = lift + Vector((W + 0.14, y, 0.0))
        for mat, push in ((white, 0.0), (dark, 0.012)):
            tag = city.label(scene, ["1st", "2nd", "3rd", "4th"][place - 1], at + Vector((0, push, 0)), 0.17, mat,
                             align='LEFT')
            tag.data.font = font
            if mat is dark:
                tag.data.offset = 0.007
            # on as it finishes, off for the replay, on again
            for fr, k in ((first - 1, 0.001), (first + 5, 1.0), (REPLAY - 1, 1.0), (REPLAY, 0.001),
                          (again - 1, 0.001), (again + 5, 1.0)):
                tag.scale = (k, k, k)
                tag.keyframe_insert("scale", frame=fr)
            moving += [(tag, "scale", k) for k in range(3)]
        print(f"[brach] {place}. {name:13s} {t_finish:.3f} s real, video frames {first} and {again}")
    ends = [race_frame(run, finishes[-1][0]) for run in (0, 1)]
    return places, lift, np.array(balls), moving, ends


def offset_keys(ob, offset):
    action = ob.animation_data.action
    for k in range(3):
        fc = action.fcurve_ensure_for_datablock(ob, "location", index=k)
        co = np.empty(2 * len(fc.keyframe_points), dtype=np.float32)
        fc.keyframe_points.foreach_get("co", co)
        co[1::2] += offset[k]
        fc.keyframe_points.foreach_set("co", co)
        fc.update()


def camera(scene, lift, balls, ends):
    """The race: above the front and a little toward the start, high enough that the four lanes separate on
    screen. The replay: closer, travelling along beside the rails with the middle of the four balls."""
    middle = balls.mean(axis=0)                                         # (x, z) per frame
    for k in range(2):                                                  # smoothed over the replay
        v = middle[k, REPLAY - 1:]
        middle[k, REPLAY - 1:] = np.convolve(np.pad(v, 20, mode='edge'), np.ones(41) / 41, mode='valid')

    def toward(a, e):
        return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))

    def wide(f):
        u = (f - 1) / (REPLAY - 2)
        target = lift + Vector((W / 2 - 0.3, 0.0, 0.75))          # the names at the start and the places at the end
        dist = 7.6 - 0.4 * city.smoothstep(1, REPLAY - 1, f)
        return target + toward(math.radians(-10 + 5 * u), math.radians(34)) * dist, target

    def pose(f):
        if f < REPLAY:
            return wide(f)
        target = Vector((float(middle[0, f - 1]), 0.0, float(middle[1, f - 1]) + 0.1))
        cam = target + toward(math.radians(-6), math.radians(26)) * 3.6
        # once all four are in, it pulls back out to the opening view, so the end loops into the start
        u = city.smoothstep(ends[1] + 5, FRAMES, f)
        cam0, target0 = wide(1)
        return cam.lerp(cam0, u), target.lerp(target0, u)

    city.keyed_camera(scene, FRAMES, pose, lens=32)
    return mv3d.camera_channels(scene.camera)


def lights(scene):
    mv3d.area_light(scene, "Key", (-1.0, -4.0, 5.0), (1.5, 0, 1.0), 3.0, 1100)
    mv3d.area_light(scene, "Fill", (5.0, -3.0, 2.5), (1.5, 0, 1.0), 2.5, 300, (0.85, 0.9, 1.0))
    mv3d.area_light(scene, "Rim", (1.5, 4.5, 4.0), (1.5, 0, 1.0), 2.5, 600, (1.0, 0.92, 0.85))


def write_sound(path, places, ends):
    """A rolling hum while they race (lower in the replay), a swish into the replay, a wooden knock as each hits
    its stop, a bright chord for the winner."""
    seconds = FRAMES / mv3d.FPS
    n = int((seconds + 0.5) * mv3d.RATE)
    t = np.arange(n) / mv3d.RATE
    out = np.zeros((n, 2))
    end, cut_at, end2 = (ends[0] - 1) / mv3d.FPS, (REPLAY - 1) / mv3d.FPS, (ends[1] - 1) / mv3d.FPS
    noise = np.random.default_rng(3).standard_normal(n)
    hum = np.convolve(noise, np.ones(300) / 300, mode="same")
    low = np.convolve(noise, np.ones(650) / 650, mode="same") * 1.5
    out += (hum * 0.25 * np.interp(t, [0, 0.2, end, end + 0.3], [0, 1, 1, 0]))[:, None]
    out += (low * 0.25 * np.interp(t, [cut_at, cut_at + 0.3, end2, end2 + 0.4], [0, 1, 1, 0]))[:, None]
    rng = np.random.default_rng(5)
    swish = np.convolve(rng.standard_normal(int(0.4 * mv3d.RATE)), np.ones(12) / 12, mode="same")
    swish *= np.linspace(0, 1, len(swish)) ** 2                          # rising into the cut
    mv3d.place(out, swish.astype(np.float32), cut_at - 0.4, level=0.5)
    for frame, name, place in places:
        at = (frame - 1) / mv3d.FPS
        mv3d.place(out, mv3d.click(freq=900 + 150 * place, decay=0.01, noise=0.5, length=0.2, rng=rng), at, level=0.6)
        if place == 1:
            for k, f0 in enumerate((523.25, 659.25, 783.99, 1046.5)):
                mv3d.place(out, mv3d.note(f0, 2.0, 0.8), at + 0.02 * k, level=0.25)
    mv3d.write_wav(path, out)


def main():
    a = mv3d.args()
    scene = bpy.context.scene
    mv3d.clear_scene()
    mv3d.vertical_short(scene, FRAMES, a.samples, a.res, look='AgX - Punchy')
    places, lift, balls, moving, ends = build(scene)
    lights(scene)
    mv3d.clean_cut(REPLAY, moving + camera(scene, lift, balls, ends))
    write_sound(os.path.join(os.path.dirname(os.path.abspath(a.build)), "sound.wav"), places, ends)
    mv3d.finish_build(scene, a)


if __name__ == "__main__":
    main()
