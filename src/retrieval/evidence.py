"""Evidence packs: for each candidate technique, the procedure examples that best match the
report, with provenance. All three systems use the same packs."""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


class EvidenceStore:
    def __init__(self, allowed_ids=None):
        lines = (ROOT / "data/processed/evidence.jsonl").read_text().splitlines()
        self.records = [json.loads(l) for l in lines if l.strip()]
        self.emb = np.load(ROOT / "data/processed/evidence_embeddings.npy")
        assert len(self.records) == len(self.emb), "evidence index is out of date: rebuild it"
        self.by_parent = {}
        for i, r in enumerate(self.records):
            if r["kind"] != "procedure_example":
                continue
            if allowed_ids is not None and r["technique_id"] not in allowed_ids:
                continue
            self.by_parent.setdefault(r["parent_id"], []).append(i)

    def pick(self, parent_id, chunk_emb, exclude=frozenset(), n=2):
        """The n examples for this technique (or its sub-techniques) closest to the report."""
        idx = [i for i in self.by_parent.get(parent_id, [])
               if self.records[i]["ev_id"] not in exclude]
        if not idx:
            return []
        sims = (chunk_emb @ self.emb[idx].T).max(axis=0)
        return [self.records[idx[j]] for j in np.argsort(-sims)[:n]]


def short(text, limit=230):
    t = text.strip()
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0] + "..."


def source_label(rec):
    parts = [f"{s.get('domain') or s.get('name')} {s.get('year') or 'n.d.'}"
             for s in rec["sources"][:2]]
    return "; ".join(parts) if parts else "uncited"


def attach_packs(cands, chunk_emb, store, exclude=frozenset(), n=2):
    """Add c['evidence'] (a list of tagged snippets) to every candidate dict."""
    for c in cands:
        ev = []
        for k, rec in enumerate(store.pick(c["id"], chunk_emb, exclude, n), start=1):
            ev.append({"tag": f"{c['id']}#{k}", "ev_id": rec["ev_id"],
                       "technique_id": rec["technique_id"],
                       "actor": f"{rec['actor_type']}: {rec['actor_name']}",
                       "source": source_label(rec), "text": short(rec["text"])})
        c["evidence"] = ev
    return cands


def pack_tags(cands):
    return {e["tag"]: e for c in cands for e in c.get("evidence", [])}
