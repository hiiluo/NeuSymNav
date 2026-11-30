"""P2a' room-type oracle v2 (EVALUATOR-ONLY). Pre-registered in docs/objectnav/journal/L3-sequential.md
("BẢN NHÁP đăng ký trước P2a'", approved by the user 29/11). Values below are FROZEN; do not tune on test.

Per region r and KB function t: P(t|r) = sigmoid(B + S_obj + S_rel + S_geom); independent Bernoulli per function,
accept t if P >= TAU (several may be accepted), unknown if max P < TAU. SigLIP term = 0 (no images in the oracle).
  S_obj : B4 KB v2 log-LR sum over GT objects with a KB label (identical to P2a / room_type_oracle.py).
  S_rel : hand-written object relations (bbox centres of GT objects from semantic.glb, same region).
  S_geom: hallway only, from runs/objectnav/l3-region-footprint/regions.jsonl (region_footprint.py).

Name matching (fixed before the test run, from dev name lists only):
  chair = head noun 'chair' (not 'armchair'); desk = head noun 'desk'; table = exactly 'table' / 'dining table';
  washer = exactly 'washing machine' / 'washer' / 'laundry machine' (never 'dishwasher'); dryer = head noun 'dryer'
  except 'hair dryer'; office device = head noun monitor / laptop / printer; bed / toilet / bathtub = exact name.

  .venv/bin/python -I tools/objectnav/l3/room_type_oracle_v2.py --kb configs/objectnav/kb/nssearch-kb-v2.json \
      --taxonomy configs/taxonomy-v1.json --dev configs/objectnav/splits/iin_text-val-dev.json --langmap ~/dl/langmap \
      --hm3d-val <hm3d-0.2/hm3d/val> --footprint runs/objectnav/l3-region-footprint/regions.jsonl \
      --out runs/objectnav/l3-room-type-oracle-v2 [--split dev|test|all]
"""
import argparse, collections as C, csv, glob, gzip, json, math, os, re, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from region_footprint import load_glb, tri_labels  # noqa: E402

# ---- frozen pre-registered values ----
B = math.log(1 / 7)
TAU = 0.30
EPS_OBJ = 0.05
REL = dict(office_desk_chair=2.0, office_device=1.0, office_bed=-3.0, dining_table_chairs=3.0,
           util_washer_dryer=1.5, util_dryer_only=1.5, util_bath=-1.0)
D_DESK_CHAIR, D_DESK_DEV, D_TABLE_CHAIR, D_WASH_DRY = 1.0, 1.5, 1.2, 1.5
GEOM = dict(elong=(1.8, 1.0), fdens=(1.5, 1.0), no_kb=1.0, open_area=(30.0, 1.3, -0.5))
ROOM_MAP = {'Bedroom': 'bedroom', 'Bathroom': 'bathroom', 'Kitchen': 'kitchen', 'Living room': 'living_room',
            'Dining room': 'dining_room', 'Office': 'office', 'Hall': 'hallway', 'Laundry room': 'utility'}


def kb_types(lm_label):
    names = [s.strip() for s in lm_label[4:].split('&')] if lm_label.startswith('Tie:') else [lm_label]
    return {ROOM_MAP[n] for n in names if n in ROOM_MAP}


def head(n):
    w = n.split()
    return w[-1] if w else ''


is_chair = lambda n: head(n) == 'chair'
is_desk = lambda n: head(n) == 'desk'
is_table = lambda n: n in ('table', 'dining table')
is_washer = lambda n: n in ('washing machine', 'washer', 'laundry machine')
is_dryer = lambda n: head(n) == 'dryer' and n != 'hair dryer'
is_device = lambda n: head(n) in ('monitor', 'laptop', 'printer')


def object_centres(path_glb, codes):
    lo, hi = {}, {}
    j, Bf = load_glb(path_glb)
    for _, V, oid in tri_labels(j, Bf, codes):
        V = V.reshape(-1, 3); o3 = np.repeat(oid, 3)
        for o in np.unique(oid[oid >= 0]):
            p = V[o3 == o]; mn, mx = p.min(0), p.max(0); o = int(o)
            lo[o] = np.minimum(lo[o], mn) if o in lo else mn; hi[o] = np.maximum(hi[o], mx) if o in hi else mx
    return {o: ((lo[o] + hi[o]) / 2).tolist() for o in lo}


