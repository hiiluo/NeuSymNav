#!/usr/bin/env python3
"""Text embeddings of the InstanceNav instance descriptions for the ``find`` attribute scorer.

The runtime has no text encoder (paper/b3/clip_client.py reads stored embeddings), so the instruction
text of every episode is encoded offline, once, with the B3 SigLIP model: no prefix, truncated to 64
tokens, L2-normalised (the encoding of attribute_study.py, whose oracle numbers it reproduces). This is
the instruction the agent is given, not ground truth. Output, keyed by the text's sha256:

    <model_dir>/instance_texts/<set>-<split>.npz   sha (n,), emb (n x dim) float32, meta (json)

    HF_HOME=local-assets/models/b3/hf HF_HUB_OFFLINE=1 .runtime/clip-ov/bin/python \
        tools/objectnav/instance/export_instance_texts.py --model-dir local-assets/models/b3/siglip2-base-patch16-224
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

ENCODING = dict(prefix='', max_length=64, truncation=True, normalized=True)


def text_sha(text: str) -> str:
    return hashlib.sha256(text.strip().encode('utf-8')).hexdigest()


def main(argv=None):
    from attribute_study import Siglip
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA, load_episode_set
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model-dir', type=Path, required=True)
    ap.add_argument('--set', default='iin_text')
    ap.add_argument('--split', default='val')
    a = ap.parse_args(argv)
    model_id = json.loads((a.model_dir / 'meta.json').read_text())['model']
    texts = sorted({e.intrinsic.strip() for e in load_episode_set(a.set, a.split, DEFAULT_HABITAT_DATA)
                    if e.intrinsic.strip()})
    enc = Siglip(model_id)
    emb = np.concatenate([enc.texts(texts[i:i + 64]) for i in range(0, len(texts), 64)]).astype(np.float32)
    out = a.model_dir / 'instance_texts' / ('%s-%s.npz' % (a.set, a.split))
    out.parent.mkdir(exist_ok=True)
    meta = dict(ENCODING, model=model_id, set=a.set, split=a.split, texts=len(texts))
    np.savez(out, sha=np.asarray([text_sha(t) for t in texts]), emb=emb, meta=json.dumps(meta))
    print('wrote %s: %d texts, dim %d' % (out, len(texts), emb.shape[1]))


if __name__ == '__main__':
    main()
