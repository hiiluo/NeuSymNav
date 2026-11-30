#!/usr/bin/env python3
"""Oracle crops for the attribute study (Habitat interpreter, EVALUATOR-ONLY: semantic ground truth).

For every InstanceNav text goal in the manifest, the pool is the goal plus every same-category
instance of its scene (ObjectNav hm3d_v2 goals, as in anchor_study.py). Each pool instance is seen
from its ObjectNav view points (nearest first, at most --views-tried), facing the instance centre,
with the paper camera; the --keep views with the most instance pixels are cropped around the
instance mask (box + margin) and saved. attribute_study.py then scores the crops against the
instance text. This bounds what an attribute scorer can do with perfect detection; it chooses
nothing at runtime.

    PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python tools/objectnav/instance/attribute_crops.py \
        --manifest configs/objectnav/splits/iin_text-val-dev.json --out runs/objectnav/l2-attr-crops/dev

Writes crops/<scene>_<object_id>.npz (crops: object array of uint8 HxWx3, pixels) and index.jsonl
(one row per instance: scene, object_id, category, views tried, kept pixels).
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))

from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA, load_episode_set, read_manifest  # noqa: E402


def _load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def crop_box(mask, margin):
    """(r0, r1, c0, c1) of the mask's box grown by ``margin`` of its size, clipped to the image."""
    rows, cols = np.nonzero(mask)
    r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
    dr, dc = int(round((r1 - r0) * margin)), int(round((c1 - c0) * margin))
    h, w = mask.shape
    return max(0, r0 - dr), min(h, r1 + dr), max(0, c0 - dc), min(w, c1 + dc)


def instance_views(goal, tried):
    """Up to ``tried`` view points nearest to the instance (xz), each facing its centre."""
    centre = np.asarray(goal.position, np.float64)
    vps = sorted(goal.view_points, key=lambda v: math.hypot(v[0] - centre[0], v[2] - centre[2]))
    out, taken = [], []
    for v in vps:
        if any(math.hypot(v[0] - t[0], v[2] - t[2]) < 0.4 for t in taken):
            continue                                   # spread the views around the instance
        taken.append(v)
        out.append((v, math.atan2(-(centre[0] - v[0]), -(centre[2] - v[2]))))
        if len(out) == tried:
            break
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--manifest', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--protocol', type=Path, default=ROOT / 'configs/objectnav/paper-hm3d-v1.json')
    ap.add_argument('--views-tried', type=int, default=8)
    ap.add_argument('--keep', type=int, default=3)
    ap.add_argument('--min-pixels', type=int, default=400)
    ap.add_argument('--margin', type=float, default=0.1)
    ap.add_argument('--habitat-data', type=Path, default=DEFAULT_HABITAT_DATA)
    a = ap.parse_args(argv)
    views = _load('sample_views', ROOT / 'tools/objectnav/detector_eval/sample_views.py')
    protocol = json.loads(a.protocol.read_text())
    cam = protocol['camera']
    views.HEIGHT, views.WIDTH = cam['resolution_hw']
    views.CAMERA_Y, views.HFOV = float(cam['position_xyz'][1]), float(cam['hfov_deg'])
    robot = dict(radius_m=protocol['agent']['radius_m'], height_m=protocol['agent']['height_m'])
    gpu = int(protocol.get('gpu_device_id', -1))

    episodes = read_manifest(a.manifest, load_episode_set('iin_text', 'val', a.habitat_data))
    objectnav = load_episode_set('hm3d_v2', 'val', a.habitat_data)
    wanted = defaultdict(set)                          # scene -> {(category)}
    for e in episodes:
        wanted[e.scene_short].add(e.object_category)
    (a.out / 'crops').mkdir(parents=True, exist_ok=True)
    index_path = a.out / 'index.jsonl'
    done = set()
    if index_path.is_file():
        done = {(r['scene'], r['object_id']) for r in map(json.loads, index_path.read_text().splitlines())}
    with open(index_path, 'a') as index:
        for scene in sorted(wanted):
            pool = {}
            for e in objectnav:
                if e.scene_short == scene and e.object_category in wanted[scene]:
                    for g in e.goals:
                        pool.setdefault(int(g.object_id), (e.object_category, g))
            for e in episodes:                         # the IIN goal itself (always an ObjectNav goal so far)
                if e.scene_short == scene:
                    pool.setdefault(int(e.goals[0].object_id), (e.object_category, e.goals[0]))
            todo = sorted(oid for oid in pool if (scene, oid) not in done)
            if not todo:
                continue
            ref = next(e for e in objectnav if e.scene_short == scene)
            sim = views.open_sim(ref.scene_path, ref.eval_dataset_config, robot, semantic=True, gpu_device_id=gpu)
            try:
                for oid in todo:
                    category, goal = pool[oid]
                    shots = []
                    tried = instance_views(goal, a.views_tried)
                    for pos, yaw in tried:
                        obs = views.render(sim, pos, yaw)
                        mask = np.asarray(obs['semantic']).astype(np.uint32) == oid
                        n = int(mask.sum())
                        if n >= a.min_pixels:
                            r0, r1, c0, c1 = crop_box(mask, a.margin)
                            shots.append((n, np.asarray(obs['rgb'])[r0:r1, c0:c1, :3].astype(np.uint8).copy()))
                    shots = sorted(shots, key=lambda s: -s[0])[:a.keep]
                    crops = np.empty(len(shots), dtype=object)
                    for i, (_, c) in enumerate(shots):
                        crops[i] = c
                    np.savez_compressed(a.out / 'crops' / ('%s_%d.npz' % (scene, oid)), crops=crops,
                                        pixels=np.asarray([s[0] for s in shots], np.int64))
                    index.write(json.dumps(dict(scene=scene, object_id=oid, category=category, tried=len(tried),
                                                pixels=[s[0] for s in shots])) + '\n')
                    index.flush()
            finally:
                sim.close()
            print('%s: %d instances' % (scene, len(todo)), flush=True)
    print('done:', a.out)


if __name__ == '__main__':
    main()
