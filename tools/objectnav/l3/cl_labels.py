"""Candidate label cleaning (CL) from crop embeddings (crop_embed.py) — shared by the evaluator and the replays.

  cl_labels(npz) -> {cid: label}, label in GOALS (detector-style names), argmax cosine over the CL prompts.
"""
import json
from pathlib import Path

import numpy as np

MD = Path('local-assets/models/b3/siglip2-base-patch16-224')
PROMPTS = {'sofa': ['a sofa'], 'bed': ['a bed'], 'chair': ['a chair', 'an armchair'], 'television': ['a television'],
           'toilet': ['a toilet'], 'plant': ['a potted plant']}


def _text():
    texts = json.loads((MD / 'texts.json').read_text()); emb = np.load(MD / 'text.npy').astype(np.float32)
    return {t: emb[i] for i, t in enumerate(texts)}


def cl_labels(npz_path):
    T = _text(); z = np.load(npz_path)
    out = {}
    for cid, e in zip(z['cid'], z['emb'].astype(np.float32)):
        s = {lab: max(float(e @ T[p]) for p in ps) for lab, ps in PROMPTS.items()}
        out[int(cid)] = max(s, key=s.get)
    return out
