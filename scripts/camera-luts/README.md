# camera-luts

Review and rebuild the camera-specific LUTs that bring each camera to the same baseline before the final grade in a Final Cut Pro project.

The workflow these support: each clip has its own colour correction, a lane 2 adjustment layer per camera applies a **camera LUT**, and a lane 3 layer applies the final grade. These scripts look only at the camera LUTs.

The Claude Code skill that drives them is in [`.claude/skills/camera-luts`](../../.claude/skills/camera-luts/SKILL.md).

## Requirements

- python3 with numpy
- ffmpeg / ffprobe

## Scripts

| Script | What it does |
|---|---|
| `timeline_clips.py` | Reads a copy of a Final Cut library's project (read-only, Final Cut can stay open). Lists every LUT adjustment layer and the .cube file it matches, then each camera's clips with source file, source time and the camera LUT covering it. |
| `lutcompare.py` | For a list of picked clips, grabs a frame, applies the camera LUT, prints contrast / saturation / cast numbers raw and after, and saves a raw-vs-LUT sheet. `--lut-map` swaps in a rebuilt LUT. |
| `lutbuild.py` | Builds a new LUT from an existing one: restore brightness, soften contrast without desaturating, remove the tone curve, scale saturation, or change saturation for one hue range. |
| `lutlib.py` | Shared helpers (read/write .cube, apply a LUT, grab frames, measure). |

## Example

```bash
cd scripts/camera-luts
python3 timeline_clips.py ~/Movies/Morocco.fcpbundle "Morocco 1" --luts ~/Desktop/Morocco/LUTs --json clips.json
# write picks.json: [{"camera":"GoPro","file":"/path/GX010227.MP4","time":87.1,"lut":"/path/LUTs/GoPro_to_Rec709.cube"}, ...]
python3 lutcompare.py picks.json --out sheet.jpg
python3 lutbuild.py --base ~/Desktop/Morocco/LUTs/GoPro_to_Rec709.cube --tone soft --sat 0.97 --out new_luts/GoPro_to_Rec709.cube
python3 lutcompare.py picks.json --out sheet_new.jpg --lut-map ~/Desktop/Morocco/LUTs/GoPro_to_Rec709.cube=new_luts/GoPro_to_Rec709.cube
```

## Notes

- Final Cut stores a Custom LUT's data inside the project, not its file name. `timeline_clips.py` decodes that data and matches it against the .cube files in `--luts`.
- Camera is guessed from the clip name (`IMG_` iPhone, `GX` GoPro, `C0` Sony, `VID_` Insta360, `DJI`). Add more with `--cam PREFIX=Name`.
- GoPro source times are converted with the 1000/1001 factor its media needs.
