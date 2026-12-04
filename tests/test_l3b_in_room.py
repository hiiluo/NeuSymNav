"""L3b: room scope, runtime v3 classifier, in_room predicate (option (d)) and the find skill's STOP / settle changes."""
import json
import math
import random
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from neusymnav.objectnav.b0.memory import CandidateMemory
from neusymnav.objectnav.detector_eval.categories import GoalCategories
from neusymnav.objectnav.l3.in_room import InRoomPredicate, RoomSceneView, room_of, room_shape
from neusymnav.objectnav.l3.room_scope import room_types
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3
from neusymnav.objectnav.paper.b3.policy import PaperB3Config
from neusymnav.objectnav.paper.b4.rooms import IncrementalRooms, RoomSegConfig
from neusymnav.objectnav.paper.runner import PaperRunner
from neusymnav.objectnav.skill import predicates
from neusymnav.objectnav.skill.find import FindConfig, FindPolicy, PARTIAL, ROOM_REJECT
from neusymnav.objectnav.skill.scene_objects import ContextObjects
from neusymnav.objectnav.skill.spec import RoomScope, TargetSpec

import test_objectnav_paper_b0 as base
from test_l3_rooms_flood import _flat
from test_objectnav_b1_vlm import RgbRoom
from test_objectnav_b3 import FakeClip
from test_objectnav_find_skill import V5, _box_points, _detector_with, _rule

ROOT = base.ROOT
sys.path.insert(0, str(ROOT / 'tools/objectnav/l3'))
CFG = dict(kb=ROOT / 'configs/objectnav/kb/nssearch-kb-v2.json', taxonomy=ROOT / 'configs/taxonomy-v1.json',
           alias=ROOT / 'configs/objectnav/l3/room-alias-v1.json')


def _clf():
    return RoomTypeV3.load(CFG['kb'], CFG['taxonomy'], CFG['alias'])


# ---------------------------------------------------------------- scope and classifier
def test_room_names_map_to_v3_types():
    assert room_types('Living room') == {'living_room'} and room_types('Hall') == {'hallway'}
    assert room_types('Tie: Kitchen & Living room') == {'kitchen', 'living_room'}
    assert room_types('Rec room') == frozenset() and room_types('') == frozenset()
    with pytest.raises(ValueError):
        RoomScope(())
    spec = TargetSpec('sofa', scope=RoomScope(('living_room',), 'Living room'))
    assert not spec.plain and spec.to_dict()['scope']['types'] == ('living_room',)


def test_runtime_classifier_scores_like_the_frozen_core():
    from room_type_v3_core import RoomTypeV3 as Frozen
    load = lambda p: json.loads(p.read_text())
    frozen = Frozen(load(CFG['kb']), load(CFG['taxonomy']), load(CFG['alias']))
    run = _clf()
    names = ['bed', 'nightstand', 'pillows', 'chair', 'desk', 'computer desk', 'monitor', 'laptop', 'dining table', 'table',
             'toilet', 'bathtub', 'sink', 'washing machine', 'dryer', 'washer-dryer', 'fridge', 'oven', 'stove', 'sofa',
             'stairs', 'coat rack', 'television', 'picture', 'plant', 'armchair', 'rug', 'kitchen island']
    rng = random.Random(0)
    for _ in range(400):
        objs = [dict(name=rng.choice(names), center=(rng.uniform(0, 6), rng.uniform(0, 6))) for _ in range(rng.randint(0, 9))]
        shape = None if rng.random() < 0.2 else dict(area=rng.uniform(2, 45), elong=rng.uniform(1, 4))
        a, b = frozen.score(objs, shape), run.score(objs, shape)
        assert a['decision'] == b['decision'] and a['fired'] == b['fired'] and a['kb'] == b['kb']
        assert all(abs(a['P'][t] - b['P'][t]) < 1e-12 for t in a['P'])


# ---------------------------------------------------------------- predicate on a two-room flat
def _flat_rooms():
    rooms = IncrementalRooms(RoomSegConfig(size_m=20.0))
    rooms.add_points(_flat(), base_z_m=0.0)
    rooms.segment()
    return rooms


def _memory():
    cfg = PaperB3Config.load(V5)
    return CandidateMemory(GoalCategories.load(cfg.resolve('mapping')), _rule(cfg)['categories'], floor_z_m=0.0,
                           robot_height_m=1.5)


