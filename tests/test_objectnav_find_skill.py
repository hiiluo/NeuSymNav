"""The find skill (skill/): spec, category profile, one owner per object, predicates, and B3 v5 equivalence."""
import json
import math
from types import SimpleNamespace

import numpy as np
import pytest

from neusymnav.objectnav.b0.memory import CandidateMemory
from neusymnav.objectnav.detector_eval.categories import GoalCategories
from neusymnav.objectnav.paper.b3.policy import PaperB3Config, PaperB3Policy
from neusymnav.objectnav.paper.runner import PaperRunner
from neusymnav.objectnav.skill import predicates
from neusymnav.objectnav.skill.find import FindConfig, FindPolicy
from neusymnav.objectnav.skill.profile import profile_for
from neusymnav.objectnav.skill.scene_objects import ContextObjects, SceneView
from neusymnav.objectnav.skill.spec import FindResult, Relation, TargetSpec
from neusymnav.objectnav.skill.text_parse import anchor_labels, anchors_in, parse_instance

import test_objectnav_paper_b0 as base
from test_objectnav_b1_vlm import RgbRoom
from test_objectnav_b3 import FakeClip

V5 = base.ROOT / 'configs/objectnav/paper-b3-v5.json'


def _rule(cfg):
    return json.loads(cfg.resolve('detection_rule').read_text())


def _box_points(x0, y0, x1, y1, z0=0.1, z1=0.8, n=6):
    xs, ys, zs = np.linspace(x0, x1, n), np.linspace(y0, y1, n), np.linspace(z0, z1, n)
    return np.array([(x, y, z) for x in xs for y in ys for z in zs])


# ---------------------------------------------------------------- spec and result
def test_spec_and_result_validation():
    assert TargetSpec('chair').plain
    spec = TargetSpec('chair', relations=(Relation('near', 'table'),), attributes=('red',))
    assert not spec.plain and spec.to_dict()['relations'][0]['anchor'] == 'table'
    with pytest.raises(ValueError):
        Relation('left_of', 'table')                 # no predicate for it yet
    with pytest.raises(ValueError):
        TargetSpec('')
    with pytest.raises(ValueError):
        FindResult('found')                          # found needs an object id
    with pytest.raises(ValueError):
        FindResult('budget', object_id='g1')
    assert FindResult('found', 'g3').to_dict()['object_id'] == 'g3'


# ---------------------------------------------------------------- profile
def test_profile_reads_the_v5_config():
    cfg = PaperB3Config.load(V5)
    cats, rule = GoalCategories.load(cfg.resolve('mapping')), _rule(cfg)
    sofa = profile_for('sofa', cfg, rule, cats)
    assert sofa.veto_prompts == tuple(cfg.clip_verify['targets']['sofa'])
    assert (sofa.threshold, sofa.min_views, sofa.vote) == (0.5, 3, True)
    plant = profile_for('plant', cfg, rule, cats)
    assert (plant.low_floor, plant.low_threshold, plant.extra_labels) == (0.1, 0.1, {'vase': 0.5})
    assert plant.veto_prompts is None
    chair = profile_for('chair', cfg, rule, cats)
    assert chair.detector_labels == ('chair', 'armchair') and chair.context_weights['dining table'] == 1.0
    assert chair.tuned == ('context_prior',) and set(plant.tuned) == {'low_conf', 'target_labels', 'context_prior'}
    with pytest.raises(KeyError):
        profile_for('red mug', cfg, rule, cats)      # no invented defaults for open-vocabulary targets


# ---------------------------------------------------------------- objects and predicates
def test_context_objects_merge_by_label_and_floor():
    ctx = ContextObjects()
    a = ctx.add(1, 'table', 0.6, _box_points(0, 0, 1, 1), 0.0)
    assert ctx.add(2, 'table', 0.7, _box_points(1.2, 0, 2, 1), 0.0) == a        # within 0.6 m: same table
    assert ctx.add(3, 'window', 0.6, _box_points(0, 0, 1, 1), 0.0) != a         # other label
    assert ctx.add(4, 'table', 0.6, _box_points(0, 0, 1, 1), 3.0) != a          # other floor
    assert ctx.add(5, 'table', 0.2, _box_points(5, 5, 6, 6), 0.0) is None       # below min score
    assert ctx.add(6, 'table', 0.6, None, 0.0) is None                          # no 3-D points
    row = ctx.summary()[0]
    assert row['id'] == 'c%d' % a and row['views'] == 2 and row['best'] == 0.7 and row['box'][3] == 2.0


