#!/usr/bin/env python3
"""Colour-correct clips in a Final Cut Pro project with Color Adjustments, measured through each clip's camera LUT.

Two steps:
  plan   measure the chosen clips and work out values (read-only, Final Cut can be open)
  apply  write a plan into the project (Final Cut must be closed; backs up the library first, reads back after)

  python3 correct.py plan LIB "PROJECT" --all --out plan.json
  python3 correct.py plan LIB "PROJECT" --from 10:39 --to 15:46 --out plan.json
  python3 correct.py plan LIB "PROJECT" --clip IMG_0239 --clip GX010196 --out plan.json
  python3 correct.py apply plan.json --backups "~/Movies/Morocco Backups"

Each chosen clip ends up with exactly one Color Adjustments, switched on, holding only the new values:
any old Color Adjustments values are reset, extra Color Adjustments are zeroed and switched off, and
Color Wheels are switched off. Other effects (HDR Tools, stabilisation, ...) are left alone.
Edit a value in plan.json before apply to override it.
"""
import argparse, filecmp, hashlib, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from plistlib import UID
import numpy as np

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fcplib import DB, Ar, fcp_closed, find_project, read_timeline, copy_project  # noqa: E402
sys.path.insert(0, os.path.join(HERE, '..', 'camera-luts'))
from lutlib import apply as lut_apply, LUMA  # noqa: E402

PARAMS = ('Exposure', 'Contrast', 'Brightness', 'Highlights', 'Shadows', 'Super Highlights', 'Saturation',
          'Highlights Warmth', 'Highlights Tint', 'Midtones Warmth', 'Midtones Tint', 'Shadows Warmth', 'Shadows Tint')
RX = lambda n: (r'(<parameter name="' + n + r'" id="\d+" factoryID="\d+">\s*<flags>\d+</flags>\s*<curve[^>]*?\bvalue=")'
                r'([-\d.e]+)"')


# ---------------- measuring ----------------
def measure(clip, w=320, h=180):
    fr = []
    for q in (.15, .5, .85):
        r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f"{max(0, clip['src'] + clip['dur'] * q):.3f}", '-i', clip['file'],
                            '-frames:v', '1', '-vf', f'scale={w}:{h}:out_color_matrix=bt709,format=rgb24',
                            '-f', 'rawvideo', '-'], capture_output=True).stdout
        if len(r) == w * h * 3:
            fr.append(np.frombuffer(r, np.uint8).reshape(-1, 3) / 255)
    if not fr:
        return None
    a = np.concatenate(fr)
    if clip['lut_data'] is not None:
        n = round(len(clip['lut_data']) ** (1 / 3))
        a = np.clip(lut_apply(clip['lut_data'].reshape(n, n, n, 3).astype(float), n, a), 0, 1)
    y = a @ LUMA
    mx, mn = a.max(1), a.min(1)
    nu = (mx - mn < .08) & (y > .25) & (y < .9)
    return dict(mean=y.mean() * 100, p1=np.percentile(y, 1) * 100, p95=np.percentile(y, 95) * 100,
                p99=np.percentile(y, 99) * 100, clip=(y > .98).mean() * 100, crush=(y < .02).mean() * 100,
                neutral=nu.mean() * 100, rb=(a[nu, 0] - a[nu, 2]).mean() * 100 if nu.sum() > 300 else 0.0)