def _scene(rooms, mem, ctx):
    cats = GoalCategories.load()
    return RoomSceneView(mem, ctx, cats.goal_category, rooms=rooms, floor_z_m=0.0,
                         label_of=lambda c: cats.labels.get(c, [c])[0])


def test_in_room_accepts_rejects_and_waits():
    rooms, mem, ctx = _flat_rooms(), _memory(), ContextObjects()
    bed = mem.add(1, 'bed', 0.9, _box_points(1.0, 1.0, 2.6, 2.8))          # bedroom (x 0-4, y 0-4)
    ctx.add(1, 'nightstand', 0.8, _box_points(2.9, 1.2, 3.3, 1.6), 0.0)
    ctx.add(1, 'oven', 0.8, _box_points(4.6, 1.0, 5.2, 1.6), 0.0)          # living room, 1.5 m away through the wall
    scene, pts = _scene(rooms, mem, ctx), mem.candidates[bed].points[:, :2]
    check = lambda types, r=2.5: InRoomPredicate(RoomScope(types), _clf(), r).check('g%d' % bed, pts, scene)
    v = check(('bedroom',))
    assert v.answer == predicates.ACCEPT and v.detail['decision'] == 'A' and v.detail['kb'] == ['bed', 'nightstand']
    assert 'oven' not in v.detail['names']                                  # other room: not evidence (option d)
    assert check(('office',)).answer == predicates.REJECT                  # E1: a bed rules out an office
    assert check(('bathroom',)).answer == predicates.PENDING               # no evidence for or against
    assert check(('kitchen', 'bedroom')).answer == predicates.ACCEPT       # Tie: best over the scope types
    near = check(('bedroom',), 0.3)                                        # radius cuts the nightstand out
    assert near.detail['kb'] == ['bed']
    empty = IncrementalRooms(RoomSegConfig(size_m=20.0))
    v = InRoomPredicate(RoomScope(('bedroom',)), _clf()).check('g%d' % bed, pts, _scene(empty, mem, ctx))
    assert v.answer == predicates.PENDING and v.detail['reason'] == 'no_rooms'


def test_room_helpers():
    rooms = _flat_rooms()
    bed = rooms.room_at((2.0, 2.0))
    assert room_of(rooms, (2.0, 2.0), 0.0) == bed and room_of(rooms, (-3.0, -3.0), 1.0) == 0
    shp = room_shape(rooms, bed)
    assert 15.0 < shp['area'] < 18.5 and 1.0 <= shp['elong'] < 1.3


def test_classifier_types_are_checked():
    with pytest.raises(ValueError):
        InRoomPredicate(RoomScope(('garage',)), _clf())
    with pytest.raises(ValueError):
        InRoomPredicate(RoomScope(('bedroom',)), _clf(), radius_m=0)


# ---------------------------------------------------------------- find: config, spec, STOP / settle
def _scope_cfg(tmp_path, **over):
    data = json.loads(V5.read_text())
    sc = dict(source='episode_room', radius_m=2.5, kb=str(CFG['kb']), taxonomy=str(CFG['taxonomy']),
              alias=str(CFG['alias']), segment_every=5, depth_stride=4)
    sc.update(over)
    path = tmp_path / 'l3b.json'
    path.write_text(json.dumps(dict(data, find=dict(scope=sc))))
    return path


def test_scope_config_and_spec_from_the_episode(tmp_path):
    cfg = FindConfig.load(_scope_cfg(tmp_path))
    for bad in (dict(source='text'), dict(radius_m=0), dict(segment_every=0)):
        with pytest.raises(ValueError):
            FindConfig.load(_scope_cfg(tmp_path, **bad))
    assert FindConfig.load(ROOT / 'configs/objectnav/find-l3b-v1.json').find['scope']['radius_m'] == 2.5
    pol = FindPolicy.__new__(FindPolicy)
    pol.cfg = cfg
    spec = pol._spec_for(SimpleNamespace(object_category='sofa', target_spec=None, room_name='Tie: Kitchen & Living room'))
    assert spec.scope.types == ('kitchen', 'living_room') and pol.scope_dropped is None
    spec = pol._spec_for(SimpleNamespace(object_category='sofa', target_spec=None, room_name='Rec room'))
    assert spec.plain and pol.scope_dropped == 'Rec room'
    pol.cfg = PaperB3Config.load(V5)                                      # no find.scope: the room is not read
    assert pol._spec_for(SimpleNamespace(object_category='sofa', target_spec=None, room_name='Living room')).plain


