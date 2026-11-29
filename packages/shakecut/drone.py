"""Drone mode for shakecut: work out how the camera flies, and find the push in / push out / orbit parts.

Every 0.2 s, points tracked over 0.6 s are split into camera rotation and camera travel. Wobble is rotation, so it
hardly changes the travel: that is what lets a shaky orbit still be recognised as an orbit.
"""

import cv2
import numpy as np

ANALYSIS = 1                      # bump when the measurements change, so old cached results aren't used
HOP, SPAN = 0.2, 3                # a measurement every HOP s, each over 2 * SPAN tracking steps of HOP / 2 s
FOCALS = (0.55, 0.61, 0.667, 0.73, 0.8, 0.97, 1.35, 1.95)   # focal length / long side (24 mm equivalent = 0.667)
PITCHES = np.radians(np.arange(0, 91, 15))
KINDS = ("other", "push in", "push out", "orbit right", "orbit left")


def sphere(n):
    i = np.arange(n) + 0.5
    z, a = 1 - 2 * i / n, np.pi * (1 + 5 ** 0.5) * i
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(a), r * np.sin(a), z], 1)


DIRS = sphere(400)


class Tracker:
    """Feeds on every decoded frame; keeps point tracks spanning 0.6 s (start, middle, end)."""

    def __init__(self, t, features):
        fps = (len(t) - 1) / (t[-1] - t[0])
        self.every = max(1, round(fps * HOP / 2))
        self.t, self.features, self.n, self.prev = t, features, 0, None
        self.sets, self.out, self.step = [], [], 0

    def add(self, g):
        k, self.n = self.n, self.n + 1
        if k % self.every or k >= len(self.t):
            return
        live = []
        for start, path in self.sets:
            p = path[-1]
            n, st, _ = cv2.calcOpticalFlowPyrLK(self.prev, g, p[:, None], None, winSize=(21, 21), maxLevel=4)
            b, st2, _ = cv2.calcOpticalFlowPyrLK(g, self.prev, n, None, winSize=(21, 21), maxLevel=4)
            ok = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm(p - b[:, 0], axis=1) < 0.7)
            path = [q[ok] for q in path] + [n[ok, 0]]
            if len(path) == 2 * SPAN + 1:
                c = np.array([g.shape[1] / 2, g.shape[0] / 2], np.float32)
                mid = self.t[k - SPAN * self.every]
                dt = self.t[k] - self.t[k - 2 * SPAN * self.every]
                self.out.append((mid, dt, path[SPAN] - c, path[-1] - path[0]))
            elif ok.sum() >= 30:
                live.append((start, path))
            else:
                self.lose(start)
        if self.step % 2 == 0:
            p = self.features(g).reshape(-1, 2)
            if len(p) >= 30:
                live.append((k, [p]))
            else:
                self.lose(k)
        self.sets, self.prev, self.step = live, g, self.step + 1

    def lose(self, start):
        """Record a measurement without points, so a gap in tracking isn't mistaken for its neighbours."""
        a, b = start + SPAN * self.every, start + 2 * SPAN * self.every
        if b < len(self.t):
            none = np.empty((0, 2), np.float32)
            self.out.append((self.t[a], self.t[b] - self.t[start], none, none))

    def result(self):
        """Padded arrays, so they can be cached."""
        m = 450
        self.out.sort(key=lambda o: o[0])
        t = np.array([o[0] for o in self.out], float)
        dt = np.array([o[1] for o in self.out], float)
        pts = np.full((len(t), m, 4), np.nan, np.float32)
        for i, (_, _, p, f) in enumerate(self.out):
            n = min(len(p), m)
            pts[i, :n, :2], pts[i, :n, 2:] = p[:n], f[:n]
        return dict(t=t, dt=dt, pts=pts)


def rot_basis(x, y):
    """Image motion caused by unit rotation about each camera axis: (N, 2, 3)."""
    return np.stack([np.stack([x * y, -(1 + x * x), y], 1), np.stack([1 + y * y, -x * y, -x], 1)], 1)


