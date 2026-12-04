"""Point-wise hall-ness at goal candidates (EVALUATOR-ONLY; journal L3-sequential 01/12, hallway study).

Halls are mostly merged into neighbouring rooms by the segmentation (S1k3 matches 12/34 GT halls), so a room-level
classifier rarely sees a hall. This tool measures local features at every goal-category candidate of a run, on the
replayed paper obstacle map (explore_replay.Ctx) and the objects seen so far, LAST_K steps after the candidate's last
sighting (or at the episode end):
  kb_local : distinct KB furniture labels within R_OBJ of the candidate (excluding the episode's goal label);
  anchor   : a closed-room anchor (bed, toilet, bathtub, fridge, oven, sink, dishwasher, washing machine) within R_OBJ;
  width    : 2 x the largest free-space clearance within R_WIDTH of the candidate (corridor width proxy);
  open_dirs: number of distinct unknown / frontier directions (8 sectors) within R_OPEN — transit spaces see many.
Label: the candidate centre lies in a GT region labelled Hall (or "Tie: Hall & ..."). Reports per-feature rates.

  PYTHONPATH=src .venv/bin/python tools/objectnav/l3/hall_point_replay.py --run runs/objectnav/l3-l3b3-dev40 \
      --emb runs/objectnav/l3-rerender/l3-l3b3-dev40 --gt runs/objectnav/l3-p2b-gt --split dev --out <txt>
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

import numpy as np
from scipy import ndimage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from explore_replay import Ctx, LABEL_OF  # noqa: E402
from p2b_eval import cells_of, locate  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402
from neusymnav.objectnav.l3.room_scope import room_types  # noqa: E402

R_OBJ, R_WIDTH, R_OPEN = 1.5, 1.0, 2.5
ANCHORS = {'bed', 'toilet', 'bathtub', 'fridge', 'oven', 'sink', 'dishwasher', 'washing machine'}


def features(ctx, step, cxy, goal_label):
    m = ctx.map
    objs = [(n, xy) for f, n, xy in ctx.objs if f <= step and math.dist(xy, cxy) <= R_OBJ]
    kb = {ctx.clf.label(n) for n, _ in objs} - {None, ctx.clf.label(goal_label)}
    anchor = any(n in ANCHORS or ctx.clf.label(n) in ANCHORS for n, _ in objs)
    free = m.level.explored & ~m.level.obstacle
    r, c = m.cell(cxy); k = int(R_WIDTH / m.res); kk = int(R_OPEN / m.res)
    r0, r1, c0, c1 = max(0, r - kk), r + kk + 1, max(0, c - kk), c + kk + 1
    win = free[r0:r1, c0:c1]
    dt = ndimage.distance_transform_edt(win) * m.res
    rr, cc = np.ogrid[r0 - r:r1 - r, c0 - c:c1 - c]
    near = (rr * rr + cc * cc) <= k * k
    width = 2 * float(dt[near].max()) if near.any() and win.any() else 0.0
    unk = ~m.level.explored[r0:r1, c0:c1]
    ring = ((rr * rr + cc * cc) <= kk * kk) & ((rr * rr + cc * cc) >= (kk // 2) ** 2)
    ang = np.arctan2(np.broadcast_to(rr, unk.shape), np.broadcast_to(cc, unk.shape))
    sect = ((ang[unk & ring] + math.pi) / (2 * math.pi) * 8).astype(int) % 8
    open_dirs = len(set(sect.tolist()))
    return dict(kb_local=len(kb), anchor=anchor, width=width, open_dirs=open_dirs)


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'emb', 'gt', 'split', 'out'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--kb', default='configs/objectnav/kb/nssearch-kb-v2.json')
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    md = Path('local-assets/models/b3/siglip2-base-patch16-224')
    texts = json.loads((md / 'texts.json').read_text()); temb = np.load(md / 'text.npy').astype(np.float32)
    text = {t: temb[i] for i, t in enumerate(texts)}
    kb = json.loads(Path(a.kb).read_text())
    clf = RoomTypeV3.load(a.kb, 'configs/taxonomy-v1.json', 'configs/objectnav/l3/room-alias-v1.json')
    run = Path(a.run); gts = {}; rows = []
    for line in open(run / 'trajectories.jsonl'):
        rec = json.loads(line); ep = eps.get(rec['uid'])
        tag = rec['uid'].replace('/', '_').replace('#', '_')
        ev, em = run / 'evidence' / (tag + '.jsonl.gz'), Path(a.emb) / (tag + '.npz')
        types = sorted(room_types(getattr(ep, 'room_name', '') or '')) if ep else []
        if ep is None or not ev.exists() or not em.exists() or not types: continue
        z = np.load(em); embs = {int(s): e for s, e in zip(z['step'], z['emb'])}
        frames = [json.loads(l) for l in gzip.open(ev)]
        sf = next(x for x in os.listdir(a.gt) if x.endswith(ep.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        ctx = Ctx(rec, frames, embs, text, types, clf, kb)
        goal = LABEL_OF.get(ctx.target, ctx.target)
        cands = [c for c in rec['diagnostics']['policy'].get('candidates', []) if c['views'].get(ctx.target)]
        at = {}
        for c in cands:
            at.setdefault(min(c['last_frame'] + 10, len(frames) - 1), []).append(c)
        z0 = rec['positions'][0][1]
        owner = {cell: g for g, r in gt['regions'].items() if r.get('grid') and abs(r['floor_z'] - z0) < 1.0
                 for cell in cells_of(r['grid'])[1]}
        for i in range(len(frames)):
            s, _ = ctx.step(i)
            for c in at.get(i, []):
                g = locate(tuple(c['centroid_xy']), owner, 0.5)
                lab = gt['regions'][g]['label'] if g else None
                if lab is None: continue
                f = features(ctx, s, tuple(c['centroid_xy']), goal)
                rows.append(dict(f, hall='Hall' in lab, lab=lab, uid=rec['uid'].split('dev/')[-1]))
        print(rec['uid'], len(rows), flush=True)
    H = [r for r in rows if r['hall']]; O = [r for r in rows if not r['hall']]
    out = ['hall point features at goal candidates: run %s; candidates with a GT region: hall %d, other %d' % (run.name, len(H), len(O))]
    tests = {'kb_local == 0': lambda r: r['kb_local'] == 0, 'kb_local <= 1': lambda r: r['kb_local'] <= 1,
             'no anchor': lambda r: not r['anchor'], 'width <= 1.6 m': lambda r: r['width'] <= 1.6,
             'width <= 2.0 m': lambda r: r['width'] <= 2.0, 'open_dirs >= 3': lambda r: r['open_dirs'] >= 3,
             'kb_local <= 1 & no anchor & width <= 2.0': lambda r: r['kb_local'] <= 1 and not r['anchor'] and r['width'] <= 2.0}
    for k, fn in tests.items():
        ph, po = np.mean([fn(r) for r in H]) if H else float('nan'), np.mean([fn(r) for r in O]) if O else float('nan')
        out.append('  %-42s hall %.2f  other %.2f  LR %.2f' % (k, ph, po, ph / max(po, 1e-3)))
    for r in H:
        out.append('    hall cand %-22s %-26s kb %d anchor %s width %.2f open %d' % (r['uid'], r['lab'], r['kb_local'], r['anchor'], r['width'], r['open_dirs']))
    txt = '\n'.join(out); print(txt); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
