# clip-colour

Colour-correct clips in a Final Cut Pro project by writing **Color Adjustments** straight into the project database, with values measured from each clip's source file through its camera LUT.

Used by the Claude Code skill [`.claude/skills/clip-colour`](../../.claude/skills/clip-colour/SKILL.md).

## Requirements

- python3 with numpy
- ffmpeg
- `scripts/camera-luts/` (shared helpers: LUT maths, timeline reading)

## Usage

```bash
cd scripts/clip-colour
# 1. plan (read-only; Final Cut can be open)
python3 correct.py plan ~/Movies/Morocco.fcpbundle "Morocco 1" --all --out plan.json
python3 correct.py plan ~/Movies/Morocco.fcpbundle "Morocco 1" --from 10:39 --to 15:46 --out plan.json
python3 correct.py plan ~/Movies/Morocco.fcpbundle "Morocco 1" --clip IMG_0239 --out plan.json
# 2. (optional) edit values in plan.json
# 3. apply (Final Cut must be closed)
python3 correct.py apply plan.json --backups "~/Movies/Morocco Backups"
```

`apply`:
- refuses if Final Cut is open, or the project changed since the plan
- backs up the whole library (APFS clone) before writing
- for each clip: resets its Color Adjustments and sets the planned values; zeroes and switches off extra Color Adjustments; switches off Color Wheels; adds a Color Adjustments where there is none (copied from a reset one already in the project); leaves other effects alone
- reads the project back and reports how many clips hold the planned values, switched on

## Files

| File | What it does |
|---|---|
| `correct.py` | `plan` and `apply` commands, measuring rules |
| `fcplib.py` | Final Cut library database helpers: read the timeline and camera LUTs, edit archived rows, clone effects |

## Notes

- Measurement: 3 frames per clip (15%, 50%, 85%), scaled to 320×180, Rec.709, through the camera LUT data embedded in the lane 2 adjustment layer.
- Mostly-white scenes (snow) are exposed from the bright end; averaging would darken them.
- Tested on a copy of a real library: 13 of 13 clips read back with the planned values, database integrity ok.