def rotation_only(X, F, sig):
    B = rot_basis(X[:, 0], X[:, 1])
    w = np.ones(len(X))
    for _ in range(5):
        A = (B * w[:, None, None]).reshape(-1, 3)
        om = np.linalg.lstsq(A, (F * w[:, None]).ravel(), rcond=None)[0]
        r = np.linalg.norm(F - B @ om, axis=1)
        w = 1 / np.sqrt(1 + (r / (2 * sig)) ** 2)
    return om, float(np.minimum((r / sig) ** 2, 9).mean())


def travel(X, F, sig, dirs, pitch):
    """Best rotation for each travel direction, for one camera tilt. -> cost (D,), rotation (D, 3)"""
    B = rot_basis(X[:, 0], X[:, 1])                                   # N 2 3
    d = np.stack([-dirs[:, :1] + X[:, 0] * dirs[:, 2:], -dirs[:, 1:2] + X[:, 1] * dirs[:, 2:]], 2)   # D N 2
    u = d / (np.linalg.norm(d, axis=2, keepdims=True) + 1e-9)
    nrm = np.stack([-u[..., 1], u[..., 0]], 2)                        # perpendicular to the travel motion
    A = nrm[..., :1] * B[None, :, 0] + nrm[..., 1:] * B[None, :, 1]   # D N 3
    b = (nrm * F).sum(2)
    # a gimbal pans and tilts but doesn't roll: rotation about the remaining axis is unlikely
    off = np.array([0, -np.sin(pitch), np.cos(pitch)])
    prior = np.outer(off, off) / np.radians(0.6) ** 2 * sig ** 2 + np.eye(3) * 1e-6
    w = np.ones(b.shape)
    for _ in range(3):
        Aw = A * w[..., None]
        om = np.linalg.solve(np.swapaxes(Aw, 1, 2) @ A + prior, np.swapaxes(Aw, 1, 2) @ b[..., None])[..., 0]
        r = F - np.einsum("nij,dj->dni", B, om)
        along = np.maximum((r * u).sum(2), 0)                         # things can't be behind the camera
        e = np.linalg.norm(r - along[..., None] * u, axis=2)
        w = 1 / (1 + (e / (2 * sig)) ** 2)
    cost = np.minimum((e / sig) ** 2, 9).mean(1) + ((om @ off) / np.radians(0.6)) ** 2 / len(X)
    return cost, om


def subset(pts, focal, limit):
    p = pts[~np.isnan(pts[:, 0])] / focal
    return p[np.linspace(0, len(p) - 1, min(limit, len(p))).astype(int)] if len(p) else p


def best_focal(d, side):
    """Turning on the spot shows the focal length; use the one that explains such turns best, else 24 mm equivalent."""
    amount = np.array([np.nanmedian(np.abs(p[:, 2])) if (~np.isnan(p[:, 0])).sum() >= 40 else 0 for p in d["pts"]])
    costs = []
    for i in np.argsort(-amount)[:40]:
        if amount[i] < 8:
            break
        c = []
        for f in FOCALS:
            p = subset(d["pts"][i], f * side, 150)
            c.append(rotation_only(p[:, :2], p[:, 2:], 0.5 / (f * side))[1])
        if min(c) < 1:                # no travel in this window
            costs.append(c)
    if len(costs) < 4:
        return 0.667
    tot = np.mean(costs, 0)
    k = int(np.argmin(tot))
    return FOCALS[k] if tot[k] < tot[FOCALS.index(0.667)] * 0.8 - 0.02 else 0.667


