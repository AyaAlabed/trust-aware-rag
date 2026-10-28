"""Embed every evidence record with the same model as the technique index."""
import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[2]
meta = json.loads((ROOT / "configs/retrieval_index.json").read_text())
lines = (ROOT / "data/processed/evidence.jsonl").read_text().splitlines()
records = [json.loads(l) for l in lines if l.strip()]
model = SentenceTransformer(meta["model"])
emb = model.encode([r["text"] for r in records], batch_size=64,
                   normalize_embeddings=True, show_progress_bar=True)
np.save(ROOT / "data/processed/evidence_embeddings.npy", emb.astype(np.float32))
info = {"model": meta["model"], "n_records": len(records), "dim": int(emb.shape[1])}
(ROOT / "configs/evidence_index.json").write_text(json.dumps(info, indent=2))
print(info)
