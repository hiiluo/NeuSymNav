import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools/objectnav/instance'))
from gated_subset import deferrals, fullrank_triggered, level_triggered, settle_triggered  # noqa: E402


def _traj(events, settling=None, ys=(0.0,) * 10):
    return dict(positions=[[0.0, y, 0.0] for y in ys], diagnostics=dict(policy=dict(find=dict(
        spec=dict(relations=[{}, {}]), settling=settling, predicates=events))))


def _check(step, cid, k):
    return [dict(step=step, cid=cid, answer='accept' if i < k else 'reject') for i in range(2)]


def test_conditions():
    t = _traj(_check(2, 1, 1) + _check(5, 3, 2))           # cid 1 deferred at 2, cid 3 full match at 5
    assert deferrals(t) == [(2, 1)] and fullrank_triggered(t)
    assert not fullrank_triggered(_traj(_check(2, 1, 1) + _check(5, 1, 2)))     # same candidate revived
    assert not fullrank_triggered(_traj(_check(2, 1, 1) + _check(5, 3, 2), settling=4))  # settle phase
    assert not fullrank_triggered(_traj(_check(5, 3, 2) + _check(7, 1, 1)))     # deferral after the match
    assert level_triggered(_traj(_check(2, 1, 1), ys=(0.0,) * 5 + (0.4,) * 5), 0.3)
    assert settle_triggered(_traj([dict(step=300, kind='settle', why='settle_step')]))
