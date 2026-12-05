# Blender Physics Shorts

Python scripts that build, light, animate and score a vertical physics video in Blender, with no manual work in the editor. One command makes the scene, a second renders it, a third adds captions and sound.

These are the scripts behind the [Made Visible 3D](https://www.youtube.com/@madevisible3d) YouTube channel.

<p>
  <img src="docs/pendulum-wave.gif" alt="Pendulum wave" width="240">
  <img src="docs/brachistochrone.jpg" alt="Brachistochrone race" width="240">
  <img src="docs/launch-angles.jpg" alt="Launch angles" width="240">
</p>

## What's in it

- **`lib/mv3d.py`**: the toolkit every Short uses.
  - Materials made in code: gold, brass, steel, walnut, glossy marbles, glowing lines.
  - A dark studio, soft-box lights and a camera aimed at a target.
  - Render settings for a 1080 × 1920, 30 fps Short in Cycles.
  - Fast keyframe baking for motion computed in Python.
  - Sound made with NumPy: struck notes and clicks, placed in stereo at exact times and written as a WAV.
- **`lib/track.py`**: curved wooden ramps and balls that roll along them without slipping.
- **`lib/city.py`**: outdoor scenes at real-world size (sky, sun, plaza, buildings, people) for scale comparisons.
- **`lib/gpu.py`**: renders on an NVIDIA GPU for one run without changing Blender's saved settings.
- **`lib/make_short.ps1`**: joins frames, sound and captions into `short.mp4` at YouTube's loudness (−14 LUFS).

## The three examples

| Example | What it shows | How the motion is made |
|---|---|---|
| [`pendulum-wave`](examples/pendulum-wave) | 15 pendulums drift into waves and line up again after 30 s, so the video loops | The exact pendulum formula as Blender drivers. Each ball plays a note as it passes the middle. |
| [`brachistochrone`](examples/brachistochrone) | Four balls race down four ramps. The cycloid wins, though the straight ramp is shorter. | Each ball's roll is integrated along its curve in Python, then baked to keyframes. |
| [`launch-angles`](examples/launch-angles) | Five balls launched at 15° to 75°. 45° goes farthest, and angles that add up to 90° land together. | Projectile equations, baked to keyframes. |

Each script's opening comment explains the physics and the numbers it uses.

## Quick start

You need [Blender](https://www.blender.org/download/) (written and tested on 5.2) and, for the last step, [ffmpeg](https://ffmpeg.org/download.html).

```powershell
cd examples\pendulum-wave

# 1. Build the scene and sound, and render one small test frame (about 10 seconds)
blender -b --factory-startup -P pendulum_wave.py -- --build pendulum_wave.blend --stills 450 --res 40

# 2. Render every frame (the slow step: 900 frames)
blender -b pendulum_wave.blend -P ..\..\lib\gpu.py -a

# 3. Add captions and sound
powershell -ExecutionPolicy Bypass -File ..\..\lib\make_short.ps1 -Folder .
```

Step 1 writes `pendulum_wave.blend`, `sound.wav` and a test image. Step 3 writes `short.mp4`.

Options for every build script:

| Option | What it does |
|---|---|
| `--build file.blend` | Where to save the scene (required) |
| `--stills 1,450` | Frames to render as test images |
| `--res 40` | Size of the test images, in percent |
| `--samples 128` | Cycles samples (default 64) |

Captions live in each example's `captions.json`: lines of text with a start and end time.

## Make your own

1. Copy an example folder and rename the script.
2. Keep the three lines that add `lib` to the path and `import mv3d`.
3. Build your objects with `mv3d.box`, `mv3d.sphere_mesh`, `mv3d.rod` and the material functions.
4. Move them with a driver (`mv3d.drive`) for motion that has a formula, or compute positions in Python and write them with `mv3d.fast_keys`.
5. Finish with `mv3d.finish_build(scene, args)`.

Try ideas with `--stills` and `--res 40` first. A test frame takes seconds; a full render takes much longer.

## Good to know

- **Windows and NVIDIA are what this was built on.** The Python scripts are plain Blender and should run anywhere Blender does. Without an NVIDIA GPU they fall back to the CPU, which is several times slower. `make_short.ps1` needs PowerShell and uses a Windows font (Segoe UI Black).
- **Tested on Blender 5.2 only.** Older versions may need small changes.
- **Render time** on a laptop RTX 5060 was a few seconds a frame at 64 samples for scenes like these.

## License

[MIT](LICENSE). Use the code for your own videos, including commercial ones. A link back is appreciated but not required.

## Author

[Mudassir Altaf](https://github.com/mudassirboss)
