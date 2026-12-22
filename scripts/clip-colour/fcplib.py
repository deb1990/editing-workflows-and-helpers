"""Final Cut Pro library helpers: read the timeline, edit Color Adjustments in the project database.

Final Cut stores a project as a Core Data SQLite file:
  <library>.fcpbundle/<event>/<project>/CurrentVersion.fcpevent   (project)
  <library>.fcpbundle/<event>/CurrentVersion.fcpevent             (event: media paths)
Rows in ZCOLLECTION (columns: 5 metadata pk, 6 identifier, 7 name, 8 type) hold NSKeyedArchiver
plists in ZCOLLECTIONMD; Z_3CHILDCOLLECTIONS links parents to children.
"""
import glob, os, plistlib, re, shutil, sqlite3, subprocess, sys, tempfile, time, uuid
from plistlib import UID

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'camera-luts'))
from timeline_clips import unarchive, rng, camera, embedded_lut  # noqa: E402

NOW = time.time() - 978307200  # Core Data epoch


def fcp_closed():
    return subprocess.run(['pgrep', '-x', 'Final Cut Pro'], capture_output=True).returncode != 0


def find_project(library, project):
    lib = os.path.expanduser(library)
    hits = glob.glob(os.path.join(glob.escape(lib), '*', glob.escape(project), 'CurrentVersion.fcpevent'))
    if not hits:
        raise SystemExit(f'project "{project}" not found in {lib}')
    pj = hits[0]
    return pj, os.path.dirname(os.path.dirname(pj))


class Ar:
    """Editable NSKeyedArchiver plist."""
    def __init__(s, b):
        s.p = plistlib.loads(b)
        s.o = s.p['$objects']
        s.root = s.o[next(iter(s.p['$top'].values())).data]

    def idx(s, k):
        for i, u in enumerate(s.root['NS.keys']):
            if s.o[u.data] == k:
                return i

    def get(s, k):
        i = s.idx(k)
        return None if i is None else s.o[s.root['NS.objects'][i].data]

    def set(s, k, v):
        i = s.idx(k)
        if i is None:
            for key, o in (('NS.keys', k), ('NS.objects', v)):
                s.o.append(o)
                s.root[key].append(UID(len(s.o) - 1))
        else:
            s.o.append(v)
            s.root['NS.objects'][i] = UID(len(s.o) - 1)

    def sub(s, m):
        for i, x in enumerate(s.o):
            if isinstance(x, str) and x in m:
                s.o[i] = m[x]

    def out(s):
        return plistlib.dumps(s.p, fmt=plistlib.FMT_BINARY, sort_keys=False)


class DB:
    def __init__(s, f):
        s.d = sqlite3.connect(f)
        s.K = {}
        for a, b in s.d.execute('select * from Z_3CHILDCOLLECTIONS'):
            s.K.setdefault(a, []).append(b)
        s.n = s.d.execute('select max(Z_PK) from ZCOLLECTION').fetchone()[0]
        s.mn = s.d.execute('select max(Z_PK) from ZCOLLECTIONMD').fetchone()[0]

    def row(s, pk):
        return list(s.d.execute('select * from ZCOLLECTION where Z_PK=?', (pk,)).fetchone())

    def ar(s, pk):
        return Ar(s.d.execute('select ZDICTIONARYDATA from ZCOLLECTIONMD where Z_PK=?', (s.row(pk)[5],)).fetchone()[0])

    def put(s, pk, a):
        s.d.execute('update ZCOLLECTIONMD set ZDICTIONARYDATA=?,Z_OPT=Z_OPT+1 where Z_PK=?', (a.out(), s.row(pk)[5]))

    def link(s, p, c):
        s.d.execute('insert into Z_3CHILDCOLLECTIONS values(?,?)', (p, c))
        s.K.setdefault(p, []).append(c)

    def unlink_all(s, p):
        s.d.execute('delete from Z_3CHILDCOLLECTIONS where Z_3PARENTCOLLECTIONS=?', (p,))
        s.K[p] = []

    def clos(s, roots):
        S, q = [], list(roots)
        while q:
            x = q.pop()
            if x in S or s.row(x)[7] == 'resourceMap':
                continue
            S.append(x)
            q += s.K.get(x, [])
        return S

    def clone(s, roots):
        """Copy rows (and their sub-tree) with fresh primary keys and identifiers. Returns old->new pk."""
        S = s.clos(roots)
        pk, ids = {}, {}
        for x in S:
            s.n += 1
            pk[x] = s.n
            r = s.row(x)
            if r[6]:
                ids[r[6]] = str(uuid.uuid4()).upper()
        for x in S:
            r = s.row(x)
            old = r[5]
            r[0] = pk[x]
            if r[6]:
                r[6] = ids[r[6]]
            if old:
                q = list(s.d.execute('select * from ZCOLLECTIONMD where Z_PK=?', (old,)).fetchone())
                s.mn += 1
                q[0] = s.mn
                q[3] = pk[x]
                r[5] = s.mn
                if q[4]:
                    q[4] = ids.get(q[4], q[4])
                if q[5]:
                    a = Ar(q[5])
                    a.sub(ids)
                    q[5] = a.out()
                s.d.execute('insert into ZCOLLECTIONMD values(?,?,?,?,?,?)', q)
            s.d.execute('insert into ZCOLLECTION values(?,?,?,?,?,?,?,?,?)', r)
        for x in S:
            for c in s.K.get(x, []):
                if c in pk:
                    s.link(pk[x], pk[c])
        return pk

    def insert_row_copy(s, pk):
        """New ZCOLLECTION row copied from pk (and its metadata row, if any). Returns new pk."""
        r = s.row(pk)
        s.n += 1
        r[0] = s.n
        if r[5]:
            md = list(s.d.execute('select * from ZCOLLECTIONMD where Z_PK=?', (r[5],)).fetchone())
            s.mn += 1
            md[0] = s.mn
            md[3] = s.n
            r[5] = s.mn
            s.d.execute('insert into ZCOLLECTIONMD values(?,?,?,?,?,?)', md)
        s.d.execute('insert into ZCOLLECTION values(?,?,?,?,?,?,?,?,?)', r)
        return s.n

    def touch_project(s):
        for ty in ('FFAnchoredSequence', 'FFMediaEventProject'):
            for (q,) in s.d.execute('select Z_PK from ZCOLLECTION where ZTYPE=?', (ty,)).fetchall():
                a = s.ar(q)
                v = a.get('modDate')
                if v is None:
                    continue
                a.set('modDate', NOW if isinstance(v, float) else {'NS.time': NOW, '$class': v['$class']})
                s.put(q, a)

    def done(s):
        s.d.execute("update Z_PRIMARYKEY set Z_MAX=? where Z_NAME='Collection'", (s.n,))
        s.d.execute("update Z_PRIMARYKEY set Z_MAX=? where Z_NAME='CollectionMD'", (s.mn,))
        s.d.commit()
        assert s.d.execute('pragma integrity_check').fetchone()[0] == 'ok'


