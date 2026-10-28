"""Semantic retrieval over ATT&CK. Shared by all three systems."""
import json
import re
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
CITE = re.compile(r"\(Citation:[^)]*\)")


def clean_text(text):
    """Remove markdown links and extra whitespace."""
    return re.sub(r"\s+", " ", LINK.sub(r"\1", text)).strip()


def chunks_of(text, size=3):
    """Split a report into chunks of `size` sentences."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_text(text))
             if len(s.strip()) > 20]
    chunks = [" ".join(sents[i:i + size]) for i in range(0, len(sents), size)]
    return chunks or [clean_text(text)[:2000]]


def short_desc(desc, limit=300):
    """Cleaned ATT&CK description, cut at a sentence boundary."""
    d = re.sub(r"\s+", " ", LINK.sub(r"\1", CITE.sub("", desc))).strip()
    d = d.replace(" .", ".")
    if len(d) <= limit:
        return d
    cut = d[:limit]
    end = max(cut.rfind(". "), cut.rfind("; "))
    return cut[:end + 1] if end > 80 else cut.rstrip()


class Retriever:
    def __init__(self):
        meta = json.loads((ROOT / "configs/retrieval_index.json").read_text())
        self.model_name = meta["model"]
        self.techs = json.loads((ROOT / "data/processed/techniques.json").read_text())
        self.emb = np.load(ROOT / "data/processed/technique_embeddings.npy")
        self.model = SentenceTransformer(self.model_name)

    def candidates(self, report_text, k=40):
        """Top-k ATT&CK entries, ranked by their best-matching report chunk."""
        chunks = chunks_of(report_text)
        ce = self.model.encode(chunks, batch_size=32, normalize_embeddings=True,
                               show_progress_bar=False)
        best = (ce @ self.emb.T).max(axis=0)
        out = []
        for j in np.argsort(-best)[:k]:
            t = self.techs[j]
            out.append({"id": t["id"], "name": t["name"],
                        "description": short_desc(t["description"]),
                        "score": round(float(best[j]), 4)})
        return out