class FakeInRoom:
    """Scripted in_room: cid -> (answer, P)."""
    name = 'in_room:bedroom'

    def __init__(self, table):
        self.table = table

    def check(self, cand_id, pts, scene):
        a, p = self.table[int(cand_id[1:])]
        return predicates.Verdict(a, dict(P={'bedroom': p}, room=1))

    def p_scope(self, v):
        return max(v.detail['P'].values())


def _scoped(table):
    pol = FindPolicy.__new__(FindPolicy)
    pol.cfg = SimpleNamespace(find={})
    pol.in_room = FakeInRoom(table)
    pol.preds = [pol.in_room]
    pol.level_guard, pol.step, pol.settle_step, pol.settling, pol._settle_cid = None, 50, 300, None, None
    pol.pred_events, pol._defer_z, pol._z = [], {}, 0.0
    pol.full_rank, pol._doubted, pol._prefer_cid, pol._room_fallback_cid = False, set(), None, None
    cands = {i: SimpleNamespace(cid=i, centroid_xy=(float(i), 0.0), points=np.zeros((3, 3)), views={'bed': {1: 0.9}},
                                rejected=None) for i in table}
    pol.memory = SimpleNamespace(candidates=cands, confirmed_for=lambda t: [], confirmed=lambda c, t: True)
    pol.target = 'bed'
    pol.nav = SimpleNamespace(robot_xy=(0.0, 0.0), map=SimpleNamespace(level=SimpleNamespace(z_m=0.0), level_change=0.5))
    pol.rooms, pol._attr = object(), lambda c: None
    pol.moves = []
    pol._to = lambda state, note='': pol.moves.append((state, note))
    pol.memory_view = None
    pol.context, pol.categories = ContextObjects(), GoalCategories.load()
    return pol, cands


def test_rejected_room_leaves_the_pool_and_comes_back_when_the_room_changes():
    pol, cands = _scoped({1: (predicates.REJECT, 0.02), 2: (predicates.PENDING, 0.3)})
    cands[1].rejected, cands[2].rejected = ROOM_REJECT, PARTIAL + '0/1'
    assert [c.cid for c in pol._deferred()] == [2]                        # a room reject is not deferred
    pol.in_room.table[1] = (predicates.PENDING, 0.4)                       # more of the room seen: no longer rejected
    pol._review()
    assert cands[1].rejected == PARTIAL + 'in_room' and pol.pred_events[0]['kind'] == 'unreject'
    pol.in_room.table[1] = (predicates.ACCEPT, 0.7)
    pol._review()
    assert cands[1].rejected is None                                      # full match: back in the STOP pool


def test_settle_ranks_accept_then_pending_by_p():
    pol, cands = _scoped({1: (predicates.PENDING, 0.2), 2: (predicates.PENDING, 0.45), 3: (predicates.ACCEPT, 0.6)})
    pol._score = lambda c, log=False: 0
    ranked = [r[3].cid for r in pol._ranked(list(cands.values()))]
    assert ranked == [3, 2, 1]


def test_room_fallback_stops_at_the_most_likely_rejected_room():
    pol, cands = _scoped({1: (predicates.REJECT, 0.02), 2: (predicates.REJECT, 0.08)})
    for c in cands.values():
        c.rejected = ROOM_REJECT
    assert pol._exhausted_hook() is True
    assert pol._room_fallback_cid == 2 and cands[2].rejected is None and pol.moves == [('APPROACH', 'room_fallback')]
    assert pol._room_fallback() is False                                  # once per episode