def values(m):
    """Rules. Measured after the camera LUT, Rec.709, luma in %."""
    cl = lambda v, a, b: int(max(a, min(b, round(v))))
    v = {}
    night = m['mean'] < 18 and m['p95'] < 55
    high_key = m['neutral'] > 60 and m['mean'] > 40 and m['p99'] < 85      # snow, white walls, overcast sky
    if night:
        v['Exposure'] = 5 if m['mean'] < 8 else 0                           # keep night dark, rescue only black frames
    elif high_key:
        v['Exposure'] = cl((88 - m['p99']) * 0.6, 0, 20)                    # bring the bright end to ~88%, never darken
    else:
        e = cl((42 - m['mean']) * 0.6, -12, 12)                             # pull the average towards ~42%
        if e < 0 and m['p99'] < 90:                                         # nothing near white: don't darken
            e = 0
        v['Exposure'] = e
    if m['clip'] > 1.5:
        v['Highlights'] = -cl(m['clip'] * 6, 0, 40)                         # recover clipped highlights
    if m['crush'] > 5 and not night:
        v['Shadows'] = cl(m['crush'] * 1.5, 0, 20)                          # open crushed shadows
    if m['p1'] > 12:
        v['Contrast'] = cl((m['p1'] - 6) * 0.8, 0, 10)                      # hazy / flat: deepen blacks
    elif m['p1'] < 0.5 and m['p99'] > 97:
        v['Contrast'] = -6                                                  # harsh: soften
    if m['neutral'] > 3 and abs(m['rb']) > 2:
        v['Midtones Warmth'] = cl(-m['rb'] * 1.2, -15, 15)                  # neutralise greys (+ = warmer)
    return {k: x for k, x in v.items() if x}


def mmss(t):
    return f'{int(t // 60)}:{t % 60:05.2f}'


def secs(s):
    if ':' in s:
        m, x = s.split(':')
        return int(m) * 60 + float(x)
    return float(s)


def cmd_plan(a):
    pj, event_dir, tmp = copy_project(a.library, a.project)
    clips = read_timeline(tmp + '/project.db', tmp + '/event.db', event_dir)
    if a.clip:
        clips = [c for c in clips if any(c['name'] == n or c['name'].startswith(n + '_') for n in a.clip)]
    if a.start is not None or a.end is not None:
        lo, hi = secs(a.start or '0'), secs(a.end or '99999')
        clips = [c for c in clips if c['start'] < hi and c['start'] + c['dur'] > lo]
    if not (a.all or a.clip or a.start or a.end):
        raise SystemExit('choose clips: --all, --clip NAME, or --from/--to')
    missing = [c['name'] for c in clips if not c['file'] or not os.path.exists(c['file'])]

    def job(c):
        if c['name'] not in missing:
            c['m'] = measure(c)
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(job, clips))
    plan = []
    for c in clips:
        if not c.get('m'):
            continue
        v = values(c['m'])
        plan.append(dict(pk=c['pk'], id=c['id'], name=c['name'], start=round(c['start'], 2),
                         lut=os.path.basename(c['lut_file']) if c['lut_file'] else
                         ('embedded LUT' if c['lut_data'] is not None else None),
                         measured={k: round(x, 1) for k, x in c['m'].items()}, values=v))
        print(f"{mmss(c['start'])}  {c['name']:28} {str(plan[-1]['lut'])[:28]:28} "
              f"mean {c['m']['mean']:4.0f} top {c['m']['p99']:4.0f}  -> {v}")
    sha = hashlib.sha256(open(tmp + '/project.db', 'rb').read()).hexdigest()
    json.dump(dict(library=os.path.expanduser(a.library), project=a.project, project_sha256=sha, clips=plan),
              open(a.out, 'w'), indent=1)
    shutil.rmtree(tmp)
    print(f'{len(plan)} clips planned -> {os.path.abspath(a.out)}' + (f'  (no media: {missing})' if missing else ''))


