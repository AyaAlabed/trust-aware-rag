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


def era_ids(truth_path="data/processed/annoctr_truth.json",
            entity_path="data/raw/anno-ctr/AnnoCTR/entities/mitre_entity.jsonl"):
    """IDs of the ATT&CK techniques that existed when AnnoCTR was annotated, plus the
    successors of IDs that were renamed (taken from the label-reconciliation policy)."""
    marker = "/techniques/"
    ids = set()
    for line in (ROOT / entity_path).read_text().splitlines():
        if not line.strip():
            continue
        idx = json.loads(line).get("idx", "")
        if marker in idx:
            ids.add(idx.split(marker)[1].replace("/", "."))
    policy = json.loads((ROOT / truth_path).read_text())["policy"]
    ids |= set(policy["map"].values())
    return ids


class Retriever:
    def __init__(self, allowed_ids=None):
        meta = json.loads((ROOT / "configs/retrieval_index.json").read_text())
        self.model_name = meta["model"]
        self.techs = json.loads((ROOT / "data/processed/techniques.json").read_text())
        self.emb = np.load(ROOT / "data/processed/technique_embeddings.npy")
        if allowed_ids is not None:
            keep = [j for j, t in enumerate(self.techs) if t["id"] in allowed_ids]
            self.techs = [self.techs[j] for j in keep]
            self.emb = self.emb[keep]
        self.model = SentenceTransformer(self.model_name)
        self.groups = {}
        for j, t in enumerate(self.techs):
            self.groups.setdefault(t["id"].split(".")[0], []).append(j)

    def candidates_parents(self, report_text, k=60):
        """Top-k PARENT techniques (ranked by the best match among the parent and
        its sub-techniques), each listed with its sub-technique names."""
        chunks = chunks_of(report_text)
        ce = self.model.encode(chunks, batch_size=32, normalize_embeddings=True,
                               show_progress_bar=False)
        best = (ce @ self.emb.T).max(axis=0)
        pscore = {p: float(max(best[j] for j in js)) for p, js in self.groups.items()}
        out = []
        for p in sorted(pscore, key=pscore.get, reverse=True)[:k]:
            js = self.groups[p]
            head = next((self.techs[j] for j in js if "." not in self.techs[j]["id"]),
                        self.techs[js[0]])
            subs = sorted(({"id": self.techs[j]["id"], "name": self.techs[j]["name"]}
                           for j in js if "." in self.techs[j]["id"]),
                          key=lambda s: s["id"])
            out.append({"id": p, "name": head["name"],
                        "description": short_desc(head["description"]),
                        "subs": subs, "score": round(pscore[p], 4)})
        return out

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
