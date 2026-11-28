# editing-workflows-and-helpers

A collection of small tools and scripts for video/photo editing workflows.

## Packages

| Package | Description |
|---|---|
| [gyrobatch](packages/gyrobatch) | Batch-stabilise video clips with Gyroflow using camera gyro data (free alternative to Sony Catalyst) |
| [landscapefix](packages/landscapefix) | Batch-fix clip orientation so everything plays in landscape, without re-encoding |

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
