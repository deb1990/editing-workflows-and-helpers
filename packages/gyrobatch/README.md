# gyrobatch

Batch-stabilise a folder of video clips with [Gyroflow](https://gyroflow.xyz) using the gyro data recorded by the camera (e.g. Sony a7C II) — a free alternative to Sony Catalyst Browse / Prepare.

- Keeps each clip's original **resolution** and **bitrate**, copies audio
- **Static zoom** by default: one crop per clip, just enough to hide black borders (same as "Static zoom" in the Gyroflow app)
- Renders several clips **in parallel**, **smallest files first**
- Live progress per clip (resolution, bitrate, file size, % done, ETA)
- Skips clips that are already rendered, so an interrupted run can be resumed

## Requirements

- macOS, zsh
- Gyroflow: `brew install --cask gyroflow`
- ffprobe: `brew install ffmpeg`

### One-time: un-sandboxed Gyroflow copy

The Homebrew/App Store build of Gyroflow runs in the macOS App Sandbox, so when started from the command line it can't read your clips (`Unable to read the video file`). Make an un-sandboxed copy in `~/Applications` — `gyrobatch` uses it automatically:

```bash
mkdir -p ~/Applications
cp -R /Applications/Gyroflow.app ~/Applications/
codesign --force --deep --sign - ~/Applications/Gyroflow.app
```

Repeat this after upgrading Gyroflow.

## Install

```bash
./install.sh
```

Symlinks `gyrobatch` into `~/.local/bin` (make sure it's on your `PATH`).

## Usage

```bash
gyrobatch -i <src_folder> -o <dest_folder> [options]
```

| Option | Description | Default |
|---|---|---|
| `-i, --src <folder>` | folder with the original clips (required) | |
| `-o, --dest <folder>` | folder for the stabilised clips (required) | |
| `-s, --smoothness <0-1>` | stabilisation smoothness | `0.5` |
| `-l, --lens <0-1>` | lens correction amount | `1.0` |
| `-z, --zoom <mode>` | `static` (fixed crop, no black bars), `dynamic` (crop follows shake), `none` (no crop) | `static` |
| `-c, --codec <name>` | `h265`, `h264`, `prores`, `av1` | `h265` |
| `-j, --jobs <n>` | clips rendered in parallel | `1` |
| `-f, --overwrite` | re-render clips that already exist in dest | off |
| `-n, --dry-run` | list what would be rendered | off |

### Examples

```bash
# Stabilise everything, 4 clips at a time
gyrobatch -i ~/Desktop/Sony -o ~/Desktop/SonyF -j 4

# Lighter stabilisation, ProRes output, re-render existing files
gyrobatch -i ~/Desktop/Sony -o ~/Desktop/SonyF -s 0.3 -c prores -f
```

## Tips for best results

- Turn **SteadyShot off** in camera (IBIS/OIS) — Gyroflow does the stabilising.
- Use a **fast shutter** (≈1/200 s or faster for walking shots); stabilisation removes shake, not motion blur.
- Always use the **original files** from the card — re-encoded or trimmed clips lose the gyro data.
