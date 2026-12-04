"""Offline gate-A replay of the S1 / S2 room-segmentation variants (journal L3-sequential, 01/12, pre-registered).

Runs the main checkout's tools/objectnav/b4/room_gate_a.py (+ merge_breakdown.py: merged pairs split by wall /
door / open) with the l3 rooms.py and RoomSegConfig overrides. With --doors-run, each episode's door centres come
from the FINAL snapshot of that P2b run's scene graph (objects named 'door' on the robot's level): optimistic, the
doors are known from the first frame.

  python3 -I tools/objectnav/l3/seg_s1s2_replay.py <main checkout> '<json overrides>' --runs <run[,run]> \
      [--doors-run <P2b run dir>] --out <json>
"""
import functools, gzip, json, sys
from pathlib import Path

L3 = Path(__file__).resolve().parents[3]
MAIN = Path(sys.argv[1]); over = json.loads(sys.argv[2])
for k, v in list(over.items()):
    if isinstance(v, list): over[k] = tuple(v)
sys.path.insert(0, str(L3 / 'src'))
from neusymnav.objectnav.paper.b4 import rooms  # noqa: E402  (l3 version, cached before the tools import it)
rooms.RoomSegConfig = functools.partial(rooms.RoomSegConfig, **over)
sys.path.insert(0, str(MAIN / 'tools/objectnav/b4'))
sys.argv = [sys.argv[0]] + sys.argv[3:]
import merge_breakdown as MB  # noqa: E402  (patches room_gate_a.score with the wall/door/open tally)
import room_gate_a as GA  # noqa: E402

LEVEL_DZ = 0.5


def doors_of(run: Path, uid: str):
    tag = ''.join(ch if ch.isalnum() or ch in '_.-' else '_' for ch in uid)
    p = run / 'evidence' / (tag + '.p2b.json.gz')
    if not p.exists():
        return []
    snap = json.load(gzip.open(p))['snapshots'][-1]
    z = snap['robot_z']
    return [(o[1], o[2]) for o in snap['objects'] if o[0] == 'door' and abs(o[3] - z) < LEVEL_DZ]


def feed_factory(args, rec):
    doors = doors_of(Path(args.doors_run), rec['uid']) if args.doors_run else []
    stats['episodes'] += 1; stats['doors'] += len(doors)

    def feed(seg, fr, base):
        if doors and not len(seg.doors):
            seg.doors = doors
        GA.feed_evidence(seg, fr, base)
    return feed


stats = dict(episodes=0, doors=0)
print('rooms module:', rooms.__file__, 'overrides:', over, flush=True)
GA.main(feed_factory=feed_factory, extra_args=[(['--doors-run'], dict(default=''))])
for k in ('wall', 'door', 'open'):
    p, m = MB.tally[(k, 'pairs')], MB.tally[(k, 'merged')]
    print('%-5s pairs %6d merged %6d rate %.3f' % (k, p, m, m / max(p, 1)))
print('doors given: %d over %d episodes' % (stats['doors'], stats['episodes']))
