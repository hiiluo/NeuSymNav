#!/usr/bin/env python3
"""Paired L2 (InstanceNav text goal) comparison of two paper-protocol runs (EVALUATOR-ONLY).

    .venv/bin/python tools/objectnav/instance/l2_compare.py runs/objectnav/<new> --ref runs/objectnav/<ref> \
        [--out runs/objectnav/<new>/l2-compare.json]

Reads the scored outcomes (0.1 m and 1 m) and the trajectories of both runs on their common episodes.
Per episode, an L2 outcome (same rule for both runs, ground truth used offline only):
  ok              success at 0.1 m
  near_ok         success at 1 m (the scorer's geodesic rule) but not at 0.1 m
  wrong_instance  called STOP within --near-m of a view point of another instance of the goal category
                  (the error L2 text is meant to remove)
  stop_elsewhere  called STOP anywhere else
  passed_goal     no STOP, but came within --near-m of the goal on the way (min distance to goal)
  never_reached   no STOP and never within --near-m of the goal
The pool of same-category instances is the ObjectNav hm3d_v2 val goals of the scene plus the IIN goal
(as in anchor_study.py); distances are floor-plan (x, z) to view points within --level-m in height.
Reported: SR / SPL at both radii, the paired win/loss table with exact McNemar p, the outcome
transition matrix ref -> new, and SR / wrong-instance rate split by the number of same-category
instances (1, 2-3, >= 4) and by whether the text names an anchor of the taxonomy.
"""
import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tools/objectnav/paper'))

from summary import mcnemar  # noqa: E402

OUTCOMES = ('ok', 'near_ok', 'wrong_instance', 'stop_elsewhere', 'passed_goal', 'never_reached')


def _jsonl(path: Path) -> dict:
    return {d['uid']: d for d in (json.loads(l) for l in path.open() if l.strip())}


def scored(run: Path, one_m: bool = False) -> dict:
    names = ('trajectories-1m-outcomes.jsonl',) if one_m else (
        'trajectories+evidence-outcomes.jsonl', 'trajectories-outcomes.jsonl')
    for name in names:
        if (run / name).exists():
            return _jsonl(run / name)
    raise SystemExit('%s has no %s' % (run, names[0]))


def _plan_dist(p, vps, level_m):
    ds = [math.hypot(p[0] - v[0], p[2] - v[2]) for v in vps if abs(p[1] - v[1]) <= level_m]
    return min(ds) if ds else float('inf')


def episode_info(uids, habitat_data, root=None):
    """uid -> dict(goal view points, other same-category view points, n, anchors)."""
    from neusymnav.objectnav.episodes import load_episode_set
    from neusymnav.objectnav.instance_episodes import load_instance_set
    from neusymnav.objectnav.skill.text_parse import anchors_in
    cats = json.loads((ROOT / 'configs/objectnav/goal-categories-v1.json').read_text())['hm3d']
    eps = {e.uid: e for e in load_instance_set('iin_text', 'val', habitat_data, **({'root': root} if root else {}))}
    missing = sorted(set(uids) - set(eps))
    if missing:
        raise SystemExit('episodes not in iin_text/val: %s' % missing[:5])
    pools = defaultdict(dict)                              # (scene, category) -> object_id -> view points
    for e in load_episode_set('hm3d_v2', 'val', habitat_data):
        for g in e.goals:
            pools[(e.scene_short, e.object_category)].setdefault(int(g.object_id), g.view_points)
    info = {}
    for u in uids:
        e = eps[u]
        goal = e.goals[0]
        pool = dict(pools[(e.scene_short, e.object_category)])
        pool[int(goal.object_id)] = goal.view_points
        others = [vp for oid, vps in pool.items() if oid != int(goal.object_id) for vp in vps]
        info[u] = dict(goal_vps=goal.view_points, other_vps=others, n=len(pool),
                       anchors=anchors_in(e.extrinsic, cats[e.object_category]), category=e.object_category)
    return info


def classify(o, o1, traj, inf, near_m, level_m):
    if o['success']:
        return 'ok'
    if o1['success']:
        return 'near_ok'
    pos = traj['positions'][-1]
    if o['called_stop']:
        if _plan_dist(pos, inf['other_vps'], level_m) <= near_m:
            return 'wrong_instance'
        return 'stop_elsewhere'
    d_min = min(_plan_dist(p, inf['goal_vps'], level_m) for p in traj['positions'])
    return 'passed_goal' if d_min <= near_m else 'never_reached'


def n_group(n):
    return 'n=1' if n == 1 else ('n=2-3' if n <= 3 else 'n>=4')


def run_rows(run, info, near_m, level_m):
    out, out1, traj = scored(run), scored(run, one_m=True), _jsonl(run / 'trajectories.jsonl')
    rows = {}
    for u, inf in info.items():
        rows[u] = dict(success=bool(out[u]['success']), success_1m=bool(out1[u]['success']), spl=out[u]['spl'],
                       outcome=classify(out[u], out1[u], traj[u], inf, near_m, level_m))
        find = traj[u]['diagnostics'].get('policy', {}).get('find')
        if find:
            rows[u]['find'] = dict(status=find['result']['status'], settling=find.get('settling'),
                                   relations=len(find['spec'].get('relations', [])))
    return rows


