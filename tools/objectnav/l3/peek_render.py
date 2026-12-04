#!/usr/bin/env python3
"""Render stage for H2 (peek through the portal) and H3 (VLM on through-portal crops) (REPLAY INFRASTRUCTURE, GPU + sim;
journal L3-sequential 03/12 night pre-registration). No semantic GT is read.

From layout_ps.py rows (marked branches: uid, decision step, portal point, view steps):
  H3: for each branch, among its recorded view steps the through-portal crop (portal_crop_embed rule) with the largest
      pixel share -> <out>/vlm_crops/<branch key>.jpg + vlm_crops.jsonl
  H2: peek pose = 0.5 m before the portal on the segment robot -> portal (robot position when closer), camera height of the
      decision frame, yaw towards the portal and +-30 deg; RGB-D rendered -> <out>/views/frames/<id>.npz (detector input,
      run_detector.py format) + views.jsonl; SigLIP2 embedding of the through-portal crop of each view (else the whole
      view) -> <out>/peek_emb.npz
Branch key = <uid with / -> _>_d<decision>_<b>.

  PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python tools/objectnav/l3/peek_render.py --run runs/objectnav/l3-nsadj-dev40 \
      --rows runs/objectnav/l3-layout/L3_PS.jsonl --split dev --out runs/objectnav/l3-layout/peek
"""
import argparse, collections as C, gzip, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from portal_crop_embed import project, portal_mask, MIN_FRAC  # noqa: E402
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA  # noqa: E402
from neusymnav.objectnav.langmap_episodes import load_langmap_set  # noqa: E402

PEEK_BACK_M = 0.5
YAWS = (0.0, math.radians(30), -math.radians(30))


def cam_T(x, y, z, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    T = np.eye(4)
    T[:3, 0] = [s, -c, 0.0]; T[:3, 1] = [0.0, 0.0, -1.0]; T[:3, 2] = [c, s, 0.0]; T[:3, 3] = [x, y, z]
    return T


def key_of(r):
    return '%s_d%d_%s' % (r['uid'].replace('/', '_'), r['dec'], r['b'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--rows', required=True); ap.add_argument('--split', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--model-dir', default='local-assets/models/b3/siglip2-base-patch16-224')
    a = ap.parse_args()
    from PIL import Image
    from rerender_embed import open_sim, render_at
    from neusymnav.objectnav.paper.b3.clip_client import ClipClient
    eps = {e.uid.split('dev/')[-1].split('test/')[-1]: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    rows = [r for r in map(json.loads, open(a.rows)) if r['marked'] and r.get('portal')]
    by_ep = C.defaultdict(list)
    for r in rows: by_ep[r['uid']].append(r)
    out = Path(a.out); (out / 'vlm_crops').mkdir(parents=True, exist_ok=True); (out / 'views' / 'frames').mkdir(parents=True, exist_ok=True)
    traj = {json.loads(l)['uid'].split('dev/')[-1]: json.loads(l) for l in open(Path(a.run) / 'trajectories.jsonl')}
    clip = ClipClient(a.model_dir, device='GPU'); sim, skey = None, None
    vlm_rows, view_rows, emb_keys, embs, emb_kind = [], [], [], [], []
    stats = C.Counter()
    try:
        for short, rs in by_ep.items():
            ep = eps[short]; tag = ep.uid.replace('/', '_').replace('#', '_')
            frames = {int(f['step']): f for f in map(json.loads, gzip.open(Path(a.run) / 'evidence' / (tag + '.jsonl.gz'), 'rt'))}
            K = np.asarray(next(iter(frames.values()))['K'], float)
            hfov = math.degrees(2 * math.atan(640 / 2 / K[0, 0]))
            if skey != (ep.scene_path, round(hfov, 3)):
                if sim is not None: sim.close()
                sim, skey = open_sim(ep.scene_path, ep.runtime_dataset_config, hfov), (ep.scene_path, round(hfov, 3))
            P = traj[short]['positions']
            for r in rs:
                k = key_of(r); px, py = r['portal']
                # H3: best through-portal crop among the recorded views
                best = None
                for s in r['views']:
                    fr = frames[int(s)]; x = project(fr['T_world_camera'], fr['K'], px, py)
                    if x is None: continue
                    rgb, depth = render_at(sim, fr['T_world_camera']); m = portal_mask(depth, K, *x)
                    if m is None or m.mean() < MIN_FRAC: continue
                    if best is None or m.mean() > best[0]:
                        rr, cc = np.nonzero(m); best = (float(m.mean()), rgb[rr.min():rr.max() + 1, cc.min():cc.max() + 1], int(s))
                if best is not None:
                    Image.fromarray(np.ascontiguousarray(best[1])).save(out / 'vlm_crops' / (k + '.jpg'), quality=92)
                    vlm_rows.append(dict(key=k, uid=r['uid'], dec=r['dec'], b=r['b'], step=best[2], frac=best[0])); stats['vlm_crop'] += 1
                # H2: peek views
                fr = frames[int(r['step'])]; z = float(np.asarray(fr['T_world_camera'])[2, 3])
                rx, ry = P[int(r['step'])][0], -P[int(r['step'])][2]
                v = np.array([px - rx, py - ry]); d = float(np.linalg.norm(v))
                if d > PEEK_BACK_M:
                    qx, qy = np.array([rx, ry]) + v * (d - PEEK_BACK_M) / d
                else:
                    qx, qy = rx, ry
                yaw0 = math.atan2(py - qy, px - qx) if d > 1e-3 else 0.0
                for j, dy in enumerate(YAWS):
                    T = cam_T(qx, qy, z, yaw0 + dy)
                    rgb, depth = render_at(sim, T)
                    fid = '%s_y%d' % (k, j)
                    np.savez_compressed(out / 'views' / 'frames' / (fid + '.npz'), rgb=rgb,
                                        depth_mm=np.clip(depth * 1000, 0, 65535).astype(np.uint16))
                    view_rows.append(dict(frame_id=fid, key=k, uid=r['uid'], step=int(r['step']), yaw_idx=j,
                                          T_world_camera=T.tolist(), K=fr['K'], peek_xy=[float(qx), float(qy)],
                                          peek_cost_m=2 * max(0.0, d - PEEK_BACK_M)))
                    x = project(T, K, px, py); m = portal_mask(depth, K, *x) if x is not None else None
                    if m is not None and m.mean() >= MIN_FRAC:
                        rr, cc = np.nonzero(m); img = rgb[rr.min():rr.max() + 1, cc.min():cc.max() + 1]; kind = 'crop'
                    else:
                        img = rgb; kind = 'full'
                    e = np.array(clip.embed([np.ascontiguousarray(img)])[0], dtype=np.float32, copy=True); e /= np.linalg.norm(e)
                    emb_keys.append(fid); embs.append(e); emb_kind.append(kind); stats['peek_' + kind] += 1
            print('%s: %d branches' % (short, len(rs)), flush=True)
    finally:
        if sim is not None: sim.close()
        clip.close()
        with open(out / 'vlm_crops.jsonl', 'w') as f:
            for r in vlm_rows: f.write(json.dumps(r) + '\n')
        with open(out / 'views' / 'views.jsonl', 'w') as f:
            for r in view_rows: f.write(json.dumps(r) + '\n')
        np.savez_compressed(out / 'peek_emb.npz', fid=np.array(emb_keys), emb=np.array(embs, np.float16).reshape(len(embs), -1),
                            kind=np.array(emb_kind))
    print('peek render done: %s' % dict(stats))


if __name__ == '__main__':
    main()
