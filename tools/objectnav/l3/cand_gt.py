#!/usr/bin/env python3
"""GT class of every detector candidate of a run (EVALUATOR-ONLY; journal L3-sequential 02/12, detector track D).

For each memory candidate (policy diagnostics `candidates`): the GT objects (l3-p2b-gt region object lists, same level as
the start) within R_M of the candidate centroid; the candidate's GT class = goal class of the nearest such object whose
raw name maps to a goal class (GT_CLASS), else 'other:<nearest raw name>' or 'none'. Also marks whether the candidate is
one of the episode's target objects (within R_M of a goal position). Output: one JSON line per candidate.

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/cand_gt.py --run runs/objectnav/l3-nsadj-dev40 \
      --gt runs/objectnav/l3-p2b-gt --split dev --out runs/objectnav/l3-nsadj-dev40/CAND_GT.jsonl
"""
import argparse, gzip, json, math, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))

R_M = 1.0
LEVEL_DZ = 1.0
GT_CLASS = {
    'chair': 'chair', 'armchair': 'chair', 'dining chair': 'chair', 'desk chair': 'chair', 'sofa chair': 'chair',
    'camping chair': 'chair', 'folding chair': 'chair', 'office chair': 'chair',
    'couch': 'sofa', 'sofa': 'sofa',
    'bed': 'bed',
    'tv': 'tv_monitor', 'led tv': 'tv_monitor', 'television': 'tv_monitor',
    'toilet': 'toilet', 'toilet seat': 'toilet',
    'plant': 'plant', 'flowerpot': 'plant', 'decorative plant': 'plant', 'potted plant': 'plant', 'flower': 'plant',
    'flower vase': 'plant',   # goal instances of plant episodes (ObjectNav val dev scenes / LangMap dev), 02/12
}


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'gt', 'split', 'out'):
        ap.add_argument('--' + k, required=True)
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    run = Path(a.run); gts = {}; rows = []
    outc = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'score-0.25m-outcomes.jsonl')}
    for line in open(run / 'trajectories.jsonl'):
        t = json.loads(line); ep = eps.get(t['uid'])
        if ep is None: continue
        sf = next(n for n in os.listdir(a.gt) if n.endswith(ep.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        z0 = t['positions'][0][1]
        objs = [(o[0], (o[1], o[2])) for r in gt['regions'].values() if abs(r.get('floor_z', z0) - z0) < LEVEL_DZ
                for o in r['objects']]
        goals = [(g.position[0], -g.position[2]) for g in ep.goals]
        pol = t['diagnostics']['policy']; target = pol['target']
        for c in pol.get('candidates', []):
            xy = tuple(c['centroid_xy'])
            near = sorted((math.dist(xy, p), n) for n, p in objs if math.dist(xy, p) <= R_M)
            cls = next((GT_CLASS[n] for _, n in near if n in GT_CLASS), None)
            if cls is None:
                cls = 'other:' + near[0][1] if near else 'none'
            rows.append(dict(uid=t['uid'].split('dev/')[-1], target=target, success=bool(outc[t['uid']]['success']),
                             cid=c['cid'], views=c['views'], best=c['best'], rejected=c['rejected'],
                             confirmed=c['confirmed'], gt=cls, is_goal=min(math.dist(xy, g) for g in goals) <= R_M,
                             d_goal=round(min(math.dist(xy, g) for g in goals), 2),
                             near=[n for _, n in near[:4]]))
    Path(a.out).write_text(''.join(json.dumps(r) + '\n' for r in rows))
    print('%d candidates -> %s' % (len(rows), a.out))


if __name__ == '__main__':
    main()
