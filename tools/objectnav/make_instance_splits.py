#!/usr/bin/env python3
"""Freeze the InstanceNav text-goal splits (run once, commit the output).

    PYTHONPATH=src .venv/bin/python tools/objectnav/make_instance_splits.py --out-dir configs/objectnav/splits

The 6 ObjectNav DEV scenes (dev + dev-extra, where B3 v5 was tuned) are the L2 DEV scenes; the other
30 scenes are L2 TEST and are only reported, never used to choose a parameter. Writes
iin_text-val-dev (all DEV-scene episodes), -smoke (2 per category from dev), -test (all others) and
-test180 (seeded sample of test).
"""
import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA, load_episode_set  # noqa: E402

OBJECTNAV_DEV = ('hm3d_v2-val-dev.json', 'hm3d_v2-val-dev-extra.json')


def dev_scenes(split_dir: Path):
    return sorted({u.split('/')[2] for name in OBJECTNAV_DEV for u in json.loads((split_dir / name).read_text())['uids']})


def make(episodes, scenes, seed):
    dev = sorted((e for e in episodes if e.scene_short in scenes), key=lambda e: e.uid)
    test = sorted((e for e in episodes if e.scene_short not in scenes), key=lambda e: e.uid)
    rng = random.Random(seed)
    smoke = []
    for cat in sorted({e.object_category for e in dev}):
        smoke += sorted(rng.sample([e for e in dev if e.object_category == cat], 2), key=lambda e: e.uid)
    test180 = sorted(random.Random(seed + 1).sample(test, 180), key=lambda e: e.uid)
    return dict(dev=dev, smoke=smoke, test=test, test180=test180)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--habitat-data', type=Path, default=DEFAULT_HABITAT_DATA)
    ap.add_argument('--out-dir', type=Path, default=ROOT / 'configs/objectnav/splits')
    ap.add_argument('--seed', type=int, default=20261126)
    a = ap.parse_args(argv)
    scenes = dev_scenes(a.out_dir)
    parts = make(load_episode_set('iin_text', 'val', a.habitat_data), scenes, a.seed)
    about = dict(
        dev='InstanceNav text-goal episodes in the 6 ObjectNav DEV scenes (B3 v5 was tuned there): L2 DEV.',
        smoke='2 episodes per category from iin_text-val-dev (seeded); debug only.',
        test='InstanceNav text-goal episodes in the 30 other scenes: L2 TEST, report only.',
        test180='Seeded 180-episode sample of iin_text-val-test for quicker reports; the full test set decides.')
    for part, eps in parts.items():
        name = 'iin_text-val-%s' % part
        out = dict(schema_version=1, name=name, description=about[part], seed=a.seed, dev_scenes=scenes,
                   uids=[e.uid for e in eps])
        (a.out_dir / (name + '.json')).write_text(json.dumps(out, indent=1) + '\n')
        print(name, len(eps))


if __name__ == '__main__':
    main()