def rates(rows, uids):
    n = len(uids)
    if not n:
        return dict(n=0)
    return dict(n=n, sr=round(sum(rows[u]['success'] for u in uids) / n, 3),
                sr_1m=round(sum(rows[u]['success_1m'] for u in uids) / n, 3),
                spl=round(sum(rows[u]['spl'] for u in uids) / n, 3),
                wrong_instance=round(sum(rows[u]['outcome'] == 'wrong_instance' for u in uids) / n, 3))


def main(argv=None):
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('run', type=Path)
    ap.add_argument('--ref', type=Path, required=True)
    ap.add_argument('--out', type=Path)
    ap.add_argument('--near-m', type=float, default=1.0)
    ap.add_argument('--level-m', type=float, default=0.5)
    ap.add_argument('--habitat-data', type=Path, default=DEFAULT_HABITAT_DATA)
    ap.add_argument('--instancenav-root', type=Path)
    a = ap.parse_args(argv)
    uids = sorted(set(scored(a.run)) & set(scored(a.ref)))
    info = episode_info(uids, a.habitat_data, a.instancenav_root)
    new, ref = (run_rows(r, info, a.near_m, a.level_m) for r in (a.run, a.ref))
    report = dict(run=a.run.name, ref=a.ref.name, episodes=len(uids), near_m=a.near_m, level_m=a.level_m)
    for tag, key in (('0.1m', 'success'), ('1m', 'success_1m')):
        wins = [u for u in uids if new[u][key] and not ref[u][key]]
        losses = [u for u in uids if ref[u][key] and not new[u][key]]
        report['paired_' + tag] = dict(ref=sum(ref[u][key] for u in uids), new=sum(new[u][key] for u in uids),
                                       wins=len(wins), losses=len(losses), net=len(wins) - len(losses),
                                       mcnemar_p=round(mcnemar(len(wins), len(losses)), 4),
                                       win_uids=wins, loss_uids=losses)
    report['overall'] = dict(ref=rates(ref, uids), new=rates(new, uids))
    report['outcomes'] = dict(ref=dict(Counter(ref[u]['outcome'] for u in uids)),
                              new=dict(Counter(new[u]['outcome'] for u in uids)))
    report['transitions'] = {'%s -> %s' % k: v for k, v in sorted(Counter(
        (ref[u]['outcome'], new[u]['outcome']) for u in uids).items()) if k[0] != k[1]}
    groups = defaultdict(list)
    for u in uids:
        groups[n_group(info[u]['n'])].append(u)
        groups['anchors' if info[u]['anchors'] else 'no_anchor'].append(u)
        groups['cat:' + info[u]['category']].append(u)
    report['groups'] = {g: dict(ref=rates(ref, us), new=rates(new, us)) for g, us in sorted(groups.items())}
    report['find'] = dict(Counter('%s/settle=%s' % (r['find']['status'], r['find']['settling'] is not None)
                                  for r in new.values() if 'find' in r))
    report['episodes_detail'] = {u: dict(n=info[u]['n'], anchors=info[u]['anchors'], ref=ref[u]['outcome'],
                                         new=new[u]['outcome']) for u in uids}
    print_report(report)
    if a.out:
        a.out.write_text(json.dumps(report, indent=1) + '\n')
    return 0


def print_report(r):
    print('== L2 paired: %s vs ref %s, %d episodes (outcome radius %.1f m)' % (r['run'], r['ref'], r['episodes'],
                                                                            r['near_m']))
    for tag in ('0.1m', '1m'):
        p = r['paired_' + tag]
        print('  SR@%-4s %d -> %d  wins %d losses %d net %+d  McNemar p %.3f' % (
            tag, p['ref'], p['new'], p['wins'], p['losses'], p['net'], p['mcnemar_p']))
    o = r['overall']
    print('  SPL %.3f -> %.3f   wrong-instance stop rate %.3f -> %.3f' % (
        o['ref']['spl'], o['new']['spl'], o['ref']['wrong_instance'], o['new']['wrong_instance']))
    print('  outcomes  %-16s %s' % ('', '  '.join('%14s' % k for k in OUTCOMES)))
    for side in ('ref', 'new'):
        print('            %-16s %s' % (side, '  '.join('%14d' % r['outcomes'][side].get(k, 0) for k in OUTCOMES)))
    print('  transitions ref -> new:', ', '.join('%s %d' % kv for kv in r['transitions'].items()) or 'none')
    print('  %-14s %5s  %-28s %s' % ('group', 'n', 'ref SR / SR1m / wrong', 'new SR / SR1m / wrong'))
    for g, v in r['groups'].items():
        f = lambda s: '%.3f / %.3f / %.3f' % (s['sr'], s['sr_1m'], s['wrong_instance'])
        print('  %-14s %5d  %-28s %s' % (g, v['ref']['n'], f(v['ref']), f(v['new'])))
    if r['find']:
        print('  find (new): %s' % r['find'])


if __name__ == '__main__':
    raise SystemExit(main())
