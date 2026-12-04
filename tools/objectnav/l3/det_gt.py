#!/usr/bin/env python3
"""Per-detection semantic ground truth for a recorded run (EVALUATOR-ONLY; journal L3-sequential 02/12, detector track D).

For every recorded detection that belongs to a memory candidate (evidence `detections[*].cid`): render depth at the
frame's T_world_camera (rerender_embed geometry; the Habitat semantic sensor renders all-zero on this machine), back-
project up to N_PTS mask pixels to the canonical world frame, and look up the nearest vertex of the HM3D annotated mesh
(<scene>.semantic.glb vertex colours -> <scene>.semantic.txt ids/names; glb frame = canonical z-up frame) within
MAX_D_M. The majority instance gives gt_id / gt_name / gt_frac. Only offline analysis reads the output.

  PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python tools/objectnav/l3/det_gt.py --run runs/objectnav/l3-nsadj-dev40 \
      --split dev --out runs/objectnav/l3-nsadj-dev40/DET_GT.jsonl

One JSON line per detection: uid, step, cid, label, goal, score, gt_id, gt_name, gt_frac, n_pts. Resumable per episode.
"""
import argparse, gzip, json, math, sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'tools/objectnav/instance'))
from rerender_embed import open_sim, render_at  # noqa: E402
from hm3d_instances import _read_glb, _accessor, _srgb8, read_annotations  # noqa: E402
from neusymnav.objectnav.detector_eval.masks import rle_decode  # noqa: E402
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA  # noqa: E402
from neusymnav.objectnav.langmap_episodes import load_langmap_set  # noqa: E402

N_PTS = 300
MAX_D_M = 0.15


def mesh_index(semantic_glb: Path):
    ann = read_annotations(semantic_glb.with_suffix('.txt'))
    by_hex = {int(k, 16): v for k, v in ann.items()}
    gltf, binary = _read_glb(semantic_glb)
    P, I = [], []
    for mesh in gltf['meshes']:
        for prim in mesh['primitives']:
            pos = _accessor(gltf, binary, prim['attributes']['POSITION']).astype(np.float32)
            col = _srgb8(_accessor(gltf, binary, prim['attributes']['COLOR_0'])[:, :3])
            key = (col[:, 0] << 16) | (col[:, 1] << 8) | col[:, 2]
            uk, inv = np.unique(key, return_inverse=True)
            lut = np.array([by_hex[int(k)]['id'] if int(k) in by_hex else 0 for k in uk], np.int32)
            P.append(pos); I.append(lut[inv])
    names = {v['id']: v['name'] for v in ann.values()}
    return cKDTree(np.concatenate(P)), np.concatenate(I), names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--split', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    by_scene = {e.scene_short: e for e in eps.values()}   # ObjectNav runs on the same scenes: scene assets only
    run, out = Path(a.run), Path(a.out)
    done = {json.loads(l)['uid'] for l in open(out)} if out.exists() else set()
    sim, key, idx = None, None, {}
    rng = np.random.default_rng(0)
    try:
        with open(out, 'a') as fo:
            for line in open(run / 'trajectories.jsonl'):
                uid = json.loads(line)['uid']; ep = eps.get(uid) or by_scene.get(uid.split('/')[2] if uid.count('/') >= 3 else '')
                tag = uid.replace('/', '_').replace('#', '_')
                ev = run / 'evidence' / (tag + '.jsonl.gz')
                if ep is None or not ev.exists() or uid in done: continue
                frames = [json.loads(l) for l in gzip.open(ev)]
                K = np.asarray(frames[0]['K'], np.float64)
                hfov = math.degrees(2 * math.atan(640 / 2 / K[0, 0]))
                if key != (ep.scene_path, round(hfov, 3)):
                    if sim is not None: sim.close()
                    sim, key = open_sim(ep.scene_path, ep.runtime_dataset_config, hfov), (ep.scene_path, round(hfov, 3))
                if ep.scene_path not in idx:
                    idx.clear(); idx[ep.scene_path] = mesh_index(Path(ep.scene_path.replace('.basis.glb', '.semantic.glb')))
                tree, vid, names = idx[ep.scene_path]
                n = 0
                for fr in frames:
                    dets = [d for d in fr['detections'] if d.get('cid') is not None and d.get('rle')]
                    if not dets: continue
                    _, depth = render_at(sim, fr['T_world_camera'])
                    T = np.asarray(fr['T_world_camera'], np.float64)
                    for d in dets:
                        m = rle_decode(d['rle']) & (depth > 0.05) & (depth < 9.0)
                        vs, us = np.nonzero(m)
                        gid, frac = 0, 0.0
                        if len(us):
                            sel = rng.choice(len(us), min(N_PTS, len(us)), replace=False)
                            u, v = us[sel].astype(np.float64), vs[sel].astype(np.float64)
                            z = depth[vs[sel], us[sel]].astype(np.float64)
                            pc = np.stack([(u - K[0, 2]) / K[0, 0] * z, (v - K[1, 2]) / K[1, 1] * z, z, np.ones_like(z)])
                            pw = (T @ pc)[:3].T
                            dist, j = tree.query(pw, distance_upper_bound=MAX_D_M)
                            ok = np.isfinite(dist)
                            ids = vid[j[ok]]; ids = ids[ids != 0]
                            if ids.size:
                                vals, cnt = np.unique(ids, return_counts=True)
                                gid, frac = int(vals[cnt.argmax()]), float(cnt.max() / len(sel))
                        fo.write(json.dumps(dict(uid=uid, step=int(fr['step']), cid=int(d['cid']), label=d['label'],
                                                 goal=d.get('goal'), score=d['score'], gt_id=gid,
                                                 gt_name=names.get(gid, ''), gt_frac=round(frac, 3),
                                                 n_pts=int(len(us)))) + '\n')
                        n += 1
                fo.flush()
                print('%s: %d detections' % (uid, n), flush=True)
    finally:
        if sim is not None: sim.close()


if __name__ == '__main__':
    main()