# ---------------------------------------------------------------- end to end
def test_scoped_episode_runs_defers_and_settles(tmp_path):
    sim = RgbRoom()
    cfg = base.small_map(FindConfig.load(_scope_cfg(tmp_path)))

    def factory():
        return FindPolicy(cfg, categories=GoalCategories.load(), detector_factory=_detector_with(sim, ('table',)),
                          evidence_dir=tmp_path / 'evidence', projector=base.FakeProjector(), clip=FakeClip(top='a chair'))
    runner = PaperRunner(base.PROTOCOL, out_dir=tmp_path, run_id='l3b', sim_factory=lambda: sim, policy_factory=factory,
                         log=lambda *_: None)
    episode = SimpleNamespace(uid='langmap_room/dev/Room/room_1', scene_path='/room.glb', object_category='chair',
                              target_spec=None, room_name='Office')
    rec = json.loads(runner.run([episode]).read_text().splitlines()[0])
    find = rec['diagnostics']['policy']['find']
    assert find['spec']['scope']['types'] == ['office'] and find['in_room']['room_views'] > 0
    checks = [e for e in find['predicates'] if e.get('predicate') == 'in_room:office']
    assert checks and checks[0]['answer'] == predicates.PENDING            # a chair alone says nothing about the room
    assert find['result']['rejected'][0][1] == 'predicate_partial:0/1'    # deferred, not dropped
    assert find['settling'] is not None and find['result']['status'] == 'found'


def test_scope_seg_overrides_reach_the_room_segmenter(tmp_path):
    v2 = FindConfig.load(ROOT / 'configs/objectnav/find-l3b-v2.json')
    assert v2.find['scope']['seg'] == {'high_min_bins': 3}
    assert 'seg' not in FindConfig.load(ROOT / 'configs/objectnav/find-l3b-v1.json').find['scope']
    with pytest.raises(ValueError):
        FindConfig.load(_scope_cfg(tmp_path, seg={'no_such_field': 1}))
    sim = RgbRoom()
    cfg = base.small_map(FindConfig.load(_scope_cfg(tmp_path, seg={'high_min_bins': 3})))
    pol = FindPolicy(cfg, categories=GoalCategories.load(), detector_factory=_detector_with(sim, ('table',)),
                     evidence_dir=tmp_path / 'evidence', projector=base.FakeProjector(), clip=FakeClip(top='a chair'))
    pol.reset(SimpleNamespace(uid='langmap_room/dev/Room/room_1', scene_path='/room.glb', object_category='chair',
                              target_spec=None, room_name='Office'))
    assert pol.rooms.cfg.high_min_bins == 3 and pol.rooms.high is not None


def test_scope_dw_weights_evidence_by_distance(tmp_path):
    v3 = FindConfig.load(ROOT / 'configs/objectnav/find-l3b-v3.json')
    assert v3.find['scope']['dw'] == [1.0, 2.5] and v3.find['scope']['seg'] == {'high_min_bins': 3}
    for bad in ([1.0], [2.0, 1.0], [1.0, 3.0]):
        with pytest.raises(ValueError):
            FindConfig.load(_scope_cfg(tmp_path, dw=bad))
    rooms, mem, ctx = _flat_rooms(), _memory(), ContextObjects()
    bed = mem.add(1, 'bed', 0.9, _box_points(1.0, 1.0, 2.6, 2.8))
    ctx.add(1, 'nightstand', 0.8, _box_points(2.9, 1.2, 3.3, 1.6), 0.0)    # about 1.4 m from the bed centre
    scene, pts = _scene(rooms, mem, ctx), mem.candidates[bed].points[:, :2]
    flat = InRoomPredicate(RoomScope(('bedroom',)), _clf(), 2.5).check('g%d' % bed, pts, scene)
    dw = InRoomPredicate(RoomScope(('bedroom',)), _clf(), 2.5, dw=(1.0, 2.5)).check('g%d' % bed, pts, scene)
    near = InRoomPredicate(RoomScope(('bedroom',)), _clf(), 2.5, dw=(2.0, 2.5)).check('g%d' % bed, pts, scene)
    assert dw.detail['kb'] == flat.detail['kb'] == ['bed', 'nightstand']
    assert dw.detail['P']['bedroom'] < flat.detail['P']['bedroom'] == near.detail['P']['bedroom']
    assert check_office_still_rejected(scene, pts, bed)


def check_office_still_rejected(scene, pts, bed):
    """The candidate itself keeps w = 1: a bed candidate still rules out an office (E1) under DW."""
    v = InRoomPredicate(RoomScope(('office',)), _clf(), 2.5, dw=(1.0, 2.5)).check('g%d' % bed, pts, scene)
    return v.answer == predicates.REJECT


