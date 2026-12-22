#!/usr/bin/env python3
"""Flat 'war-documentary' style flight map: beige land, navy sea, paper texture,
destination country in orange halftone, dashed flight line with a glowing head,
monospace labels. Camera follows the flight, zooming out mid-way.

    python3 flight_map.py --config flight_london_marrakesh.json --data ~/Desktop/Morocco/map_anim \
        --out ~/Desktop/Morocco/map_anim/London_Marrakesh_4K.mov [--still 180]

--data needs ne10_countries.geojson (Natural Earth 10m admin 0) and fonts/IBMPlexMono-{Bold,Medium}.ttf.
"""
import argparse, json, math, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
ap.add_argument("--data", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--fps", type=int, default=30)
ap.add_argument("--width", type=int, default=3840)
ap.add_argument("--height", type=int, default=2160)
ap.add_argument("--still", default="", help="comma list of frames; --out is then a folder for PNGs")
A = ap.parse_args()

C = json.load(open(os.path.expanduser(A.config)))
D = os.path.expanduser(A.data)
W, H = A.width, A.height
U = W / 3840
SS = 2                                        # supersample for clean edges
FR = int(round(C.get("seconds", 6) * A.fps))

SEA = (27, 37, 54); LAND = (221, 201, 165); BORDER = (150, 132, 104)
ORANGE = (166, 60, 48); DOT = (134, 44, 35); INK = (38, 33, 29); RED = (200, 40, 36)
LINE = (242, 234, 216)
FB = os.path.join(D, "fonts/IBMPlexMono-Bold.ttf"); FM = os.path.join(D, "fonts/IBMPlexMono-Medium.ttf")
R_ = 6371.0


def merc(lat, lon):
    return np.array([R_ * math.radians(lon), -R_ * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))])


# ---------- countries near the flight ----------
a, b = C["from"], C["to"]
lat_lo, lat_hi = min(a["lat"], b["lat"]) - 14, max(a["lat"], b["lat"]) + 10
lon_lo, lon_hi = min(a["lon"], b["lon"]) - 25, max(a["lon"], b["lon"]) + 25
gj = json.load(open(os.path.join(D, "ne10_countries.geojson")))
LANDS, HIGH, AUTO = [], [], []
skip = set(C.get("label_skip", [])) | {C["highlight"]}
over = C.get("label_overrides", {})
for ft in gj["features"]:
    pr = ft["properties"]
    if pr.get("LABELRANK", 9) <= C.get("label_rank", 4) and pr["ADMIN"] not in skip:
        o = over.get(pr["ADMIN"], [pr["LABEL_Y"], pr["LABEL_X"]])
        la_, lo_, sz = o[0], o[1], (o[2] if len(o) > 2 else 54)   # optional 3rd value: font size
        if lat_lo < la_ < lat_hi and lon_lo < lo_ < lon_hi:
            AUTO.append((pr["NAME"].upper(), la_, lo_, sz))
    g = ft["geometry"]
    if not g: continue
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    for poly in polys:
        ring = np.array(poly[0])
        if ring[:, 0].max() < lon_lo or ring[:, 0].min() > lon_hi or ring[:, 1].max() < lat_lo or ring[:, 1].min() > lat_hi:
            continue
        lat = np.clip(ring[:, 1], -85, 85)
        xy = np.stack([R_ * np.radians(ring[:, 0]), -R_ * np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))], 1)
        (HIGH if ft["properties"].get("ADMIN") == C["highlight"] else LANDS).append(xy)

# ---------- flight path: gentle arc in Mercator ----------
P0, P1 = merc(a["lat"], a["lon"]), merc(b["lat"], b["lon"])
dvec = P1 - P0; nrm = np.array([dvec[1], -dvec[0]]); nrm /= np.linalg.norm(nrm)
if nrm[0] > 0: nrm = -nrm                      # bulge west, over the sea
t = np.linspace(0, 1, 600)
PATH = P0 + np.outer(t, dvec) + np.outer(np.sin(np.pi * t), nrm) * np.linalg.norm(dvec) * C.get("arc_bulge", 0.1)
seg = np.linalg.norm(np.diff(PATH, axis=0), axis=1); S = np.concatenate([[0], np.cumsum(seg)]); TOT = S[-1]

