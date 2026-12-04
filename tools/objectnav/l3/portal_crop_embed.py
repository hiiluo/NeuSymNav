#!/usr/bin/env python3
"""SigLIP2 embeddings of the image part seen THROUGH a portal (REPLAY INFRASTRUCTURE; L3 layout plan, journal
L3-sequential 03/12 "L3 lần sửa duy nhất"). GPU + sim workload: run alone.

Jobs come from layout_ps.py (<L3_PS.jsonl>: per marked branch, the portal point (canonical x, y) and <= 5 view steps).
For each (episode, step): RGB-D re-rendered at the recorded T_world_camera (rerender_embed.render_at); for each portal of
that step: project the portal at camera height into the image (column u), keep the columns within the angle of
+-HALF_W_M at the portal distance and the pixels whose rendered depth exceeds the portal depth + BEYOND_M; crop = bbox of
those pixels; skipped when they cover < MIN_FRAC of the image. No semantic GT is read.

  PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python tools/objectnav/l3/portal_crop_embed.py \
      --run runs/objectnav/l3-nsadj-dev40 --jobs runs/objectnav/l3-layout/L3_PS.jsonl --split dev \
      --out runs/objectnav/l3-rerender/l3-nsadj-dev40-portals [--dry]

Writes <out>/<episode tag>.npz: step, px, py, emb (float16, L2-normalised), frac. Resumable. --dry: projection only, no
render (checks the geometry, no GPU).
"""
import argparse, collections as C, gzip, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA  # noqa: E402
from neusymnav.objectnav.langmap_episodes import load_langmap_set  # noqa: E402

HALF_W_M = 0.6
BEYOND_M = 0.3
MIN_FRAC = 0.02


def project(T, K, px, py):
    """Portal (canonical x, y) at camera height -> (u, depth along the optical axis) or None."""
    T = np.asarray(T, float); K = np.asarray(K, float)
    pw = np.array([px, py, T[2, 3], 1.0])
    pc = np.linalg.inv(T) @ pw
    if pc[2] <= 0.1:
        return None
    return K[0, 0] * pc[0] / pc[2] + K[0, 2], float(pc[2])


def portal_mask(depth, K, u, zc):
    H, W = depth.shape
    hw = K[0, 0] * HALF_W_M / max(zc, 0.3)
    c0, c1 = int(max(0, math.floor(u - hw))), int(min(W, math.ceil(u + hw)))
    if c1 - c0 < 4:
        return None
    m = np.zeros_like(depth, bool)
    m[:, c0:c1] = depth[:, c0:c1] > zc + BEYOND_M
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--jobs', required=True); ap.add_argument('--split', required=True)
    ap.add_argument('--out', required=True); ap.add_argument('--dry', action='store_true')
    ap.add_argument('--model-dir', default='local-assets/models/b3/siglip2-base-patch16-224')
    a = ap.parse_args()
    eps = {e.uid.split('dev/')[-1].split('test/')[-1]: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    jobs = C.defaultdict(lambda: C.defaultdict(set))          # short uid -> step -> {(px, py)}
    for l in open(a.jobs):
        r = json.loads(l)
        if r['marked'] and r.get('portal'):
            for s in r['views']:
                jobs[r['uid']][int(s)].add((round(r['portal'][0], 3), round(r['portal'][1], 3)))
    run, out = Path(a.run), Path(a.out); out.mkdir(parents=True, exist_ok=True)
    clip, sim, key = None, None, None
    if not a.dry:
        from rerender_embed import open_sim, render_at
        from neusymnav.objectnav.paper.b3.clip_client import ClipClient
        clip = ClipClient(a.model_dir, device='GPU')
    stats = C.Counter()
    try:
        for short, by_step in jobs.items():
            ep = eps[short]; tag = ep.uid.replace('/', '_').replace('#', '_')
            dst = out / (tag + '.npz')
            if dst.exists() and not a.dry:
                continue
            frames = {int(f['step']): f for f in map(json.loads, gzip.open(run / 'evidence' / (tag + '.jsonl.gz'), 'rt'))}
            hfov = math.degrees(2 * math.atan(640 / 2 / float(next(iter(frames.values()))['K'][0][0])))
            if not a.dry and key != (ep.scene_path, round(hfov, 3)):
                if sim is not None: sim.close()
                sim, key = open_sim(ep.scene_path, ep.runtime_dataset_config, hfov), (ep.scene_path, round(hfov, 3))
            rows = []
            for s, portals in sorted(by_step.items()):
                fr = frames[s]
                proj = [(p, project(fr['T_world_camera'], fr['K'], *p)) for p in sorted(portals)]
                stats['jobs'] += len(proj); stats['behind_camera'] += sum(x is None for _, x in proj)
                if a.dry:
                    stats['u_in_image'] += sum(x is not None and 0 <= x[0] < 640 for _, x in proj); continue
                rgb, depth = render_at(sim, fr['T_world_camera'])
                K = np.asarray(fr['K'], float)
                for (px, py), x in proj:
                    if x is None: continue
                    m = portal_mask(depth, K, *x)
                    frac = float(m.mean()) if m is not None else 0.0
                    if m is None or frac < MIN_FRAC:
                        stats['too_small'] += 1; continue
                    rr, cc = np.nonzero(m)
                    crop = np.ascontiguousarray(rgb[rr.min():rr.max() + 1, cc.min():cc.max() + 1])
                    if crop.shape[0] < 8 or crop.shape[1] < 8:
                        stats['too_small'] += 1; continue
                    e = np.array(clip.embed([crop])[0], dtype=np.float32, copy=True); e /= np.linalg.norm(e)
                    rows.append((s, px, py, e, frac)); stats['crops'] += 1
            if not a.dry:
                np.savez_compressed(dst, step=np.array([r[0] for r in rows], int), px=np.array([r[1] for r in rows]),
                                    py=np.array([r[2] for r in rows]), frac=np.array([r[4] for r in rows]),
                                    emb=np.array([r[3] for r in rows], np.float16).reshape(len(rows), -1))
                print('%s: %d crops' % (short, len(rows)), flush=True)
    finally:
        if sim is not None: sim.close()
        if clip is not None: clip.close()
    print('portal crops %s: %s' % ('dry run' if a.dry else 'done', dict(stats)))


if __name__ == '__main__':
    main()
