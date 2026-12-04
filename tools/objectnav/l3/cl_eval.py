"""CL recognition accuracy (EVALUATOR-ONLY; journal L3-sequential 02/12): detector majority label vs CL label against the
nearest GT goal-like object within 0.75 m of each candidate centroid.

  python3 tools/objectnav/l3/cl_eval.py --run runs/objectnav/l3-l3b3-dev40 --crops runs/objectnav/l3-rerender/l3-l3b3-dev40-crops \
      --gt runs/objectnav/l3-p2b-gt
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cl_labels import cl_labels  # noqa: E402

GT_MAP = {'couch': 'sofa', 'sofa': 'sofa', 'chair': 'chair', 'armchair': 'chair', 'bed': 'bed', 'tv': 'television',
          'led tv': 'television', 'television': 'television', 'plant': 'plant', 'flower': 'plant', 'toilet': 'toilet'}
DET = {'tv_monitor': 'television'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--crops', required=True); ap.add_argument('--gt', required=True)
    a = ap.parse_args()
    gts = {}; conf = {'det': C.Counter(), 'cl': C.Counter()}; per = C.Counter()
    for line in open(Path(a.run) / 'trajectories.jsonl'):
        t = json.loads(line); tag = t['uid'].replace('/', '_').replace('#', '_')
        npz = Path(a.crops) / (tag + '.npz')
        if not npz.exists(): continue
        cl = cl_labels(npz); scene = t['uid'].split('/')[2]
        sf = next(n for n in os.listdir(a.gt) if n.endswith(scene + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        gobj = [(GT_MAP[o[0]], (o[1], o[2])) for r in gt['regions'].values() for o in r['objects'] if o[0] in GT_MAP]
        for c in t['diagnostics']['policy'].get('candidates', []):
            if c['cid'] not in cl: continue
            xy = tuple(c['centroid_xy'])
            near = sorted((math.dist(xy, p), lab) for lab, p in gobj if math.dist(xy, p) <= 0.75)
            truth = near[0][1] if near else 'none'
            det = max(c['views'], key=lambda k: c['views'][k]); det = DET.get(det, det)
            per[truth] += 1
            conf['det'][(truth, det)] += 1; conf['cl'][(truth, cl[c['cid']])] += 1
    for k in ('det', 'cl'):
        tot = sum(v for (tr, _), v in conf[k].items() if tr != 'none')
        ok = sum(v for (tr, p), v in conf[k].items() if tr != 'none' and tr == p)
        print('%-3s label accuracy on candidates with a GT goal object: %.3f (%d/%d)' % (k, ok / max(tot, 1), ok, tot))
        for tr in sorted(per):
            row = {p: v for (t_, p), v in conf[k].items() if t_ == tr}
            print('    truth %-10s n %3d -> %s' % (tr, per[tr], dict(sorted(row.items(), key=lambda x: -x[1]))))


if __name__ == '__main__':
    main()