def test_scope_self_label_keeps_only_the_goal_label_of_the_candidate(tmp_path):
    v4 = FindConfig.load(ROOT / 'configs/objectnav/find-l3b-v4.json')
    assert v4.find['scope']['self_label'] is True and v4.find['scope']['dw'] == [1.0, 2.5]
    for bad in ({'self_label': 1}, {'hall_rule': 'yes'}):
        with pytest.raises(ValueError):
            FindConfig.load(_scope_cfg(tmp_path, **bad))
    rooms, mem, ctx = _flat_rooms(), _memory(), ContextObjects()
    sofa = mem.add(1, 'sofa', 0.9, _box_points(1.0, 1.0, 2.6, 2.8))
    mem.add(2, 'bed', 0.6, _box_points(1.0, 1.0, 2.6, 2.8))                 # the same object, also called 'bed'
    cid = 'g%d' % sofa
    scene, pts = _scene(rooms, mem, ctx), mem.candidates[sofa].points[:, :2]
    if 'bed' not in {n for o, n, _ in scene.all_objects() if o == cid}:
        pytest.skip('memory merged the two labels into separate candidates')
    off = InRoomPredicate(RoomScope(('office',)), _clf(), 2.5).check(cid, pts, scene)
    sl = InRoomPredicate(RoomScope(('office',)), _clf(), 2.5, self_label='sofa').check(cid, pts, scene)
    assert 'E1_bed' in off.detail['fired'] and off.answer == predicates.REJECT
    assert 'E1_bed' not in sl.detail['fired'] and sl.answer != predicates.REJECT and sl.detail['names'] == {'sofa': 1}


def test_hall_rule_needs_geometry_and_every_closed_room_ruled_out():
    from neusymnav.objectnav.l3.in_room import hall_accept
    out = dict(P={'hallway': 0.28, 'bedroom': 0.05}, decision={'hallway': 'D', 'bedroom': 'R', 'bathroom': 'R',
                                                              'kitchen': 'R', 'office': 'R', 'living_room': 'D'})
    assert hall_accept(out)
    assert not hall_accept(dict(out, P={'hallway': 0.125}))
    assert not hall_accept(dict(out, decision=dict(out['decision'], office='D')))


# ---------------------------------------------------------------- L3 H3: room-directed exploration
def _explorer(types=('living_room',), **over):
    from neusymnav.objectnav.l3.room_explore import RoomExplore
    kb = json.loads(CFG['kb'].read_text())
    kw = dict(weight_m=4.0, unknown_k=3.0, unknown_radius_m=1.5)
    kw.update(over)
    return RoomExplore(types, _clf(), kb['adjacency'], **kw)


def test_room_explore_prefers_the_frontier_of_the_requested_room():
    rooms, mem, ctx = _flat_rooms(), _memory(), ContextObjects()
    mem.add(1, 'bed', 0.9, _box_points(1.0, 1.0, 2.6, 2.8))                 # bedroom (x 0-4)
    ctx.add(1, 'nightstand', 0.8, _box_points(2.9, 1.2, 3.3, 1.6), 0.0)
    ctx.add(1, 'sofa', 0.8, _box_points(6.0, 1.0, 7.5, 1.8), 0.0)           # living room (x 4-10)
    ctx.add(1, 'coffee table', 0.8, _box_points(6.2, 2.2, 7.0, 2.8), 0.0)
    scene = _scene(rooms, mem, ctx)
    explored = np.zeros((400, 400), bool)
    fr = [SimpleNamespace(xy=(2.0, 2.0), cell=(200, 200)), SimpleNamespace(xy=(7.0, 2.0), cell=(200, 260))]
    ex = _explorer()
    bonus, trace = ex.bonus(fr, rooms, scene, explored, 0.05)
    assert not trace['flat'] and bonus[1] > bonus[0] == 0.0
    assert abs(bonus[1] - 4.0 * (1 - np.exp(-3.0))) < 1e-9                 # U = 1, all unknown around
    bed = ex.belief(rooms, rooms.room_at((2.0, 2.0)), [dict(name='bed', center=(1.8, 1.9))])
    assert ex.types[int(np.argmax(bed))] == 'bedroom'
    # behind: from a confident bedroom the next room is most likely a hallway (KB adjacency)
    hall = _explorer(('hallway',))
    assert hall.utility(bed) > hall.utility(None) > 0
    # curiosity: a frontier with nothing unknown around it gets no bonus
    seen = np.ones((400, 400), bool)
    assert ex.unknown_score(seen, (200, 260), 0.05) == 0.0
    assert ex.bonus(fr, rooms, scene, seen, 0.05)[0].tolist() == [0.0, 0.0]