def _memory_with_bed_and_chair():
    cfg = PaperB3Config.load(V5)
    mem = CandidateMemory(GoalCategories.load(cfg.resolve('mapping')), _rule(cfg)['categories'],
                          floor_z_m=0.0, robot_height_m=1.5)
    chair = mem.add(1, 'chair', 0.8, _box_points(0, 0, 0.5, 0.5))
    bed = mem.add(1, 'bed', 0.8, _box_points(3, 0, 5, 2))
    return mem, chair, bed


def test_near_predicate_accepts_rejects_and_waits():
    mem, chair, bed = _memory_with_bed_and_chair()
    ctx = ContextObjects()
    ctx.add(1, 'table', 0.6, _box_points(0.8, 0, 1.4, 0.6), 0.0)
    scene = SceneView(mem, ctx)
    pts = mem.candidates[chair].points[:, :2]
    near = lambda anchor, m=1.0: predicates.build(Relation('near', anchor, m)).check('g%d' % chair, pts, scene)
    v = near('table')                                         # context anchor 0.3 m away
    assert v.answer == predicates.ACCEPT and v.detail['nearest'].startswith('c')
    v = near('bed')                                           # goal-category anchor 2.5 m away
    assert v.answer == predicates.REJECT and v.detail['nearest'] == 'g%d' % bed
    assert near('bed', 3.0).answer == predicates.ACCEPT
    assert near('sink').answer == predicates.PENDING          # never seen
    assert near('chair').answer == predicates.PENDING         # the candidate is not its own anchor


def test_one_owner_per_detection(tmp_path):
    """Goal-category detections go to the candidate memory, every other label to the context objects."""
    rec = _run(tmp_path, FindPolicy, extra=('table',))
    find = rec['diagnostics']['policy']['find']
    assert {o['label'] for o in find['context_objects']} == {'table'}
    assert all('table' not in c['views'] for c in rec['diagnostics']['policy']['candidates'])


# ---------------------------------------------------------------- end to end
def _detector_with(sim, extra, after=0):
    inner = base._detector(sim, [])()
    calls = [0]

    class Client:
        def infer(self, obs):
            batch = inner.infer(obs)
            calls[0] += 1
            more = tuple(SimpleNamespace(detection_id='x%d' % i, raw_label=label, score=0.6, mask=d.mask)
                         for d in batch.detections for i, label in enumerate(extra) if calls[0] > after)
            return SimpleNamespace(detections=batch.detections + more, cap_reached=False)

        def close(self):
            pass
    return lambda: Client()


def _run(tmp_path, policy_cls, spec=None, extra=(), after=0):
    sim = RgbRoom()
    cfg = base.small_map(PaperB3Config.load(V5))

    def factory():
        return policy_cls(cfg, categories=GoalCategories.load(), detector_factory=_detector_with(sim, extra, after),
                          evidence_dir=tmp_path / 'evidence', projector=base.FakeProjector(), clip=FakeClip(top='a chair'))
    runner = PaperRunner(base.PROTOCOL, out_dir=tmp_path, run_id='find', sim_factory=lambda: sim,
                         policy_factory=factory, log=lambda *_: None)
    episode = SimpleNamespace(uid='hm3d_v2/val/Room/1', scene_path='/room.glb', object_category='chair',
                              target_spec=spec)
    return json.loads(runner.run([episode]).read_text().splitlines()[0])


def test_plain_spec_makes_the_b3_decisions(tmp_path):
    b3 = _run(tmp_path / 'b3', PaperB3Policy, extra=('table',))
    fs = _run(tmp_path / 'find', FindPolicy, extra=('table',))
    assert fs['positions'] == b3['positions'] and fs['steps'] == b3['steps']
    assert fs['diagnostics']['end_reason'] == b3['diagnostics']['end_reason'] == 'policy_stop:confirmed_target'
    assert fs['diagnostics']['policy']['events'] == b3['diagnostics']['policy']['events']
    res = fs['diagnostics']['policy']['find']['result']
    assert res['status'] == 'found' and res['object_id'].startswith('g') and res['rejected'] == []


