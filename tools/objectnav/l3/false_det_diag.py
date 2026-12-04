"""Diagnosis of failed stops of a find run (EVALUATOR-ONLY, descriptive; journal L3-sequential 01/12).
For each episode that called STOP without success: the stopped candidate (views / best score per category, confirmed,
fallback) and the GT objects near its centroid (region objects of p2b_gt, same level). Class:
  no_same_class  : no GT object of the goal class within NEAR_M of the candidate (detector false positive)
  same_class     : a GT object of the goal class within NEAR_M (right class, wrong instance / room, or too far)
  python3 -I tools/objectnav/l3/false_det_diag.py <run dir> [gt dir]
"""
import collections as C, gzip, json, math, os, sys
from pathlib import Path

NEAR_M = 1.5
CLASS_WORDS = dict(chair=('chair',), bed=('bed',), sofa=('sofa', 'couch'), toilet=('toilet',),
                   tv_monitor=('tv', 'television', 'monitor'), plant=('plant',))
run = Path(sys.argv[1]); gtd = Path(sys.argv[2] if len(sys.argv) > 2 else 'runs/objectnav/l3-p2b-gt')
outc = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'score-0.25m-outcomes.jsonl')}
gts, rows = {}, []
is_cls = lambda n, cat: any(w in n.split() or n.endswith(w) for w in CLASS_WORDS[cat])
for line in open(run / 'trajectories.jsonl'):
    t = json.loads(line); o = outc[t['uid']]
    if o['success'] or not o['called_stop']:
        continue
    p = t['diagnostics']['policy']; cat = p['target']; st = p.get('stop') or {}
    f = p.get('find') or {}; res = f.get('result') or {}
    cand = next((c for c in p.get('candidates', []) if c['cid'] == st.get('cid')), None)
    scene = t['uid'].split('/')[2]
    sf = next(n for n in os.listdir(gtd) if n.endswith(scene + '.json.gz'))
    gt = gts.setdefault(sf, json.load(gzip.open(gtd / sf)))
    z = t['positions'][-1][1]
    near = []
    if cand:
        cx, cy = cand['centroid_xy']
        for rid, r in gt['regions'].items():
            if abs(r.get('floor_z', z) - z) > 1.0: continue
            for n, x, y in r['objects']:
                d = math.dist((x, y), (cx, cy))
                if d <= NEAR_M: near.append((round(d, 2), n, r['label']))
    near.sort()
    same = [x for x in near if is_cls(x[1], cat)]
    kind = 'no_candidate' if not cand else ('same_class' if same else 'no_same_class')
    rows.append(dict(uid=t['uid'].split('dev/')[-1], cat=cat, kind=kind, note=st.get('note'), dtg=round(o['dtg_end_m'], 2),
                     fail=o['failure_mode'], fallback=res.get('fallback'), steps=t['steps'],
                     cand=None if not cand else dict(views=cand['views'], best=cand['best'], confirmed=cand['confirmed'],
                                                      voxels=cand['voxels']),
                     dist_obj=st.get('distance_to_object_m'), same=same[:2], near=[(d, n) for d, n, _ in near[:6]],
                     region=near[0][2] if near else None))
for r in rows:
    print(json.dumps(r, ensure_ascii=False))
print('kinds', dict(C.Counter(r['kind'] for r in rows)), 'of', len(rows), 'failed stops')
