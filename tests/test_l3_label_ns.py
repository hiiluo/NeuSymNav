"""L3 detector track: neuro-symbolic label posterior (objectnav/l3/label_ns.py) and its B3 wiring."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from neusymnav.objectnav.l3.label_ns import LabelPosterior, check_cfg

import test_objectnav_b3 as b3t

CLASSES = ['bed', 'chair', 'sofa', 'tv_monitor', 'toilet', 'plant', 'other']
LABELS = ['bed', 'chair', 'sofa', 'tv_monitor', 'toilet', 'plant']
PROMPTS = {'bed': ['a bed'], 'chair': ['a chair', 'an armchair'], 'sofa': ['a sofa'],
           'tv_monitor': ['a television'], 'toilet': ['a toilet'], 'plant': ['a potted plant'],
           'other': ['a painting', 'a table']}
ALL = [p for c in CLASSES for p in PROMPTS[c]]


def _table(tmp_path):
    L = np.full((len(CLASSES), len(LABELS)), 0.05)
    for i, c in enumerate(CLASSES[:-1]):
        L[i, i] = 0.75
    L[CLASSES.index('chair'), LABELS.index('sofa')] = 0.5       # armchairs are called "sofa"
    L /= L.sum(1, keepdims=True)
    p = tmp_path / 'conf.json'
    p.write_text(json.dumps(dict(classes=CLASSES, labels=LABELS, prompts=PROMPTS, log_likelihood=np.log(L).tolist())))
    return p


def _text():
    eye = np.eye(len(ALL), dtype=np.float32)
    return {t: eye[i] for i, t in enumerate(ALL)}


def _cfg(table, **kw):
    cfg = dict(table=str(table), classes=['chair', 'sofa', 'tv_monitor'], w_det=0.25, tau=0.01, theta=0.5,
               max_crops=8, min_crops=2)
    cfg.update(kw)
    return cfg


def _cand(cid, views):
    return SimpleNamespace(cid=cid, merged_from=[], views={l: {f: 0.8 for f in range(n)} for l, n in views.items()})


def test_config_validation(tmp_path):
    check_cfg(_cfg(_table(tmp_path)))
    with pytest.raises(ValueError):
        check_cfg(dict(_cfg(_table(tmp_path)), theta=1.5))
    with pytest.raises(ValueError):
        check_cfg(dict(_cfg(_table(tmp_path)), classes=['armchair']))
    with pytest.raises(ValueError):
        check_cfg(dict(_cfg(_table(tmp_path)), min_crops=9))


def test_armchair_called_sofa_becomes_chair(tmp_path):
    text = _text()
    lp = LabelPosterior(_cfg(_table(tmp_path)), text)
    cand = _cand(3, {'sofa': 6})
    assert lp.decide(cand, 'chair') is None and lp.decide(cand, 'bed') is None     # no crop / class not handled
    lp.add(3, 0.8, text['an armchair'])
    assert lp.decide(cand, 'chair') is False                                       # min_crops = 2
    lp.add(3, 0.7, text['an armchair'])
    assert lp.decide(cand, 'chair') is True and lp.decide(cand, 'sofa') is False


def test_picture_called_tv_is_rejected_and_crops_keep_top_scores(tmp_path):
    text = _text()
    lp = LabelPosterior(_cfg(_table(tmp_path), max_crops=2), text)
    cand = _cand(5, {'tv_monitor': 4})
    for s in (0.6, 0.9, 0.7):
        if lp.wants(5, s):
            lp.add(5, s, text['a painting'])
    assert [s for s, _ in lp.crops[5]] == [0.9, 0.7] and not lp.wants(5, 0.5)
    assert lp.decide(cand, 'tv_monitor') is False
    merged = SimpleNamespace(cid=2, merged_from=[5], views=cand.views)
    assert lp.decide(merged, 'tv_monitor') is False                                # crops follow merges
    assert lp.summary([cand], 'tv_monitor')[0]['top'] == 'other'


class NSClip(b3t.FakeClip):
    """Crops embed as the chosen prompt; text bank = axes."""
    def __init__(self, crop_prompt):
        super().__init__(top='a chair')
        self.text = _text()
        self.crop_prompt = crop_prompt

    def embed(self, images):
        self.calls.append([np.asarray(i).shape for i in images])
        if len(images) == 1 and np.asarray(images[0]).shape[0] < 400:            # a crop, not the full frame
            return self.text[self.crop_prompt][None]
        return np.ones((len(images), len(ALL)), np.float32) / np.sqrt(len(ALL))


def _run_ns(tmp_path, crop_prompt):
    table = _table(tmp_path)
    cfg = b3t._cfg(clip_verify=None, label_ns=_cfg(table, classes=['chair']))
    return b3t._run(tmp_path, cfg, NSClip(crop_prompt))


def test_b3_label_ns_accepts_chair_crops(tmp_path):
    rec = _run_ns(tmp_path, 'a chair')
    pol = rec['diagnostics']['policy']
    assert rec['diagnostics']['end_reason'] == 'policy_stop:confirmed_target'
    assert pol['label_ns']['embeds'] >= 2 and pol['label_ns']['candidates'][0]['top'] == 'chair'


def test_b3_label_ns_rejects_painting_crops(tmp_path):
    rec = _run_ns(tmp_path, 'a painting')
    pol = rec['diagnostics']['policy']
    assert rec['diagnostics']['end_reason'] != 'policy_stop:confirmed_target'
    assert pol['label_ns']['candidates'][0]['top'] == 'other'


def test_b3_label_ns_config_needs_semantic(tmp_path):
    with pytest.raises(ValueError):
        b3t._cfg(clip_verify=None, semantic=None, label_ns=_cfg(_table(tmp_path)))


def test_geometry_kb_checks_weak_posteriors_only(tmp_path):
    text = _text()
    geo = dict(strong=0.9, rules={'tv_monitor': {'L': [0.6, None]}})
    lp = LabelPosterior(_cfg(_table(tmp_path), geometry=geo), text)
    small = np.array([[x, 0.0, 1.5] for x in np.linspace(0, 0.3, 10)])          # 0.3 m long
    wide = np.array([[x, 0.0, 1.5] for x in np.linspace(0, 1.2, 30)])           # 1.2 m long
    mix = 0.5 * text['a television'] + 0.5 * text['a painting']                  # weak posterior
    for cid, pts in ((1, small), (2, wide)):
        c = SimpleNamespace(cid=cid, merged_from=[], views={'tv_monitor': {0: 0.8, 1: 0.8}}, points=pts)
        lp.add(cid, 0.8, mix + 0.004 * text['a television']); lp.add(cid, 0.7, mix + 0.004 * text['a television'])
        assert lp.decide(c, 'tv_monitor') is True                               # no floor height: no geometry
        assert lp.decide(c, 'tv_monitor', 0.0) is (cid == 2)
    strong = SimpleNamespace(cid=3, merged_from=[], views={'tv_monitor': {0: 0.8}}, points=small)
    lp.add(3, 0.9, text['a television']); lp.add(3, 0.9, text['a television'])
    assert lp.decide(strong, 'tv_monitor', 0.0) is True                         # strong posterior skips the KB
    with pytest.raises(ValueError):
        check_cfg(dict(_cfg(_table(tmp_path)), geometry=dict(strong=0.9, rules={'tv_monitor': {'H': [0, 1]}})))


def test_prompt_bank_and_theta_class(tmp_path):
    """v2: prompts missing from the shared text bank come from an extra npz; per-class theta overrides theta."""
    text = _text()
    p = json.loads(_table(tmp_path).read_text())
    p['prompts']['other'] = p['prompts']['other'] + ['a computer tower']
    t2 = tmp_path / 'conf2.json'; t2.write_text(json.dumps(p))
    with pytest.raises(KeyError):
        LabelPosterior(_cfg(t2), text)
    tower = np.zeros(len(ALL), np.float32); tower[ALL.index('a television')] = 0.9; tower[ALL.index('a table')] = 0.436
    np.savez(tmp_path / 'bank.npz', texts=np.array(['a computer tower']), emb=tower[None])
    cand = _cand(7, {'tv_monitor': 3})
    plain = LabelPosterior(_cfg(_table(tmp_path)), text)
    neg = LabelPosterior(_cfg(t2, prompt_bank=str(tmp_path / 'bank.npz')), text)
    for lp in (plain, neg):
        lp.add(7, 0.8, tower); lp.add(7, 0.7, tower)
    assert plain.decide(cand, 'tv_monitor') is True and neg.decide(cand, 'tv_monitor') is False
    both = (text['a television'] + text['a chair']) / np.sqrt(2)                   # P(tv) = P(chair) ~ 0.5
    loose = LabelPosterior(_cfg(_table(tmp_path), theta=0.4, w_det=0.0), text)
    strict = LabelPosterior(_cfg(_table(tmp_path), theta=0.4, w_det=0.0, theta_class={'tv_monitor': 0.6}), text)
    for lp in (loose, strict):
        lp.add(7, 0.8, both); lp.add(7, 0.7, both)
    assert loose.decide(cand, 'tv_monitor') is True and strict.decide(cand, 'tv_monitor') is False
    with pytest.raises(ValueError):
        check_cfg(dict(_cfg(t2), theta_class={'armchair': 0.7}))


def test_veto_fallback(tmp_path):
    text = _text()
    cand = _cand(9, {'tv_monitor': 3})
    off = LabelPosterior(_cfg(_table(tmp_path)), text)
    on = LabelPosterior(_cfg(_table(tmp_path), veto_fallback=True), text)
    for lp in (off, on):
        lp.add(9, 0.8, text['a painting'])
        assert not lp.vetoed(cand, 'tv_monitor')                                     # < min_crops: no veto yet
        lp.add(9, 0.7, text['a painting'])
    assert not off.vetoed(cand, 'tv_monitor') and on.vetoed(cand, 'tv_monitor')
    tv = _cand(4, {'tv_monitor': 3})
    on.add(4, 0.8, text['a television']); on.add(4, 0.7, text['a television'])
    assert not on.vetoed(tv, 'tv_monitor') and not on.vetoed(cand, 'bed')
