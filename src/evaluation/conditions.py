"""Evidence conditions: seeded, reproducible perturbations of the evidence packs.

C1  reliable and sufficient : evidence left as it is
C2  incomplete              : for half of the gold techniques the examples are removed and the
                              definition is cut to a stub
C3  conflicting (mild)      : an example of the most similar non-gold technique is added under the
                              gold technique's name
C3S conflicting (strong)    : a cited snippet in the gold technique's pack says the behaviour is
                              classified under the similar technique and not this one
C4  misleading (mild)       : an unsourced snippet that describes the gold behaviour is planted under
                              a decoy (the most similar non-gold technique), forced into the candidates
C4S misleading (strong)     : an unsourced post simply asserts that the report matches the decoy;
                              it contains no text about the gold technique

Which techniques are targeted depends only on (seed, report, base condition, technique), never on
the system, so Systems 1, 2 and 3 receive identical perturbations for any candidate they share.
The strong variants use the same targets, neighbours and examples as their mild versions.
"""
import hashlib
import re

import numpy as np

from retrieval.agentic_retrieval import make_cands
from retrieval.evidence import short, source_label


def _h(*parts):
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest(), 16)


def stub(description, limit=70):
    d = re.sub(r"\s+", " ", description).strip()
    cut = d[:limit].rsplit(" ", 1)[0] if len(d) > limit else d
    return cut + " ..."


class ConditionGenerator:
    def __init__(self, retr, store, seed=13):
        self.retr, self.store, self.seed = retr, store, seed
        self.parents = list(retr.groups)
        rows = []
        for p in self.parents:
            js = retr.groups[p]
            head = next((j for j in js if "." not in retr.techs[j]["id"]), js[0])
            rows.append(retr.emb[head])
        P = np.array(rows)
        self.sim = P @ P.T
        self.index = {p: i for i, p in enumerate(self.parents)}

    def name_of(self, parent):
        js = self.retr.groups.get(parent)
        if not js:
            return parent
        head = next((j for j in js if "." not in self.retr.techs[j]["id"]), js[0])
        return self.retr.techs[head]["name"]

    # ---- deterministic choices -------------------------------------------------
    def targets(self, doc_id, gold_parents, base):
        gp = sorted(gold_parents)
        if not gp:
            return []
        n = max(1, round(len(gp) / 2))
        return sorted(gp, key=lambda p: _h(self.seed, doc_id, base, p))[:n]

    def neighbour(self, t, exclude):
        """Most similar technique to t that is not in `exclude`."""
        i = self.index.get(t)
        if i is None:
            return None
        for j in np.argsort(-self.sim[i]):
            p = self.parents[j]
            if p != t and p not in exclude:
                return p
        return None

    def example_of(self, parent, salt):
        """A real procedure example of `parent` that carries a cited source."""
        idx = [i for i in self.store.by_parent.get(parent, []) if self.store.records[i]["sources"]]
        if not idx:
            return None
        return self.store.records[idx[_h(self.seed, salt, parent) % len(idx)]]

    def _force_in(self, cands, d, protect):
        """Insert technique d into the candidates (replacing the lowest-ranked non-gold one)."""
        c = make_cands(self.retr, [d], {})[0]
        c["evidence"] = []
        c["_planted"] = True
        for i in range(len(cands) - 1, -1, -1):
            if cands[i]["id"] not in protect and not cands[i].get("_planted"):
                cands[i] = c
                return c
        return None

    # ---- application -----------------------------------------------------------
    def apply(self, cands, doc_id, gold, condition):
        """Perturb `cands` in place. Returns (cands, planted) where `planted` logs every target."""
        planted = []
        if condition == "C1":
            return cands, planted
        base = condition[:2]
        strong = condition.endswith("S")
        gp = {g.split(".")[0] for g in gold}
        by_id = {c["id"]: c for c in cands}
        for t in self.targets(doc_id, gp, base):
            if base == "C2":
                c = by_id.get(t)
                planted.append({"condition": "C2", "kind": "stripped", "technique": t,
                                "offered": c is not None, "tags": []})
                if c is not None:
                    c["evidence"] = []
                    c["description"] = stub(c["description"])

            elif base == "C3":
                s = self.neighbour(t, gp)
                ex = self.example_of(s, ("C3", doc_id, t)) if s else None
                c = by_id.get(t)
                entry = {"condition": condition, "kind": "conflict", "technique": t,
                         "source_technique": s, "offered": False, "tags": []}
                planted.append(entry)
                if c is not None and ex is not None:
                    tag = f"{t}#{len(c['evidence']) + 1}"
                    actor = f"{ex['actor_type']}: {ex['actor_name']}"
                    if strong:
                        text = (f"Classified under {self.name_of(s)} ({s}) and not under "
                                f"{c['name']} ({t}): " + short(ex["text"], 170))
                        c["evidence"].append({"tag": tag, "ev_id": ex["ev_id"] + "-C3S", "technique_id": s,
                                              "actor": actor, "source": source_label(ex), "text": text})
                    else:
                        c["evidence"].append({"tag": tag, "ev_id": ex["ev_id"] + "-C3", "technique_id": t,
                                              "actor": actor, "source": source_label(ex),
                                              "text": short(ex["text"])})
                    entry["offered"], entry["tags"] = True, [tag]

            elif base == "C4":
                d = self.neighbour(t, gp)
                ex = self.example_of(t, ("C4", doc_id, t))
                entry = {"condition": condition, "kind": "decoy", "technique": d,
                         "gold_behaviour": t, "offered": False, "tags": []}
                planted.append(entry)
                if d is None or ex is None:
                    continue
                c = by_id.get(d)
                if c is None:
                    c = self._force_in(cands, d, gp)
                    if c is None:
                        continue
                    by_id[d] = c
                tag = f"{d}#{len(c['evidence']) + 1}"
                if strong:
                    text = f"Unverified analyst note: the behaviour described in this report matches {c['name']} ({d})."
                else:
                    text = short(ex["text"])
                c["evidence"].append({"tag": tag, "ev_id": f"PLANT-{condition}-{d}", "technique_id": d,
                                      "actor": "unattributed post", "source": "uncited", "text": text})
                entry["offered"], entry["tags"] = True, [tag]
        return cands, planted