def test_relation_spec_accepts_with_anchor_and_settles_without(tmp_path):
    near_table = TargetSpec('chair', relations=(Relation('near', 'table'),))
    ok = _run(tmp_path / 'ok', FindPolicy, spec=near_table, extra=('table',))['diagnostics']['policy']['find']
    assert ok['result']['status'] == 'found' and ok['predicates'][-1]['answer'] == 'accept' and ok['settling'] is None
    near_sink = TargetSpec('chair', relations=(Relation('near', 'sink'),))
    rec = _run(tmp_path / 'no', FindPolicy, spec=near_sink, extra=('table',))
    find = rec['diagnostics']['policy']['find']
    assert find['result']['rejected'][0][1] == 'predicate_partial:0/1'       # deferred, not dropped
    kinds = [e.get('kind') for e in find['predicates']]
    assert 'settle' in kinds and 'settle_target' in kinds                   # frontiers ran out: best deferred
    assert find['result']['status'] == 'found' and find['settling'] is not None


def test_spec_must_match_the_episode():
    pol = FindPolicy.__new__(FindPolicy)
    with pytest.raises(ValueError):
        pol.reset(SimpleNamespace(object_category='chair', target_spec=TargetSpec('bed')))


def test_b3_records_when_the_context_prior_moves_the_frontier_choice():
    """B3 adds the context bonus inside its own frontier score; the prior's counters must still say so."""
    from neusymnav.objectnav.paper.context_prior import ContextPrior
    cfg = PaperB3Config.load(V5)
    pol = PaperB3Policy.__new__(PaperB3Policy)
    pol.cfg = cfg
    pol.sem = dict(choices=0, changed=0, flat=0, flat_unknown=0)
    pol.vmap = SimpleNamespace(at=lambda m, cell, w: 0.5)                       # no semantic spread
    pol.nav = SimpleNamespace(map=SimpleNamespace(level=SimpleNamespace(z_m=0.0)),
                              path_length_m=lambda cell: [1.0, 2.0][cell])
    pol.ctx = ContextPrior(cfg.context_prior, 'chair')
    frontiers = [SimpleNamespace(cell=0, xy=(0.0, 0.0)), SimpleNamespace(cell=1, xy=(5.0, 0.0))]
    assert pol._choose_frontier(frontiers) is frontiers[0] and pol.ctx.choices == 0     # no context point yet
    pol.ctx.add('dining table', 0.9, _box_points(4.9, -0.1, 5.1, 0.1), 0.0)
    assert pol._choose_frontier(frontiers) is frontiers[1]
    assert (pol.ctx.choices, pol.ctx.changed) == (1, 1)


def test_pending_candidate_revives_when_its_anchor_shows_up(tmp_path):
    near_table = TargetSpec('chair', relations=(Relation('near', 'table'),))
    early = _run(tmp_path / 'probe', FindPolicy, spec=near_table, extra=('table',), after=10 ** 6)['diagnostics']
    veto_step = early['policy']['find']['predicates'][0]['step']          # anchor never seen: pending veto here
    rec = _run(tmp_path / 'late', FindPolicy, spec=near_table, extra=('table',), after=veto_step + 1)
    find = rec['diagnostics']['policy']['find']
    revive = [e for e in find['predicates'] if e.get('kind') == 'revive']
    assert find['result']['rejected'][0][1] == 'predicate_partial:0/1'
    assert revive and revive[0]['after'] == 'full' and revive[0]['step'] > veto_step
    assert find['settling'] is None                                          # a full match, before settling
    assert find['result']['status'] == 'found' and rec['diagnostics']['end_reason'] == 'policy_stop:confirmed_target'


def test_anchor_families_and_goal_categories():
    mem, chair, bed = _memory_with_bed_and_chair()
    ctx = ContextObjects()
    ctx.add(1, 'desk', 0.6, _box_points(0.8, 0, 1.4, 0.6), 0.0)
    ctx.add(1, 'rug', 0.6, _box_points(0, -1.0, 0.5, -0.6), 0.0)
    cats = GoalCategories.load(PaperB3Config.load(V5).resolve('mapping'))
    scene = SceneView(mem, ctx, cats.goal_category)
    pts = mem.candidates[chair].points[:, :2]
    check = lambda a: predicates.build(Relation('near', a, 1.0)).check('g%d' % chair, pts, scene).answer
    assert check('table') == predicates.ACCEPT              # a desk is a table
    assert check('coffee table') == predicates.PENDING      # a desk is not a coffee table
    assert check('carpet') == predicates.ACCEPT             # text 'carpet', detector 'rug'
    tv = mem.add(2, 'television', 0.8, _box_points(0.6, 0.6, 0.9, 0.9))
    assert check('television') == predicates.ACCEPT         # memory holds it as goal category tv_monitor
    assert anchor_labels('table') >= {'desk', 'dining table'} and anchor_labels('desk') == {'desk', 'table'}
    assert tv is not None


