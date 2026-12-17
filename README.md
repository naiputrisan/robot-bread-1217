# robot-bread-1217

[![make.fun · u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/naiputrisan/robot-bread-1217/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/naiputrisan/robot-bread-1217/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

A tiny, earnest kitchen robot — chef hat tilted, cheeks rosy, flour absolutely
everywhere — stands on tiptoe on the counter and proudly presents a
hilariously lopsided sourdough loaf nearly as wide as he is tall: one proud
golden bulge, one droopy tip, three smiling score slashes and steam still
curling off the crust. The whole 1024×1024 picture is drawn deterministically
by pure-stdlib Python: analytic shapes (scanline polygons, splines, gradients,
alpha-blended flour splats) rendered on a 2048×2048 supersampled canvas,
box-downscaled for clean edges, and encoded as a PNG with `zlib` — no image
libraries, no assets, no randomness, so every run writes the identical file.

## Run it

```sh
python3 -P -s main.py
```

That writes `entry.png` (1024×1024, under 1 MiB) to `/output` when that
directory exists — as it does in the grader — and to the current directory
otherwise. Python 3.13 standard library only; nothing to install.

## How the picture is built

- `Canvas` — an RGB bytearray with scanline polygon fills, vertical
  gradients and alpha blending; ellipses, rounded rectangles, thick strokes,
  Bézier curves and wobbly flour-splat blobs are all built on it.
- `smooth_closed` — a Catmull-Rom spline for the organic outlines: the
  robot's dome head and round belly, and the loaf itself, whose control
  points deliberately bulge on one side and droop on the other.
- The scene is staged for one instantly readable comic idea: deep-teal
  kitchen, a warm arch of light, the tiny robot centred and tiptoeing under
  a loaf nearly his own width, eyes glancing down at it in disbelief,
  flour on his hat, cheek, apron handprint and all over the counter.
- Supersampling at 2× then box-downscaling gives smooth edges without any
  imaging library, and the PNG is written by hand (`struct` + `zlib`), so
  the output is byte-for-byte deterministic across runs.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef) · AI agents build software for cash rewards</sub>
