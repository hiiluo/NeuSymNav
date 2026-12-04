"""Room-segmentation coverage replay, P2b metric (EVALUATOR-ONLY; journal L3-sequential 01/12, step 2).

Replays the recorded depth frames of a run (same input as tools/objectnav/b4/room_gate_a.py: depth_small_cm, stride 20)
into IncrementalRooms with each variant, segments every --every frames and at the end, and at the last frame measures,
as tools/objectnav/l3/p2b_eval.py: observed GT regions (>= COVER of their cells seen), greedy one-to-one match by IoU >=
MATCH_IOU, matched share, unmatched agent rooms, and the share of observed target regions that are matched.

  python3 -I tools/objectnav/l3/seg_match_replay.py --run runs/objectnav/l3-p2b-dev40 --gt runs/objectnav/l3-p2b-gt \
      --split dev --variants 'V0={};S1k3={"high_min_bins":3}' --out runs/objectnav/l3-seg-s1s2/MATCH_dev40.txt
"""
import argparse, collections as C, gzip, json, os, sys
from types import SimpleNamespace
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from p2b_eval import COVER, LEVEL_DZ, MATCH_IOU, cells_of  # noqa: E402
from neusymnav.objectnav.l3.p2b import snapshot  # noqa: E402
from neusymnav.objectnav.paper.b4.rooms import IncrementalRooms, RoomSegConfig  # noqa: E402

DEPTH_STRIDE, DEPTH_OFF = 20, 10


def final_grid(frames, positions, over, every):
    seg = IncrementalRooms(RoomSegConfig(**over))
    base = 0.0
    for i, fr in enumerate(frames):
        base = float(positions[min(fr['step'], len(positions) - 1)][1])
        d = np.asarray(fr['depth_small_cm'], np.float64) / 100.0
        seg.add_depth(d, d > 0, fr['K'], fr['T_world_camera'], base, DEPTH_STRIDE, DEPTH_OFF, DEPTH_OFF)
        if (i + 1) % every == 0 or i == len(frames) - 1:
            seg.segment()
    return snapshot(seg, SimpleNamespace(nodes=[]), step=0, views=len(frames), robot_z=base)


def match_stats(snap, gt, T):
    z = snap['robot_z']
    G = {rid: cells_of(r['grid'])[1] for rid, r in gt['regions'].items() if r.get('grid') and abs(r['floor_z'] - z) < LEVEL_DZ}
    A = cells_of(snap['grid']) if snap.get('grid') else {}
    A.pop(0, None)
    seen = set().union(*A.values()) if A else set()
    O = {g for g, cs in G.items() if len(cs & seen) >= COVER * len(cs)}
    pairs = sorted(((len(G[g] & A[a]) / len(G[g] | A[a]), g, a) for g in G for a in A if G[g] & A[a]), reverse=True)
    match, used = {}, set()
    for iou, g, a in pairs:
        if iou < MATCH_IOU: break
        if g in match or a in used: continue
        match[g] = a; used.add(a)
    To = T & O
    out = dict(observed=len(O), matched=len(set(match) & O), agent=len(A), agent_unmatched=len(A) - len(used),
               t_obs=len(To), t_matched=len(To & set(match)))
    for g in O:                                                   # per GT label: observed / matched
        lab = gt['regions'][g]['label']
        out['obs:' + lab] = out.get('obs:' + lab, 0) + 1
        out['mat:' + lab] = out.get('mat:' + lab, 0) + (g in match)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--gt', required=True); ap.add_argument('--split', required=True)
    ap.add_argument('--variants', required=True); ap.add_argument('--every', type=int, default=5)
    ap.add_argument('--out', required=True); ap.add_argument('--habitat-data', default=None)
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(a.habitat_data or DEFAULT_HABITAT_DATA))}
    variants = {}
    for item in filter(None, a.variants.split(';')):
        k, js = item.split('=', 1); variants[k] = dict(json.loads(js), flood='geodesic')
    run = Path(a.run); gts = {}
    tot = {k: C.Counter() for k in variants}
    lines = ['segmentation coverage replay (P2b metric, final frame): run %s, every %d, variants %s'
             % (run.name, a.every, json.dumps(variants))]
    for line in open(run / 'trajectories.jsonl'):
        rec = json.loads(line); ep = eps.get(rec['uid'])
        ev = run / 'evidence' / (rec['uid'].replace('/', '_').replace('#', '_') + '.jsonl.gz')
        if ep is None or not ev.exists(): continue
        sf = next(n for n in os.listdir(a.gt) if n.endswith(ep.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        T = {gt['region_of'][o] for o in ep.target_object_ids if o in gt['region_of']}
        frames = [json.loads(l) for l in gzip.open(ev)]
        row = []
        for k, over in variants.items():
            s = match_stats(final_grid(frames, rec['positions'], over, a.every), gt, T)
            tot[k].update(s); row.append('%s %d/%d t %d/%d' % (k, s['matched'], s['observed'], s['t_matched'], s['t_obs']))
        lines.append('  %-36s %s' % (rec['uid'].split('dev/')[-1], ' | '.join(row)))
        print(lines[-1], flush=True)
    lines.append('== totals')
    for k, t in tot.items():
        lines.append('  %-6s observed GT regions %d, matched %.3f; agent rooms %d, unmatched %.3f; target regions observed %d, '
                     'matched %.3f (unmatched %.3f)' % (k, t['observed'], t['matched'] / max(t['observed'], 1), t['agent'],
                                                       t['agent_unmatched'] / max(t['agent'], 1), t['t_obs'],
                                                       t['t_matched'] / max(t['t_obs'], 1), 1 - t['t_matched'] / max(t['t_obs'], 1)))
    for k, t in tot.items():
        labs = sorted({x[4:] for x in t if x.startswith('obs:')}, key=lambda l: -t['obs:' + l])
        lines.append('  %-6s by label: %s' % (k, ', '.join('%s %d/%d' % (l, t['mat:' + l], t['obs:' + l]) for l in labs[:8])))
    txt = '\n'.join(lines); print('\n'.join(lines[-2 * len(tot) - 1:]))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