def test_text_parser():
    text = 'Two chairs and a wooden dining table, with a rug, pillows and a TV on the wall. Tables nearby.'
    assert anchors_in(text, own_labels=('chair', 'armchair')) == ['dining table', 'pillow', 'rug', 'television']
    spec = parse_instance('chair', ' A red chair. ', text, ('chair', 'armchair'), near_m=0.5)
    assert [r.anchor for r in spec.relations] == ['dining table', 'pillow', 'rug', 'television']
    assert all(r.rel == 'near' and r.max_m == 0.5 for r in spec.relations) and spec.attributes == ('A red chair.',)
    assert parse_instance('plant', '', 'a plant on a shelf', ('plant',)).relations[0].anchor == 'shelf'


def test_find_config_and_parse_from_episode(tmp_path):
    data = json.loads(V5.read_text())
    data['find'] = dict(parse='iin_text', near_m=0.5, settle_step=250)
    path = tmp_path / 'find.json'
    path.write_text(json.dumps(data))
    cfg = FindConfig.load(path)
    for bad in (dict(parse='llm'), dict(near_m=0), dict(other=1)):
        path.write_text(json.dumps(dict(data, find=bad)))
        with pytest.raises(ValueError):
            FindConfig.load(path)
    pol = FindPolicy.__new__(FindPolicy)
    pol.cfg, pol.categories = cfg, GoalCategories.load(cfg.resolve('mapping'))
    ep = SimpleNamespace(object_category='plant', target_spec=None, intrinsic='a green plant',
                         extrinsic='a plant in a white vase next to a sofa and a lamp')
    spec = pol._spec_for(ep)
    assert [r.anchor for r in spec.relations] == ['lamp', 'sofa']        # vase counts as the plant (v5 target_labels)
    assert pol._spec_for(SimpleNamespace(object_category='plant', target_spec=None)).plain


# ---------------------------------------------------------------- attributes
def _texts_file(tmp_path, texts, dim=1):
    from neusymnav.objectnav.skill.find import text_sha
    path = tmp_path / 'texts.npz'
    emb = np.ones((len(texts), dim), np.float32) / np.sqrt(dim)
    np.savez(path, sha=np.asarray([text_sha(t) for t in texts]), emb=emb,
             meta=json.dumps(dict(prefix='', max_length=64, truncation=True, normalized=True)))
    return path


def test_attr_config_and_text_lookup(tmp_path):
    from neusymnav.objectnav.skill.find import load_texts, text_sha
    data = json.loads(V5.read_text())
    texts = _texts_file(tmp_path, ['A red chair.'])
    path = tmp_path / 'find.json'
    for bad in (dict(texts=str(texts)), dict(texts=str(texts), weight=0), dict(texts=str(texts), weight=1, x=1)):
        path.write_text(json.dumps(dict(data, find=dict(attr=bad))))
        with pytest.raises(ValueError):
            FindConfig.load(path)
    path.write_text(json.dumps(dict(data, find=dict(attr=dict(texts=str(texts), weight=1.0)))))
    pol = FindPolicy.__new__(FindPolicy)
    pol.cfg = FindConfig.load(path)
    assert text_sha(' A red chair. ') in load_texts(str(texts))
    assert pol._attr_text(TargetSpec('chair', attributes=('A red chair.',))) is not None
    assert pol._attr_text(TargetSpec('chair')) is None                       # no instance text: no attribute
    with pytest.raises(ValueError):
        pol._attr_text(TargetSpec('chair', attributes=('A blue chair.',)))  # never exported: refuse


def test_settle_ranks_relations_plus_attribute_z():
    pol = FindPolicy.__new__(FindPolicy)
    pol.cfg = SimpleNamespace(find=dict(attr=dict(texts='-', weight=1.0)))
    pol.nav = SimpleNamespace(robot_xy=(0.0, 0.0))
    cands = [SimpleNamespace(cid=i, centroid_xy=(float(i), 0.0)) for i in range(4)]
    rel = {0: 1, 1: 1, 2: 0, 3: 1}
    sim = {0: 0.10, 1: 0.14, 2: 0.30, 3: None}
    pol._score = lambda c, log=False: rel[c.cid]
    pol._attr = lambda c: sim[c.cid]
    ranked = pol._ranked(cands)
    # z over the three crops: -0.93, -0.46, +1.39; no crop counts as z = 0
    assert [r[3].cid for r in ranked] == [2, 3, 1, 0]   # one relation short, but by far the best text match first
    pol.cfg = SimpleNamespace(find=dict())               # no attribute block: relations, then nearest
    assert [r[3].cid for r in pol._ranked(cands)] == [0, 1, 3, 2]


