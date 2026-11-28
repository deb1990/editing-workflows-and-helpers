# editing-workflows-and-helpers

A collection of small tools and scripts for video/photo editing workflows.

## Jobs before editing

| Footage | Job | Script |
|---|---|---|
| **Sony** | Stabilise | [gyrobatch](packages/gyrobatch) |
| | Cut by shake and remove jerky parts? | none yet |
| | Fix rotation | [landscapefix](packages/landscapefix) |
| **iPhone** | Apply LUT | [iphonelut](packages/iphonelut) |
| | Cut by shake and remove jerky parts? | none yet |
| | Fix rotation | [landscapefix](packages/landscapefix) (run before `iphonelut`, which bakes rotation in) |
| **Drone + GoPro** | Cut by shake and remove jerky parts? | none yet |

`landscapefix` fixes wrong rotation flags. Clips that end up upside down need `--rotate 180`, and turns mid-clip aren't handled yet ([TODO](packages/landscapefix/TODO.md)).

## Packages

| Package | Description |
|---|---|
| [gyrobatch](packages/gyrobatch) | Batch-stabilise video clips with Gyroflow using camera gyro data (free alternative to Sony Catalyst) |
| [landscapefix](packages/landscapefix) | Batch-fix clip orientation so everything plays in landscape, without re-encoding |
| [iphonelut](packages/iphonelut) | Find iPhone Apple Log / Final Cut Camera clips and apply Apple's official Log to Rec.709 LUT |

## Scripts

| Scripts | Description |
|---|---|
| [hop-on-voice](scripts/hop-on-voice) | Gemini voice cloning and speech synthesis for Hop On travel documentary voiceovers |

## Agent skills

Skills live in [`.agents/skills/`](.agents/skills), so Antigravity (`agy`) discovers them automatically when you open this repo.

| Skill | Description |
|---|---|
| [hopon-scriptwriter](.agents/skills/hopon-scriptwriter) | Writes spoken voiceover scripts for Hop On in Debarshi's Kolkata Banglish style |
| [voice-memory-profiler](.agents/skills/voice-memory-profiler) | Analyses voice recordings and saves a voice & delivery blueprint (pitch, tempo, pauses, emphasis) for future scripts |

## Layout

- `packages/<name>` — installable CLI tools, each with its own README and install script
- `scripts/<name>` — standalone scripts, grouped by workflow
- `.agents/skills/<name>` — agent skills