# ---------- timing ----------
f_go, f_land = int(A.fps * 1.0), int(A.fps * 4.8)



def ease(x):
    x = min(max(x, 0), 1); return x * x * (3 - 2 * x)


def ease_io(x):
    x = min(max(x, 0), 1); return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def head_s(fr):
    return TOT * ease_io((fr - f_go) / (f_land - f_go))


def at(s):
    i = min(max(int(np.searchsorted(S, s)), 1), len(S) - 1)
    u = (s - S[i - 1]) / max(S[i] - S[i - 1], 1e-9)
    return PATH[i - 1] * (1 - u) + PATH[i] * u


def camera(fr):
    """centre (merc km) and view width (km)."""
    x = (fr - f_go) / (f_land - f_go)
    p = at(head_s(fr))
    ec = C.get("end_center")
    end_c = merc(ec["lat"], ec["lon"]) if ec else P1 + np.array([0, -0.08 * C["end_width_km"]])
    if fr <= f_go:
        c = P0.copy()
    else:
        # follow the plane, ease from origin to destination framing
        c = P0 * (1 - ease(x)) + end_c * ease(x)
        f_ = math.sin(math.pi * min(max(x, 0), 1)) * 0.75
        c = c * (1 - f_) + p * f_
    w0, wm, w1 = C["start_width_km"], C["mid_width_km"], C["end_width_km"]
    xe = min(max(x, 0), 1)
    w = (w0 * (1 - ease(xe)) + w1 * ease(xe)) + (wm - (w0 + w1) / 2) * math.sin(math.pi * xe) ** 1.5
    # slow push-in during the hold
    w *= 1 - 0.04 * ease((fr - f_land) / (FR - f_land))
    return c, w


def inside(pt, ring):
    x, y = pt; xs, ys = ring[:, 0], ring[:, 1]
    xj, yj = np.roll(xs, 1), np.roll(ys, 1)
    hit = ((ys > y) != (yj > y)) & (x < (xj - xs) * (y - ys) / np.where(yj - ys == 0, 1e-12, yj - ys) + xs)
    return hit.sum() % 2 == 1


# country turns red the moment the plane crosses its border
f_fill = f_land
for fr_ in range(f_go, f_land + 1):
    if any(inside(at(head_s(fr_)), r) for r in HIGH):
        f_fill = fr_; break


# plane icon: Zapf Dingbats airliner (macOS system font), nose along +x
_pf = ImageFont.truetype("/System/Library/Fonts/ZapfDingbats.ttf", int(190 * U * SS))
_l, _t, _r, _b = _pf.getbbox("\u2708", stroke_width=int(3 * U * SS))
PLANE_IMG = Image.new("RGBA", (_r - _l + 8, _b - _t + 8), (0, 0, 0, 0))
ImageDraw.Draw(PLANE_IMG).text((4 - _l, 4 - _t), "\u2708", font=_pf, fill=LINE + (255,),
                               stroke_width=int(3 * U * SS), stroke_fill=INK + (255,))
PLANE_ANG = [0.0]

# ---------- static layers ----------
rng = np.random.default_rng(3)