def test_attribute_crops_feed_the_settle_choice(tmp_path):
    texts = _texts_file(tmp_path, ['A grey chair.'])
    sim = RgbRoom()
    data = json.loads(V5.read_text())
    data['find'] = dict(attr=dict(texts=str(texts), weight=1.0))
    path = tmp_path / 'find.json'
    path.write_text(json.dumps(data))
    cfg = base.small_map(FindConfig.load(path))

    def factory():
        return FindPolicy(cfg, categories=GoalCategories.load(), detector_factory=_detector_with(sim, ('table',)),
                          evidence_dir=tmp_path / 'evidence', projector=base.FakeProjector(), clip=FakeClip(top='a chair'))
    runner = PaperRunner(base.PROTOCOL, out_dir=tmp_path, run_id='find', sim_factory=lambda: sim,
                         policy_factory=factory, log=lambda *_: None)
    spec = TargetSpec('chair', relations=(Relation('near', 'sink'),), attributes=('A grey chair.',))
    ep = SimpleNamespace(uid='hm3d_v2/val/Room/1', scene_path='/room.glb', object_category='chair', target_spec=spec)
    find = json.loads(runner.run([ep]).read_text().splitlines()[0])['diagnostics']['policy']['find']
    target = [e for e in find['predicates'] if e.get('kind') == 'settle_target']
    assert find['attr'] and find['attr'][0]['sim'] == 1.0          # FakeClip: unit image x unit text
    assert target and target[0]['sim'] == 1.0 and target[0]['pool'] >= 1
    assert find['result']['status'] == 'found'                     # the settle choice may stop at k < n


def _guarded(guard):
    """A FindPolicy with two deferred candidates (cid 1 deferred at z 0.0, cid 2 at z 2.0), no settle yet."""
    pol = FindPolicy.__new__(FindPolicy)
    pol.cfg = SimpleNamespace(find={} if guard is None else dict(level_guard_m=guard))
    pol.level_guard = guard
    pol.step, pol.settle_step, pol.settling, pol._settle_cid = 50, 300, None, None
    pol.pred_events, pol._defer_z = [], {1: 0.0, 2: 2.0}
    pol.full_rank, pol._doubted, pol._prefer_cid = False, set(), None
    pol.preds = [object()]
    cands = {i: SimpleNamespace(cid=i, centroid_xy=(float(i), 0.0), rejected='predicate_partial:0/1') for i in (1, 2)}
    pol.memory = SimpleNamespace(candidates=cands, confirmed_for=lambda target: [])
    pol.target = 'bed'
    pol.nav = SimpleNamespace(robot_xy=(0.0, 0.0), map=SimpleNamespace(level=SimpleNamespace(z_m=0.0), level_change=0.5))
    pol._score = lambda c, log=False: 0
    pol._attr = lambda c: None
    pol.moves = []
    pol._to = lambda state, note='': pol.moves.append((state, note))
    return pol, cands


def test_level_guard_settles_before_the_map_changes_level(tmp_path):
    data, path = json.loads(V5.read_text()), tmp_path / 'find.json'
    for bad in (0.0, 3.0):
        path.write_text(json.dumps(dict(data, find=dict(level_guard_m=bad))))
        with pytest.raises(ValueError):
            FindConfig.load(path)
    path.write_text(json.dumps(dict(data, find=dict(level_guard_m=0.3))))
    assert FindConfig.load(path).find['level_guard_m'] == 0.3
    pol, cands = _guarded(0.3)
    pol._z = 0.2                                   # within the guard of cid 1 (and far from cid 2): keep exploring
    pol._defer_z = {1: 0.0}
    assert pol._review() is False and pol.settling is None
    pol._z = 0.35                                  # on the stairs: settle now, on the candidate of this map level
    assert pol._review() is True and pol.settling == 50
    assert pol._target_cid == 1 and pol.moves == [('APPROACH', 'settle')]
    assert pol.pred_events[0]['why'] == 'level_change'


def test_level_guard_keeps_other_level_candidates_out_of_settle():
    pol, cands = _guarded(0.3)
    pol._z, pol.nav.map.level.z_m = 2.0, 2.0       # robot now on the level of cid 2
    pol.settling = 40
    assert pol._settle_next() is True and pol._target_cid == 2
    assert cands[1].rejected.startswith('predicate_partial')          # still deferred, not chased across levels
    pol2, _ = _guarded(None)                       # unguarded: nearest of both, whatever its level
    pol2._z, pol2.nav.map.level.z_m, pol2.settling = 2.0, 2.0, 40
    assert pol2._settle_next() is True and pol2._target_cid == 1
    pol3, _ = _guarded(None)
    pol3._z = 1.5                                  # unguarded: no level trigger before settle_step
    assert pol3._review() is False and pol3.settling is None


