# landscapefix TODO

Status on 2026-11-28: v1.0.0 pushed (`2a6d1e0`). Nothing below is built yet.

## Problem
- Some iPhone clips come out upside down after the flag is reset to 0°. The one checked had a sideways original, turned the opposite way from most clips. Likely cause: recording started upright, then the phone was turned the other way. If so, the flag can't tell the two groups apart (not confirmed).
- Orientation sometimes changes mid-clip. One rotation flag covers the whole clip, so a flag alone can't fix those.
- Shooting mistakes will keep happening, so the script should work it out from the picture.

## 1. `--auto`: detect orientation from the picture
- [ ] Sample about 1 frame/s, classify which way is up, smooth out stray guesses, build a timeline per clip
- [ ] Same orientation throughout: set the flag (no re-encode)
- [ ] Brief turn at start/end: set the flag for the main part, report the bad seconds
- [ ] Landscape to opposite landscape mid-clip: split at the turn, each part with its own flag
- [ ] Vertical to landscape mid-clip: split, keep the vertical part separate
- [ ] Unsure (dark, top-down, sky, abstract): don't guess, put in a `review` folder
- [ ] Report every decision; `-n` preview; originals never modified
- [ ] Test on stock photos turned into fake clips, then preview on real footage

Known trade-offs: lossless splits start at keyframes (cuts may be off by around a second); splitting Sony clips may lose gyro data (stabilise first); needs frame decoding, so slower.

### Model candidate
- DuarteBarbosa/deep-image-orientation-detection (MIT, runs locally, 80 MB). Author reports 98.82% on own validation set; **not tested by us yet**
- https://huggingface.co/DuarteBarbosa/deep-image-orientation-detection
- File `orientation_model_v2_0.9882.onnx`, revision `9bc7687b9fd5152e220084ca23e13e7fa1daec38`, sha256 `cffe911c1dff47fbfbbd90110aaab9c07134645c460d35b3ae8832079bea91ba`
- Input `[N,3,384,384]`: RGB, resize 416x416, centre crop 384, ImageNet mean/std (preprocessing from the GitHub main branch; check it suits the v2 file)
- Output: 0 = upright, 1 = rotate 90° CW to fix, 2 = rotate 180°, 3 = rotate 90° CCW
- onnxruntime 1.31.1, numpy, PIL and cv2 are already in the system Python 3.12
- Independent test photos: Kodak set (r0k.us) and macOS wallpapers. Don't commit the model or media

## 2. Leave 180° flags alone by default
- [ ] Landscape + 180° already plays in landscape; resetting it can turn a correct clip upside down. Change the code, usage/README table and tests

## 3. Optional: `--flip-tag Red`
- [ ] Flip clips tagged red in Finder by 180°, then remove the tag. Manual fallback when `--auto` is wrong

Workaround today: copy the originals of upside-down clips to a folder, then
`landscapefix -i <folder> -o <dest> --rotate 180 -f`

## Open questions
- Mid-clip turns: split parts (recommended, lossless) or one continuous file (re-encoded)?
- OK to run the stock-photo accuracy test?
