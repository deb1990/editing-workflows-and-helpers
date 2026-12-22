#!/usr/bin/env python3
"""List the clips on a Final Cut Pro timeline, grouped by camera, and the camera LUT that covers each one.

Read-only: it copies the library's databases to a temp folder and reads the copies.
Final Cut can stay open; nothing in the library is changed.

  python3 timeline_clips.py ~/Movies/Morocco.fcpbundle "Morocco 1" --luts ~/Desktop/Morocco/LUTs
  python3 timeline_clips.py LIB PROJECT --luts DIR --json clips.json   # also save everything as JSON

Camera is guessed from the clip name (edit CAMERAS below, or pass --cam PREFIX=Name).
"""
import argparse, glob, json, os, plistlib, re, shutil, sqlite3, string, tempfile
from plistlib import UID
import numpy as np

CAMERAS = [('IMG_', 'iPhone'), ('GX', 'GoPro'), ('GH', 'GoPro'), ('GOPR', 'GoPro'), ('C0', 'Sony'),
           ('VID_', 'Insta360'), ('LRV_', 'Insta360'), ('DJI', 'DJI')]


def camera(name):
    for p, c in CAMERAS:
        if name.startswith(p):
            return c
    return 'other'


# ---------- Core Data / NSKeyedArchiver ----------
def unarchive(b):
    if not b:
        return {}
    p = plistlib.loads(b)
    o = p['$objects']

    def r(x, n=0):
        if isinstance(x, UID):
            x = o[x.data]
        if n > 8:
            return None
        if isinstance(x, dict):
            if 'NS.keys' in x:
                return {str(r(k, n + 1)): r(v, n + 1) for k, v in zip(x['NS.keys'], x['NS.objects'])}
            if 'NS.objects' in x:
                return [r(v, n + 1) for v in x['NS.objects']]
            if 'NS.time' in x:
                return x['NS.time']
            return None
        return x
    return r(next(iter(p['$top'].values())))


def secs(s):
    a, b = s.split('/')
    return float(a) / float(b)


def rng(s):
    return [secs(x) for x in re.findall(r'-?[\d.]+/\d+', s or '')]


# ---------- embedded LUT data (Custom LUT effect) ----------
_AL = '*-' + string.digits + string.ascii_uppercase + string.ascii_lowercase
_M = {c: i for i, c in enumerate(_AL)}


def decode_ozdata(s):
    """Final Cut's base64 variant (alphabet *-0-9A-Za-z, big-endian 6-bit groups)."""
    s = s.replace('\n', '')
    out = bytearray()
    for i in range(0, len(s) - len(s) % 4, 4):
        q = [_M[c] for c in s[i:i + 4]]
        out += (q[0] << 18 | q[1] << 12 | q[2] << 6 | q[3]).to_bytes(3, 'big')
    return bytes(out)