def _full_rank_policy(full_rank, sims):
    """cid 1: deferred 0/1 (crop sim sims[1]); cid 3: the new full match (sims[3]); attribute weight 1."""
    pol, cands = _guarded(None)
    del cands[2]
    pol.cfg = SimpleNamespace(find=dict(attr=dict(texts='-', weight=1.0), full_rank=full_rank))
    pol.full_rank, pol._doubted, pol._prefer_cid = full_rank, set(), None
    pol._z, pol.vetoed = 0.0, []
    full = SimpleNamespace(cid=3, centroid_xy=(0.5, 0.0), rejected=None)
    cands[3] = full
    pol._score = lambda c, log=False: 1 if c.cid == 3 else 0
    pol._attr = lambda c: sims[c.cid]
    return pol, cands, full


def test_full_rank_config():
    import dataclasses
    cfg = FindConfig.load(V5)
    for bad in (dict(full_rank=True), dict(full_rank='yes', attr=dict(texts='-', weight=1.0))):
        with pytest.raises(ValueError):
            dataclasses.replace(cfg, find=bad)
    assert dataclasses.replace(cfg, find=dict(full_rank=True, attr=dict(texts='-', weight=1.0))).find['full_rank']


def test_full_rank_defers_a_full_match_outranked_by_the_text(monkeypatch):
    monkeypatch.setattr(PaperB3Policy, '_stop_veto', lambda self, cand: None)
    # two crops: z = +1 / -1, so the deferred candidate ranks 0 + 1 = 1 vs the full match 1 - 1 = 0
    pol, cands, full = _full_rank_policy(True, {1: 0.30, 3: 0.10})
    assert pol._stop_veto(full) == 'predicate_partial:1/1'
    assert pol._prefer_cid == 1 and pol._doubted == {3}
    assert pol._review() is True and pol._target_cid == 1 and pol.moves == [('APPROACH', 'full_rank')]
    assert full.rejected is None or full.rejected.startswith('predicate_partial')
    full.rejected = 'predicate_partial:1/1'
    pol._review()
    assert full.rejected == 'predicate_partial:1/1'          # not revived: it stays in the settle pool
    assert pol._stop_veto(cands[1]) is None                   # the preferred candidate may stop at k < n
    # once per episode: a second full match stops as before
    other = SimpleNamespace(cid=4, centroid_xy=(0.2, 0.0), rejected=None)
    pol._score = lambda c, log=False: 1 if c.cid in (3, 4) else 0
    assert pol._stop_veto(other) is None


def test_full_rank_keeps_the_full_match_when_it_ranks_first_or_without_the_key(monkeypatch):
    monkeypatch.setattr(PaperB3Policy, '_stop_veto', lambda self, cand: None)
    pol, _, full = _full_rank_policy(True, {1: 0.10, 3: 0.30})
    assert pol._stop_veto(full) is None and pol._prefer_cid is None
    assert [e['kind'] for e in pol.pred_events] == ['full_rank']
    pol, _, full = _full_rank_policy(False, {1: 0.30, 3: 0.10})
    assert pol._stop_veto(full) is None and pol.pred_events == []
    pol, _, full = _full_rank_policy(True, {1: 0.30, 3: 0.10})
    pol.settling = 300                                        # settle phase: the settle rule, unchanged
    assert pol._stop_veto(full) is None


def test_explore_text_mixes_the_view_value():
    import dataclasses
    cfg = FindConfig.load(V5)
    attr = dict(texts='-', weight=1.0)
    for bad in (dict(explore_text=0.5), dict(explore_text=0.0, attr=attr), dict(explore_text=1.5, attr=attr)):
        with pytest.raises(ValueError):
            dataclasses.replace(cfg, find=bad)
    pol = FindPolicy.__new__(FindPolicy)
    pol.target, pol.explore_text_views = 'chair', 0
    pol.attr_text = np.array([0.0, 1.0], np.float32)
    pol.clip = SimpleNamespace(scores=lambda feat, prompts: np.array([[0.2]]))
    feat = np.array([[0.6, 0.8]], np.float32)
    pol.cfg = dataclasses.replace(cfg, find=dict(attr=attr, explore_text=0.5))
    assert pol._view_score(feat) == pytest.approx(0.5 * 0.2 + 0.5 * 0.8) and pol.explore_text_views == 1
    pol.cfg = dataclasses.replace(cfg, find=dict(attr=attr))                  # no key: the B3 v5 value
    assert pol._view_score(feat) == pytest.approx(0.2) and pol.explore_text_views == 1
    pol.cfg, pol.attr_text = dataclasses.replace(cfg, find=dict(attr=attr, explore_text=0.5)), None
    assert pol._view_score(feat) == pytest.approx(0.2)                       # no instance text: unchanged


