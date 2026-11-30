#!/usr/bin/env python3
"""L1 gate of the find skill: a run must reproduce a reference run trajectory for trajectory.

    python3 tools/objectnav/skill/l1_gate.py runs/objectnav/<find run> <reference run dir>

Compares, per episode present in both, positions, steps, called_stop and end_reason. Exit 0 only when
every common episode is identical and the run has no episode missing from the reference.
"""
import argparse
import json
import sys
from pathlib import Path


def load(run: Path) -> dict:
    return {r['uid']: r for r in (json.loads(l) for l in (run / 'trajectories.jsonl').read_text().splitlines() if l.strip())}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('run', type=Path)
    ap.add_argument('ref', type=Path)
    a = ap.parse_args(argv)
    run, ref = load(a.run), load(a.ref)
    missing = sorted(set(run) - set(ref))
    diff = []
    for uid in sorted(set(run) & set(ref)):
        x, y = run[uid], ref[uid]
        keys = [k for k in ('positions', 'steps', 'called_stop') if x[k] != y[k]]
        if x['diagnostics']['end_reason'] != y['diagnostics']['end_reason']:
            keys.append('end_reason')
        if keys:
            diff.append((uid, keys))
    same = len(set(run) & set(ref)) - len(diff)
    print('L1 gate: %d identical, %d different, %d not in the reference' % (same, len(diff), len(missing)))
    for uid, keys in diff:
        print('  differs: %s (%s)' % (uid, ', '.join(keys)))
    return 0 if not diff and not missing and same > 0 else 1


if __name__ == '__main__':
    sys.exit(main())