# ---------------- writing ----------------
def cmd_apply(a):
    P = json.load(open(a.plan))
    pj, _ = find_project(P['library'], P['project'])
    if not fcp_closed():
        raise SystemExit('Final Cut Pro is open: quit it, then run apply again. Nothing written.')
    if hashlib.sha256(open(pj, 'rb').read()).hexdigest() != P['project_sha256']:
        raise SystemExit('The project changed since the plan was made: run plan again. Nothing written.')
    work = os.path.join(os.path.dirname(os.path.abspath(a.plan)), '.clipcolour_work')
    os.makedirs(work, exist_ok=True)
    shutil.copy(pj, work + '/p0.db')
    shutil.copy(pj, work + '/p1.db')
    p = DB(work + '/p1.db')

    pv = lambda x, n: float(re.search(RX(n), x)[2])

    def inner(b):
        r = [x for x in p.clos([b]) if p.row(x)[8] == 'FFFxPlugEffect']
        return r[0] if r else None

    def name_of(b):
        return p.ar(b).get('displayName')

    def set_switch(b, label, on):
        a_ = p.ar(b)
        w = a_.get('channelData').decode()
        w, k = re.subn(r'(<parameter name="' + label + r' 1" id="\d+" factoryID="\d+">\s*<flags>)\d+(</flags>)',
                       r'\g<1>' + ('4113' if on else '4112') + r'\2', w)
        assert k == 1, label
        a_.set('channelData', w.encode())
        p.put(b, a_)

    def set_values(b, val, fx=None):
        fx = fx or inner(b)
        a_ = p.ar(fx)
        x = a_.get('channelData').decode()
        for n in PARAMS:
            x, k = re.subn(RX(n), lambda m: m[1] + str(val.get(n, 0)) + '"', x)
            assert k == 1, n
        a_.set('channelData', x.encode())
        p.put(fx, a_)

    # a neutral Color Adjustments to copy for clips that have none
    tpl = None
    for (b,) in p.d.execute("select Z_PK from ZCOLLECTION where ZTYPE='FFInnerOuterCorrectionBaseEffect'"):
        if name_of(b) != 'Color Adjustments' or inner(b) is None or len(p.clos([b])) != 3:
            continue
        x = p.ar(inner(b)).get('channelData').decode()
        z = re.search(r'Neutralization Data.*?<defaultVal>(.*?)</defaultVal>\s*<dataValue>(.*?)</dataValue>', x, re.S)
        if z and z[1] == z[2] and all(pv(x, n) == 0 for n in PARAMS) and pv(x, 'Mix') == 1:
            tpl = b
            break
    arr = next((x for x in p.K if p.row(x)[7] == 'effects' and len(p.K[x]) == 1
                and p.row(p.K[x][0])[8] == 'FFInnerOuterCorrectionBaseEffect'), None)
    selset = None
    if arr:
        stk = next(x for x in p.K if arr in p.K[x])
        selset = next(x for x in p.K[stk] if p.row(x)[7] == 'selectedColorEffect')

    def new_ca(val):
        if tpl is None or arr is None:
            raise SystemExit('No reset Color Adjustments found to copy. In Final Cut, add Color Adjustments to any clip '
                             'and leave it at its defaults, quit, then run again. Nothing written.')
        q = p.clone([tpl])
        base = q[tpl]
        set_values(base, val, fx=q[inner(tpl)])
        set_switch(base, 'Color Adjustments', True)
        return base

    def mark(c, extra):
        a_ = p.ar(c)
        a_.set('aoFlags', (a_.get('aoFlags') or 0) | 128)
        a_.set('combinedEffectCount', (a_.get('combinedEffectCount') or 0) + extra)
        p.put(c, a_)

    done, skipped = [], []
    for d in P['clips']:
        c = d['pk']
        if p.row(c)[6] != d['id']:
            skipped.append((d['name'], 'clip not found'))
            continue
        ve = [x for x in p.K.get(c, []) if p.row(x)[7] == 'videoEffects']
        st = p.K[ve[0]][0] if ve and p.K.get(ve[0]) else None
        if not st or p.row(st)[8] != 'FFEffectStack':
            skipped.append((d['name'], 'no effect stack'))
            continue
        ef = [x for x in p.K.get(st, []) if p.row(x)[7] == 'effects']
        items = p.K.get(ef[0], []) if ef else []
        cas = [b for b in items if p.row(b)[8] == 'FFInnerOuterCorrectionBaseEffect' and name_of(b) == 'Color Adjustments'
               and inner(b) is not None]
        for b in items:
            if p.row(b)[8] == 'FFInnerOuterCorrectionBaseEffect' and name_of(b) == 'Color Wheels':
                set_switch(b, 'Color Wheels', False)
        if cas:
            set_values(cas[0], d['values'])
            set_switch(cas[0], 'Color Adjustments', True)
            for b in cas[1:]:
                set_values(b, {})
                set_switch(b, 'Color Adjustments', False)
            done.append((d, cas[0]))
        elif not ef:
            base = new_ca(d['values'])
            A = p.insert_row_copy(arr)
            o = Ar(p.d.execute('select ZDICTIONARYDATA from ZCOLLECTIONMD where Z_PK=?', (p.row(A)[5],)).fetchone()[0])
            ordr = o.get('$order')
            o.o.append(p.row(base)[6])
            ordr['NS.objects'] = [UID(len(o.o) - 1)]
            p.put(A, o)
            S = p.insert_row_copy(selset)
            for x, y in ((st, A), (st, S), (A, base), (S, base)):
                p.link(x, y)
            mark(c, 1)
            done.append((d, base))
        else:
            base = new_ca(d['values'])
            E = ef[0]
            o = p.ar(E)
            o.o.append(p.row(base)[6])
            o.get('$order')['NS.objects'].append(UID(len(o.o) - 1))
            p.put(E, o)
            p.link(E, base)
            ss = [x for x in p.K.get(st, []) if p.row(x)[7] == 'selectedColorEffect']
            if ss:
                p.unlink_all(ss[0])
                p.link(ss[0], base)
            else:
                S = p.insert_row_copy(selset)
                p.link(st, S)
                p.link(S, base)
            mark(c, 1)
            done.append((d, base))
    p.touch_project()
    p.done()
    p.d.close()

    lib = P['library']
    B = os.path.join(os.path.expanduser(a.backups), os.path.basename(lib).replace('.fcpbundle', '') + '_backup_' +
                     time.strftime('%Y%m%d_%H%M%S') + '_before_colour.fcpbundle')
    os.makedirs(os.path.dirname(B), exist_ok=True)
    subprocess.run(['cp', '-Rc', lib, B], check=True)
    rel = os.path.relpath(pj, lib)
    assert filecmp.cmp(pj, os.path.join(B, rel), False), 'backup check failed'
    print('backup', B)
    if not fcp_closed():
        raise SystemExit('Final Cut Pro was opened: nothing written.')
    if not filecmp.cmp(pj, work + '/p0.db', False):
        raise SystemExit('The project changed while working: nothing written.')
    with open(work + '/p1.db', 'rb') as i, open(pj, 'r+b') as w:
        shutil.copyfileobj(i, w)
        w.truncate()
        w.flush()
        os.fsync(w.fileno())
    print('written', len(done), 'clips', ('skipped: ' + str(skipped)) if skipped else '')

    # read back from the live file
    shutil.copy(pj, work + '/back.db')
    p = DB(work + '/back.db')
    ok = 0
    for d, b in done:
        x = p.ar(inner(b)).get('channelData').decode()
        fl = int(re.search(r'<flags>(\d+)</flags>', p.ar(b).get('channelData').decode())[1])
        if fl & 1 and all(pv(x, n) == d['values'].get(n, 0) for n in PARAMS):
            ok += 1
        else:
            print('READ BACK MISMATCH', d['name'], d['start'])
    print(f'read back: on with the planned values {ok} of {len(done)}')
    shutil.rmtree(work)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    a = sp.add_parser('plan')
    a.add_argument('library')
    a.add_argument('project')
    a.add_argument('--all', action='store_true')
    a.add_argument('--clip', action='append', default=[], help='clip name (repeatable)')
    a.add_argument('--from', dest='start')
    a.add_argument('--to', dest='end')
    a.add_argument('--out', default='plan.json')
    b = sp.add_parser('apply')
    b.add_argument('plan')
    b.add_argument('--backups', required=True, help='folder for the library backup')
    a_ = ap.parse_args()
    cmd_plan(a_) if a_.cmd == 'plan' else cmd_apply(a_)


if __name__ == '__main__':
    main()