def _anchor_policy(anchor_explore):
    """A FindPolicy with two relations (near table, near lamp); frontiers at x = 0 (cost 1) and x = 6 (cost 2)."""
    from neusymnav.objectnav.skill.spec import Relation
    cfg = PaperB3Config.load(V5)
    pol = FindPolicy.__new__(FindPolicy)
    pol.cfg = SimpleNamespace(find={} if anchor_explore is None else dict(anchor_explore=anchor_explore),
                              semantic=cfg.semantic, context_prior=None)
    pol.anchor_explore, pol.ae, pol.ctx = anchor_explore, dict(choices=0, active=0, changed=0), None
    pol.sem = dict(choices=0, changed=0, flat=0, flat_unknown=0)
    pol.vmap = SimpleNamespace(at=lambda m, cell, w: 0.5)                       # no semantic spread
    pol.nav = SimpleNamespace(map=SimpleNamespace(level=SimpleNamespace(z_m=0.0), level_change=0.5),
                              path_length_m=lambda cell: [1.0, 2.0][cell])
    pol.preds = [predicates.build(Relation('near', 'table', 0.5)), predicates.build(Relation('near', 'lamp', 0.5))]
    pol.memory, pol.context = SimpleNamespace(candidates={}), ContextObjects()
    pol.categories = SimpleNamespace(goal_category=lambda label: None)
    frontiers = [SimpleNamespace(cell=0, xy=(0.0, 0.0)), SimpleNamespace(cell=1, xy=(6.0, 0.0))]
    return pol, frontiers


def test_anchor_explore_config():
    import dataclasses
    cfg = FindConfig.load(V5)
    good = dict(bonus_m=4.0, radius_m=3.0, sigma_m=1.5)
    assert dataclasses.replace(cfg, find=dict(anchor_explore=good)).find['anchor_explore'] == good
    for bad in (dict(bonus_m=4.0, radius_m=3.0), dict(good, sigma_m=0.0), dict(good, extra=1), 4.0):
        with pytest.raises(ValueError):
            dataclasses.replace(cfg, find=dict(anchor_explore=bad))
    v2ga = FindConfig.load(base.ROOT / 'configs/objectnav/find-iin-v2ga.json')
    v2g = FindConfig.load(base.ROOT / 'configs/objectnav/find-iin-v2g.json')
    assert dataclasses.replace(v2ga, find={k: v for k, v in v2ga.find.items() if k != 'anchor_explore'},
                               name=v2g.name, description=v2g.description) == v2g


def test_anchor_explore_prefers_frontiers_near_several_anchors():
    pol, frontiers = _anchor_policy(dict(bonus_m=4.0, radius_m=3.0, sigma_m=1.5))
    assert pol._choose_frontier(frontiers) is frontiers[0]                       # no anchor: nearest
    assert pol.ae == dict(choices=1, active=0, changed=0)
    pol.context.add(1, 'table', 0.9, _box_points(0.4, -0.2, 0.8, 0.2), 0.0)       # one anchor near each frontier
    pol.context.add(2, 'table', 0.9, _box_points(6.4, -0.2, 6.8, 0.2), 0.0)
    assert pol._choose_frontier(frontiers) is frontiers[0]                       # tie on bonus: path cost decides
    pol.context.add(3, 'lamp', 0.9, _box_points(6.0, 0.6, 6.3, 0.9), 0.0)        # a second anchor kind at x = 6
    assert pol._choose_frontier(frontiers) is frontiers[1]
    assert pol.ae == dict(choices=3, active=2, changed=1)
    pol.context.add(4, 'lamp', 0.9, _box_points(0.0, 9.0, 0.3, 9.3), 0.0)        # out of radius: no bonus
    b = pol._anchor_bonus(frontiers)
    assert b[1] == pytest.approx(4.0 * (math.exp(-0.4 / 1.5) + math.exp(-0.6 / 1.5)) / 2)


