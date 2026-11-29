# iphonelut TODO

Saved 2026-11-28. Unticked items aren't built yet.

## 1. HLG clips look too sharp next to log
User feedback: converted log looks nice, with no extra sharpness; converted HLG looks too sharp.

Likely cause (not measured): iPhone sharpens and processes normal HDR video in camera, much less so log. iphonelut adds no sharpening and doesn't resize. Halos and smoothed-away texture can't be fully undone.

- [ ] Measure edge sharpness: HLG original vs converted, to confirm the conversion isn't adding it
- [ ] Make 3 softening strengths from `IMG_0005.mov`, 100% crops beside the current version, for the user to choose
- [ ] If possible, aim for the sharpness of a similar log clip (user to name one)
- [ ] `--hlg-soften <0-1>`: gentle softening on brightness only, HLG only, in the same encode (both engines); default from the comparison
- [ ] `--only hlg|log`, so `-f` can redo HLG without redoing log
- [ ] If halos still stand out: edge-only softening (slower, needs tuning)
- Other options: lower contrast/saturation (changes the look), or do it in the editor. Noise reduction probably won't help
- HLG clips already in the dest folder must be converted again
- For future shoots: record in log when possible

## 2. Still to check
- [ ] Log marker and result metadata on a real log clip (tests used generated clips; the user says the converted log looks nice)
- [ ] Timecode on the variable-frame-rate test came out as `01:00:00:000`, probably the test file; it was right on `IMG_0005.mov`
- [x] Speed: GPU engine added in 1.2.0 (about 5 s instead of 30 s for a 5 s 4K clip)
- [ ] GPU engine on a real log clip and on a clip with spatial audio
