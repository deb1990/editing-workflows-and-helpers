# editing-workflows-and-helpers

A collection of small tools and scripts for video/photo editing workflows.

## Jobs before editing

| Footage | Job | Script |
|---|---|---|
| **Sony** | Stabilise | [gyrobatch](packages/gyrobatch) |
| | Cut out shaky parts | [shakecut](packages/shakecut) |
| | Fix rotation | [landscapefix](packages/landscapefix) |
| **iPhone** | Apply LUT / normalise to Rec.709 (Log and HLG) | [iphonelut](packages/iphonelut) |
| | Cut out shaky parts | [shakecut](packages/shakecut) |
| | Fix rotation | [landscapefix](packages/landscapefix) (run before `iphonelut`; its ffmpeg fallback bakes rotation in) |
| **Drone** | Keep only push in, push out and orbit shots | [shakecut](packages/shakecut) `--drone` (tested on generated clips and one real orbit) |
| **GoPro** | Cut out shaky parts | [shakecut](packages/shakecut) (not tested on these yet) |

`landscapefix` fixes wrong rotation flags. Clips that end up upside down need `--rotate 180`, and turns mid-clip aren't handled yet ([TODO](packages/landscapefix/TODO.md)).

`iphonelut`: converted HLG clips look sharper than log ([TODO](packages/iphonelut/TODO.md)).

## Packages

| Package | Description |
|---|---|
| [gyrobatch](packages/gyrobatch) | Batch-stabilise video clips with Gyroflow using camera gyro data (free alternative to Sony Catalyst) |
| [landscapefix](packages/landscapefix) | Batch-fix clip orientation so everything plays in landscape, without re-encoding |
| [iphonelut](packages/iphonelut) | Normalise iPhone Apple Log and HLG (HDR) clips to Rec.709 |
| [shakecut](packages/shakecut) | Cut the shaky bits out of clips, saving each steady part without re-encoding; drone mode keeps only push and orbit shots |

## Scripts

| Scripts | Description |
|---|---|
| [hop-on-voice](scripts/hop-on-voice) | Gemini voice cloning and speech synthesis for Hop On travel documentary voiceovers |
| [clip-colour](scripts/clip-colour) | Measure clips through their camera LUT and write Color Adjustments straight into a Final Cut project |
| [camera-luts](scripts/camera-luts) | Review and rebuild camera-specific LUTs in a Final Cut project so every camera hits the same baseline before the final grade |
| [trip-map](scripts/trip-map) | Flat documentary-style 4K map animations: flight (plane, country turns red on entry) and road-trip route (car, stop tags), rendered in parallel |

## Agent skills

Skills live in [`.agents/skills/`](.agents/skills), so Antigravity (`agy`) discovers them automatically when you open this repo.

| Skill | Description |
|---|---|
| [hopon-scriptwriter](.agents/skills/hopon-scriptwriter) | Writes spoken voiceover scripts for Hop On in Debarshi's Kolkata Banglish style |
| [voice-memory-profiler](.agents/skills/voice-memory-profiler) | Analyses voice recordings and saves a voice & delivery blueprint (pitch, tempo, pauses, emphasis) for future scripts |

Claude Code skills live in [`.claude/skills/`](.claude/skills) and are symlinked into `~/.claude/skills`.

| Skill | Description |
|---|---|
| [clip-colour](.claude/skills/clip-colour) | Colour-correct one clip, a time range or the whole timeline in a Final Cut project (Claude Code) |
| [camera-luts](.claude/skills/camera-luts) | Review the camera LUTs on a Final Cut timeline and create corrected ones (Claude Code) |
| [trip-map](.claude/skills/trip-map) | Flight and road-trip map animations for a travel video in the approved flat style (Claude Code) |

## Layout

- `packages/<name>` — installable CLI tools, each with its own README and install script
- `scripts/<name>` — standalone scripts, grouped by workflow
- `.agents/skills/<name>` — agent skills (Antigravity)
- `.claude/skills/<name>` — Claude Code skills, symlinked into `~/.claude/skills`