def measure(d, side):
    """Per window: yaw (deg/s), travel direction, travel (nearer part) and turn, confidence."""
    n = len(d["t"])
    focal = best_focal(d, side)
    f = focal * side
    # tolerance: loose for the coarse search (near ground moves far, and tried directions are some way apart), then tighter
    size = np.array([np.nanpercentile(np.abs(p[:, 2:]).max(1), 75) if (~np.isnan(p[:, 0])).any() else 0 for p in d["pts"]])
    fine, coarse = np.maximum(0.5, 0.015 * size) / f, np.maximum(0.5, 0.08 * size) / f
    cost = np.full((n, len(PITCHES)), np.nan)
    for i in range(n):
        p = subset(d["pts"][i], f, 120)
        if len(p) >= 40:
            cost[i] = [travel(p[:, :2], p[:, 2:], coarse[i], DIRS, a)[0].min() for a in PITCHES]
    out = np.full((n, 9), np.nan)
    for i in range(n):
        p = subset(d["pts"][i], f, 250)
        if len(p) < 40:
            continue
        X, F = p[:, :2], p[:, 2:]
        near = np.nanmean(cost[max(0, i - 10):i + 11], axis=0)        # tilt changes slowly: decide over about 4 s
        pitch = PITCHES[int(np.argmin(near))]
        _, c0 = rotation_only(X, F, fine[i])
        c, om = travel(X, F, coarse[i], DIRS, pitch)
        starts = []                                                   # a few different directions to refine
        for k in np.argsort(c):
            if all(DIRS[k] @ DIRS[j] < 0.9 for j in starts):
                starts.append(k)
            if len(starts) == 3:
                break
        best = None
        for j in starts:
            t, rng = DIRS[j], np.random.default_rng(1)
            for spread, share in ((0.1, 0.5), (0.04, 0.2), (0.015, 0)):   # refine the direction
                dirs = np.vstack([t, t + rng.normal(0, spread, (40, 3))])
                dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
                c, om = travel(X, F, fine[i] + share * (coarse[i] - fine[i]), dirs, pitch)
                k = int(np.argmin(c))
                t = dirs[k]
            if best is None or c[k] < best[0]:
                best = (c[k], t, om[k])
        cbest, t, w = best
        yaw = w @ [0, np.cos(pitch), np.sin(pitch)]
        r = F - rot_basis(X[:, 0], X[:, 1]) @ w
        dd = np.stack([-t[0] + X[:, 0] * t[2], -t[1] + X[:, 1] * t[2]], 1)
        rho = np.maximum((r * dd).sum(1) / ((dd ** 2).sum(1) + 1e-3), 0)   # inverse depth x speed
        mid = np.abs(X[:, 0]) < 0.35
        q = np.percentile(rho[mid] if mid.sum() > 10 else rho, 75)    # the nearer part: the rest may be far scenery
        dt = d["dt"][i]
        out[i] = (np.degrees(yaw) / dt, *t, q / dt, w[1] / dt, c0, cbest, np.median(np.linalg.norm(F, axis=1)) * f / dt)
    return out, focal, f


def ramp(x, a, b):
    return np.clip((x - a) / (b - a), 0, 1)


def steady(x, half):
    """Median over time, ignoring gaps."""
    out = np.empty_like(x)
    for i in range(len(x)):
        s = x[max(0, i - half):i + half + 1]
        out[i] = np.median(s[~np.isnan(s)]) if (~np.isnan(s)).any() else 0
    return out


