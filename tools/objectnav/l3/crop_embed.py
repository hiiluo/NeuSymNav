#!/usr/bin/env python3
"""SigLIP2 embeddings of goal-candidate crops re-rendered at the recorded camera poses (REPLAY INFRASTRUCTURE; journal
L3-sequential 02/12, candidate label cleaning CL). For each memory candidate of a run: up to --per-cand frames with the
candidate's highest-scored detections (recorded bbox), RGB re-rendered at T_world_camera (rerender_embed.render_at),
crop = bbox + 15 % margin, image embedding; stores the mean per candidate. No semantic GT is read.

  PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python tools/objectnav/l3/crop_embed.py --run runs/objectnav/l3-l3b3-dev40 \
      --split dev --out runs/objectnav/l3-rerender/l3-l3b3-dev40-crops
"""
import argparse, gzip, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from rerender_embed import open_sim, render_at  # noqa: E402
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA  # noqa: E402
from neusymnav.objectnav.langmap_episodes import load_langmap_set  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--split', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--per-cand', type=int, default=5)
    ap.add_argument('--model-dir', default='local-assets/models/b3/siglip2-base-patch16-224')
    a = ap.parse_args()
    from neusymnav.objectnav.paper.b3.clip_client import ClipClient
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    by_scene = {e.scene_short: e for e in eps.values()}   # ObjectNav runs on the same scenes: scene assets only
    run, out = Path(a.run), Path(a.out); out.mkdir(parents=True, exist_ok=True)
    clip = ClipClient(a.model_dir, device='GPU'); sim, key = None, None
    try:
        for line in open(run / 'trajectories.jsonl'):
            uid = json.loads(line)['uid']; ep = eps.get(uid) or by_scene.get(uid.split('/')[2] if uid.count('/') >= 3 else ''); tag = uid.replace('/', '_').replace('#', '_')
            ev, dst = run / 'evidence' / (tag + '.jsonl.gz'), out / (tag + '.npz')
            if ep is None or not ev.exists() or dst.exists(): continue
            frames = [json.loads(l) for l in gzip.open(ev)]
            hfov = math.degrees(2 * math.atan(640 / 2 / float(frames[0]['K'][0][0])))
            if key != (ep.scene_path, round(hfov, 3)):
                if sim is not None: sim.close()
                sim, key = open_sim(ep.scene_path, ep.runtime_dataset_config, hfov), (ep.scene_path, round(hfov, 3))
            by = {}
            for i, fr in enumerate(frames):
                for d in fr['detections']:
                    if d.get('cid') is not None and d.get('goal'):
                        by.setdefault(int(d['cid']), []).append((float(d['score']), i, d['bbox'], d.get('label', '')))
            cids, embs, ns, crops = [], [], [], []
            for cid, dets in sorted(by.items()):
                es = []
                for score, i, (x0, y0, x1, y1), lab in sorted(dets, reverse=True)[:a.per_cand]:
                    rgb, _ = render_at(sim, frames[i]['T_world_camera'])
                    mx, my = 0.15 * (x1 - x0), 0.15 * (y1 - y0)
                    c = rgb[max(0, int(y0 - my)):int(y1 + my) + 1, max(0, int(x0 - mx)):int(x1 + mx) + 1]
                    if c.shape[0] >= 8 and c.shape[1] >= 8:
                        es.append(clip.embed([np.ascontiguousarray(c)])[0])
                        crops.append((cid, lab, score, int(frames[i]['step']), es[-1]))
                if es:
                    e = np.mean(es, 0); cids.append(cid); embs.append(e / np.linalg.norm(e)); ns.append(len(es))
            np.savez_compressed(dst, cid=np.array(cids), emb=np.array(embs, np.float16), n=np.array(ns),
                                crop_cid=np.array([c[0] for c in crops], int), crop_label=np.array([c[1] for c in crops]),
                                crop_score=np.array([c[2] for c in crops]), crop_step=np.array([c[3] for c in crops], int),
                                crop_emb=np.array([c[4] for c in crops], np.float16).reshape(len(crops), -1))
            print('%s: %d candidates' % (uid, len(cids)), flush=True)
    finally:
        if sim is not None: sim.close()
        clip.close()


if __name__ == '__main__':
    main()
