#!/usr/bin/env python3
"""Re-render the robot's RGB at every recorded camera pose of a run and store its SigLIP2 image embedding
(EVALUATOR / REPLAY INFRASTRUCTURE, journal L3-sequential 01/12: offline replay of room-directed exploration).

Paper runs record per step only the subsampled depth, K, T_world_camera and detections; the semantic value map needs the
RGB. This tool renders RGB-D at T_world_camera (canonical z-up world, OpenCV camera) with a Habitat camera at the
agent origin and the hfov of K, checks the render against the recorded depth (fidelity), and embeds the RGB with the
runtime SigLIP2 worker. No semantic GT is read; the output is only used by offline replay tools.

  PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python tools/objectnav/l3/rerender_embed.py \
      --run runs/objectnav/l3-l3b3-dev40 --split dev --out runs/objectnav/l3-rerender/l3-l3b3-dev40 [--limit N]

Writes <out>/<episode tag>.npz: step (n,), emb (n, D) float16, depth_mae_m (n,), and <out>/SUMMARY.txt. Resumable.
"""
import argparse, gzip, json, math, sys, time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA  # noqa: E402
from neusymnav.objectnav.langmap_episodes import load_langmap_set  # noqa: E402

DEPTH_STRIDE, DEPTH_OFF = 20, 10
M = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]])      # canonical (x, y, z_up) -> habitat (x, y_up, z) = (x, z, -y)
CV_TO_HAB_CAM = np.diag([1.0, -1.0, -1.0])                    # OpenCV camera axes -> Habitat camera axes


def open_sim(scene_path, dataset_config, hfov_deg, hw=(480, 640)):
    import habitat_sim as hs
    cfg = hs.SimulatorConfiguration()
    cfg.scene_id = scene_path
    if dataset_config:
        cfg.scene_dataset_config_file = dataset_config
    cfg.enable_physics = False
    cfg.gpu_device_id = -1
    specs = []
    for uuid, kind in (('rgb', hs.SensorType.COLOR), ('depth', hs.SensorType.DEPTH)):
        s = hs.CameraSensorSpec()
        s.uuid, s.sensor_type, s.sensor_subtype = uuid, kind, hs.SensorSubType.PINHOLE
        s.resolution, s.position, s.orientation, s.hfov = list(hw), [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], float(hfov_deg)
        if kind == hs.SensorType.DEPTH:
            s.normalize_depth = False
        specs.append(s)
    agent = hs.agent.AgentConfiguration()
    agent.sensor_specifications = specs
    return hs.Simulator(hs.Configuration(cfg, [agent]))


def render_at(sim, T):
    import habitat_sim as hs
    import magnum as mn
    T = np.asarray(T, np.float64)
    R = M @ T[:3, :3] @ CV_TO_HAB_CAM
    st = hs.AgentState()
    st.position = (M @ T[:3, 3]).astype(np.float32)
    q = mn.Quaternion.from_matrix(mn.Matrix3x3(mn.Vector3(*R[:, 0]), mn.Vector3(*R[:, 1]), mn.Vector3(*R[:, 2])))
    from habitat_sim.utils.common import quat_from_magnum
    st.rotation = quat_from_magnum(q)
    sim.get_agent(0).set_state(st, reset_sensors=True, infer_sensor_states=False)
    obs = sim.get_sensor_observations()
    return np.asarray(obs['rgb'])[..., :3], np.asarray(obs['depth'], np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--split', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--limit', type=int, default=0); ap.add_argument('--every', type=int, default=1)
    ap.add_argument('--model-dir', default='local-assets/models/b3/siglip2-base-patch16-224')
    ap.add_argument('--habitat-data', default=None)
    a = ap.parse_args()
    from neusymnav.objectnav.paper.b3.clip_client import ClipClient
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(a.habitat_data or DEFAULT_HABITAT_DATA))}
    run, out = Path(a.run), Path(a.out); out.mkdir(parents=True, exist_ok=True)
    clip = ClipClient(a.model_dir, device='GPU')
    sim, key, n_ep, maes, t0 = None, None, 0, [], time.time()
    try:
        for line in open(run / 'trajectories.jsonl'):
            uid = json.loads(line)['uid']; ep = eps.get(uid)
            tag = uid.replace('/', '_').replace('#', '_')
            ev, dst = run / 'evidence' / (tag + '.jsonl.gz'), out / (tag + '.npz')
            if ep is None or not ev.exists(): continue
            if dst.exists():
                maes += list(np.load(dst)['depth_mae_m']); n_ep += 1; continue
            frames = [json.loads(l) for l in gzip.open(ev)][::a.every]
            K = np.asarray(frames[0]['K'], np.float64)
            hfov = math.degrees(2 * math.atan(640 / 2 / K[0, 0]))
            if key != (ep.scene_path, round(hfov, 3)):
                if sim is not None: sim.close()
                sim, key = open_sim(ep.scene_path, ep.runtime_dataset_config, hfov), (ep.scene_path, round(hfov, 3))
            steps, embs, mae = [], [], []
            for fr in frames:
                rgb, depth = render_at(sim, fr['T_world_camera'])
                rec = np.asarray(fr['depth_small_cm'], np.float64) / 100.0
                ren = depth[DEPTH_OFF::DEPTH_STRIDE, DEPTH_OFF::DEPTH_STRIDE][:rec.shape[0], :rec.shape[1]]
                ok = (rec > 0) & (ren > 0) & (rec < 4.9)
                mae.append(float(np.abs(ren[ok] - rec[ok]).mean()) if ok.any() else float('nan'))
                embs.append(clip.embed([rgb])[0]); steps.append(int(fr['step']))
            np.savez_compressed(dst, step=np.array(steps), emb=np.array(embs, np.float16), depth_mae_m=np.array(mae))
            maes += mae; n_ep += 1
            print('%s: %d frames, depth MAE median %.3f m (%.0f s)' % (uid, len(steps), np.nanmedian(mae), time.time() - t0), flush=True)
            if a.limit and n_ep >= a.limit: break
    finally:
        if sim is not None: sim.close()
        clip.close()
    m = np.asarray(maes, float)
    txt = ('re-render %s: %d episodes, %d frames; depth MAE vs recorded: median %.3f m, p90 %.3f m, share < 0.05 m %.3f\n'
           % (run.name, n_ep, len(m), np.nanmedian(m), np.nanpercentile(m, 90), np.nanmean(m < 0.05)))
    print(txt, end=''); (out / 'SUMMARY.txt').write_text(txt)


if __name__ == '__main__':
    main()
