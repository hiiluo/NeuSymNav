"""Room-entry diagnostic of a LangMap room-task run (EVALUATOR-ONLY; journal L3-sequential 01/12, H3 headroom / proxy).

For every episode: the target regions T (GT regions holding the episode's target objects, as p2b_eval.task_outcome),
the robot path mapped to GT regions (Habitat (x, y_h, z_h) -> canonical (x, -z_h); 0.10 m cells, nearest region within
0.3 m, same floor), and:
  entered  : the robot was ever inside a region of T;
  t_entry  : first step inside T (None if never);
  pre_rooms: distinct other regions visited before t_entry (or before the end);
  in_T     : fraction of the steps spent inside T.
No sim, no policy change; semantic GT read here only.

  .venv/bin/python -I tools/objectnav/l3/room_entry_diag.py --run runs/objectnav/l3-l3b3-dev40 [--run ...] \
      --gt runs/objectnav/l3-p2b-gt --split dev
"""
import argparse, collections as C, gzip, json, os, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from p2b_eval import cells_of, locate  # noqa: E402

LEVEL_DZ = 1.0
NEAR_M = 0.3


def episode_rows(run: Path, gt_dir: str, eps):
    gts = {}
    outc = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'score-0.25m-outcomes.jsonl')}
    rows = []
    for line in open(run / 'trajectories.jsonl'):
        t = json.loads(line); uid = t['uid']; ep = eps.get(uid)
        if ep is None: continue
        sf = next(n for n in os.listdir(gt_dir) if n.endswith(ep.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(gt_dir, sf))))
        T = {gt['region_of'][o] for o in ep.target_object_ids if o in gt['region_of']}
        z0 = t['positions'][0][1]
        owner = {c: rid for rid, r in gt['regions'].items() if r.get('grid') and abs(r['floor_z'] - z0) < LEVEL_DZ
                 for c in cells_of(r['grid'])[1]}
        seq = [locate((p[0], -p[2]), owner, NEAR_M) for p in t['positions']]
        t_entry = next((i for i, g in enumerate(seq) if g in T), None)
        pre = {g for g in seq[:t_entry if t_entry is not None else len(seq)] if g is not None and g not in T}
        rows.append(dict(uid=uid.split('dev/')[-1].split('test/')[-1], room=ep.room_name, T=sorted(T), entered=t_entry is not None,
                         t_entry=t_entry, steps=len(seq), pre_rooms=len(pre),
                         in_T=sum(g in T for g in seq) / max(len(seq), 1), success=bool(outc[uid]['success']),
                         called_stop=bool(outc[uid].get('called_stop')), end_in_T=seq[-1] in T if seq else False))
    return rows


def summary(name, rows):
    out = ['== %s: %d episodes' % (name, len(rows))]
    for lab, sel in (('all', lambda r: True), ('success', lambda r: r['success']), ('failure', lambda r: not r['success'])):
        R = [r for r in rows if sel(r)]
        if not R: continue
        te = [r['t_entry'] for r in R if r['entered']]
        out.append('  %-8s n %2d  entered T %2d  never %2d  t_entry median %s mean %s  pre-entry other rooms mean %.2f  '
                   'time in T %.2f' % (lab, len(R), len(te), len(R) - len(te), int(np.median(te)) if te else None,
                                        int(np.mean(te)) if te else None, np.mean([r['pre_rooms'] for r in R]),
                                        np.mean([r['in_T'] for r in R])))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', action='append', required=True); ap.add_argument('--gt', required=True)
    ap.add_argument('--split', required=True); ap.add_argument('--habitat-data', default=None)
    ap.add_argument('--out', default=None)
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(a.habitat_data or DEFAULT_HABITAT_DATA))}
    out = ['room-entry diagnostic (evaluator-only), split %s, GT %s' % (a.split, a.gt)]
    per = {}
    for r in a.run:
        rows = episode_rows(Path(r), a.gt, eps); per[Path(r).name] = rows
        out += summary(Path(r).name, rows)
        out.append('  failures:')
        for x in rows:
            if not x['success']:
                out.append('    %-22s %-12s entered %-5s t_entry %4s / %3d steps  pre-rooms %d  in T %.2f' % (
                    x['uid'], x['room'], x['entered'], x['t_entry'], x['steps'], x['pre_rooms'], x['in_T']))
    txt = '\n'.join(out); print(txt)
    if a.out:
        Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
