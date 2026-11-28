# landscapefix

Batch-fix the orientation of a folder of video clips so they all play in landscape. Made for landscape shots that play sideways or upside down because the camera wrote the wrong rotation flag.

- **No re-encoding**: copies the clip and changes only the rotation flag, so quality, bitrate, audio and timecode are untouched
- Keeps the camera's **gyro data**, so clips can go through [gyrobatch](../gyrobatch) afterwards
- Uses instant APFS clones when source and dest are on the same drive
- **Originals are never modified**; every copy is verified with ffprobe
- Skips clips that are already done, so an interrupted run can be resumed
- Keeps file modification dates

## Requirements

- macOS, zsh, perl (both included with macOS)
- ffprobe: `brew install ffmpeg`

## Install

```bash
./install.sh
```

Symlinks `landscapefix` into `~/.local/bin` (make sure it's on your `PATH`).

## Usage

```bash
landscapefix -i <src_folder> -o <dest_folder> [options]
```

| Option | Description | Default |
|---|---|---|
| `-i, --src <folder>` | folder with the original clips (required) | |
| `-o, --dest <folder>` | folder for the landscape clips (required) | |
| `-r, --recursive` | include subfolders, keeping their structure | off |
| `--rotate <deg>` | force the rotation flag to `90`, `180` or `270` (clockwise, relative to the stored picture) for every clip | auto |
| `-j, --jobs <n>` | clips copied in parallel | `1` |
| `-f, --overwrite` | redo clips that already exist in dest | off |
| `-n, --dry-run` | list what would be done | off |

The source and dest folders can't contain each other.

### What happens to each clip

| Stored picture | Rotation flag | Action |
|---|---|---|
| Landscape | 0° | copied unchanged |
| Landscape | 90° / 180° / 270° | copied, flag reset to 0° |
| Portrait | 90° / 270° (plays landscape) | copied unchanged |
| Portrait | 0° / 180° | skipped and reported |

With `--rotate`, clips that would end up portrait are skipped and reported.

### Examples

```bash
# Preview, then fix everything
landscapefix -i ~/Desktop/Sony -o ~/Desktop/SonyL -n
landscapefix -i ~/Desktop/Sony -o ~/Desktop/SonyL -j 4

# Clips whose picture is stored upside down
landscapefix -i ~/Desktop/UpsideDown -o ~/Desktop/Fixed --rotate 180
```

## Limits

- It reads the flag, not the picture. A genuine vertical shot stored as landscape + flag would be laid on its side, so keep those in a separate folder.
- It doesn't crop: turning a true vertical video into 16:9 needs a re-encode.
- MP4, MOV and M4V only.
