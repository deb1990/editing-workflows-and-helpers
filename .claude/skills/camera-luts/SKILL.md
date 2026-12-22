---
name: camera-luts
description: Review and rebuild the camera-specific LUTs that bring every camera (iPhone, Sony, GoPro, Insta360, drone) to the same baseline before the final grade in a Final Cut Pro project. Use when the user asks to check, fix, match or create camera LUTs, or says the cameras don't match before the final grade.
---

# Camera LUTs: review and create

The user's colour workflow in Final Cut Pro:
- each clip has its own Color Adjustments (per-clip exposure and white balance)
- lane 2: one adjustment layer per camera with a **camera LUT**, which moves that camera to a shared baseline
- lane 3: one final adjustment layer with the creative grade LUT

This skill only covers the camera LUTs: reviewing them and creating corrected ones.
It does **not** put the new LUTs into the project. The user does that, or asks for it separately.

Scripts: `/Users/debarshibhaumik/Documents/repos/editing-workflows-and-helpers/scripts/camera-luts/`
(run them from that folder; they need python3, numpy and ffmpeg).

## Rules

- Never open, close or control Final Cut Pro. `timeline_clips.py` only reads copies of the databases, so it is fine with Final Cut open.
- Judge the camera LUT alone: raw clip vs raw clip through its camera LUT. Leave out the per-clip corrections and the final grade.
- The user's concerns are **contrast, saturation and hue**. A warm or cool cast on whites is white balance, which is handled per clip: report it once, don't fix it unless asked.
- Sample from the **timeline**, not from footage folders. A folder of one day's footage tells you about that scene, not the camera.
- Don't touch existing .cube files. Write new LUTs to a new folder the user agrees on, with plain names (e.g. `GoPro_to_Rec709.cube`), and copy over the LUTs that don't need changing so the folder is complete.
- Keep answers short. Show a table per camera: what's wrong, what the new LUT changes.

## Steps

1. **List the timeline**
   ```
   python3 timeline_clips.py <library.fcpbundle> "<project>" --luts <LUT folder> --json clips.json
   ```
   This prints the LUT on every adjustment layer (matched to the .cube files in the LUT folder by their data, since the project stores LUT data, not names), then each camera's clips with source file, source time and the camera LUT covering it.
   Note any layer whose LUT doesn't fit its footage (e.g. a Log LUT over Rec.709 iPhone clips) and tell the user.

2. **Pick 1–2 clips per camera** from different parts of the timeline (different locations and light). Prefer shots with greys, skin, sky and earth tones. Write `picks.json`:
   ```json
   [{"camera": "GoPro", "file": "/path/GX010227.MP4", "time": 87.1, "lut": "/path/LUTs/GoPro_to_Rec709.cube"}]
   ```
   `time` is the source time in seconds: the clip's `src` plus about half its `dur`.

3. **Compare raw vs camera LUT**
   ```
   python3 lutcompare.py picks.json --out sheet.jpg
   ```
   Read the numbers and look at the sheet (raw left, LUT right). Per camera, after its LUT:
   - **Contrast**: black (2nd percentile) and white (98th) close to the other cameras; the LUT shouldn't lift blacks into milkiness, darken mids, or pull whites down. Ignore what is clearly the scene (haze, overcast, a dark dashboard).
   - **Saturation**: `colourful` value close across cameras; a LUT that drains a camera (e.g. a 30% cut) or leaves an over-punchy camera hot is wrong.
   - **Hue**: skies, skin, foliage and terracotta should land on the same hue across cameras (e.g. no electric cyan skies, no pink earth tones).
   Decide per camera: fine, or needs a change, and why. Tell the user and wait for a yes before building.

4. **Build the new LUTs** with `lutbuild.py`, starting from the existing LUT. Pick only the fixes the review called for:
   | Problem | Option |
   |---|---|
   | LUT darkens or pulls whites down | `--tone restore` (keeps its colour, puts brightness back) |
   | LUT drains colour but its contrast softening is good | `--tone soft --sat 0.97` |
   | LUT lifts blacks / flattens | `--tone none` |
   | Too much / too little saturation | `--sat K` |
   | One hue range too strong (e.g. cyan sky) | `--hue-sat 205:35:-0.12` (centre degrees : width : change) |
   ```
   python3 lutbuild.py --base OLD.cube --tone soft --sat 0.97 --out NEW_FOLDER/GoPro_to_Rec709.cube
   ```
   It prints the grey ramp and reference colours before and after.

5. **Check the new LUTs on the same picks**
   ```
   python3 lutcompare.py picks.json --out sheet_new.jpg --lut-map OLD.cube=NEW.cube [--lut-map ...]
   ```
   Tune the options until each camera's contrast, saturation and hue sit with the others, then report: one row per camera with the before/after numbers that matter, the new folder, and the sheet path.

Reference values from the Morocco project (Rec.709 footage, after the rebuilt camera LUTs), colourful-pixel saturation:
iPhone 28–34, Sony 38–42, GoPro 37–47, Insta360 about 44 on desert scenes; blacks 1–3% on contrasty scenes.