def classify(m, f):
    """-> index into KINDS per window, reason per window (for 'other')."""
    lost = np.isnan(m[:, 0])
    vec = m[:, 1:4] * m[:, 4:5]                                       # travel speed (per unit of scene depth)
    gain = np.where(lost, 0, m[:, 6] - m[:, 7])                       # how much travel explains beyond rotation

    def features(half):
        v = np.stack([steady(vec[:, c], half) for c in range(3)], 1)
        sp = np.linalg.norm(v, axis=1) + 1e-9
        return v / sp[:, None], sp, steady(m[:, 0], half), steady(m[:, 5], half)

    real = ramp(steady(gain, 2), 0.1, 0.5)
    # push: forward or backward (with some climb), hardly any turning
    t, sp, yaw, _ = features(2)
    moving = ramp(sp * f, 2.5, 5)                                     # px/s at 640 px, for the nearer part of the picture
    still = 1 - ramp(np.abs(yaw), 2.5, 5)
    straight = 1 - ramp(np.abs(t[:, 0]), 0.3, 0.5)
    base = real * moving * still * straight
    pin, pout = base * ramp(t[:, 2], 0.35, 0.55), base * ramp(-t[:, 2], 0.35, 0.55)
    # orbit: sideways, turning the other way to keep the subject in frame; judged over longer, so wobble averages out
    t2, sp2, yaw2, wy2 = features(5)
    moving2 = ramp(sp2 * f, 2.5, 5)
    ratio = -wy2 / (sp2 * t2[:, 0] + 1e-9)                            # 1 = subject held exactly in place
    held = ramp(ratio, 0.2, 0.4) * (1 - ramp(ratio, 3, 5))
    orb = real * moving2 * held * ramp(np.abs(t2[:, 0]), 0.45, 0.65)
    right, left = orb * (t2[:, 0] > 0), orb * (t2[:, 0] < 0)

    s = np.stack([pin, pout, right, left], 1)
    s[lost] = 0
    s = np.concatenate([1 - s.max(1, keepdims=True), s], 1)
    ll = np.log(s + 0.04)
    ll[lost] *= 0.5
    # best sequence, where changing move costs something: short doubts inside one move don't split it
    switch, n, K = 6.0, len(ll), len(KINDS)
    score, back = ll[0].copy(), np.zeros((n, K), int)
    for i in range(1, n):
        best = int(np.argmax(score))
        back[i] = np.where(score >= score[best] - switch, np.arange(K), best)
        score = np.maximum(score, score[best] - switch) + ll[i]
    seq = np.zeros(n, int)
    seq[-1] = int(np.argmax(score))
    for i in range(n - 1, 0, -1):
        seq[i - 1] = back[i, seq[i]]

    why = []
    for i in range(n):
        if lost[i]:
            why.append("can't be tracked")
        elif m[i, 8] < 4:
            why.append("hovering")
        elif real[i] * moving[i] < 0.5:
            why.append("turning on the spot" if abs(yaw[i]) > 2.5 else "barely moving")
        elif abs(t[i, 0]) > 0.5 and abs(yaw[i]) < 2.5:
            why.append("sideways")
        elif abs(yaw[i]) > 2.5:
            why.append("turning / changing direction")
        elif abs(t[i, 1]) > 0.8:
            why.append("up or down")
        else:
            why.append("unclear")
    return seq, why


def segments(d, side, end):
    """-> [(start, end, kind, reason)] covering the whole clip, or None."""
    if len(d["t"]) < 5:
        return None
    m, _, f = measure(d, side)
    if np.isnan(m[:, 0]).mean() > 0.5:
        return None
    seq, why = classify(m, f)
    speed = steady(m[:, 4], 2)
    edges = np.r_[0, (d["t"][1:] + d["t"][:-1]) / 2, end]
    out, i = [], 0
    while i < len(seq):
        j = i
        while j < len(seq) and seq[j] == seq[i]:
            j += 1
        part = why[i:j]
        if seq[i] == 0:
            out.append((edges[i], edges[j], "other", max(sorted(set(part)), key=part.count)))
        else:
            # a real shot holds its speed; a quick reposition only speeds up and slows down
            x = speed[i:j]
            usual = np.median(x)
            if ((x > 0.5 * usual) & (x < 1.7 * usual)).mean() < 0.5:
                out.append((edges[i], edges[j], "other", "repositioning: speed never settles"))
            else:
                going = np.flatnonzero(x > 0.25 * usual)
                a, b = i + going[0], i + going[-1] + 1
                if a > i:
                    out.append((edges[i], edges[a], "other", "starting"))
                out.append((edges[a], edges[b], KINDS[seq[i]], ""))
                if b < j:
                    out.append((edges[b], edges[j], "other", "stopping"))
        i = j
    return out
