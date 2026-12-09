"""Offline index build.

  python -m backend.search.build --passages   docs.jsonl -> passages.jsonl (offline)
  python -m backend.search.build --vectors    passages.jsonl -> vectors.npy (calls Bedrock; role A runs it)
"""
import argparse
import json
import sys

import numpy as np

from backend.search.chunk import chunk
from backend.search.index import CORPUS_DIR, PASSAGES_PATH, VECTORS_PATH

DOCS_PATH = CORPUS_DIR / "docs.jsonl"


def build_passages() -> int:
    n = 0
    with open(DOCS_PATH, encoding="utf-8") as f, open(PASSAGES_PATH, "w", encoding="utf-8") as out:
        for line in f:
            if not line.strip():
                continue
            for p in chunk(json.loads(line)):
                out.write(p.model_dump_json() + "\n")
                n += 1
    return n


def build_vectors() -> int:
    from backend.search.embed import embed
    with open(PASSAGES_PATH, encoding="utf-8") as f:
        texts = [json.loads(line)["text"] for line in f if line.strip()]
    if VECTORS_PATH.exists() and len(np.load(VECTORS_PATH, mmap_mode="r")) != len(texts):
        sys.exit("refusing: existing vectors.npy row count != passages.jsonl; delete it or rebuild passages consistently")
    try:
        vecs = embed(texts)
    except Exception as e:
        sys.exit(f"embedding failed ({type(e).__name__}: {e}); nothing written, rerun --vectors")
    if vecs.shape != (len(texts), 512):
        sys.exit(f"unexpected embedding shape {vecs.shape}")
    tmp = VECTORS_PATH.with_name(VECTORS_PATH.name + ".tmp")
    with open(tmp, "wb") as f:
        np.save(f, vecs.astype(np.float32))
    tmp.replace(VECTORS_PATH)  # only a complete file ever appears under the real name
    return len(texts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--passages", action="store_true")
    g.add_argument("--vectors", action="store_true")
    a = ap.parse_args()
    print(build_passages() if a.passages else build_vectors(), "rows")
