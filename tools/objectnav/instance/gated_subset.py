#!/usr/bin/env python3
"""Run a gated policy change only where it can act, and merge back (EVALUATOR-ONLY, development speed-up).

The paper protocol is deterministic (fixed start, no actuation noise, deterministic perception and
policy: the L1 gate reproduced B3 v5 12/12). A change that only acts under a condition therefore
leaves every episode where the condition never occurs identical to the reference run. ``select`` reads
the reference run and lists the episodes where the condition occurs (a superset), plus a few control
episodes where it does not; ``merge`` builds a full run from the subset run (its episodes) and the
reference (all others), after checking the controls reproduced the reference exactly. Merged numbers
choose a direction during development only; reported numbers come from full runs.

Condition ``level``: a candidate is deferred (predicate_partial) at some step and the robot base later
moves more than --guard-m in height from where it was then (the find.level_guard_m trigger; the guard
can also change the settle target only after such a move, so this is a superset).
Condition ``settle``: the settle phase began on ``settle_step`` (a later settle_step changes only
these episodes: before it the rule is the same, and a settle on exhaustion or level change is not timed).
Condition ``fullrank``: a candidate fully matched in the search phase while another candidate had been
deferred before (the find.full_rank trigger: it ranks only such full matches against deferred ones).

    python3 tools/objectnav/instance/gated_subset.py select level runs/objectnav/<ref> --guard-m 0.3 \
        --controls 5 --out configs/objectnav/splits/<name>.json
    python3 tools/objectnav/instance/gated_subset.py merge runs/objectnav/<subset-run> --ref runs/objectnav/<ref> \
        --out runs/objectnav/<merged>
"""
import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

OUTCOME_FILES = ('trajectories-outcomes.jsonl', 'trajectories-1m-outcomes.jsonl', 'trajectories+evidence-outcomes.jsonl')


def _jsonl(path: Path) -> dict:
    return {d['uid']: d for d in (json.loads(l) for l in path.open() if l.strip())}


def deferrals(traj):
    """[(step, cid)] where the find STOP rule deferred a candidate (all its relations checked, k < n)."""
    f = traj['diagnostics']['policy'].get('find') or {}
    n = len(f.get('spec', {}).get('relations', []))
    checks = defaultdict(lambda: [0, 0])
    for e in f.get('predicates', []):
        if e.get('kind') is None:
            c = checks[(e['step'], e['cid'])]
            c[0] += e['answer'] == 'accept'
            c[1] += 1
    return sorted((s, cid) for (s, cid), (k, m) in checks.items() if n and m == n and k < n)


def level_triggered(traj, guard_m):
    ys = [p[1] for p in traj['positions']]
    for s, _ in deferrals(traj):
        if s < len(ys) and any(abs(y - ys[s]) > guard_m for y in ys[s:]):
            return True
    return False


def settle_triggered(traj):
    f = traj['diagnostics']['policy'].get('find') or {}
    return any(e.get('kind') == 'settle' and e.get('why') == 'settle_step' for e in f.get('predicates', []))


def fullrank_triggered(traj):
    f = traj['diagnostics']['policy'].get('find') or {}
    n = len(f.get('spec', {}).get('relations', []))
    if not n:
        return False
    settle = f.get('settling')
    checks = defaultdict(lambda: [0, 0])
    for e in f.get('predicates', []):
        if e.get('kind') is None:
            c = checks[(e['step'], e['cid'])]
            c[0] += e['answer'] == 'accept'
            c[1] += 1
    deferred = deferrals(traj)
    return any(k == n and m == n and (settle is None or s < settle) and any(ds < s and dc != cid for ds, dc in deferred)
               for (s, cid), (k, m) in checks.items())


def select(a):
    trajs = _jsonl(a.ref / 'trajectories.jsonl')
    test = dict(level=lambda t: level_triggered(t, a.guard_m), settle=settle_triggered,
                fullrank=fullrank_triggered)[a.condition]
    hit = sorted(u for u, t in trajs.items() if test(t))
    rest = sorted(set(trajs) - set(hit))
    controls = sorted(random.Random(a.seed).sample(rest, min(a.controls, len(rest))))
    man = dict(schema_version=1, name=a.out.stem, seed=a.seed,
               description='gated subset (%s, guard %.2f m) of %s: %d triggered + %d controls; merge with '
                           'gated_subset.py merge' % (a.condition, a.guard_m, a.ref.name, len(hit), len(controls)),
               triggered=hit, controls=controls, uids=sorted(hit + controls))
    a.out.write_text(json.dumps(man, indent=1) + '\n')
    print('%d triggered, %d controls -> %s' % (len(hit), len(controls), a.out))


def merge(a):
    man = json.loads((a.run / 'manifest.json').read_text())
    new_t, ref_t = _jsonl(a.run / 'trajectories.jsonl'), _jsonl(a.ref / 'trajectories.jsonl')
    bad = []
    for u in man.get('controls', []):
        x, y = new_t[u], ref_t[u]
        if (x['steps'], x['called_stop'], x['positions'][-1]) != (y['steps'], y['called_stop'], y['positions'][-1]):
            bad.append(u)
    if bad:
        raise SystemExit('controls differ from the reference (the change is not gated): %s' % bad)
    a.out.mkdir(parents=True, exist_ok=True)
    for name in ('trajectories.jsonl',) + OUTCOME_FILES:
        if not (a.ref / name).exists():
            continue
        ref = _jsonl(a.ref / name)
        new = _jsonl(a.run / name) if (a.run / name).exists() else {}
        missing = [u for u in man['uids'] if u not in new]
        if missing and name != 'trajectories+evidence-outcomes.jsonl':
            raise SystemExit('%s lacks %d subset episodes in %s' % (a.run, len(missing), name))
        rows = [new.get(u, ref[u]) if u in man['uids'] else ref[u] for u in sorted(ref)]
        (a.out / name).write_text(''.join(json.dumps(r) + '\n' for r in rows))
    (a.out / 'MERGED.txt').write_text('merged: %s (%d episodes) over %s; controls %d identical\n' % (
        a.run.name, len(man['uids']), a.ref.name, len(man.get('controls', []))))
    print((a.out / 'MERGED.txt').read_text().strip())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('select')
    s.add_argument('condition', choices=['level', 'settle', 'fullrank'])
    s.add_argument('ref', type=Path)
    s.add_argument('--guard-m', type=float, default=0.3)
    s.add_argument('--controls', type=int, default=5)
    s.add_argument('--seed', type=int, default=20261128)
    s.add_argument('--out', type=Path, required=True)
    m = sub.add_parser('merge')
    m.add_argument('run', type=Path)
    m.add_argument('--ref', type=Path, required=True)
    m.add_argument('--out', type=Path, required=True)
    a = ap.parse_args(argv)
    (select if a.cmd == 'select' else merge)(a)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
