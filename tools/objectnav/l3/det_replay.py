#!/usr/bin/env python3
"""Detector replay on a recorded run (EVALUATOR-ONLY; journal L3-sequential 02/12, detector track D, recall study).

Recorded evidence keeps only goal-label detections at the runtime floor 0.25, so detections the policy never used
(near-miss labels such as bench for a chair, mirror for a TV; goal labels below 0.25) cannot be studied from it.
Three stages, two environments:

  render (habitat env): every --stride-th recorded frame of episodes whose target is in --targets -> RGB-D re-rendered
      at T_world_camera, saved as <out>/views/frames/<frame_id>.npz (rgb, depth_mm) + views.jsonl (uid, step, T, K).
  detect (detector env): tools/objectnav/detector_eval/run_detector.py --views <out>/views --out <out>/pred.jsonl
      --confidence-floor 0.1  (runtime YOLOE, profile assets; lower floor only).
  label (habitat env): for each predicted detection that is a goal label or a near-miss label (NEAR) of the episode's
      target: GT instance from the annotated mesh (det_gt.py method), world centroid, SigLIP2 crop embedding
      (crop_embed.py method) -> <out>/DETS.npz.

  ~/miniconda3/envs/habitat/bin/python tools/objectnav/l3/det_replay.py render --run R --split dev --out O
  .runtime/detector26/bin/python tools/objectnav/detector_eval/run_detector.py --views O/views --out O/pred.jsonl --confidence-floor 0.1
  ~/miniconda3/envs/habitat/bin/python tools/objectnav/l3/det_replay.py label --run R --split dev --out O
"""
import argparse, gzip, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'tools/objectnav/instance'))

NEAR = {'chair': ('bench', 'stool'), 'sofa': ('bench',), 'bed': (),
        'tv_monitor': ('computer monitor', 'mirror', 'painting')}
GOAL_LABELS = {'chair': ('chair', 'armchair', 'sofa', 'bed'), 'sofa': ('sofa', 'armchair', 'chair', 'bed'),
               'bed': ('bed', 'sofa', 'armchair', 'chair'), 'tv_monitor': ('television',)}


def episodes(split):
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', split, Path(DEFAULT_HABITAT_DATA))}
    return eps, {e.scene_short: e for e in eps.values()}


def runs(a):
    eps, by_scene = episodes(a.split)
    for line in open(Path(a.run) / 'trajectories.jsonl'):
        t = json.loads(line); uid = t['uid']; target = t['diagnostics']['policy']['target']
        if target not in a.targets: continue
        ep = eps.get(uid) or by_scene.get(uid.split('/')[2] if uid.count('/') >= 3 else '')
        tag = uid.replace('/', '_').replace('#', '_')
        ev = Path(a.run) / 'evidence' / (tag + '.jsonl.gz')
        if ep is not None and ev.exists():
            yield uid, tag, target, ep, ev


def render(a):
    from rerender_embed import open_sim, render_at
    out = Path(a.out) / 'views'; (out / 'frames').mkdir(parents=True, exist_ok=True)
    vj = out / 'views.jsonl'
    done = {json.loads(l)['uid'] for l in open(vj)} if vj.exists() else set()
    sim, key = None, None
    try:
        with open(vj, 'a') as fo:
            for uid, tag, target, ep, ev in runs(a):
                if uid in done: continue
                frames = [json.loads(l) for l in gzip.open(ev)]
                K = np.asarray(frames[0]['K'], np.float64)
                hfov = math.degrees(2 * math.atan(640 / 2 / K[0, 0]))
                if key != (ep.scene_path, round(hfov, 3)):
                    if sim is not None: sim.close()
                    sim, key = open_sim(ep.scene_path, ep.runtime_dataset_config, hfov), (ep.scene_path, round(hfov, 3))
                rows = []
                for fr in frames[::a.stride]:
                    rgb, depth = render_at(sim, fr['T_world_camera'])
                    fid = '%s_s%04d' % (tag, int(fr['step']))
                    np.savez_compressed(out / 'frames' / (fid + '.npz'), rgb=rgb,
                                        depth_mm=np.clip(depth * 1000, 0, 65535).astype(np.uint16))
                    rows.append(dict(frame_id=fid, uid=uid, target=target, step=int(fr['step']),
                                     T_world_camera=fr['T_world_camera'], K=fr['K']))
                for r in rows: fo.write(json.dumps(r) + '\n')
                fo.flush()
                print('%s %s: %d frames' % (uid, target, len(rows)), flush=True)
    finally:
        if sim is not None: sim.close()


