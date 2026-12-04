"""Replay of the logged L3b in_room checks with classifier / evidence variants (EVALUATOR-ONLY; journal L3-sequential
01/12, pre-registered "in_room cho không gian mở"). No sim.

Objects come from the run's end-of-episode diagnostics (memory candidates: centroid + goal categories; ContextObjects:
box centre, views, first_frame). Evidence of a check at step s = objects with first_frame <= s within 2.5 m of the
candidate, then reduced to the logged name table (k nearest per name, k = logged count) to stand in for the room
intersection. Hallway commands are skipped (the room shape is not replayed). Label: type of the GT region holding the
candidate centre (p2b_gt), positive = it is one of the command's types. Fidelity: V0 on the rebuilt evidence must give
the logged decision.

  python3 -I tools/objectnav/l3/inroom_replay.py --run runs/objectnav/l3-l3b2-dev40 --gt runs/objectnav/l3-p2b-gt
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from p2b_eval import cells_of, locate  # noqa: E402
from clf_replay import weigh  # noqa: E402
import room_type_oracle_v2 as V2  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402
from neusymnav.objectnav.l3.in_room import hall_accept  # noqa: E402

RADIUS = 2.5
LABEL_OF = dict(tv_monitor='television')
OPEN = {'living_room', 'dining_room', 'kitchen', 'office'}
VARIANTS = {'V0': {}, 'R15': dict(radius=1.5), 'DW': dict(dw=[1.0, 2.5])}
ROUND2 = {'DW': dict(dw=[1.0, 2.5]), 'SL': dict(dw=[1.0, 2.5], sl=True), 'HX': dict(dw=[1.0, 2.5], hx=True),
          'SL+HX': dict(dw=[1.0, 2.5], sl=True, hx=True)}      # journal 01/12 step 2, base = DW (run l3-l3b3-dev40)
ROUND3 = {'DW': dict(dw=[1.0, 2.5]), 'MAJ': dict(dw=[1.0, 2.5], maj=True),
          'SH30': dict(dw=[1.0, 2.5], share=0.3)}             # journal 01/12 T0.2: memory candidates' label filter
ROUND4 = {'DW': dict(dw=[1.0, 2.5]), 'NS1': dict(dw=[1.0, 2.5], nsv=1.0), 'NS05': dict(dw=[1.0, 2.5], nsv=0.5),
          'MAJ+NS1': dict(dw=[1.0, 2.5], maj=True, nsv=1.0)}   # journal 01/12: v3 + SigLIP view room evidence (needs --emb)
ROUND5 = {'DW': dict(dw=[1.0, 2.5]), 'HX2': dict(dw=[1.0, 2.5], hx2=True), 'NS05h': dict(dw=[1.0, 2.5], nsv=0.5, ns_nohall=True),
          'NS05h+HX2': dict(dw=[1.0, 2.5], nsv=0.5, ns_nohall=True, hx2=True),
          'MAJ+NS05h': dict(dw=[1.0, 2.5], maj=True, nsv=0.5, ns_nohall=True)}   # journal 01/12 hallway by exclusion
ROUND6 = {'DW': dict(dw=[1.0, 2.5]), 'NS05h': dict(dw=[1.0, 2.5], nsv=0.5, ns_nohall=True),
          'CL': dict(dw=[1.0, 2.5], cl=True), 'CL+NS05h': dict(dw=[1.0, 2.5], cl=True, nsv=0.5, ns_nohall=True)}   # journal 02/12 CL
VIEW_K, VIEW_HALF_FOV, VIEW_MAX_M, TAU = 10, math.radians(40.0), 4.0, 100.0


def shape_from_fired(fired, n_labels):
    """A room shape that makes the v3 G rules fire exactly as logged (the replay has no room grid)."""
    el, kb, op = 'g_elong' in fired, 'g_kbdens' in fired, 'g_open' in fired
    elong = 2.0 if el else (1.0 if op else 1.5)
    if kb:
        area = 1e4
    elif op:
        area = 31.0
    else:
        area = 1.0
    return dict(area=area, elong=elong)
ORD = 'RDA'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--gt', required=True)
    ap.add_argument('--kb', default='configs/objectnav/kb/nssearch-kb-v2.json')
    ap.add_argument('--taxonomy', default='configs/taxonomy-v1.json')
    ap.add_argument('--alias', default='configs/objectnav/l3/room-alias-v1.json')
    ap.add_argument('--round', default='1', choices=('1', '2', '3', '4', '5', '6'))
    ap.add_argument('--crops', default=None)
    ap.add_argument('--emb', default=None)
    a = ap.parse_args()
    variants = {'1': VARIANTS, '2': ROUND2, '3': ROUND3, '4': ROUND4, '5': ROUND5, '6': ROUND6}[a.round]
    CLL = {}
    if a.round == '6':
        from cl_labels import cl_labels
    vp = None
    if a.round in ('4', '5', '6'):
        import gzip as _gz, numpy as np
        md = Path('local-assets/models/b3/siglip2-base-patch16-224')
        texts = json.loads((md / 'texts.json').read_text()); temb = np.load(md / 'text.npy').astype(np.float32)
        kb = json.loads(Path(a.kb).read_text()); T8 = list(kb['room_prompts'])
        RP = np.stack([temb[texts.index(kb['room_prompts'][t])] for t in T8])

        def vp(tag, step, cxy, _cache={}):
            """mean softmax room probabilities (classifier type order) of the last VIEW_K frames that looked at cxy"""
            if tag not in _cache:
                z = np.load(Path(a.emb) / (tag + '.npz'))
                fr = {json.loads(l)['step']: np.asarray(json.loads(l)['T_world_camera'], float)
                      for l in _gz.open(Path(a.run) / 'evidence' / (tag + '.jsonl.gz'))}
                _cache[tag] = ({int(s_): e for s_, e in zip(z['step'], z['emb'])}, fr)
            embs, fr = _cache[tag]; got = []
            for s_ in range(step, -1, -1):
                T = fr.get(s_); e = embs.get(s_)
                if T is None or e is None: continue
                dx, dy = cxy[0] - T[0, 3], cxy[1] - T[1, 3]
                off = math.atan2(dy, dx) - math.atan2(T[1, 2], T[0, 2]); off = (off + math.pi) % (2 * math.pi) - math.pi
                if abs(off) <= VIEW_HALF_FOV and math.hypot(dx, dy) <= VIEW_MAX_M:
                    l_ = TAU * (RP @ e.astype(np.float32)); q = np.exp(l_ - l_.max()); got.append(q / q.sum())
                    if len(got) >= VIEW_K: break
            return dict(zip(T8, np.mean(got, 0))) if got else None
    base = 'V0' if a.round == '1' else 'DW'
    clf = RoomTypeV3.load(a.kb, a.taxonomy, a.alias)
    run = Path(a.run); gts = {}
    rows = []; fid = C.Counter()
    for line in open(run / 'trajectories.jsonl'):
        t = json.loads(line); p = t['diagnostics']['policy']; f = p.get('find') or {}
        preds = [e for e in f.get('predicates', []) if str(e.get('predicate', '')).startswith('in_room') and 'names' in e]
        if not preds: continue
        types = set(preds[0]['predicate'].split(':', 1)[1].split('|'))
        if 'hallway' in types and a.round == '1': continue
        goal = LABEL_OF.get(p['target'], p['target'])
        scene = t['uid'].split('/')[2]
        sf = next(n for n in os.listdir(a.gt) if n.endswith(scene + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(Path(a.gt) / sf)))
        z = t['positions'][-1][1]
        g_owner = {c: rid for rid, r in gt['regions'].items() if r.get('grid') and abs(r['floor_z'] - z) < 1.0
                   for c in cells_of(r['grid'])[1]}
        cands = {c['cid']: c for c in p.get('candidates', [])}
        objs = []
        for c in cands.values():
            nv = sum(v for v in c['views'].values() if v); top = max(c['views'].values(), default=0)
            for cat, v in c['views'].items():
                if v: objs.append(dict(oid='g%d' % c['cid'], name=LABEL_OF.get(cat, cat), center=tuple(c['centroid_xy']),
                                       first=c['first_frame'], share=v / nv, maj=v == top))
        for o in f.get('context_objects', []):
            b = o['box']
            objs.append(dict(oid=o['id'], name=o['label'], center=((b[0] + b[3]) / 2, (b[1] + b[4]) / 2),
                             first=o['first_frame'], views=o['views']))
        for e in preds:
            c = cands.get(e['cid'])
            if c is None: fid['no_cand'] += 1; continue
            cxy = tuple(c['centroid_xy'])
            pool = sorted(((math.dist(o['center'], cxy), o) for o in objs
                           if o['first'] <= e['step'] and math.dist(o['center'], cxy) <= RADIUS), key=lambda x: x[0])
            left = dict(e['names']); ev = []
            for d, o in pool:
                if o['oid'] == 'g%d' % e['cid'] or left.get(o['name'], 0) > 0:
                    if o['oid'] != 'g%d' % e['cid']: left[o['name']] -= 1
                    ev.append(dict(o, d=d, keep=o['oid'] == 'g%d' % e['cid']))
            g = locate(cxy, g_owner, 0.5)
            lab = V2.kb_types(gt['regions'][g]['label']) if g else set()
            rows.append(dict(tag=t['uid'].replace('/', '_').replace('#', '_'), cxy=cxy,
                             uid=t['uid'].split('dev/')[-1], step=e['step'], cid=e['cid'], types=types, logged=e['decision'],
                             goal=goal, fired=e.get('fired', []), logged_answer=e['answer'],
                             ev=ev, pos=bool(lab & types), lab=gt['regions'][g]['label'] if g else None,
                             missing=sum(max(v, 0) for v in left.values())))
    def dec(cl, r, v):
        ev = weigh(r['ev'], v)
        if v.get('sl'):
            ev = [o for o in ev if not o['keep'] or o['name'] == r['goal']]
        if v.get('cl'):
            if r['tag'] not in CLL:
                f_ = Path(a.crops) / (r['tag'] + '.npz'); CLL[r['tag']] = cl_labels(f_) if f_.exists() else {}
            lab_ = CLL[r['tag']]; seen_ = set(); ev2 = []
            for o in ev:
                if o['oid'].startswith('g') and int(o['oid'][1:]) in lab_:
                    if o['oid'] in seen_: continue
                    seen_.add(o['oid']); o = dict(o, name=lab_[int(o['oid'][1:])])
                ev2.append(o)
            ev = ev2
        if v.get('maj'):
            ev = [o for o in ev if 'share' not in o or o['maj']]
        if 'share' in v:
            ev = [o for o in ev if 'share' not in o or o['share'] >= v['share']]
        shape = shape_from_fired(r['fired'], 0) if 'hallway' in r['types'] else None
        out = cl.score(ev, shape); d = dict(out['decision'])
        if v.get('nsv') and vp is not None:
            q = vp(r['tag'], r['step'], r['cxy'])
            if q is not None:
                for t, P in out['P'].items():
                    if v.get('ns_nohall') and t == 'hallway': continue
                    x = math.log(P / (1 - P)) + v['nsv'] * math.log(max(q.get(t, 1e-6), 1e-6) * len(q))
                    P2 = 1 / (1 + math.exp(-x)); d[t] = 'A' if P2 >= 0.5 else ('D' if P2 >= 0.1 else 'R')
        if v.get('hx') and 'hallway' in r['types'] and hall_accept(out):
            d['hallway'] = 'A'
        if v.get('hx2') and 'hallway' in r['types'] and all(d.get(t) == 'R' for t in ('bedroom', 'bathroom', 'kitchen', 'office')):
            d['hallway'] = 'A'                            # HX2: a hall is accepted when every closed room type is ruled out
        return max((d[x] for x in r['types']), key=ORD.index)
    v0 = [dec(clf, r, variants[base]) for r in rows]
    match = sum(x == r['logged'] for x, r in zip(v0, rows))
    out = ['in_room replay round %s: run %s, %d checks (unlabelled region %d), fidelity %s = logged %d/%d (%.2f), '
           'evidence names not rebuilt %d' % (a.round, run.name, len(rows), sum(r['lab'] is None for r in rows), base, match,
                                             len(rows), match / max(len(rows), 1), sum(r['missing'] for r in rows))]
    res = {}
    for k, v in variants.items():
        cl = RoomTypeV3.load(a.kb, a.taxonomy, a.alias, **{x: y for x, y in v.items() if x not in ('radius', 'dw', 'sl', 'hx', 'maj', 'share', 'nsv', 'hx2', 'ns_nohall', 'cl')})
        res[k] = [dec(cl, r, v) for r in rows]
        for name, sel in (('all', lambda r: r['lab'] is not None), ('open plan', lambda r: r['lab'] is not None and r['types'] <= OPEN),
                          ('hall', lambda r: r['lab'] is not None and 'hallway' in r['types'])):
            P = C.Counter(d for d, r in zip(res[k], rows) if sel(r) and r['pos'])
            N = C.Counter(d for d, r in zip(res[k], rows) if sel(r) and not r['pos'])
            out.append('  %-4s %-9s pos A %2d D %2d R %2d | neg (wrong room) A %2d D %2d R %2d' % (
                k, name, P['A'], P['D'], P['R'], N['A'], N['D'], N['R']))
    out.append('changed decisions vs %s:' % base)
    for k in variants:
        if k == base: continue
        for d0, d1, r in zip(res[base], res[k], rows):
            if d0 != d1:
                out.append('  %-4s %-22s step %3d cid %2d %s -> %s  (%s, GT %s)' % (
                    k, r['uid'], r['step'], r['cid'], d0, d1, 'right room' if r['pos'] else 'WRONG room', r['lab']))
    txt = '\n'.join(out); print(txt)
    (run / ('INROOM_REPLAY.txt' if a.round == '1' else 'INROOM_REPLAY_r%s.txt' % a.round)).write_text(txt + '\n')


if __name__ == '__main__':
    main()
