#!/usr/bin/env python3
"""Build a corrected camera LUT from an existing one (or from scratch), one fix at a time.

Fixes are applied in this order:
  --tone  keep      keep the base LUT's tone curve as is (default)
          restore   keep the base LUT's colour but put brightness back to the input's (undo darkening / white pull)
          soft      use only the base LUT's grey curve on luminance, keeping colour ratios (no desaturation)
          none      no tone change at all (no black lift, no curve)
  --sat K           scale saturation around luminance (1 = unchanged, 0.9 = 10% less)
  --hue-sat H:W:D   extra saturation change D for hues around H degrees, width W (e.g. 205:35:-0.12 calms cyan-blue skies)
                    can be given more than once
  --base none       start from identity instead of a base LUT (only --tone none makes sense then)

  python3 lutbuild.py --base OLD.cube --tone restore --out NEW/iPhone.cube
  python3 lutbuild.py --base OLD.cube --tone soft --sat 0.97 --out NEW/GoPro.cube
  python3 lutbuild.py --base OLD.cube --tone none --sat 0.74 --hue-sat 205:35:-0.12 --out NEW/Insta360.cube

Prints the grey ramp and a few reference colours so the change can be read without footage.
"""
import argparse, os
import numpy as np
from lutlib import load_cube, save_cube, apply, identity, luma


def hue_sat(a):
    mx, mn = a.max(-1), a.min(-1)
    d = np.maximum(mx - mn, 1e-6)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    return h


def report(lut, n, title):
    g = np.linspace(0, 1, 11)
    o = apply(lut, n, np.stack([g, g, g], -1)) * 100
    print(f'== {title}  grey in -> out R/G/B %')
    print('  ' + '  '.join(f'{int(v * 100)}:{o[k, 0]:.0f}/{o[k, 1]:.0f}/{o[k, 2]:.0f}' for k, v in enumerate(g)))
    sat = lambda v: (v.max() - v.min()) / max(v.max(), 1e-6)
    for k, c in {'skin': (.75, .55, .45), 'sky': (.45, .6, .8), 'foliage': (.35, .5, .25),
                 'terracotta': (.7, .45, .3)}.items():
        c = np.array(c)
        o2 = apply(lut, n, c)
        print(f'  {k:10} in {np.round(c * 100).astype(int)} out {np.round(o2 * 100).astype(int)} sat x{sat(o2) / sat(c):.2f}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True, help='existing camera LUT, or "none"')
    ap.add_argument('--tone', choices=['keep', 'restore', 'soft', 'none'], default='keep')
    ap.add_argument('--sat', type=float, default=1.0)
    ap.add_argument('--hue-sat', action='append', default=[])
    ap.add_argument('--size', type=int, default=33)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()

    n = a.size
    X = identity(n)
    g = np.linspace(0, 1, n)
    if a.base == 'none':
        base = lambda x: x
        ramp = g
    else:
        bl, bn = load_cube(os.path.expanduser(a.base))
        base = lambda x: apply(bl, bn, x)
        ramp = base(np.stack([g, g, g], -1))[:, 1]
        report(bl, bn, 'base ' + os.path.basename(a.base))

    if a.tone == 'keep':
        T = base(X)
    elif a.tone == 'restore':
        o = base(X)
        T = o * (luma(X) / np.maximum(luma(o), 1e-4))
    elif a.tone == 'soft':
        y = luma(X)
        y2 = np.interp(y, g, ramp)
        T = np.where(y < 1e-3, y2, X * (y2 / np.maximum(y, 1e-4)))
    else:
        T = X.copy()

    k = np.full(X.shape[:-1] + (1,), a.sat)
    h = hue_sat(X)
    for spec in a.hue_sat:
        hc, w, dd = map(float, spec.split(':'))
        dist = np.minimum(abs(h - hc), 360 - abs(h - hc))
        k = k + dd * np.exp(-(dist / w) ** 2)[..., None]
    y = luma(T)
    T = y + (T - y) * k

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    title = os.path.splitext(os.path.basename(a.out))[0]
    save_cube(a.out, T, title)
    lut, nn = load_cube(a.out)
    report(lut, nn, 'new ' + title)
    print('saved', os.path.abspath(a.out))


if __name__ == '__main__':
    main()
