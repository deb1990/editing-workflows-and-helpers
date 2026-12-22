#!/usr/bin/env python3
"""Road-trip route map in the same flat style as flight_map.py: starts wide (where the
flight clip ends), eases in to frame every stop with the neighbouring countries,
then a solid line draws along the roads, each stop popping in with a name tag.

    python3 road_map.py --config morocco.json --data ~/Desktop/Morocco/map_anim \
        --out ~/Desktop/Morocco/map_anim/Morocco_route_4K.mov [--still 1,150,300]

Config: the route list of morocco.json ([lat, lon] waypoints, [lat, lon, NAME, side] stops)
plus a "road_map" block (see morocco.json).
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

CFG = json.load(open(os.path.expanduser(A.config)))
C = CFG["road_map"]
D = os.path.expanduser(A.data)
W, H = A.width, A.height
U = W / 3840
SS = 2
FR = int(round(C.get("seconds", 10) * A.fps))

SEA = (27, 37, 54); LAND = (221, 201, 165); BORDER = (150, 132, 104)
FILL = (166, 60, 48); DOT = (134, 44, 35); INK = (38, 33, 29); RED = (200, 40, 36)
LINE = (242, 234, 216)
FB = os.path.join(D, "fonts/IBMPlexMono-Bold.ttf"); FM = os.path.join(D, "fonts/IBMPlexMono-Medium.ttf")
R_ = 6371.0


def merc(lat, lon):
    return np.array([R_ * math.radians(lon), -R_ * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))])


route = CFG["route"]
RP = np.array([merc(p[0], p[1]) for p in route])
lats = [p[0] for p in route]; lons = [p[1] for p in route]
lat_lo, lat_hi, lon_lo, lon_hi = min(lats) - 15, max(lats) + 15, min(lons) - 25, max(lons) + 25

# ---------- countries ----------
gj = json.load(open(os.path.join(D, "ne10_countries.geojson")))
LANDS, HIGH, AUTO = [], [], []
skip = set(C.get("label_skip", [])) | {C["highlight"]}
over = C.get("label_overrides", {})
for ft in gj["features"]:
    pr = ft["properties"]
    if pr.get("LABELRANK", 9) <= C.get("label_rank", 4) and pr["ADMIN"] not in skip:
        o = over.get(pr["ADMIN"], [pr["LABEL_Y"], pr["LABEL_X"]])
        if lat_lo < o[0] < lat_hi and lon_lo < o[1] < lon_hi:
            AUTO.append((pr["NAME"].upper(), o[0], o[1], o[2] if len(o) > 2 else 54))
    g = ft["geometry"]
    if not g: continue
    for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
        ring = np.array(poly[0])
        if ring[:, 0].max() < lon_lo or ring[:, 0].min() > lon_hi or ring[:, 1].max() < lat_lo or ring[:, 1].min() > lat_hi:
            continue
        lat = np.clip(ring[:, 1], -85, 85)
        xy = np.stack([R_ * np.radians(ring[:, 0]), -R_ * np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))], 1)
        (HIGH if pr.get("ADMIN") == C["highlight"] else LANDS).append(xy)


# ---------- route: smooth spline through waypoints ----------
def catmull(P, per=40):
    out, idx = [], []
    Q = np.vstack([P[0], P, P[-1]])
    for i in range(len(P) - 1):
        p0, p1, p2, p3 = Q[i:i + 4]
        idx.append(len(out))
        for t in np.linspace(0, 1, per, endpoint=False):
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    idx.append(len(out)); out.append(P[-1])
    return np.array(out), idx


PATH, pidx = catmull(RP)
S = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(PATH, axis=0), axis=1))]); TOT = S[-1]
STOPS = [(i, p[2], p[3] if len(p) > 3 else "right") for i, p in enumerate(route) if len(p) > 2]
STOP_S = [S[pidx[i]] for i, _, _ in STOPS]


def at(s):
    i = min(max(int(np.searchsorted(S, s)), 1), len(S) - 1)
    u = (s - S[i - 1]) / max(S[i] - S[i - 1], 1e-9)
    return PATH[i - 1] * (1 - u) + PATH[i] * u


# ---------- timing ----------
def ease(x):
    x = min(max(x, 0), 1); return x * x * (3 - 2 * x)


def ease_io(x):
    x = min(max(x, 0), 1); return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


f_zoom0, f_zoom1 = int(A.fps * 0.3), int(A.fps * 2.0)
f_go, f_end = int(A.fps * 1.6), int(A.fps * 8.5)


def head_s(fr):
    return TOT * ease((fr - f_go) / (f_end - f_go))


def arrive(k):
    s = STOP_S[k]
    if s <= 0: return f_go
    lo, hi = f_go, f_end
    for _ in range(40):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if head_s(m) < s else (lo, m)
    return hi


ARR = [arrive(k) for k in range(len(STOPS))]

# camera: start = flight end framing, end = route bbox with margin
sc = C["start_center"]; C0 = merc(sc["lat"], sc["lon"]); W0 = C["start_width_km"]
lo_, hi_ = RP.min(0), RP.max(0)
C1 = (lo_ + hi_) / 2 + np.array(C.get("fit_offset_km", [0, 0]))
W1 = max(hi_[0] - lo_[0], (hi_[1] - lo_[1]) * 16 / 9) * C.get("fit_margin", 1.6)


def camera(fr):
    e = ease_io((fr - f_zoom0) / (f_zoom1 - f_zoom0))
    c = C0 * (1 - e) + C1 * e
    w = math.exp(math.log(W0) * (1 - e) + math.log(W1) * e)
    w *= 1 - 0.03 * ease((fr - f_zoom1) / (FR - f_zoom1))      # very slow push-in
    return c, w


# ---------- static layers ----------
rng = np.random.default_rng(3)


def noise(scale, amp):
    n = rng.standard_normal((H // scale + 2, W // scale + 2)).astype(np.float32)
    return np.asarray(Image.fromarray(n).resize((W, H), Image.BICUBIC), np.float32) * amp


PAPER = noise(2, 0.012) + noise(60, 0.010) + noise(300, 0.012)
yy, xx = np.mgrid[0:H, 0:W]
VIG = 1 - 0.45 * ((xx / W - 0.5) ** 2 * 1.2 + (yy / H - 0.5) ** 2 * 1.6)
del yy, xx
dots = Image.new("RGB", (W * SS, H * SS), FILL); dd = ImageDraw.Draw(dots)
sp, rd = 16 * U * SS, 3.4 * U * SS
for j in range(int(H * SS / sp) + 2):
    for i in range(int(W * SS / sp) + 2):
        x0 = i * sp + (sp / 2 if j % 2 else 0); y0 = j * sp
        dd.ellipse((x0 - rd, y0 - rd, x0 + rd, y0 + rd), fill=DOT)
# car icon: top-down, nose along +x, cream with ink outline (same language as the plane glyph)
def car_icon(length, Q=4):
    L = int(length*Q); Wd = int(L*0.47); pad = int(L*0.12)
    im = Image.new("RGBA", (L+2*pad, Wd+2*pad), (0,0,0,0)); d = ImageDraw.Draw(im)
    ox, oy = pad, pad; s = max(2, int(L*0.035))
    # mirrors
    for yy in (oy-int(L*0.06), oy+Wd-int(L*0.01)):
        d.rounded_rectangle((ox+int(L*0.55), yy, ox+int(L*0.63), yy+int(L*0.07)), radius=int(L*0.025), fill=LINE, outline=INK, width=s//2+1)
    # body: boxy with rounded corners, nose slightly rounder than tail
    d.rounded_rectangle((ox, oy, ox+L, oy+Wd), radius=int(Wd*0.30), fill=LINE, outline=INK, width=s)
    # windscreen (front, +x), roof, rear window
    d.polygon([(ox+L*0.44, oy+Wd*0.20), (ox+L*0.63, oy+Wd*0.09), (ox+L*0.63, oy+Wd*0.91), (ox+L*0.44, oy+Wd*0.80)], fill=INK)
    d.polygon([(ox+L*0.14, oy+Wd*0.12), (ox+L*0.24, oy+Wd*0.20), (ox+L*0.24, oy+Wd*0.80), (ox+L*0.14, oy+Wd*0.88)], fill=INK)
    # side windows
    d.line([(ox+L*0.25, oy+Wd*0.12), (ox+L*0.43, oy+Wd*0.12)], fill=INK, width=max(2, int(Wd*0.07)))
    d.line([(ox+L*0.25, oy+Wd*0.88), (ox+L*0.43, oy+Wd*0.88)], fill=INK, width=max(2, int(Wd*0.07)))
    # bonnet crease
    d.line([(ox+L*0.70, oy+Wd*0.30), (ox+L*0.93, oy+Wd*0.36)], fill=INK, width=max(1, s//3))
    d.line([(ox+L*0.70, oy+Wd*0.70), (ox+L*0.93, oy+Wd*0.64)], fill=INK, width=max(1, s//3))
    return im.resize((im.width//Q, im.height//Q), Image.LANCZOS)


CAR = car_icon(120 * U * SS)
fB = lambda s: ImageFont.truetype(FB, int(s * U * SS))
fM = lambda s: ImageFont.truetype(FM, int(s * U * SS))


def spaced(d, xy, text, font, fill, track, anchor="mm"):
    widths = [font.getlength(ch) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x, y = xy
    if anchor == "mm": x -= total / 2
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=font, fill=fill, anchor="lm"); x += w_ + track
    return total


def tag(od, x, y, side, name, al):
    """dark name tag next to a stop dot."""
    fnt, trk = fM(56), 5 * U * SS
    tw = sum(fnt.getlength(ch) for ch in name) + trk * (len(name) - 1)
    px, py = 22 * U * SS, 16 * U * SS
    th = fnt.size * 0.75
    bw_, bh_ = tw + 2 * px, th + 2 * py
    off = 34 * U * SS
    if side == "left": x0, y0 = x - off - bw_, y - bh_ / 2
    elif side == "above": x0, y0 = x - bw_ / 2, y - off - bh_
    elif side == "below": x0, y0 = x - bw_ / 2, y + off
    else: x0, y0 = x + off, y - bh_ / 2
    od.rectangle((x0 + 8 * U * SS, y0 + 10 * U * SS, x0 + bw_ + 8 * U * SS, y0 + bh_ + 10 * U * SS), fill=(0, 0, 0, int(al * 0.35)))
    od.rectangle((x0, y0, x0 + bw_, y0 + bh_), fill=(36, 33, 31, int(al * 0.92)))
    spaced(od, (x0 + px, y0 + bh_ / 2), name, fnt, LINE + (al,), trk, anchor="lm")


CAR_AT, FACE = [], [0.0]


def frame(fr):
    c, wkm = camera(fr)
    k = W * SS / wkm

    def scr(P):
        return (np.asarray(P) - c) * k + np.array([W * SS / 2, H * SS / 2])

    img = Image.new("RGB", (W * SS, H * SS), SEA); d = ImageDraw.Draw(img)
    bw = max(1, int(3 * U * SS))
    for xy in LANDS:
        q = scr(xy)
        if q[:, 0].max() < 0 or q[:, 0].min() > W * SS or q[:, 1].max() < 0 or q[:, 1].min() > H * SS: continue
        d.polygon([tuple(p) for p in q], fill=LAND, outline=BORDER, width=bw)
    hm = Image.new("L", img.size, 0); hd = ImageDraw.Draw(hm)
    for xy in HIGH:
        hd.polygon([tuple(p) for p in scr(xy)], fill=255)
    img.paste(dots, (0, 0), hm)
    for xy in HIGH:
        q = scr(xy)
        d.line([tuple(p) for p in q] + [tuple(q[0])], fill=INK, width=max(1, int(4 * U * SS)), joint="curve")

    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    for nm, la_, lo2, sz in AUTO:
        x, y = scr(merc(la_, lo2))
        if -400 < x < W * SS + 400 and -200 < y < H * SS + 200:
            on_sea = 0 <= x < W * SS and 0 <= y < H * SS and img.getpixel((int(x), int(y))) == SEA
            spaced(od, (x, y), nm, fB(sz), (LINE if on_sea else INK) + (130,), sz / 6 * U * SS)
    for lab in C.get("country_labels", []):
        x, y = scr(merc(lab["lat"], lab["lon"]))
        spaced(od, (x, y), lab["text"], fB(lab.get("size", 84)), INK + (235,), 12 * U * SS)

    # route: cream line with ink edge, drawn up to the head
    s = head_s(fr)
    if fr > f_go:
        n = int(np.searchsorted(S, s))
        pts = [tuple(p) for p in scr(np.vstack([PATH[:n], at(s)]))]
        if len(pts) > 1:
            od.line(pts, fill=INK + (255,), width=int(13 * U * SS), joint="curve")
            od.line(pts, fill=LINE + (255,), width=int(7 * U * SS), joint="curve")
        if fr < f_end + 8:
            CAR_AT.append((pts[-1], fr))
    # stops
    for kk, (i, name, side) in enumerate(STOPS):
        show = ARR[kk] - 2 if kk else -20          # first stop already shown (continues from the flight clip)
        if fr < show: continue
        if kk == 0 and fr >= f_end - 2 and TOT - STOP_S[-1] > 1:
            show = f_end - 2                         # loop closes: Marrakesh pops again
        x_ = (fr - show) / 8
        pop = 1 if x_ >= 1 else 1 + 2.7 * (x_ - 1) ** 3 + 1.7 * (x_ - 1) ** 2
        x, y = scr(RP[i])
        r = 12 * U * SS * pop
        od.ellipse((x - r * 1.3, y - r * 1.3, x + r * 1.3, y + r * 1.3), fill=INK + (255,))
        od.ellipse((x - r, y - r, x + r, y + r), fill=LINE + (255,))
        od.ellipse((x - r * 0.45, y - r * 0.45, x + r * 0.45, y + r * 0.45), fill=RED + (255,))
        if pop > 0.6:
            tag(od, x, y, side, name, int(255 * min(1, pop)))

    # car sits on top of everything, upright, facing its direction of travel
    for (hx, hy), _ in CAR_AT[-1:]:
        ahead = scr(at(min(s + TOT * 0.004, TOT))); behind = scr(at(max(s - TOT * 0.004, 0)))
        if math.dist(ahead, behind) > 1: FACE[0] = math.atan2(ahead[1] - behind[1], ahead[0] - behind[0])
        car = CAR.rotate(-math.degrees(FACE[0]), resample=Image.BICUBIC, expand=True)
        fade = 1 - ease((fr - f_end) / 8)
        a_ = car.getchannel("A").point(lambda v: int(v * fade)); car = car.copy(); car.putalpha(a_)
        sh = Image.new("RGBA", car.size, (0, 0, 0, 0)); sh.putalpha(a_.point(lambda v: int(v * 0.5)))
        sh = sh.filter(ImageFilter.GaussianBlur(6 * U * SS))
        x0, y0 = int(hx - car.width / 2), int(hy - car.height / 2)
        ov.alpha_composite(sh, (x0 + int(8 * U * SS), y0 + int(12 * U * SS)))
        ov.alpha_composite(car, (x0, y0))
    CAR_AT.clear()
    img = img.convert("RGBA"); img.alpha_composite(ov)
    img = img.convert("RGB").resize((W, H), Image.LANCZOS)
    rgb = np.asarray(img, np.float32) / 255
    sea = (np.abs(rgb - np.array(SEA, np.float32) / 255).max(-1) < 0.02).astype(np.float32)
    rgb *= (1 + PAPER * (1 - 0.8 * sea))[..., None]
    rgb *= VIG[..., None]
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))


if __name__ == "__main__":
    out = os.path.expanduser(A.out)
    if A.still:
        os.makedirs(out, exist_ok=True)
        for fr in [int(x) for x in A.still.split(",")]:
            frame(fr).save(os.path.join(out, f"road_{fr:04d}.png"))
        print("stills in", out)
    else:
        import multiprocessing as mp
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                               "-s", f"{W}x{H}", "-r", str(A.fps), "-i", "-",
                               "-c:v", "h264_videotoolbox", "-profile:v", "high", "-b:v", "40M", "-pix_fmt", "yuv420p",
                               "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", out],
                              stdin=subprocess.PIPE)
        with mp.get_context("fork").Pool(max(1, os.cpu_count() - 1)) as pool:
            for im in pool.imap(frame, range(1, FR + 1), chunksize=2):
                ff.stdin.write(im.tobytes())
        ff.stdin.close(); ff.wait()
        print("saved", out)
