# shakecut

Finds the shaky parts of video clips (bumps, fumbles, swinging the camera to the ground) and saves each steady part as its own clip. Works on any camera: it measures movement from the picture, so it needs no gyro data. Runs locally, no AI.

- **No re-encoding**: frame-accurate cuts with Apple's passthrough export, so quality and bitrate don't change
- Smooth pans are kept, and cars or people crossing the frame aren't usually mistaken for shake
- Keeps the rotation flag, audio tracks, recording time and file date
- **Originals are never modified**, and it never replaces a file it didn't make
- Parallel jobs, resume, preview (analysis is cached, so the real run after a preview is quick)

## Requirements

- macOS 15 or later, `brew install ffmpeg`
- Xcode command line tools: `xcode-select --install`
- `python3 -m pip install opencv-python numpy`

## Install

```bash
./install.sh
```

Symlinks `shakecut` into `~/.local/bin` (make sure it's on your `PATH`).

## Usage

```bash
shakecut -i <clip or folder> [-o <dest_folder>] [options]
```

| Option | Description | Default |
|---|---|---|
| `-i, --src <path>` | a clip, or a folder of clips (required) | |
| `-o, --dest <folder>` | where to save | next to the originals |
| `-r, --recursive` | include subfolders, keeping their structure | off |
| `-s, --sensitivity <0-1>` | higher removes smaller shakes | `0.5` |
| `-m, --min <sec>` | drop steady parts shorter than this | `2` |
| `--margin <sec>` | extra trimmed either side of a shake | `0.25` |
| `-j, --jobs <n>` | clips processed in parallel | `1` |
| `-f, --overwrite` | redo clips that already have results | off |
| `-n, --dry-run` | show what would be cut | off |

### What happens to each clip

| Clip | Result |
|---|---|
| Some shaky parts | `NAME_1.mov`, `NAME_2.mov`... |
| Steady throughout | copied whole (left as is when saving next to the originals) |
| No steady part long enough | reported, not saved |
| Can't be tracked (dark, blurred, plain) | reported, not saved |

### Examples

```bash
# Preview, then cut
shakecut -i ~/Desktop/Sony -o ~/Desktop/SonySteady -n
shakecut -i ~/Desktop/Sony -o ~/Desktop/SonySteady -j 2

# One clip, saved next to the original, cutting only big shakes
shakecut -i ~/Desktop/C0230.mp4 -s 0.3
```

## How it works

1. ffmpeg decodes small grey frames at about 30 fps.
2. OpenCV tracks points spread over the frame and finds the movement that carries on smoothly from before (the background).
3. Movement is smoothed over about a second and subtracted, so pans cancel out and jerks remain.
4. A part is cut if it peaks above a limit, or tracking is lost for 0.4 s or more.

## Limits

- Limits were set on two handheld clips (iPhone and Sony); walking and drone footage aren't tested.
- It looks at movement only: a steady shot of the ground is kept, and cuts can land mid-sentence.
- A fast but deliberate swing counts as shake.
- A subject filling much of the frame can hide camera shake.
- Cut parts are always `.mov`. Frames needed by the first cut frame stay hidden in the file.
- Camera-specific metadata tracks (such as Sony gyro data) may not survive: stabilise first.
- Timecode in cut parts isn't checked; it may show the original's start.