def test_room_explore_is_flat_without_room_evidence():
    rooms, mem, ctx = _flat_rooms(), _memory(), ContextObjects()
    fr = [SimpleNamespace(xy=(2.0, 2.0), cell=(200, 200)), SimpleNamespace(xy=(7.0, 2.0), cell=(200, 260))]
    ex = _explorer()
    bonus, trace = ex.bonus(fr, rooms, _scene(rooms, mem, ctx), np.zeros((400, 400), bool), 0.05)
    assert trace['flat'] and not bonus.any() and ex.stats['flat'] == 1


def test_scope_explore_config_and_episode(tmp_path):
    h3 = FindConfig.load(ROOT / 'configs/objectnav/find-l3b-h3-v1.json')
    v3 = FindConfig.load(ROOT / 'configs/objectnav/find-l3b-v3.json')
    assert h3.find['scope']['explore'] == dict(weight_m=4.0, unknown_k=3.0, unknown_radius_m=1.5, prompt_mix=0.3)
    assert {k: v for k, v in h3.find['scope'].items() if k != 'explore'} == v3.find['scope']
    good = dict(weight_m=4.0, unknown_k=3.0, unknown_radius_m=1.5, prompt_mix=0.3)
    for bad in (dict(weight_m=4.0), dict(good, prompt_mix=2.0), dict(good, unknown_radius_m=0), dict(good, extra=1)):
        with pytest.raises(ValueError):
            FindConfig.load(_scope_cfg(tmp_path, explore=bad))
    sim = RgbRoom()
    cfg = base.small_map(FindConfig.load(_scope_cfg(tmp_path, explore=good)))

    def factory():
        return FindPolicy(cfg, categories=GoalCategories.load(), detector_factory=_detector_with(sim, ('table',)),
                          evidence_dir=tmp_path / 'evidence', projector=base.FakeProjector(), clip=FakeClip(top='a chair'))
    runner = PaperRunner(base.PROTOCOL, out_dir=tmp_path, run_id='h3', sim_factory=lambda: sim, policy_factory=factory,
                         log=lambda *_: None)
    episode = SimpleNamespace(uid='langmap_room/dev/Room/room_1', scene_path='/room.glb', object_category='chair',
                              target_spec=None, room_name='Office')
    rec = json.loads(runner.run([episode]).read_text().splitlines()[0])
    ex = rec['diagnostics']['policy']['find']['in_room']['explore']
    assert set(ex) == {'choices', 'flat', 'changed', 'rooms_scored'}
    assert rec['diagnostics']['policy']['find']['result']['status'] == 'found'


def test_scope_maj_label_names_candidates_by_their_majority_label(tmp_path):
    rooms, mem, ctx = _flat_rooms(), _memory(), ContextObjects()
    pts = _box_points(6.0, 1.0, 7.5, 1.8)
    sofa = mem.add(1, 'sofa', 0.9, pts)
    for f in (2, 3):
        mem.add(f, 'sofa', 0.9, pts)
    mem.add(4, 'bed', 0.6, pts)                                             # one stray 'bed' view on the sofa
    cats = GoalCategories.load()
    view = lambda maj: RoomSceneView(mem, ctx, cats.goal_category, rooms=rooms, floor_z_m=0.0,
                                     label_of=lambda c: cats.labels.get(c, [c])[0], maj_label=maj)
    names = lambda maj: sorted(n for o, n, _ in view(maj).all_objects() if o == 'g%d' % sofa)
    assert len(mem.candidates) == 1 and names(False) == ['bed', 'sofa'] and names(True) == ['sofa']
    v = InRoomPredicate(RoomScope(('living_room',)), _clf()).check('g%d' % sofa, mem.candidates[sofa].points[:, :2], view(True))
    assert 'bed' not in v.detail['names'] and 'E1_bed' not in v.detail['fired']
    for bad in (1, 'yes'):
        with pytest.raises(ValueError):
            FindConfig.load(_scope_cfg(tmp_path, maj_label=bad))
    assert FindConfig.load(_scope_cfg(tmp_path, maj_label=True)).find['scope']['maj_label'] is True


