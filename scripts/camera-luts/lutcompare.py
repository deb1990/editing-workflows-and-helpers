#!/usr/bin/env python3
"""Show clips raw and through their camera LUT, side by side, with numbers.

Picks file is JSON: a list of {"camera", "file", "time", "lut"} (time = source seconds, lut = .cube path).
  python3 lutcompare.py picks.json --out sheet.jpg
  python3 lutcompare.py picks.json --out sheet_new.jpg --lut-map OLD.cube=NEW.cube   # same picks, rebuilt LUT

For each clip it prints black / mid / white (luma %), saturation (all pixels and colourful pixels)
and the R-B cast of near-neutral pixels, raw and after the LUT. The sheet has raw on the left,
LUT on the right, one row per clip.
"""
import argparse, json, os, subprocess
import numpy as np
from lutlib import load_cube, apply, frame, stats, fmt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('picks')
    ap.add_argument('--out', default='lut_compare.jpg')
    ap.add_argument('--lut-map', action='append', default=[],
                    help='OLD=NEW: use NEW .cube wherever a pick names OLD (to check rebuilt LUTs)')
    a = ap.parse_args()
    remap = dict(m.split('=', 1) for m in a.lut_map)
    picks = json.load(open(a.picks))
    cache, rows, summary = {}, [], {}
    for p in picks:
        lut_path = os.path.expanduser(remap.get(p['lut'], p['lut']))
        if lut_path not in cache:
            cache[lut_path] = load_cube(lut_path)
        lut, n = cache[lut_path]
        raw = frame(os.path.expanduser(p['file']), p['time'])
        out = np.clip(apply(lut, n, raw), 0, 1)
        sr, so = stats(raw), stats(out)
        print(f"{p['camera']:9} {os.path.basename(p['file'])[:30]:30} RAW {fmt(sr)}")
        print(f"{'':40} LUT {fmt(so)}   ({os.path.basename(lut_path)})")
        summary.setdefault(p['camera'], []).append(so)
        rows.append(np.concatenate([raw, out], 1))
    print('== after LUT, per camera (mean)')
    for cam, ss in summary.items():
        m = {k: np.nanmean([s[k] for s in ss]) for k in ss[0]}
        print(f'  {cam:9} {fmt(m)}')
    img = (np.concatenate(rows, 0) * 255).astype(np.uint8)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                    '-s', f'{img.shape[1]}x{img.shape[0]}', '-i', '-', '-frames:v', '1', '-q:v', '3', a.out],
                   input=img.tobytes(), check=True)
    print('sheet', os.path.abspath(a.out))


if __name__ == '__main__':
    main()
