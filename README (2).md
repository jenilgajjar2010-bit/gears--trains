# Gear Train Ratio Calculator – Mr. Pythons (final)

## Files (put all in ONE folder / GitHub repo root)
| File | What it does |
|---|---|
| `app.py` | Streamlit app (run this) |
| `gear_engine.py` | Ratio / speed / torque / power maths (unchanged) |
| `gear_layout.py` | 3D positions + tooth phasing of every gear (1 bug fixed, see below) |
| `gear_viewer.py` | NEW – Three.js 3D viewer for all gear types, any number of gears, PNG export |
| `requirements.txt` | `streamlit`, `pandas` |

Run locally: `pip install -r requirements.txt` then `streamlit run app.py`
(Streamlit Cloud: main file = `app.py`.) The 3D viewer loads three.js from cdnjs, so the browser needs internet.

## Gear trains available (sidebar -> Gear train type)
Simple, Compound, **Reverted**, **Epicyclic (Planetary)** - every one with Spur, Helical, Bevel,
Rack & Pinion, Worm and Internal meshes, and any number of gears / stages (try 100, 1000 ...).

## See any gear in 3D / save an image
1. Open the **3D Gear Model & Image** tab.
2. Choose **Single gear-type demo** -> pick Worm & wheel, Rack & pinion, Bevel, Helical, Internal, Planetary ...
   or keep **My gear train** to see the train you entered in the Calculator tab.
3. Left-drag = rotate, right-drag (or **Pan** button) = move, wheel / pinch = zoom.
   Buttons: Fit, Iso, Face, Side, Pause/Play, Labels, **Gear # / Go / < / >** (fly to any gear in a 1000-gear train).
4. **Save PNG image** -> 2x resolution picture -> **Download PNG** (or right-click -> Save image as).
5. Below the viewer: **Download ... HTML** keeps an interactive copy.

Worm: in the table, the driver row's *Teeth* = number of worm starts; the next row (Mesh = Worm) is the wheel.
Rack & Pinion: that row is the rack and ends the chain.

## Changes
- 3D view no longer limited to 24 gears; geometry is cached per tooth count, huge trains switch to a lighter
  look automatically (>150 gears: <=120 modelled teeth/gear, >250 gears: no hubs/shafts).
- Real 3D shapes: twisted helical teeth, tapered bevel cones, threaded worm, skewed worm wheel,
  internal ring gear, finite rack with endless-motion illusion, planetary stages stacked along one axis.
- Bug fix in `gear_layout.py`: the pinion of a bevel pair always got a 45 deg cone angle; it now gets the real
  one (e.g. 33.69 deg for 20/30 at 90 deg).