def test_view_rooms_query_and_ns_fusion(tmp_path):
    from neusymnav.objectnav.l3.in_room import ViewRooms
    vr = ViewRooms(k=2, half_fov_deg=40.0, max_m=4.0)
    liv = {t: (0.9 if t == 'living_room' else 0.1 / 7) for t in _clf().types}
    vr.add((0.0, 2.0), 0.0, {t: 1 / 8 for t in liv})            # aimed at (7, 2) but 7 m away: too far
    vr.add((5.0, 2.0), math.pi, {t: 1 / 8 for t in liv})          # (7, 2) is behind the camera
    vr.add((4.5, 2.0), 0.0, liv)                                  # aimed at (7, 2) from 2.5 m
    q, ids = vr.query((7.0, 2.0))
    assert ids == (2,) and abs(q['living_room'] - 0.9) < 1e-9
    assert vr.query((-5.0, -5.0)) == (None, ())
    rooms, mem, ctx = _flat_rooms(), _memory(), ContextObjects()
    sofa = mem.add(1, 'sofa', 0.9, _box_points(6.5, 1.5, 7.5, 2.5))
    scene, pts = _scene(rooms, mem, ctx), mem.candidates[sofa].points[:, :2]
    base = InRoomPredicate(RoomScope(('living_room',)), _clf()).check('g%d' % sofa, pts, scene)
    ns = InRoomPredicate(RoomScope(('living_room',)), _clf(), views=vr, ns_beta=0.5).check('g%d' % sofa, pts, scene)
    assert ns.detail['P']['living_room'] > base.detail['P']['living_room'] and ns.detail['ns_views'] == 1
    hall = InRoomPredicate(RoomScope(('hallway',)), _clf(), views=vr, ns_beta=0.5).check('g%d' % sofa, pts, scene)
    hall0 = InRoomPredicate(RoomScope(('hallway',)), _clf()).check('g%d' % sofa, pts, scene)
    assert hall.detail['P'] == hall0.detail['P']                  # hallway keeps the object-only P
    cfg = FindConfig.load(ROOT / 'configs/objectnav/find-l3b-ns-v1.json')
    assert cfg.find['scope']['ns'] == dict(beta=0.5, k=10, half_fov_deg=40.0, max_m=4.0, tau=100.0)
    for bad in (dict(beta=0.5), dict(beta=3.0, k=10, half_fov_deg=40.0, max_m=4.0, tau=100.0)):
        with pytest.raises(ValueError):
            FindConfig.load(_scope_cfg(tmp_path, ns=bad))


def test_scoped_episode_runs_with_ns(tmp_path):
    sim = RgbRoom()
    cfg = base.small_map(FindConfig.load(_scope_cfg(tmp_path, ns=dict(beta=0.5, k=10, half_fov_deg=40.0, max_m=4.0, tau=100.0))))
    clip = FakeClip(top='a chair')
    clip.text = {p: np.ones(1, np.float32) for p in json.loads(CFG['kb'].read_text())['room_prompts'].values()}
    pol = FindPolicy(cfg, categories=GoalCategories.load(), detector_factory=_detector_with(sim, ('table',)),
                     evidence_dir=tmp_path / 'evidence', projector=base.FakeProjector(), clip=clip)
    runner = PaperRunner(base.PROTOCOL, out_dir=tmp_path, run_id='ns', sim_factory=lambda: sim, policy_factory=lambda: pol,
                         log=lambda *_: None)
    episode = SimpleNamespace(uid='langmap_room/dev/Room/room_1', scene_path='/room.glb', object_category='chair',
                              target_spec=None, room_name='Office')
    rec = json.loads(runner.run([episode]).read_text().splitlines()[0])
    assert pol.view_rooms is not None and pol.view_rooms.count > 0
    assert rec['diagnostics']['policy']['find']['result']['status'] == 'found'


