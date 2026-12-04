#!/usr/bin/env python3
"""Candidate table for detector-track analysis (EVALUATOR-ONLY; journal L3-sequential 02/12, detector track D).

Joins, per memory candidate of a run: policy diagnostics (views, best, confirmed, rejected, stop), per-detection GT
(det_gt.py -> majority annotated instance over the candidate's detections), replay geometry (cand_geom.py) and
SigLIP2 crop embeddings (crop_embed.py). Adds whether the GT instance is one of the episode's goal objects.

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/cand_table.py --run <run dir> --data <dir with DET_GT.jsonl,
      CAND_GEOM.jsonl, crops/> --kind langmap|objectnav --split dev --out <CAND_TABLE.pkl>
"""
import argparse, collections as C, json, os, pickle, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from cand_gt import GT_CLASS  # noqa: E402


def goal_ids(kind, split):
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA, load_episode_set
    if kind == 'langmap':
        from neusymnav.objectnav.langmap_episodes import load_langmap_set
        return {e.uid: {g.object_id for g in e.goals} for e in load_langmap_set('langmap_room', split, Path(DEFAULT_HABITAT_DATA))}
    return {e.uid: {g.object_id for g in e.goals} for e in load_episode_set('hm3d_v2', 'val', Path(DEFAULT_HABITAT_DATA))}


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'data', 'kind', 'split', 'out'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--radius', default='0.25m', help='score file suffix for success (langmap 0.25m, objectnav 0.1m)')
    a = ap.parse_args()
    run, data = Path(a.run), Path(a.data)
    gids = goal_ids(a.kind, a.split)
    sc = run / ('score-%s-outcomes.jsonl' % a.radius)
    if not sc.exists():
        sc = run / 'trajectories-outcomes.jsonl'          # paper-mode ObjectNav runs (L1)
    outc = {json.loads(l)['uid']: json.loads(l) for l in open(sc)} if sc.exists() else {}
    det = C.defaultdict(list)
    for l in open(data / 'DET_GT.jsonl'):
        d = json.loads(l); det[(d['uid'], d['cid'])].append(d)
    geo = {}
    for l in open(data / 'CAND_GEOM.jsonl'):
        g = json.loads(l); geo[(g['uid'], g['cid'])] = g
    rows = []
    for line in open(run / 'trajectories.jsonl'):
        t = json.loads(line); uid = t['uid']; pol = t['diagnostics']['policy']
        tag = uid.replace('/', '_').replace('#', '_')
        cf = data / 'crops' / (tag + '.npz')
        cr = np.load(cf) if cf.exists() else None
        stop = pol.get('stop') or {}
        o = outc.get(uid, {})
        for c in pol.get('candidates', []):
            k = (uid, c['cid']); ds = det.get(k, [])
            inst = C.Counter((d['gt_id'], d['gt_name']) for d in ds if d['gt_id'])
            (gid, gname), n = inst.most_common(1)[0] if inst else ((0, ''), 0)
            g = geo.get(k, {})
            crops = None
            if cr is not None and 'crop_cid' in cr.files:
                m = cr['crop_cid'] == c['cid']
                crops = cr['crop_emb'][m].astype(np.float32) if m.any() else None
            rows.append(dict(uid=uid, scene=uid.split('/')[2], cid=c['cid'], target=pol['target'],
                             success=bool(o.get('success')), stopped_here=stop.get('cid') == c['cid'],
                             stop_note=stop.get('note'), views=c['views'], best=c['best'], confirmed=c['confirmed'],
                             rejected=c['rejected'], first_frame=c.get('first_frame', 0), labs=C.Counter(d['goal'] for d in ds),
                             gt_id=gid, gt_name=gname, gt=GT_CLASS.get(gname, 'other' if gname else 'none'),
                             purity=n / max(1, len(ds)), is_goal=gid in gids.get(uid, set()),
                             n_vox=g.get('n_vox'), L=g.get('L'), W=g.get('W'), z_lo=g.get('z_lo'), z_hi=g.get('z_hi'),
                             crops=crops))
    pickle.dump(rows, open(a.out, 'wb'))
    print('%d candidates, %d with GT, %d with crops -> %s' % (len(rows), sum(r['gt_id'] > 0 for r in rows),
                                                               sum(r['crops'] is not None for r in rows), a.out))


if __name__ == '__main__':
    main()
