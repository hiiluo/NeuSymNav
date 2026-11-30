#!/usr/bin/env python3
"""Oracle attribute study: does SigLIP on an instance crop single out the goal from its text? (EVALUATOR-ONLY)

Inputs: crops from attribute_crops.py (perfect detection, ObjectNav view points) and the anchor study
rows (anchor_study.py, same pools). Per goal, every pool instance with crops gets
  attr  = mean over its crops of cos(image, text(intrinsic))      (SigLIP2, the B3 model, CPU)
  cat   = the same with the bare category prompt                  (control: crop quality, not text)
and the reported P(pick goal) compares, over the goals whose instances all have crops:
  naive 1/n; attr argmax; cat argmax (control); anchor count (r = 0.5 m, uniform among the best);
  count, ties broken by attr; count + w * z(attr) for a few w.

    HF_HOME=local-assets/models/b3/hf HF_HUB_OFFLINE=1 .runtime/clip-ov/bin/python \
        tools/objectnav/instance/attribute_study.py --crops runs/objectnav/l2-attr-crops \
        --anchors runs/objectnav/l2-anchor-study/rows.jsonl --out runs/objectnav/l2-attr-study
"""
import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
MODEL = 'google/siglip2-base-patch16-224'
RADIUS = 0.5
WEIGHTS = (0.25, 0.5, 1.0, 2.0)


def load_texts(root):
    """goal_key -> (category, intrinsic text) through the episode loader."""
    import sys
    sys.path.insert(0, str(ROOT / 'src'))
    from neusymnav.objectnav.instance_episodes import load_instance_set
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    eps = load_instance_set('iin_text', 'val', DEFAULT_HABITAT_DATA, **({'root': root} if root else {}))
    return {e.goal_key: (e.object_category, e.intrinsic) for e in eps}, 'iin_text/val (instance_episodes.py)'


class Siglip:
    def __init__(self, model_id=MODEL):
        import torch
        from transformers import AutoModel, AutoProcessor
        self.torch = torch
        self.model = AutoModel.from_pretrained(model_id).eval()
        self.proc = AutoProcessor.from_pretrained(model_id)

    @staticmethod
    def _feat(out):
        return out if hasattr(out, 'norm') else out.pooler_output

    def images(self, ims):
        from PIL import Image
        with self.torch.no_grad():
            px = self.proc(images=[Image.fromarray(i) for i in ims], return_tensors='pt')['pixel_values']
            f = self._feat(self.model.get_image_features(pixel_values=px))
        return (f / f.norm(dim=-1, keepdim=True)).numpy()

    def texts(self, texts):
        with self.torch.no_grad():
            tok = self.proc(text=list(texts), return_tensors='pt', padding='max_length', truncation=True,
                            max_length=64)
            f = self._feat(self.model.get_text_features(input_ids=tok['input_ids']))
        return (f / f.norm(dim=-1, keepdim=True)).numpy()


def instance_features(crops_root, enc, cache):
    """(scene, object_id) -> array (n crops x dim), cached in ``cache`` (npz)."""
    feats = {}
    if cache.is_file():
        z = np.load(cache, allow_pickle=True)
        feats = dict(z['feats'].item())
    new = 0
    for npz in sorted(Path(crops_root).rglob('crops/*.npz')):
        scene, oid = npz.stem.rsplit('_', 1)
        key = (scene, int(oid))
        if key in feats:
            continue
        crops = list(np.load(npz, allow_pickle=True)['crops'])
        feats[key] = enc.images(crops) if crops else np.zeros((0, 768), np.float32)
        new += 1
    if new:
        np.savez(cache, feats=np.array(feats, dtype=object))
    return feats


def _pick(scores, goal_index):
    """P(goal) picking uniformly among the instances with the best score."""
    best = max(scores)
    top = [i for i, s in enumerate(scores) if s >= best - 1e-9]
    return (goal_index in top) / len(top)


def _z(x):
    x = np.asarray(x, np.float64)
    return (x - x.mean()) / (x.std() + 1e-6)


def summarize(rows):
    out = dict(goals=len(rows))
    keys = ['naive', 'attr', 'cat', 'count', 'count_then_attr'] + ['count+%sz' % w for w in WEIGHTS]
    for k in keys:
        out[k] = round(float(np.mean([r['p'][k] for r in rows])), 3) if rows else None
    out['attr_goal_rank1'] = round(float(np.mean([r['attr_rank'] == 1 for r in rows])), 3) if rows else None
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--crops', type=Path, required=True)
    ap.add_argument('--anchors', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--instancenav-root', type=Path)
    ap.add_argument('--text-prefix', default='')
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    texts, text_path = load_texts(a.instancenav_root)
    enc = Siglip()
    feats = instance_features(a.crops, enc, a.out / 'image_feats.npz')
    anchors = [json.loads(l) for l in a.anchors.read_text().splitlines()]
    dev = set(json.loads((ROOT / 'configs/objectnav/splits/iin_text-val-dev.json').read_text())['dev_scenes'])
    rows, skipped = [], dict(no_text=0, missing_crops=0, single=0)
    usable = [r for r in anchors if r['goal'] in texts]
    skipped['no_text'] = len(anchors) - len(usable)
    t_attr = enc.texts([a.text_prefix + texts[r['goal']][1] for r in usable])
    cats = sorted({r['category'] for r in usable})
    t_cat = dict(zip(cats, enc.texts(['a photo of a %s' % c.replace('_', ' ') for c in cats])))
    for r, ta in zip(usable, t_attr):
        ids = [r['goal_id']] + r['distractor_ids']
        if len(ids) < 2:
            skipped['single'] += 1
            continue
        fs = [feats.get((r['scene'], i)) for i in ids]
        if any(f is None or not len(f) for f in fs):
            skipped['missing_crops'] += 1
            continue
        attr = [float((f @ ta).mean()) for f in fs]
        cat = [float((f @ t_cat[r['category']]).mean()) for f in fs]
        count = [sum(v <= RADIUS for v in d.values()) for d in [r['goal_d']] + r['distractor_d']]
        p = dict(naive=1.0 / len(ids), attr=_pick(attr, 0), cat=_pick(cat, 0), count=_pick(count, 0),
                 count_then_attr=_pick([c + 1e-3 * (s - min(attr)) / (np.ptp(attr) + 1e-9) for c, s in zip(count, attr)], 0))
        za = _z(attr)
        for w in WEIGHTS:
            p['count+%sz' % w] = _pick(list(np.asarray(count) + w * za), 0)
        rows.append(dict(goal=r['goal'], scene=r['scene'], category=r['category'], n=len(ids), anchors=r['anchors'],
                         attr=[round(x, 4) for x in attr], count=count, p=p,
                         attr_rank=1 + sum(x > attr[0] for x in attr[1:])))
    (a.out / 'rows.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    report = dict(text_file=str(text_path), model=MODEL, text_prefix=a.text_prefix, radius_m=RADIUS, skipped=skipped,
                  dev=summarize([r for r in rows if r['scene'] in dev]),
                  test=summarize([r for r in rows if r['scene'] not in dev]))
    by_cat = {}
    for c in cats:
        sel = [r for r in rows if r['category'] == c and r['scene'] not in dev]
        by_cat[c] = dict(goals=len(sel), naive=summarize(sel)['naive'], attr=summarize(sel)['attr'])
    report['test_by_category'] = by_cat
    (a.out / 'summary.json').write_text(json.dumps(report, indent=1) + '\n')
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