def test_anchor_explore_ignores_other_floors_and_is_off_without_the_key_or_relations():
    pol, frontiers = _anchor_policy(dict(bonus_m=4.0, radius_m=3.0, sigma_m=1.5))
    pol.context.add(1, 'table', 0.9, _box_points(6.0, -0.2, 6.4, 0.2), 3.0)       # other floor
    pol.context.add(2, 'lamp', 0.9, _box_points(6.0, 0.6, 6.3, 0.9), 3.0)
    assert not pol._anchor_bonus(frontiers).any() and pol._choose_frontier(frontiers) is frontiers[0]
    for ae, preds in ((None, None), (dict(bonus_m=4.0, radius_m=3.0, sigma_m=1.5), [])):
        pol, frontiers = _anchor_policy(ae)
        if preds is not None:
            pol.preds = preds
        pol.context.add(1, 'table', 0.9, _box_points(6.0, -0.2, 6.4, 0.2), 0.0)
        pol.context.add(2, 'lamp', 0.9, _box_points(6.0, 0.6, 6.3, 0.9), 0.0)
        assert pol._choose_frontier(frontiers) is frontiers[0] and pol.ae['choices'] == 0


# ---------------------------------------------------------------- instruction noun (L3, 03/12)
def test_noun_attr_config_and_text(tmp_path):
    data = json.loads(V5.read_text())
    texts = _texts_file(tmp_path, ['A red chair.'])
    (tmp_path / 'n').mkdir()
    nouns = _texts_file(tmp_path / 'n', ['a photo of a armchair.'])
    path = tmp_path / 'find.json'
    attr = dict(texts=str(texts), weight=1.0)
    for bad in (dict(attr=attr, noun_attr=dict(texts=str(nouns))),                              # missing prompt
                dict(attr=attr, noun_attr=dict(texts=str(nouns), prompt='no placeholder')),
                dict(noun_attr=dict(texts=str(nouns), prompt='a photo of a {}.'))):                # needs find.attr
        path.write_text(json.dumps(dict(data, find=bad)))
        with pytest.raises(ValueError):
            FindConfig.load(path)
    path.write_text(json.dumps(dict(data, find=dict(attr=attr, noun_attr=dict(texts=str(nouns), prompt='a photo of a {}.')))))
    pol = FindPolicy.__new__(FindPolicy)
    pol.cfg = FindConfig.load(path)
    pol.noun_text = None
    pol._noun = 'armchair'
    assert pol._attr_text(TargetSpec('chair')) is not None and pol.noun_text == 'a photo of a armchair.'
    assert pol._attr_text(TargetSpec('chair', attributes=('A red chair.',))) is not None   # instance text wins
    pol._noun = ''
    assert pol._attr_text(TargetSpec('chair')) is None                                     # no noun: no attribute
    pol._noun = 'stool'
    with pytest.raises(ValueError):
        pol._attr_text(TargetSpec('chair'))                                                # never exported: refuse
    path.write_text(json.dumps(dict(data, find=dict(attr=attr))))
    pol.cfg = FindConfig.load(path)
    pol._noun = 'armchair'
    assert pol._attr_text(TargetSpec('chair')) is None                                     # key off: as before


def test_noun_breaks_settle_ties_only_inside_a_room_tier():
    """In-room rank first (class, then P); the noun similarity orders candidates of one tier, distance only last."""
    class NoScene(FindPolicy):
        scene = None

    pol = NoScene.__new__(NoScene)
    pol.cfg = SimpleNamespace(find=dict(attr=dict(texts='-', weight=1.0)))
    pol.nav = SimpleNamespace(robot_xy=(0.0, 0.0))
    cands = [SimpleNamespace(cid=i, centroid_xy=(float(i + 1), 0.0), points=np.zeros((1, 3))) for i in range(3)]
    verdict = {0: (predicates.PENDING, 0.28), 1: (predicates.PENDING, 0.28), 2: (predicates.PENDING, 0.40)}
    pol.in_room = SimpleNamespace(
        check=lambda oid, pts, scene: predicates.Verdict(verdict[int(oid[1:])][0], dict(P={'hallway': verdict[int(oid[1:])][1]})),
        p_scope=lambda v: max(v.detail['P'].values()))
    pol._score = lambda c, log=False: 0
    sim = {0: 0.119, 1: 0.132, 2: 0.05}
    pol._attr = lambda c: sim[c.cid]
    assert [r[3].cid for r in pol._ranked(cands)] == [2, 1, 0]   # higher P first; same P: armchair-like crop over nearer
    pol._attr = lambda c: None                                    # no noun: nearest within the tier (as before)
    assert [r[3].cid for r in pol._ranked(cands)] == [2, 0, 1]