def embedded_lut(md_blob):
    """Float32 RGB rows of the LUT stored in a Custom LUT parameter value, or None."""
    p = plistlib.loads(md_blob)
    x = next((o for o in p['$objects'] if isinstance(o, bytes)), b'').decode(errors='ignore')
    m = re.search(r'<dataValue>(.*?)</dataValue>', x, re.S)
    if not m or 'name="LUT"' not in x:
        return None
    raw = decode_ozdata(m[1])
    n = int.from_bytes(raw[4:8], 'big')
    outer = plistlib.loads(raw[9:9 + n])
    inner = plistlib.loads(outer['$objects'][1])
    return np.frombuffer(inner['$objects'][1], np.float32).reshape(-1, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('library')
    ap.add_argument('project')
    ap.add_argument('--luts', help='folder of .cube files to identify the LUTs used by adjustment layers')
    ap.add_argument('--camera-lane', type=int, default=2, help='lane of the camera adjustment layers (default 2)')
    ap.add_argument('--clip-lane', type=int, default=1, help='lane the video clips sit on (default 1)')
    ap.add_argument('--cam', action='append', default=[], help='extra name prefix mapping, e.g. A7S=Sony')
    ap.add_argument('--json')
    a = ap.parse_args()
    for m in a.cam:
        p, c = m.split('=')
        CAMERAS.insert(0, (p, c))

    lib = os.path.expanduser(a.library)
    hits = glob.glob(os.path.join(glob.escape(lib), '*', glob.escape(a.project), 'CurrentVersion.fcpevent'))
    if not hits:
        raise SystemExit(f'project "{a.project}" not found in {lib}')
    proj_db = hits[0]
    event_dir = os.path.dirname(os.path.dirname(proj_db))
    tmp = tempfile.mkdtemp()
    shutil.copy(proj_db, tmp + '/p.db')
    shutil.copy(os.path.join(event_dir, 'CurrentVersion.fcpevent'), tmp + '/e.db')
    d = sqlite3.connect(tmp + '/p.db')

    C = {}
    for pk, t, n, i, b in d.execute(
            "select c.Z_PK,c.ZTYPE,c.ZNAME,c.ZIDENTIFIER,m.ZDICTIONARYDATA from ZCOLLECTION c "
            "left join ZCOLLECTIONMD m on m.Z_PK=c.ZMETADATA where c.ZTYPE!='FFMotionEffectValue'"):
        C[pk] = (t, n, i, unarchive(b) or {})
    K, PAR = {}, {}
    for p_, c_ in d.execute('select Z_3PARENTCOLLECTIONS,Z_3CHILDCOLLECTIONS from Z_3CHILDCOLLECTIONS'):
        K.setdefault(p_, []).append(c_)
        PAR.setdefault(c_, []).append(p_)

    def kids(pk):
        o = C[pk][3].get('$order') if isinstance(C[pk][3], dict) else None
        ks = [k for k in K.get(pk, []) if k in C]
        if o:
            ks.sort(key=lambda k: o.index(C[k][2]) if C[k][2] in o else 999)
        return ks

    root = next(k for k in C if C[k][0] == 'FFAnchoredCollection' and C[k][3].get('isProject'))
    cont = next(k for k in K[root] if k in C and C[k][1] == 'containedItems')
    spine = kids(cont)

    items = []

    def walk(item, base):
        g = rng(C[item][3]['clippedRange'])
        for s in K.get(item, []):
            if s not in C or C[s][1] != 'anchoredItems':
                continue
            for k in K.get(s, []):
                t, _, _, m = C.get(k, (None,) * 4)
                if t not in ('FFAnchoredCollection', 'FFAnchoredGeneratorComponent') or 'clippedRange' not in m:
                    continue
                an, c = rng(m['anchorPair']), rng(m['clippedRange'])
                start = base + an[1] - g[0] - (an[0] - c[0])
                us = (rng(m.get('unclippedStart') or '0/1') or [0])[0]
                name = m.get('displayName') or ''
                # GoPro media time runs at 1000/1001 of the collection time
                src = c[0] - us * 1000 / 1001 if camera(name) == 'GoPro' else c[0] - us
                refs, seen, q = set(), set(), list(K.get(k, []))
                while q:
                    y = q.pop()
                    if y in seen or y not in C:
                        continue
                    seen.add(y)
                    if C[y][0] == 'FFAssetRef':
                        refs.add(C[y][3].get('mediaIdentifier'))
                    if C[y][1] != 'anchoredItems':
                        q += K.get(y, [])
                items.append(dict(pk=k, type=t, name=name, lane=m.get('anchoredLane', 0),
                                  start=start, dur=c[1], src=src, refs=list(refs)))
                if t == 'FFAnchoredCollection':
                    walk(k, start)

    b = 0
    for s in spine:
        walk(s, b)
        b += rng(C[s][3]['clippedRange'])[1]

    # media paths
    rep = {}
    for (bl,) in sqlite3.connect(tmp + '/e.db').execute(
            "select m.ZDICTIONARYDATA from ZCOLLECTION c join ZCOLLECTIONMD m on m.Z_PK=c.ZMETADATA where c.ZTYPE='FFMediaRep'"):
        m = unarchive(bl)
        if m.get('projectRelativePath'):
            rep.setdefault(m.get('md5Seed'), os.path.realpath(event_dir + '/' + m['projectRelativePath']))

    # LUT per adjustment layer
    files = {}
    if a.luts:
        for f in glob.glob(os.path.join(os.path.expanduser(a.luts), '**', '*.cube'), recursive=True):
            rows = [l.split() for l in open(f) if l[:1].isdigit() or l[:1] in '-.']
            files[os.path.relpath(f, os.path.expanduser(a.luts))] = np.array(rows, np.float32)
    layer_lut = {}
    for pk, bl in d.execute("select c.Z_PK,m.ZDICTIONARYDATA from ZCOLLECTION c join ZCOLLECTIONMD m on m.Z_PK=c.ZMETADATA "
                            "where c.ZTYPE='FFMotionEffectValue' and instr(m.ZDICTIONARYDATA,'LUT')>0"):
        try:
            lut = embedded_lut(bl)
        except Exception:
            lut = None
        if lut is None:
            continue
        name = next((f for f, v in files.items() if v.shape == lut.shape and np.abs(v - lut).max() < 1e-5),
                    f'unknown {round(len(lut) ** (1 / 3))}-point LUT')
        c = pk
        for _ in range(8):
            c = PAR.get(c, [None])[0]
            if c is None or (c in C and C[c][0] == 'FFAnchoredGeneratorComponent'):
                break
        if c is not None:
            layer_lut[c] = name

    layers = sorted([dict(lane=i['lane'], start=i['start'], end=i['start'] + i['dur'], lut=layer_lut[i['pk']])
                     for i in items if i['pk'] in layer_lut], key=lambda x: (x['lane'], x['start']))
    clips = []
    for i in sorted(items, key=lambda x: x['start']):
        if i['type'] != 'FFAnchoredCollection' or i['lane'] != a.clip_lane or len(i['refs']) != 1:
            continue
        mid = i['start'] + i['dur'] / 2
        cover = [l['lut'] for l in layers if l['lane'] == a.camera_lane and l['start'] <= mid < l['end']]
        clips.append(dict(camera=camera(i['name']), name=i['name'], start=round(i['start'], 2),
                          dur=round(i['dur'], 2), src=round(i['src'], 2), file=rep.get(i['refs'][0]),
                          camera_lut=cover[0] if cover else None))

    mmss = lambda t: f'{int(t // 60)}:{t % 60:05.2f}'
    print('== LUT adjustment layers')
    for l in layers:
        print(f"  lane {l['lane']}  {mmss(l['start'])} - {mmss(l['end'])}  {l['lut']}")
    for cam in sorted({c['camera'] for c in clips}):
        cs = [c for c in clips if c['camera'] == cam]
        print(f'== {cam}: {len(cs)} clips')
        for c in cs:
            print(f"  {mmss(c['start'])}  {c['name']:32} src {c['src']:7.2f}s  dur {c['dur']:5.2f}s  "
                  f"lut {c['camera_lut']}  {c['file']}")
    if a.json:
        json.dump(dict(layers=layers, clips=clips), open(a.json, 'w'), indent=1)
        print('saved', a.json)
    shutil.rmtree(tmp)


if __name__ == '__main__':
    main()