def near(a, b, d):
    return math.dist(a, b) <= d


def s_rel(objs, cen, types):
    """objs: list of (oid, name) in the region -> dict type -> LLR and list of fired rules."""
    s = dict.fromkeys(types, 0.0); fired = []
    c = lambda o: cen.get(o)
    chairs = [o for o, n in objs if is_chair(n) and c(o)]
    desks = [o for o, n in objs if is_desk(n) and c(o)]
    devs = [o for o, n in objs if is_device(n) and c(o)]
    names = {n for _, n in objs}
    if any(any(near(c(d), c(ch), D_DESK_CHAIR) for ch in chairs) for d in desks):
        s['office'] += REL['office_desk_chair']; fired.append('office_desk_chair')
        if any(any(near(c(d), c(v), D_DESK_DEV) for v in devs) for d in desks):
            s['office'] += REL['office_device']; fired.append('office_device')
    if 'bed' in names:
        s['office'] += REL['office_bed']; fired.append('office_bed')
    if any(sum(near(c(t), c(ch), D_TABLE_CHAIR) for ch in chairs) >= 3 for t in (o for o, n in objs if is_table(n) and c(o))):
        s['dining_room'] += REL['dining_table_chairs']; fired.append('dining_table_chairs')
    wash = [o for o, n in objs if is_washer(n) and c(o)]; dry = [o for o, n in objs if is_dryer(n) and c(o)]
    if wash and any(near(c(w), c(d), D_WASH_DRY) for w in wash for d in dry):
        s['utility'] += REL['util_washer_dryer']; fired.append('util_washer_dryer')
    elif dry and not wash:
        s['utility'] += REL['util_dryer_only']; fired.append('util_dryer_only')
    if 'toilet' in names or 'bathtub' in names:
        s['utility'] += REL['util_bath']; fired.append('util_bath')
    return s, fired


def s_geom(fp, n_kb):
    if not fp or not fp.get('has_floor'):
        return 0.0, []
    v = 0.0; fired = []
    if fp['elong'] >= GEOM['elong'][0]: v += GEOM['elong'][1]; fired.append('elong')
    if fp['furn_density'] < GEOM['fdens'][0]: v += GEOM['fdens'][1]; fired.append('fdens')
    if n_kb == 0: v += GEOM['no_kb']; fired.append('no_kb')
    if fp['area'] > GEOM['open_area'][0] and fp['elong'] < GEOM['open_area'][1]: v += GEOM['open_area'][2]; fired.append('open_area')
    return v, fired


