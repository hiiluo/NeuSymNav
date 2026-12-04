#!/usr/bin/env python3
"""Did the robot know the room it was sweeping on the way was not the requested one? (EVALUATOR-ONLY, offline; journal
L3-sequential 03/12, after the SPL breakdown.)

Joins the per-step waste of spl_breakdown.py (<run>/SPL_BREAKDOWN.jsonl: w = moved - geodesic progress, phase, GT region)
with the replayed room belief at that step (explore_replay.Ctx, as stay_diag.py):
  dec : NS decision of the robot's current HOV-SG room (A / D / R, best over the instruction's room types; 'none' = no
        segmented room under the robot yet), recomputed every --every steps and held until the next one;
  pT  : view room probability of the instruction types, mean of the last 5 SigLIP views (softmax over the 8 KB prompts).
Truth (evaluator side): is the GT region under the robot of one of the instruction's room types (room_types of its label).
Reported for the waste made before the robot first entered a target region (pre_entry) outside it:
  - waste by decision, and how right the decision was (R on a GT non-target-type room = right);
  - per transit visit (maximal run of steps in one GT region): waste before the first R and after it.

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/transit_room_diag.py --run runs/objectnav/l3-nsadj-dev40 \
      --emb runs/objectnav/l3-rerender/l3-nsadj-dev40 --gt runs/objectnav/l3-p2b-gt --split dev \
      --out runs/objectnav/l3-nsadj-dev40/TRANSIT_ROOM_DIAG.txt
"""
import argparse, collections as C, gzip, json, os, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from explore_replay import Ctx  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402
from neusymnav.objectnav.l3.room_scope import room_types  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'emb', 'gt', 'split', 'out'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--every', type=int, default=5)
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    md = Path('local-assets/models/b3/siglip2-base-patch16-224')
    texts = json.loads((md / 'texts.json').read_text()); temb = np.load(md / 'text.npy').astype(np.float32)
    text = {t: temb[i] for i, t in enumerate(texts)}
    kbp = 'configs/objectnav/kb/nssearch-kb-v2.json'; kb = json.loads(Path(kbp).read_text())
    clf = RoomTypeV3.load(kbp, 'configs/taxonomy-v1.json', 'configs/objectnav/l3/room-alias-v1.json')
    run = Path(a.run)
    brk = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'SPL_BREAKDOWN.jsonl')}
    gts = {}
    W = {g: C.Counter() for g in ('success', 'failure')}          # (dec, truth) -> waste, pre_entry outside T
    visits = {g: [] for g in ('success', 'failure')}
    PT = {g: C.defaultdict(list) for g in ('success', 'failure')}   # GT kind of the room under the robot -> view pT per step
    DEC = {g: C.Counter() for g in ('success', 'failure')}
    lines = ['transit-room diagnostic: run %s, every %d steps (evaluator-only)' % (run.name, a.every)]
    for line in open(run / 'trajectories.jsonl'):
        rec = json.loads(line); u = rec['uid']; ep = eps.get(u); b = brk.get(u)
        tag = u.replace('/', '_').replace('#', '_')
        ev, em = run / 'evidence' / (tag + '.jsonl.gz'), Path(a.emb) / (tag + '.npz')
        types = sorted(room_types(getattr(ep, 'room_name', '') or '')) if ep else []
        if ep is None or b is None or not ev.exists() or not em.exists() or not types:
            continue
        z = np.load(em); embs = {int(s): e for s, e in zip(z['step'], z['emb'])}
        frames = [json.loads(l) for l in gzip.open(ev)]
        sf = next(x for x in os.listdir(a.gt) if x.endswith(ep.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        ctx = Ctx(rec, frames, embs, text, types, clf, kb)
        dec_at, pT_at, cur = {}, {}, ('none', None)
        for i in range(len(frames)):
            s, xy = ctx.step(i)
            if i % a.every == 0:
                d, _ = ctx.current_room_decision(s, xy)
                q = [p for _, p in ctx.recent[-5:]]
                cur = (d or 'none', float(np.mean([p[ctx.scope].sum() for p in q])) if q else None)
            dec_at[s], pT_at[s] = cur
        grp = 'success' if b['success'] else 'failure'
        last = ('none', None)
        run_rid, vis = None, None
        for x in b['steps']:
            t = x['t']
            if t in dec_at: last = (dec_at[t], pT_at[t])
            if x['rid'] is not None and last[1] is not None:
                lab_ = gt['regions'][x['rid']]['label']
                kind = 'T' if x['region'] == 'T' else ('target_type' if set(room_types(lab_)) & set(types) else 'other_type')
                PT[grp][kind].append(last[1]); DEC[grp][(kind, last[0])] += 1
            if x['phase'] != 'pre_entry' or x['region'] == 'T' or x['rid'] is None:
                run_rid = None; continue
            label = gt['regions'][x['rid']]['label']
            truth = 'target_type' if set(room_types(label)) & set(types) else 'other_type'
            W[grp][(last[0], truth)] += x['w']
            if x['rid'] != run_rid:
                run_rid = x['rid']
                vis = dict(uid=u.split('dev/')[-1], rid=x['rid'], label=label, truth=truth, t0=t, first_R=None,
                           w_before_R=0.0, w_after_R=0.0, moved=0.0, pT=[])
                visits[grp].append(vis)
            if last[0] == 'R' and vis['first_R'] is None: vis['first_R'] = t
            vis['w_after_R' if vis['first_R'] is not None else 'w_before_R'] += x['w']; vis['moved'] += x['s']
            if last[1] is not None: vis['pT'].append(last[1])
        print('%s done' % u, flush=True)
    for grp in ('success', 'failure'):
        tot = sum(W[grp].values())
        lines.append('\n== %s: pre-entry waste outside the target region %.1f m' % (grp, tot))
        for truth in ('other_type', 'target_type'):
            sub = {d: W[grp][(d, truth)] for d in ('none', 'D', 'R', 'A')}
            lines.append('  GT room %-11s %.1f m: ' % (truth, sum(sub.values())) +
                         '  '.join('%s %.1f m (%.0f %%)' % (d, v, 100 * v / max(sum(sub.values()), 1e-9)) for d, v in sub.items()))
        V = [v for v in visits[grp] if v['moved'] > 1.0 and v['truth'] == 'other_type']
        if V:
            wb = sum(v['w_before_R'] for v in V); wa = sum(v['w_after_R'] for v in V)
            delay = [v['first_R'] - v['t0'] for v in V if v['first_R'] is not None]
            lines.append('  transit visits in other-type rooms (moved > 1 m): %d; R reached in %d (median %s steps after entering); '
                         'waste before R %.1f m, after R %.1f m' % (len(V), len(delay), int(np.median(delay)) if delay else None, wb, wa))
            pts = [np.mean(v['pT']) for v in V if v['pT']]
            if pts:
                lines.append('  view P(instruction room types) inside these rooms: median %.2f, >= 0.5 in %d / %d visits' % (
                    np.median(pts), sum(p >= 0.5 for p in pts), len(pts)))
            lines.append('  largest transit visits (waste):')
            for v in sorted(V, key=lambda v: -(v['w_before_R'] + v['w_after_R']))[:12]:
                lines.append('    %-24s %-10s %-26s moved %5.1f  waste before R %5.1f after R %5.1f  first R +%s  view pT %s' % (
                    v['uid'], v['rid'], v['label'][:26], v['moved'], v['w_before_R'], v['w_after_R'],
                    None if v['first_R'] is None else v['first_R'] - v['t0'], '%.2f' % np.mean(v['pT']) if v['pT'] else None))
    lines.append('\n== room belief vs GT room under the robot, all moving steps (both groups)')
    for kind in ('T', 'target_type', 'other_type'):
        v = np.array(PT['success'][kind] + PT['failure'][kind])
        d = C.Counter()
        for g in DEC:
            d.update({k[1]: n for k, n in DEC[g].items() if k[0] == kind})
        if len(v):
            lines.append('  %-11s steps %4d  view pT median %.2f, >= 0.3 %.2f, >= 0.5 %.2f | NS decision %s' % (
                kind, len(v), np.median(v), np.mean(v >= 0.3), np.mean(v >= 0.5), dict(d)))
    txt = '\n'.join(lines); print(txt); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