def label(a):
    from det_gt import mesh_index, N_PTS, MAX_D_M
    from neusymnav.objectnav.detector_eval.masks import rle_decode
    from neusymnav.objectnav.paper.b3.clip_client import ClipClient
    out = Path(a.out)
    views = {}
    for l in open(out / 'views' / 'views.jsonl'):
        r = json.loads(l); views[r['frame_id']] = r
    eps, by_scene = episodes(a.split)
    clip = ClipClient(a.model_dir, device='GPU'); idx = {}
    rng = np.random.default_rng(0)
    cols = {k: [] for k in ('uid', 'target', 'step', 'label', 'score', 'xyz', 'gt_id', 'gt_name', 'emb')}
    try:
        for l in open(out / 'pred.jsonl'):
            p = json.loads(l); v = views[p['frame_id']]; T_ = v['target']
            keep = [d for d in p['detections'] if d['label'] in GOAL_LABELS[T_] + NEAR[T_]]
            if not keep: continue
            ep = eps.get(v['uid']) or by_scene.get(v['uid'].split('/')[2])
            if ep.scene_path not in idx:
                idx.clear(); idx[ep.scene_path] = mesh_index(Path(ep.scene_path.replace('.basis.glb', '.semantic.glb')))
            tree, vid, names = idx[ep.scene_path]
            with np.load(out / 'views' / 'frames' / (p['frame_id'] + '.npz')) as z:
                rgb, depth = z['rgb'], z['depth_mm'].astype(np.float64) / 1000.0
            K, T = np.asarray(v['K'], np.float64), np.asarray(v['T_world_camera'], np.float64)
            for d in keep:
                x0, y0, x1, y1 = d['bbox']
                mx, my = 0.15 * (x1 - x0), 0.15 * (y1 - y0)
                c = rgb[max(0, int(y0 - my)):int(y1 + my) + 1, max(0, int(x0 - mx)):int(x1 + mx) + 1]
                m = rle_decode(d['rle']) & (depth > 0.05) & (depth < 5.0)
                vs, us = np.nonzero(m)
                if c.shape[0] < 8 or c.shape[1] < 8 or not len(us): continue
                sel = rng.choice(len(us), min(N_PTS, len(us)), replace=False)
                z_ = depth[vs[sel], us[sel]]
                pc = np.stack([(us[sel] - K[0, 2]) / K[0, 0] * z_, (vs[sel] - K[1, 2]) / K[1, 1] * z_, z_, np.ones_like(z_)])
                pw = (T @ pc)[:3].T
                dist, j = tree.query(pw, distance_upper_bound=MAX_D_M)
                ids = vid[j[np.isfinite(dist)]]; ids = ids[ids != 0]
                gid = 0
                if ids.size:
                    vals, cnt = np.unique(ids, return_counts=True); gid = int(vals[cnt.argmax()])
                for k, val in (('uid', v['uid']), ('target', T_), ('step', v['step']), ('label', d['label']),
                               ('score', d['score']), ('xyz', np.median(pw, 0)), ('gt_id', gid),
                               ('gt_name', names.get(gid, '')), ('emb', clip.embed([np.ascontiguousarray(c)])[0])):
                    cols[k].append(val)
    finally:
        clip.close()
    np.savez_compressed(out / 'DETS.npz', **{k: (np.array(v, np.float16) if k == 'emb' else np.array(v))
                                             for k, v in cols.items()})
    print('%d detections -> %s' % (len(cols['uid']), out / 'DETS.npz'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=('render', 'label'))
    ap.add_argument('--run', required=True); ap.add_argument('--split', default='dev'); ap.add_argument('--out', required=True)
    ap.add_argument('--targets', nargs='+', default=['chair', 'sofa', 'tv_monitor', 'bed'])
    ap.add_argument('--stride', type=int, default=2)
    ap.add_argument('--model-dir', default='local-assets/models/b3/siglip2-base-patch16-224')
    a = ap.parse_args()
    render(a) if a.stage == 'render' else label(a)


if __name__ == '__main__':
    main()
