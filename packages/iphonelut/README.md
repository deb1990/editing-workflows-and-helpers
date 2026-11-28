# iphonelut

Finds iPhone clips shot in Apple Log or with Final Cut Camera, and applies Apple's official Log to Rec.709 LUT to the log ones.

- Detects log from the marker Apple stores in the file (Apple Log and Apple Log 2), not by guessing from the picture
- Uses the **matching LUT** for each: Apple Log or Apple Log 2
- Keeps resolution, frame timing, all audio tracks ffmpeg can copy, timecode, metadata and modification date
- Live progress, parallel jobs, resume, dry run
- **Originals are never modified**

## What happens to each clip

| Clip | Action |
|---|---|
| Apple Log / Apple Log 2, any camera app | LUT applied, saved as 10-bit Rec.709 `.mov` |
| Final Cut Camera, not log | copied unchanged (a log LUT would ruin it) |
| Anything else | ignored |

## Requirements

- macOS, zsh, perl
- `brew install ffmpeg`
- Apple's LUTs. They aren't included here (Apple's files); they are found automatically in:
  1. `~/Library/Application Support/ProApps/Camera LUTs` or `Custom LUTs`: `AppleLogToRec709*.cube`, `AppleLog2ToRec709*.cube`
  2. Final Cut Pro itself, which contains both

  Without Final Cut Pro, download "Apple Log Profile" from [Apple Developer Downloads](https://developer.apple.com/download/all/?q=apple%20log) (free login) and use `--lut` / `--lut2`.

## Install

```bash
./install.sh
```

Symlinks `iphonelut` into `~/.local/bin` (make sure it's on your `PATH`).

## Usage

```bash
iphonelut -i <src_folder> -o <dest_folder> [options]
```

| Option | Description | Default |
|---|---|---|
| `-i, --src <folder>` | folder with the original clips (required) | |
| `-o, --dest <folder>` | folder for the converted clips (required) | |
| `-r, --recursive` | include subfolders, keeping their structure | off |
| `--fcc-only` | only clips shot with Final Cut Camera | off |
| `-c, --codec <name>` | `auto` (ProRes stays ProRes 422 HQ, the rest becomes 10-bit H.265), `h265`, `prores`, `h264` (8-bit) | `auto` |
| `--lut <file>` | `.cube` for Apple Log | Apple's |
| `--lut2 <file>` | `.cube` for Apple Log 2 | Apple's |
| `-j, --jobs <n>` | clips converted in parallel | `1` |
| `-f, --overwrite` | redo clips that already exist in dest | off |
| `-n, --dry-run` | list what would be done | off |

### Examples

```bash
# Preview, then convert
iphonelut -i ~/Desktop/IPhone -o ~/Desktop/IPhone709 -n
iphonelut -i ~/Desktop/IPhone -o ~/Desktop/IPhone709 -j 2
```

## Notes

- This re-encodes, because the LUT changes every pixel. H.265 sources keep their bitrate.
- The LUT is baked in: highlights it clips can't be recovered, so fix exposure/white balance on the log original first if a clip needs it.
- Rotation is baked in too. Run [landscapefix](../landscapefix) **first** if clips play sideways.
- Files re-saved by other apps can lose Apple's log marker and will then be ignored; use the originals.
- Apple's spatial audio (APAC) track can't be copied by ffmpeg and is dropped; the normal stereo track is kept.
- Final Cut Camera is recognised by its name in the file's metadata.
