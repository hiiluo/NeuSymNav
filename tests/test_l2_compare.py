import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    'l2_compare', Path(__file__).resolve().parents[1] / 'tools/objectnav/instance/l2_compare.py')
l2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(l2)

INF = dict(goal_vps=[(0.0, 0.0, 0.0)], other_vps=[(5.0, 0.0, 0.0), (9.0, 3.0, 0.0)])


def _o(success=False, stop=True):
    return dict(success=success, called_stop=stop)


def _t(*pts):
    return dict(positions=[list(p) for p in pts])


def test_l2_outcomes():
    c = lambda o, o1, t: l2.classify(o, o1, t, INF, 1.0, 0.5)
    assert c(_o(True), _o(True), _t((0, 0, 0))) == 'ok'
    assert c(_o(), _o(True), _t((0.5, 0, 0))) == 'near_ok'
    assert c(_o(), _o(), _t((5.3, 0, 0.4))) == 'wrong_instance'
    assert c(_o(), _o(), _t((9.0, 0, 0))) == 'stop_elsewhere'        # other instance is a floor up
    assert c(_o(stop=False), _o(stop=False), _t((0.2, 0, 0), (7, 0, 0))) == 'passed_goal'
    assert c(_o(stop=False), _o(stop=False), _t((3, 0, 0), (0, 2.0, 0))) == 'never_reached'


def test_groups_and_mcnemar():
    assert [l2.n_group(n) for n in (1, 2, 3, 4, 9)] == ['n=1', 'n=2-3', 'n=2-3', 'n>=4', 'n>=4']
    assert l2.mcnemar(0, 0) == 1.0 and l2.mcnemar(6, 0) < 0.05
