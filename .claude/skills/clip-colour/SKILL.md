---
name: clip-colour
description: Colour-correct clips in a Final Cut Pro project (exposure, contrast, shadows, highlights, white balance) by writing Color Adjustments straight into the project, measured through each clip's camera LUT. Use when the user asks to colour correct, fix exposure or white balance, or redo the corrections of one clip, a time range or the whole timeline.
---

# Clip colour correction

The user's colour workflow in Final Cut Pro:
- each clip on lane 1 has its own **Color Adjustments** (this skill)
- lane 2: camera adjustment layers with camera LUTs (see the `camera-luts` skill)
- lane 3: final grade LUT

This skill sets each clip's own correction so that, **after its camera LUT**, it is correctly exposed, has sane contrast and neutral greys. It never looks at the final grade.

Script: `/Users/debarshibhaumik/Documents/repos/editing-workflows-and-helpers/scripts/clip-colour/correct.py`
(needs python3, numpy, ffmpeg; uses the `scripts/camera-luts/` helpers).

## Rules

- **Never open, close or control Final Cut Pro.** `plan` is read-only and fine while it is open. `apply` refuses to run while Final Cut is open: ask the user to quit it, then run apply.
- Work on the real project. `apply` backs up the whole library first, writes, then reads the project back. Report the read-back count and the backup path.
- Do only what was asked: the named clip(s), the time range, or the whole timeline. Ask before touching parts of a project the user has locked (check the project memory).
- A run **starts afresh** for every chosen clip: old Color Adjustments values are reset, extra Color Adjustments are zeroed and switched off, Color Wheels are switched off. Other effects (HDR Tools, stabilisation) stay. If the user hand-tuned clips in the range, say so before applying.
- Don't run extra checks or reviews the user didn't ask for. Keep answers short: what changed, how many clips, read-back result, backup path.

## Steps

1. **Plan** (measures 3 frames per clip from the source file, through the camera LUT on lane 2):
   ```
   python3 correct.py plan <library.fcpbundle> "<project>" --all --out plan.json
   python3 correct.py plan LIB "PROJECT" --from 10:39 --to 15:46 --out plan.json
   python3 correct.py plan LIB "PROJECT" --clip IMG_0239 --out plan.json
   ```
   One line per clip: time, name, camera LUT, mean and top brightness, and the values it will set.

2. **Read the plan** before applying, watching for the known failure cases:
   - **Mostly-white scenes** (snow, white walls, overcast sky) must get exposure from the bright end, never be darkened because their average is high. The rules handle this; check snow shots got a positive exposure.
   - **Night** stays dark on purpose.
   - Big values (exposure beyond ±12, contrast 10) deserve a second look.
   To override a clip, edit its `values` in plan.json.

3. **Apply** (Final Cut closed):
   ```
   python3 correct.py apply plan.json --backups "~/Movies/<Library> Backups"
   ```
   It refuses if Final Cut is open or the project changed since the plan (then re-plan).

## Rules used (`values()` in correct.py)

Measured after the camera LUT, luma in %:

| Case | Setting |
|---|---|
| Normal | Exposure pulls the average towards 42% (×0.6, ±12), but never darkens a clip with nothing near white |
| Mostly white (neutral > 60%, mean > 40, top < 85) | Exposure = (88 − top) × 0.6, 0…20 |
| Night (mean < 18, 95th pct < 55) | Exposure 0 (5 if nearly black) |
| Clipped highlights > 1.5% | Highlights −(clip × 6), down to −40 |
| Crushed shadows > 5% | Shadows +(crush × 1.5), up to 20 |
| Hazy / flat (1st pct > 12) | Contrast +(p1 − 6) × 0.8, up to 10 |
| Harsh (blacks < 0.5, top > 97) | Contrast −6 |
| Grey cast (R−B of neutral pixels > 2) | Midtones Warmth −(cast × 1.2), ±15 (+ = warmer) |

The exposure scale (0.6 per luma point) is an estimate. If the user says clips come out too dark or too bright overall, adjust it.
