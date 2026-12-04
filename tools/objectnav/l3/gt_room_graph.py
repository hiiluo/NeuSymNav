#!/usr/bin/env python3
"""Dump the GT room graph (layout_ceiling.build_graph) of every scene of a LangMap split (EVALUATOR-ONLY, offline;
L3 layout plan, used by layout_ps.py which runs without Habitat).

  PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python -I tools/objectnav/l3/gt_room_graph.py --split dev \
      --gt runs/objectnav/l3-p2b-gt --out runs/objectnav/l3-layout/gt_room_graph_dev.json
"""
import argparse, gzip, json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from layout_ceiling import build_graph  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--split', required=True); ap.add_argument('--gt', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    from neusymnav.objectnav import habitat_tools as ht
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    from neusymnav.objectnav.l3.room_scope import room_types
    eps = load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))
    out = {}
    for scene in sorted({e.scene_path for e in eps}):
        e0 = next(e for e in eps if e.scene_path == scene)
        sf = next(n for n in os.listdir(a.gt) if n.endswith(e0.scene_short + '.json.gz'))
        gt = json.load(gzip.open(os.path.join(a.gt, sf)))
        sim = ht.open_scene(scene, e0.runtime_dataset_config, with_actions=False)
        try:
            reg, adj = build_graph(sim, gt, ht, lambda lab: set(room_types(lab)))
        finally:
            sim.close()
        out[e0.scene_short] = {r: sorted(v) for r, v in adj.items()}
        print(e0.scene_short, len(adj), flush=True)
    Path(a.out).write_text(json.dumps(out))


if __name__ == '__main__':
    main()
