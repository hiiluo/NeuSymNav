#!/usr/bin/env python3
"""Text embeddings of the LangMap room-level instruction nouns for ``find.noun_attr`` (journal L3-sequential 03/12).

The runtime has no text encoder, so ``prompt.format(noun)`` for every noun of the kept room-level episodes (all splits)
is encoded offline once with the B3 SigLIP model, with the encoding of export_instance_texts.py (no prefix, 64 tokens,
L2-normalised); keyed by sha256(text) so ``find.load_texts`` reads it. The noun is part of the instruction the agent is
given ("Find the armchair in the Hall"), not ground truth.

  HF_HOME=local-assets/models/b3/hf HF_HUB_OFFLINE=1 .runtime/clip-ov/bin/python tools/objectnav/l3/export_noun_texts.py \
      --out configs/objectnav/l3/langmap-noun-texts-v1.npz
"""
import argparse, json, sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tools/objectnav/instance'))
PROMPT = 'a photo of a {}.'


def main():
    from attribute_study import Siglip
    from export_instance_texts import ENCODING, text_sha
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--prompt', default=PROMPT)
    ap.add_argument('--model-dir', type=Path, default=ROOT / 'local-assets/models/b3/siglip2-base-patch16-224')
    a = ap.parse_args()
    nouns = sorted({e.instruction_noun.strip() for e in load_langmap_set('langmap_room', 'all', Path(DEFAULT_HABITAT_DATA))
                    if e.instruction_noun.strip()})
    texts = [a.prompt.format(n) for n in nouns]
    model_id = json.loads((a.model_dir / 'meta.json').read_text())['model']
    emb = np.asarray(Siglip(model_id).texts(texts), dtype=np.float32)
    meta = dict(ENCODING, model=model_id, set='langmap_room', split='all', prompt=a.prompt, nouns=nouns, texts=len(texts))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(a.out, sha=np.asarray([text_sha(t) for t in texts]), emb=emb, meta=json.dumps(meta))
    print('wrote %s: %d nouns %s, dim %d' % (a.out, len(nouns), nouns, emb.shape[1]))


if __name__ == '__main__':
    main()
