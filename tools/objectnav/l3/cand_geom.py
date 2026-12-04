#!/usr/bin/env python3
"""Offline 3-D geometry of every memory candidate of a recorded run (REPLAY INFRASTRUCTURE; journal L3-sequential 02/12,
detector track D: object-size plausibility).

Rebuilds each candidate's point set like the runtime memory does: every recorded detection assigned to the candidate
(evidence `detections[*].cid`) is back-projected with depth re-rendered at T_world_camera (rerender_embed geometry; the
runtime depth matches within ~3 mm), depth <= MAX_DEPTH_M, then fused into 5 cm voxels. Per candidate it stores:
  n_vox; L, W = 5-95 % spread along the two principal floor-plane axes (m); z_lo, z_hi = 5 / 95 % height above the
  start floor (m); per-label view counts. No semantic GT is read.

  PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python tools/objectnav/l3/cand_geom.py --run runs/objectnav/l3-nsadj-dev40 \
      --split dev --out runs/objectnav/l3-nsadj-dev40/CAND_GEOM.jsonl
"""
import argparse, collections as C, gzip, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from rerender_embed import open_sim, render_at  # noqa: E402
from neusymnav.objectnav.detector_eval.masks import rle_decode  # noqa: E402
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA  # noqa: E402
from neusymnav.objectnav.langmap_episodes import load_langmap_set  # noqa: E402

VOXEL_M = 0.05
MAX_DEPTH_M = 5.0
STRIDE = 4          # mask pixel subsampling


def geometry(vox: np.ndarray, floor_z: float) -> dict:
    p = (vox.astype(np.float64) + 0.5) * VOXEL_M
    xy = p[:, :2] - p[:, :2].mean(0)
    if len(p) >= 3:
        _, _, vt = np.linalg.svd(xy, full_matrices=False)
        proj = xy @ vt.T
        ext = np.percentile(proj, 95, axis=0) - np.percentile(proj, 5, axis=0)
    else:
        ext = np.zeros(2)
    z = p[:, 2] - floor_z
    return dict(n_vox=int(len(p)), L=round(float(ext.max()), 3), W=round(float(ext.min()), 3),
                z_lo=round(float(np.percentile(z, 5)), 3), z_hi=round(float(np.percentile(z, 95)), 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--split', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    by_scene = {e.scene_short: e for e in eps.values()}   # ObjectNav runs on the same scenes: scene assets only
    run, out = Path(a.run), Path(a.out)
    done = {json.loads(l)['uid'] for l in open(out)} if out.exists() else set()
    sim, key = None, None
    try:
        with open(out, 'a') as fo:
            for line in open(run / 'trajectories.jsonl'):
                t = json.loads(line); uid = t['uid']; ep = eps.get(uid) or by_scene.get(uid.split('/')[2] if uid.count('/') >= 3 else '')
                tag = uid.replace('/', '_').replace('#', '_')
                ev = run / 'evidence' / (tag + '.jsonl.gz')
                if ep is None or not ev.exists() or uid in done: continue
                frames = [json.loads(l) for l in gzip.open(ev)]
                K = np.asarray(frames[0]['K'], np.float64)
                hfov = math.degrees(2 * math.atan(640 / 2 / K[0, 0]))
                if key != (ep.scene_path, round(hfov, 3)):
                    if sim is not None: sim.close()
                    sim, key = open_sim(ep.scene_path, ep.runtime_dataset_config, hfov), (ep.scene_path, round(hfov, 3))
                floor_z = float(t['positions'][0][1])
                vox, labs, scores = C.defaultdict(set), C.defaultdict(C.Counter), C.defaultdict(list)
                for fr in frames:
                    dets = [d for d in fr['detections'] if d.get('cid') is not None and d.get('rle')]
                    if not dets: continue
                    _, depth = render_at(sim, fr['T_world_camera'])
                    T = np.asarray(fr['T_world_camera'], np.float64)
                    for d in dets:
                        cid = int(d['cid'])
                        labs[cid][d.get('goal') or d['label']] += 1
                        scores[cid].append((d.get('goal') or d['label'], float(d['score'])))
                        m = rle_decode(d['rle'])[::STRIDE, ::STRIDE]
                        dd = depth[::STRIDE, ::STRIDE]
                        m &= (dd > 0.05) & (dd <= MAX_DEPTH_M)
                        vs, us = np.nonzero(m)
                        if not len(us): continue
                        z = dd[vs, us].astype(np.float64); u, v = us * STRIDE, vs * STRIDE
                        pc = np.stack([(u - K[0, 2]) / K[0, 0] * z, (v - K[1, 2]) / K[1, 1] * z, z, np.ones_like(z)])
                        pw = (T @ pc)[:3].T
                        vox[cid].update(map(tuple, np.floor(pw / VOXEL_M).astype(np.int64).tolist()))
                for cid, s in vox.items():
                    g = geometry(np.array(sorted(s)), floor_z)
                    fo.write(json.dumps(dict(uid=uid, cid=cid, labs=dict(labs[cid]), **g)) + '\n')
                fo.flush()
                print('%s: %d candidates' % (uid, len(vox)), flush=True)
    finally:
        if sim is not None: sim.close()


if __name__ == '__main__':
    main()