def main():
    ap = argparse.ArgumentParser()
    for k in ('kb', 'taxonomy', 'dev', 'langmap', 'hm3d_val', 'footprint', 'out'):
        ap.add_argument('--' + k.replace('_', '-'), required=True)
    ap.add_argument('--split', default='all', choices=('dev', 'test', 'all'))
    a = ap.parse_args()
    kb = json.load(open(a.kb)); types = list(kb['room_prompts'])
    llr = {}
    for lab, v in kb['object_room'].items():
        if lab.startswith('_'): continue
        p = [float(v[t]) for t in types]; m = sum(p) / len(p)
        llr[lab] = [math.log((x + EPS_OBJ) / (m + EPS_OBJ)) for x in p]
    tax = json.load(open(a.taxonomy)); cats = set(tax['categories']); alias = tax['aliases']
    to_label = lambda n: next((c for c in (n, alias.get(n)) if c and c in cats and c in llr), None)
    dev = set(json.load(open(a.dev))['dev_scenes']); root = os.path.expanduser(a.langmap)
    excl = set(re.findall(r'"(\d{5}-\w+_\w+_\d+)"', open(root + '/README.hf.md').read()))
    fps = {(r['scene'], r['region']): r for r in map(json.loads, open(a.footprint))}
    os.makedirs(a.out, exist_ok=True); cache_p = a.out + '/object_centres.json'
    cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    systems = ('P2a', 'v2', 'v2-noRel', 'v2-noGeom')
    R = {s: C.Counter() for s in systems}; ece = {s: [] for s in systems}; per_type = {s: C.Counter() for s in systems}
    fire = C.Counter(); rows = []
    for f in sorted(glob.glob(root + '/annotations/*.json.gz')):
        sf = os.path.basename(f)[:-8]; scene = sf.split('-')[1]; split = 'dev' if scene in dev else 'test'
        if a.split != 'all' and split != a.split: continue
        d = json.load(gzip.open(f)); regions = d['region_annotation']
        sem = {}; codes = {}
        for line in open('%s/%s/%s.semantic.txt' % (a.hm3d_val, sf, scene)).read().splitlines()[1:]:
            p = next(csv.reader([line])); o = int(p[0]); sem[o] = (p[2].lower().strip(), int(p[3])); codes[int(p[1], 16)] = o
        if sf not in cache:
            cache[sf] = {str(k): v for k, v in object_centres('%s/%s/%s.semantic.glb' % (a.hm3d_val, sf, scene), codes).items()}
            json.dump(cache, open(cache_p, 'w'))
        cen = {int(k): v for k, v in cache[sf].items()}
        objs_in = C.defaultdict(list)
        for o, (n, r) in sem.items(): objs_in['region_%d' % r].append((o, n))
        acc = {s: {} for s in systems}
        for rid, ra in regions.items():
            ok = kb_types(ra['region_category']); objs = objs_in.get(rid, [])
            labs = [l for l in (to_label(n) for _, n in objs) if l]
            so = [sum(llr[l][i] for l in labs) for i in range(len(types))]
            sr, fr = s_rel(objs, cen, types); sg, fg = s_geom(fps.get((sf, rid)), len(labs))
            fire.update(fr + ['geom_' + x for x in fg])
            for s in systems:
                if s == 'P2a':
                    top = types[int(np.argmax(so))] if labs else None
                    acc[s][rid] = {top} if top else set(); P = None; evid = bool(labs); score = so
                else:
                    score = [so[i] + (0 if s == 'v2-noRel' else sr[t]) + (sg if t == 'hallway' and s != 'v2-noGeom' else 0)
                             for i, t in enumerate(types)]
                    P = [1 / (1 + math.exp(-(B + x))) for x in score]
                    acc[s][rid] = {t for t, p in zip(types, P) if p >= TAU}
                    evid = bool(labs) or any(sr.values()) and s != 'v2-noRel' or (sg != 0 and s != 'v2-noGeom')
                if not ok:
                    R[s][(split, 'oov_n')] += 1; R[s][(split, 'oov_unknown')] += not acc[s][rid]; continue
                R[s][(split, 'n')] += 1
                if evid:
                    R[s][(split, 'we')] += 1
                    R[s][(split, 'top1')] += types[int(np.argmax(score))] in ok
                if P is not None:
                    ece[s] += [(p, t in ok) for t, p in zip(types, P)]
            if a.split != 'test' or True:
                rows.append(dict(scene=sf, split=split, region=rid, label=ra['region_category'], rel=fr, geom=fg,
                                 accept_v2=sorted(acc['v2'][rid])))
        objlvl = {}
        for e in d['episodes_by_object_level']:
            objlvl.setdefault(e['object_category'], set()).update(e['target_object_ids'])
        reg_of = lambda oid: 'region_%d' % sem[int(oid.rsplit('_', 1)[1])][1]
        for e in d['episodes_by_room_level']:
            if '%s_room_%d' % (sf, e['episode_id']) in excl: continue
            ok = kb_types(e['room_name'])
            if not ok: continue
            T = set(e['target_object_ids']); D = objlvl.get(e['object_category'], set()) - T
            for s in systems:
                good = lambda o: bool(acc[s].get(reg_of(o), set()) & ok)
                R[s][(split, 'm2_n')] += 1; R[s][(split, 'hit')] += any(good(o) for o in T)
                R[s][(split, 'cost')] += sum(not good(o) for o in T); R[s][(split, 'targets')] += len(T)
                R[s][(split, 'd')] += len(D); R[s][(split, 'd_rej')] += sum(not good(o) for o in D)
                for t in ok:
                    per_type[s][(split, t, 'n')] += 1; per_type[s][(split, t, 'hit')] += any(good(o) for o in T)

    def g(s, sp, k):
        return sum(R[s][(x, k)] for x in (('dev', 'test') if sp == 'all' else (sp,)))
    out = ['P2a\' room-type oracle v2 (pre-registered, frozen values; B=%.3f TAU=%.2f)' % (B, TAU)]
    for sp in ('dev', 'test', 'all'):
        if not g('v2', sp, 'n'): continue
        out.append('== split %s' % sp)
        for s in systems:
            m2 = max(g(s, sp, 'm2_n'), 1)
            out.append('  %-10s M1 top-1 %.3f (%d with evidence / %d)  M2 hit %.3f  cost %.3f true cand. rejected/task (of %.2f)'
                       '  distractor rej %.3f  OOV unknown %.3f (%d)' % (
                           s, g(s, sp, 'top1') / max(g(s, sp, 'we'), 1), g(s, sp, 'we'), g(s, sp, 'n'), g(s, sp, 'hit') / m2,
                           g(s, sp, 'cost') / m2, g(s, sp, 'targets') / m2, g(s, sp, 'd_rej') / max(g(s, sp, 'd'), 1),
                           g(s, sp, 'oov_unknown') / max(g(s, sp, 'oov_n'), 1), g(s, sp, 'oov_n')))
        for s in systems:
            out.append('    %-10s hit by type: ' % s + ', '.join('%s %.2f (%d)' % (t, sum(per_type[s][(x, t, 'hit')] for x in (('dev', 'test') if sp == 'all' else (sp,))) / max(1, sum(per_type[s][(x, t, 'n')] for x in (('dev', 'test') if sp == 'all' else (sp,)))), sum(per_type[s][(x, t, 'n')] for x in (('dev', 'test') if sp == 'all' else (sp,)))) for t in types))
    for s in systems[1:]:
        e = ece[s]
        if e:
            p = np.array([x for x, _ in e]); y = np.array([v for _, v in e], float); b = np.minimum((p * 10).astype(int), 9)
            val = sum(abs(p[b == k].mean() - y[b == k].mean()) * (b == k).sum() for k in range(10) if (b == k).any()) / len(p)
            out.append('ECE (10 bins, %s, all evaluated splits, region x function pairs %d): %.3f' % (s, len(p), val))
    out.append('rules fired (regions): %s' % dict(fire))
    sp = 'test' if a.split in ('test', 'all') else 'dev'
    if g('v2', sp, 'n'):
        t1 = g('v2', sp, 'top1') / max(g('v2', sp, 'we'), 1); hit = g('v2', sp, 'hit') / max(g('v2', sp, 'm2_n'), 1)
        cv2 = g('v2', sp, 'cost') / max(g('v2', sp, 'm2_n'), 1); cp = g('P2a', sp, 'cost') / max(g('P2a', sp, 'm2_n'), 1)
        drej = g('v2', sp, 'd_rej') / max(g('v2', sp, 'd'), 1)
        go = t1 >= 0.70 and hit >= 0.80; gc = cv2 <= 0.5 * cp and drej >= 0.85
        out.append('GATE on %s (pre-registered): G-old M1 %.3f>=0.70 & hit %.3f>=0.80 -> %s ; G-cost %.3f<=0.5x%.3f & distractor rej %.3f>=0.85 -> %s ; OVERALL %s' % (
            sp, t1, hit, 'PASS' if go else 'FAIL', cv2, cp, drej, 'PASS' if gc else 'FAIL', 'PASS' if go and gc else 'FAIL'))
    txt = '\n'.join(out); print(txt)
    open(a.out + '/REPORT_%s.txt' % a.split, 'w').write(txt + '\n')
    with open(a.out + '/regions_v2_%s.jsonl' % a.split, 'w') as fo:
        for r in rows: fo.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