def noise(scale, amp):
    n = rng.standard_normal((H // scale + 2, W // scale + 2)).astype(np.float32)
    return np.asarray(Image.fromarray(n).resize((W, H), Image.BICUBIC), np.float32) * amp


PAPER = noise(2, 0.012) + noise(60, 0.010) + noise(300, 0.012)
yy, xx = np.mgrid[0:H, 0:W]
VIG = 1 - 0.45 * ((xx / W - 0.5) ** 2 * 1.2 + (yy / H - 0.5) ** 2 * 1.6)
del yy, xx
# halftone dots, fixed to the screen
dots = Image.new("RGBA", (W * SS, H * SS), ORANGE + (255,)); dd = ImageDraw.Draw(dots)
sp, rd = 16 * U * SS, 3.4 * U * SS
for j in range(int(H * SS / sp) + 2):
    for i in range(int(W * SS / sp) + 2):
        x0 = i * sp + (sp / 2 if j % 2 else 0); y0 = j * sp
        dd.ellipse((x0 - rd, y0 - rd, x0 + rd, y0 + rd), fill=DOT + (255,))
fB = lambda s: ImageFont.truetype(FB, int(s * U * SS))
fM = lambda s: ImageFont.truetype(FM, int(s * U * SS))


def spaced(d, xy, text, font, fill, track, anchor="mm"):
    """draw letter-spaced text centred (mm) or left/right anchored at xy."""
    widths = [font.getlength(ch) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x, y = xy
    if anchor == "mm": x -= total / 2
    elif anchor == "rm": x -= total
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=font, fill=fill, anchor="lm"); x += w_ + track


def frame(fr):
    c, wkm = camera(fr)
    k = W * SS / wkm                             # px per km (supersampled)

    def scr(P):
        P = np.asarray(P)
        return (P - c) * k + np.array([W * SS / 2, H * SS / 2])

    img = Image.new("RGB", (W * SS, H * SS), SEA); d = ImageDraw.Draw(img)
    bw = max(1, int(3 * U * SS))
    for xy in LANDS:
        q = scr(xy)
        if q[:, 0].max() < 0 or q[:, 0].min() > W * SS or q[:, 1].max() < 0 or q[:, 1].min() > H * SS: continue
        d.polygon([tuple(p) for p in q], fill=LAND, outline=BORDER, width=bw)
    # destination country: ink outline from the start, red halftone once the plane crosses the border
    fill_a = ease((fr - f_fill) / (A.fps * 0.4))
    hm = Image.new("L", img.size, 0); hd = ImageDraw.Draw(hm)
    for xy in HIGH:
        q = scr(xy)
        d.polygon([tuple(p) for p in q], fill=LAND, outline=BORDER, width=bw)
        hd.polygon([tuple(p) for p in q], fill=255)
    if fill_a > 0:
        img.paste(dots.convert("RGB"), (0, 0), hm.point(lambda v: int(v * fill_a)))
    for xy in HIGH:
        q = scr(xy)
        d.line([tuple(p) for p in q] + [tuple(q[0])], fill=INK, width=max(1, int(4 * U * SS)), joint="curve")

    # flight line: thin faint full track + dashed drawn part + glowing head
    s = head_s(fr)
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    if fr > f_go:
        n = int(np.searchsorted(S, s))
        pts = [tuple(p) for p in scr(np.vstack([PATH[:n], at(s)]))]
        dash, gap = 26 * U * SS, 16 * U * SS
        acc, on = 0.0, True
        cur = [pts[0]]
        for p, q in zip(pts[:-1], pts[1:]):
            L = math.dist(p, q); pos = 0.0
            while pos < L:
                lim = (dash if on else gap) - acc
                step = min(lim, L - pos)
                pos += step; acc += step
                pt = (p[0] + (q[0] - p[0]) * pos / L, p[1] + (q[1] - p[1]) * pos / L)
                if on: cur.append(pt)
                if acc >= (dash if on else gap) - 1e-6:
                    if on and len(cur) > 1: od.line(cur, fill=LINE + (235,), width=int(4.5 * U * SS))
                    on = not on; acc = 0.0; cur = [pt]
        if on and len(cur) > 1: od.line(cur, fill=LINE + (235,), width=int(4.5 * U * SS))
    # city dots + labels
    for city, show in ((a, -20), (b, f_land - 2)):
        if fr < show: continue
        pop = 1 if fr - show > 8 else 1 + 2.7 * ((fr - show) / 8 - 1) ** 3 + 1.7 * ((fr - show) / 8 - 1) ** 2
        x, y = scr(merc(city["lat"], city["lon"]))
        r = 11 * U * SS * pop
        od.ellipse((x - r * 1.3, y - r * 1.3, x + r * 1.3, y + r * 1.3), fill=INK + (255,))
        od.ellipse((x - r, y - r, x + r, y + r), fill=LINE + (255,))
        od.ellipse((x - r * 0.45, y - r * 0.45, x + r * 0.45, y + r * 0.45), fill=RED + (255,))
        if pop > 0.6:
            side = city.get("label_side", "right")
            off = 34 * U * SS
            # dark tag with light text (reads on land, sea and the red fill)
            fnt, trk = fM(56), 5 * U * SS
            tw = sum(fnt.getlength(ch) for ch in city["name"]) + trk * (len(city["name"]) - 1)
            px, py = 22 * U * SS, 16 * U * SS
            th = fnt.size * 0.75
            x0_ = x + off if side == "right" else x - off - tw - 2 * px
            al = int(255 * min(1, pop))
            od.rectangle((x0_ + 8 * U * SS, y - th / 2 - py + 10 * U * SS, x0_ + tw + 2 * px + 8 * U * SS, y + th / 2 + py + 10 * U * SS), fill=(0, 0, 0, int(al * 0.35)))
            od.rectangle((x0_, y - th / 2 - py, x0_ + tw + 2 * px, y + th / 2 + py), fill=(36, 33, 31, int(al * 0.92)))
            spaced(od, (x0_ + px, y), city["name"], fnt, LINE + (al,), trk, anchor="lm")
    for nm, la_, lo_, sz in AUTO:                      # other countries: smaller, muted
        x, y = scr(merc(la_, lo_))
        if -400 < x < W * SS + 400 and -200 < y < H * SS + 200:
            on_sea = 0 <= x < W * SS and 0 <= y < H * SS and img.getpixel((int(x), int(y))) == SEA
            spaced(od, (x, y), nm, fB(sz), (LINE if on_sea else INK) + (130,), sz / 6 * U * SS)
    for lab in C.get("country_labels", []):
        alpha = 1.0 if lab.get("appear") != "arrival" else ease((fr - f_fill - 4) / 10)
        if alpha <= 0: continue
        x, y = scr(merc(lab["lat"], lab["lon"]))
        spaced(od, (x, y), lab["text"], fB(84), INK + (int(255 * alpha),), 12 * U * SS)
    if fr > f_go and fr <= f_land + 8:
        hx, hy = scr(at(s))
        bx_, by_ = scr(at(max(s - TOT * 0.01, 0)))
        ang = math.atan2(hy - by_, hx - bx_) if fr < f_land else PLANE_ANG[0]
        if fr < f_land: PLANE_ANG[0] = ang
        fade = 1 - ease((fr - f_land) / 8)
        pl = PLANE_IMG.rotate(-math.degrees(ang), resample=Image.BICUBIC, expand=True)
        if fade < 1:
            pl = pl.resize((max(1, int(pl.width * (0.7 + 0.3 * fade))), max(1, int(pl.height * (0.7 + 0.3 * fade)))), Image.BICUBIC)
        al = pl.getchannel("A").point(lambda v: int(v * fade))
        sh = Image.new("RGBA", pl.size, (0, 0, 0, 0)); sh.putalpha(al.point(lambda v: int(v * 0.55)))
        sh = sh.filter(ImageFilter.GaussianBlur(6 * U * SS))
        px_, py_ = int(hx - pl.width / 2), int(hy - pl.height / 2)
        ov.alpha_composite(sh, (px_ + int(10 * U * SS), py_ + int(14 * U * SS)))
        pl.putalpha(al)
        ov.alpha_composite(pl, (px_, py_))
    img = img.convert("RGBA"); img.alpha_composite(ov)
    img = img.convert("RGB").resize((W, H), Image.LANCZOS)
    rgb = np.asarray(img, np.float32) / 255
    # faint fixed paper texture on land, almost none on the sea; no animated grain
    sea = (np.abs(rgb - np.array(SEA, np.float32) / 255).max(-1) < 0.02).astype(np.float32)
    rgb *= (1 + PAPER * (1 - 0.8 * sea))[..., None]
    rgb *= VIG[..., None]
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))


out = os.path.expanduser(A.out)
if A.still:
    os.makedirs(out, exist_ok=True)
    for fr in [int(x) for x in A.still.split(",")]:
        frame(fr).save(os.path.join(out, f"flight_{fr:04d}.png"))
    print("stills in", out)
else:
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(A.fps), "-i", "-",
                           "-c:v", "h264_videotoolbox", "-profile:v", "high", "-b:v", "40M", "-pix_fmt", "yuv420p",
                           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", out],
                          stdin=subprocess.PIPE)
    import multiprocessing as mp
    # frames are independent: render on all cores, write to ffmpeg in order
    with mp.get_context("fork").Pool(max(1, os.cpu_count() - 1)) as pool:
        for im in pool.imap(frame, range(1, FR + 1), chunksize=2):
            ff.stdin.write(im.tobytes())
    ff.stdin.close(); ff.wait()
    print("saved", out)