def test_scope_room_pull_config_and_episode(tmp_path):
    cfg = FindConfig.load(ROOT / 'configs/objectnav/find-l3b-nsadj-v1.json')
    assert cfg.find['scope']['room_pull'] == dict(weight_m=8.0, adj_mix=0.5) and 'ns' in cfg.find['scope']
    ns = dict(beta=0.5, k=10, half_fov_deg=40.0, max_m=4.0, tau=100.0)
    with pytest.raises(ValueError):                       # room_pull needs ns
        FindConfig.load(_scope_cfg(tmp_path, room_pull=dict(weight_m=8.0, adj_mix=0.5)))
    for bad in (dict(weight_m=8.0), dict(weight_m=0.0, adj_mix=0.5), dict(weight_m=8.0, adj_mix=2.0)):
        with pytest.raises(ValueError):
            FindConfig.load(_scope_cfg(tmp_path, ns=ns, room_pull=bad))
    sim = RgbRoom()
    cfg = base.small_map(FindConfig.load(_scope_cfg(tmp_path, ns=ns, room_pull=dict(weight_m=8.0, adj_mix=0.5))))
    clip = FakeClip(top='a chair')
    clip.text = {p: np.ones(1, np.float32) for p in json.loads(CFG['kb'].read_text())['room_prompts'].values()}
    pol = FindPolicy(cfg, categories=GoalCategories.load(), detector_factory=_detector_with(sim, ('table',)),
                     evidence_dir=tmp_path / 'evidence', projector=base.FakeProjector(), clip=clip)
    runner = PaperRunner(base.PROTOCOL, out_dir=tmp_path, run_id='rp', sim_factory=lambda: sim, policy_factory=lambda: pol,
                         log=lambda *_: None)
    episode = SimpleNamespace(uid='langmap_room/dev/Room/room_1', scene_path='/room.glb', object_category='chair',
                              target_spec=None, room_name='Office')
    rec = json.loads(runner.run([episode]).read_text().splitlines()[0])
    rp = rec['diagnostics']['policy']['find']['in_room']['room_pull']
    assert set(rp) == {'choices', 'flat', 'changed'} and pol._rp['vmap'] is not None
    assert rec['diagnostics']['policy']['find']['result']['status'] == 'found'


def test_current_room_decision_and_stay_config(tmp_path):
    from neusymnav.objectnav.l3.in_room import ViewRooms, current_room_decision
    rooms, mem, ctx = _flat_rooms(), _memory(), ContextObjects()
    mem.add(1, 'bed', 0.9, _box_points(1.0, 1.0, 2.6, 2.8))
    ctx.add(1, 'nightstand', 0.8, _box_points(2.9, 1.2, 3.3, 1.6), 0.0)
    scene = _scene(rooms, mem, ctx)
    dec, rid = current_room_decision(rooms, scene, _clf(), ViewRooms(), ('bedroom',), (2.0, 2.0))
    assert dec == 'A' and rid == rooms.room_at((2.0, 2.0))
    assert current_room_decision(rooms, scene, _clf(), ViewRooms(), ('office',), (2.0, 2.0))[0] == 'R'   # a bed rules out an office
    assert current_room_decision(None, scene, _clf(), None, ('bedroom',), (2.0, 2.0)) == (None, 0)
    cfg = FindConfig.load(ROOT / 'configs/objectnav/find-l3b-nsadjstay-v1.json')
    assert cfg.find['scope']['stay'] == dict(bonus_m=4.0)
    with pytest.raises(ValueError):
        FindConfig.load(_scope_cfg(tmp_path, stay=dict(bonus_m=4.0)))           # needs ns


def test_scoped_episode_runs_with_stay(tmp_path):
    sim = RgbRoom()
    ns = dict(beta=0.5, k=10, half_fov_deg=40.0, max_m=4.0, tau=100.0)
    cfg = base.small_map(FindConfig.load(_scope_cfg(tmp_path, ns=ns, room_pull=dict(weight_m=8.0, adj_mix=0.5),
                                                    stay=dict(bonus_m=4.0))))
    clip = FakeClip(top='a chair')
    clip.text = {p: np.ones(1, np.float32) for p in json.loads(CFG['kb'].read_text())['room_prompts'].values()}
    pol = FindPolicy(cfg, categories=GoalCategories.load(), detector_factory=_detector_with(sim, ('table',)),
                     evidence_dir=tmp_path / 'evidence', projector=base.FakeProjector(), clip=clip)
    runner = PaperRunner(base.PROTOCOL, out_dir=tmp_path, run_id='st', sim_factory=lambda: sim, policy_factory=lambda: pol,
                         log=lambda *_: None)
    episode = SimpleNamespace(uid='langmap_room/dev/Room/room_1', scene_path='/room.glb', object_category='chair',
                              target_spec=None, room_name='Office')
    rec = json.loads(runner.run([episode]).read_text().splitlines()[0])
    assert rec['diagnostics']['policy']['find']['result']['status'] == 'found'
    assert 'stay' in rec['diagnostics']['policy']['find']['in_room']
