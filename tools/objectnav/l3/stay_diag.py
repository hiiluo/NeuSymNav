"""Stay opportunity (EVALUATOR-ONLY; journal L3-sequential 02/12): per step, is the robot inside a GT target region, and what
is the NS decision of its current HOV-SG room (explore_replay.Ctx.current_room_decision)? Counts exits from the target
region made while NS said A (a Stay rule could have kept the robot), and how often NS says A outside the target region
(a Stay rule would then hold the robot in a wrong room).

  PYTHONPATH=src .venv/bin/python tools/objectnav/l3/stay_diag.py --run runs/objectnav/l3-nsadj-dev40 \
      --emb runs/objectnav/l3-rerender/l3-nsadj-dev40 --gt runs/objectnav/l3-p2b-gt --split dev --out <txt>
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from explore_replay import Ctx  # noqa: E402
from p2b_eval import cells_of  # noqa: E402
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
    run = Path(a.run); gts = {}
    out = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'score-0.25m-outcomes.jsonl')}
    tot = C.Counter(); lines = ['stay diagnostic: run %s, every %d steps' % (run.name, a.every)]
    for line in open(run / 'trajectories.jsonl'):
        rec = json.loads(line); ep = eps.get(rec['uid']); tag = rec['uid'].replace('/', '_').replace('#', '_')
        ev, em = run / 'evidence' / (tag + '.jsonl.gz'), Path(a.emb) / (tag + '.npz')
        types = sorted(room_types(getattr(ep, 'room_name', '') or '')) if ep else []
        if ep is None or not ev.exists() or not em.exists() or not types: continue
        z = np.load(em); embs = {int(s): e for s, e in zip(z['step'], z['emb'])}
        frames = [json.loads(l) for l in gzip.open(ev)]
        sf = next(x for x in os.listdir(a.gt) if x.endswith(ep.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        Tr = {gt['region_of'][o] for o in ep.target_object_ids if o in gt['region_of']}
        tset = {c for g in Tr if gt['regions'][g].get('grid') for c in cells_of(gt['regions'][g]['grid'])[1]}
        ctx = Ctx(rec, frames, embs, text, types, clf, kb)
        prev_in, prev_dec, ep_exits_A = None, None, 0
        for i in range(len(frames)):
            s, xy = ctx.step(i)
            if i % a.every: continue
            inside = (int(math.floor(xy[0] / 0.1)), int(math.floor(xy[1] / 0.1))) in tset
            dec, _ = ctx.current_room_decision(s, xy)
            tot[('in' if inside else 'out', dec or 'none')] += 1
            if prev_in and not inside and prev_dec == 'A':
                ep_exits_A += 1
            prev_in, prev_dec = inside, dec
        ok = out[rec['uid']]['success']
        tot['exitA_ep_fail' if not ok and ep_exits_A else ('exitA_ep_ok' if ok and ep_exits_A else 'none')] += 1
        lines.append('  %-24s success %-5s exits from target room while NS said A: %d' % (rec['uid'].split('dev/')[-1], ok, ep_exits_A))
        print(lines[-1], flush=True)
    a_in, a_out = tot[('in', 'A')], tot[('out', 'A')]
    n_in = sum(v for k, v in tot.items() if isinstance(k, tuple) and k[0] == 'in')
    lines.append('NS current-room A while inside the target region: %d / %d samples (%.2f); A while outside: %d samples; '
                 'precision of A for "inside" %.2f' % (a_in, n_in, a_in / max(n_in, 1), a_out, a_in / max(a_in + a_out, 1)))
    lines.append('episodes with an exit from the target region while NS said A: failures %d, successes %d'
                 % (tot['exitA_ep_fail'], tot['exitA_ep_ok']))
    txt = '\n'.join(lines); print('\n'.join(lines[-2:])); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