def read_timeline(project_db, event_db, event_dir, luts_dir=None, camera_lane=2, clip_lane=1):
    """Clips on clip_lane with start/dur/source time/file and the camera LUT file covering each."""
    d = sqlite3.connect(project_db)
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
    items = []

    def walk(item, base):
        g = rng(C[item][3]['clippedRange'])
        for s_ in K.get(item, []):
            if s_ not in C or C[s_][1] != 'anchoredItems':
                continue
            for k in K.get(s_, []):
                t, _, ident, m = C.get(k, (None,) * 4)
                if t not in ('FFAnchoredCollection', 'FFAnchoredGeneratorComponent') or 'clippedRange' not in m:
                    continue
                an, c = rng(m['anchorPair']), rng(m['clippedRange'])
                start = base + an[1] - g[0] - (an[0] - c[0])
                us = (rng(m.get('unclippedStart') or '0/1') or [0])[0]
                name = m.get('displayName') or ''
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
                items.append(dict(pk=k, id=ident, type=t, name=name, lane=m.get('anchoredLane', 0),
                                  start=start, dur=c[1], src=src, refs=list(refs)))
                if t == 'FFAnchoredCollection':
                    walk(k, start)

    b = 0
    for s_ in kids(cont):
        walk(s_, b)
        b += rng(C[s_][3]['clippedRange'])[1]

    rep = {}
    for (bl,) in sqlite3.connect(event_db).execute(
            "select m.ZDICTIONARYDATA from ZCOLLECTION c join ZCOLLECTIONMD m on m.Z_PK=c.ZMETADATA where c.ZTYPE='FFMediaRep'"):
        m = unarchive(bl)
        if m.get('projectRelativePath'):
            rep.setdefault(m.get('md5Seed'), os.path.realpath(event_dir + '/' + m['projectRelativePath']))

    files = {}
    if luts_dir:
        import numpy as np
        for f in glob.glob(os.path.join(os.path.expanduser(luts_dir), '**', '*.cube'), recursive=True):
            rows = [l.split() for l in open(f) if l[:1].isdigit() or l[:1] in '-.']
            files[f] = np.array(rows, np.float32)
    layer = {}
    for pk, bl in d.execute("select c.Z_PK,m.ZDICTIONARYDATA from ZCOLLECTION c join ZCOLLECTIONMD m on m.Z_PK=c.ZMETADATA "
                            "where c.ZTYPE='FFMotionEffectValue' and instr(m.ZDICTIONARYDATA,'LUT')>0"):
        try:
            lut = embedded_lut(bl)
        except Exception:
            lut = None
        if lut is None:
            continue
        import numpy as np
        f = next((f for f, v in files.items() if v.shape == lut.shape and np.abs(v - lut).max() < 1e-5), None)
        c = pk
        for _ in range(8):
            c = PAR.get(c, [None])[0]
            if c is None or (c in C and C[c][0] == 'FFAnchoredGeneratorComponent'):
                break
        if c is not None:
            layer[c] = (f, lut)
    layers = [(i['start'], i['start'] + i['dur'], layer[i['pk']]) for i in items
              if i['pk'] in layer and i['lane'] == camera_lane]
    clips = []
    for i in sorted(items, key=lambda x: x['start']):
        if i['type'] != 'FFAnchoredCollection' or i['lane'] != clip_lane or len(i['refs']) != 1:
            continue
        mid = i['start'] + i['dur'] / 2
        cov = [l for a, b, l in layers if a <= mid < b]
        i['file'] = rep.get(i['refs'][0])
        i['lut_file'] = cov[0][0] if cov else None
        i['lut_data'] = cov[0][1] if cov else None
        clips.append(i)
    return clips


def copy_project(library, project):
    """Copies of the project and event databases in a temp folder (never read the live files directly)."""
    pj, event_dir = find_project(library, project)
    tmp = tempfile.mkdtemp(prefix='clipcolour_')
    shutil.copy(pj, tmp + '/project.db')
    shutil.copy(os.path.join(event_dir, 'CurrentVersion.fcpevent'), tmp + '/event.db')
    return pj, event_dir, tmp
