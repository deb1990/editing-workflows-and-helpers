"""Shared helpers: read/write .cube files, apply a 3D LUT with numpy, grab frames, measure them."""
import subprocess
import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722])


def load_cube(path):
    """Return (lut[b][g][r][3], size). Standard .cube order: red changes fastest."""
    rows = [l.split() for l in open(path) if l[:1].isdigit() or l[:1] in '-.']
    a = np.array(rows, float)
    n = round(len(a) ** (1 / 3))
    return a.reshape(n, n, n, 3), n


def save_cube(path, lut, title):
    lut = np.clip(lut, 0, 1)
    n = lut.shape[0]
    with open(path, 'w') as f:
        f.write(f'TITLE "{title}"\nLUT_3D_SIZE {n}\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n')
        for v in lut.reshape(-1, 3):
            f.write('%.6f %.6f %.6f\n' % tuple(v))


def apply(lut, n, rgb):
    """Trilinear lookup of RGB values in 0..1 (any leading shape)."""
    x = np.clip(rgb, 0, 1) * (n - 1)
    i = np.floor(x).astype(int).clip(0, n - 2)
    f = x - i
    out = 0
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                w = ((f[..., 0] if dr else 1 - f[..., 0]) * (f[..., 1] if dg else 1 - f[..., 1])
                     * (f[..., 2] if db else 1 - f[..., 2]))
                out = out + w[..., None] * lut[i[..., 2] + db, i[..., 1] + dg, i[..., 0] + dr]
    return out


def identity(n=33):
    g = np.linspace(0, 1, n)
    b, gg, r = np.meshgrid(g, g, g, indexing='ij')
    return np.stack([r, gg, b], -1)


def luma(a):
    return (a * LUMA).sum(-1, keepdims=True)


def frame(path, t, w=640, h=360):
    """One Rec.709 RGB frame (0..1) at time t seconds."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', path, '-frames:v', '1',
                          '-vf', f'scale={w}:{h}:out_color_matrix=bt709,format=rgb24',
                          '-f', 'rawvideo', '-'], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3) / 255


def stats(a):
    """Contrast (black/mid/white luma %), saturation (all pixels and colourful ones), neutral cast."""
    y = a @ LUMA
    p = np.percentile(y, [2, 50, 98]) * 100
    mx, mn = a.max(-1), a.min(-1)
    s = (mx - mn) / np.maximum(mx, 1e-3)
    col = s > .15
    neu = (mx - mn < .08) & (y > .25) & (y < .9)
    return dict(black=p[0], mid=p[1], white=p[2], sat=s.mean() * 100,
                sat_colourful=s[col].mean() * 100 if col.any() else 0,
                cast_rb=(a[neu, 0] - a[neu, 2]).mean() * 100 if neu.sum() > 50 else float('nan'))


def fmt(s):
    return (f"black {s['black']:4.1f}  mid {s['mid']:4.1f}  white {s['white']:4.1f} | "
            f"sat {s['sat']:4.1f}  colourful {s['sat_colourful']:4.1f} | R-B {s['cast_rb']:+4.1f}")
