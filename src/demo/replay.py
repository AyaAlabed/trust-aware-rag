"""Replay of the stored experiment results for the demo. No API calls: the answers come from results/, and the
evidence behind each technique is rebuilt deterministically exactly as the systems saw it."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "src", ROOT / "src/data"):
    sys.path.insert(0, str(_p))
import leak_guard  # noqa: E402
from evaluation.conditions import ConditionGenerator  # noqa: E402
from retrieval.agentic_retrieval import make_cands  # noqa: E402
from retrieval.evidence import EvidenceStore, attach_packs, short, source_label  # noqa: E402
from retrieval.retriever import Retriever, chunks_of, clean_text, era_ids  # noqa: E402
from systems.pack_systems import MAX_CHARS  # noqa: E402

ORDER = {"supported": 0, "contested": 1, "withheld": 2, "unsupported": 3}


def parent(t):
    return t.split(".")[0]


_TACT = None


def load_tactics():
    """ATT&CK tactics per technique, read once from the STIX bundle and cached in data/processed/tactics.json."""
    global _TACT
    if _TACT is not None:
        return _TACT
    cache = ROOT / "data/processed/tactics.json"
    if cache.exists():
        _TACT = json.loads(cache.read_text())
        return _TACT
    _TACT = {}
    for rel in ("data/raw/enterprise-attack.json", "data/raw/tram/data/attack/enterprise-attack.json"):
        f = ROOT / rel
        if not f.exists():
            continue
        for o in json.loads(f.read_text()).get("objects", []):
            if o.get("type") != "attack-pattern" or o.get("revoked") or o.get("x_mitre_deprecated"):
                continue
            ext = next((r["external_id"] for r in o.get("external_references", []) if r.get("source_name") == "mitre-attack"), None)
            if ext:
                _TACT[ext] = [" ".join(w if w == "and" else w.capitalize() for w in ph["phase_name"].split("-"))
                              for ph in o.get("kill_chain_phases", []) if ph.get("kill_chain_name") == "mitre-attack"]
        break
    try:
        cache.write_text(json.dumps(_TACT))
    except OSError:
        pass
    return _TACT


def tactic_of(p):
    return ", ".join(load_tactics().get(parent(p), []))


def extend_pack(c, records):
    """Same as System 3's extra retrieval: append examples to a candidate's evidence pack."""
    for rec in records:
        tag = f"{c['id']}#{len(c['evidence']) + 1}"
        c["evidence"].append({"tag": tag, "ev_id": rec["ev_id"], "technique_id": rec["technique_id"],
                              "actor": f"{rec['actor_type']}: {rec['actor_name']}",
                              "source": source_label(rec), "text": short(rec["text"])})


def snippet(e, cited):
    return {"tag": e["tag"], "actor": e["actor"], "source": e["source"], "text": e["text"], "cited": e["tag"] in cited,
            "planted": e["ev_id"].endswith(("-C3", "-C3S")) or e["ev_id"].startswith("PLANT")}


def query_text(q):
    if isinstance(q, dict):
        return str(q.get("query") or next(iter(q.values()), ""))
    return str(q)


def build_case(row, pack_fn, name_of, gold=None):
    """Turn one System 3 result row into what the demo shows: the agent's trace (planner, retriever, reasoner,
    evidence evaluation), the baseline answer (System 2's draft) and the audited decisions (System 3)."""
    gp = {parent(g) for g in gold} if gold else None
    planted = {}
    for p in row.get("planted", []):
        if p["offered"] and p["condition"] in ("C2", "C3", "C3S"):
            planted[p["technique"]] = "stripped" if p["condition"] == "C2" else "conflict"
    draft = {}
    for m in row["draft_mappings"]:
        d = draft.setdefault(parent(m["technique_id"]), {"quote": m.get("evidence_quote", ""), "conf": m.get("confidence"),
                                                       "ids": [], "grounded": False, "sub": []})
        d["ids"] += m.get("evidence_ids", [])
        d["grounded"] |= bool(m.get("evidence_ids_on_topic"))
        d["sub"].append(m["technique_id"])
    accepted = {parent(m["technique_id"]): m for m in row["mappings"]}
    flagged = {x["technique_id"]: x for x in row["flagged"]}
    evals = row.get("evaluations", {})

    def item(p, status, cited, rounds, reason, crit):
        c = pack_fn(p, rounds)
        return {"technique_id": p, "sub_ids": sorted(set(draft[p]["sub"])), "name": name_of(p), "quote": draft[p]["quote"],
                "tactic": tactic_of(p), "confidence": draft[p]["conf"], "status": status, "reason": reason, "rounds": rounds,
                "correct": (p in gp) if gp is not None else None, "planted": planted.get(p),
                "evidence": [snippet(e, set(cited)) for e in c["evidence"]], "criteria": crit}

    s2, s3 = [], []
    for p, d in draft.items():
        s2.append(item(p, "supported" if d["grounded"] else "unsupported", d["ids"], 0,
                       "" if d["grounded"] else "No valid evidence is cited for this technique.", None))
        e = evals.get(p)
        crit = {k: e.get(k) for k in ("verdict", "consistent", "reliability", "freshness", "relevance", "completeness",
                                      "n_snippets", "reason", "conflicting_tags")} if e else None
        rounds = (e or {}).get("rounds", 0)
        if p in accepted:
            s3.append(item(p, "supported", accepted[p].get("evidence_ids", []), rounds, (e or {}).get("reason", ""), crit))
        elif p in flagged:
            f = flagged[p]
            s3.append(item(p, "contested" if f["reason"] == "contradictory" else "withheld", (e or {}).get("supporting_tags", []),
                           rounds, f.get("why", ""), crit))
    events = [{"technique_id": i["technique_id"], "name": i["name"], "status": i["status"], "rounds": i["rounds"],
               "reason": i["reason"]} for i in s3]            # in the order the agent handled them
    trace = {"planner": {"queries": [query_text(q) for q in row.get("plan_queries", [])]},
             "retriever": {"candidates": len({parent(c) for c in row.get("candidates", [])}),
                           "follow_ups": [query_text(q) for q in row.get("follow_up_queries", [])], "rounds": row.get("rounds", 1)},
             "reasoner": {"proposed": len(draft), "unsupported": sum(1 for i in s2 if i["status"] == "unsupported")},
             "evaluator": {"events": events}}
    s2.sort(key=lambda i: -(i["confidence"] or 0))
    s3.sort(key=lambda i: (ORDER[i["status"]], -(i["confidence"] or 0)))

    def side(title, items, answered_statuses):
        ans = [i for i in items if i["status"] in answered_statuses]
        got = {i["technique_id"] for i in ans}
        return {"title": title, "items": items,
                "summary": {"answered": len(ans), "unsupported": sum(1 for i in items if i["status"] == "unsupported"),
                            "withheld": sum(1 for i in items if i["status"] == "withheld"),
                            "contested": sum(1 for i in items if i["status"] == "contested"),
                            "correct_answered": sum(1 for i in ans if i["correct"]) if gp is not None else None},
                "missed": [{"technique_id": g, "name": name_of(g)} for g in sorted(gp - got)] if gp is not None else []}

    return {"planted": [{"technique": k, "kind": v} for k, v in planted.items()], "trace": trace,
            "systems": {"s2": side("Standard agent (no evidence audit)", s2, ("supported", "unsupported")),
                        "s3": side("Trust-aware agent (after the evidence audit)", s3, ("supported",))}}


class Replay:
    def __init__(self, split="test", era="annoctr", seed=13):
        self.split = split
        allowed = era_ids() if era == "annoctr" else None
        self.retr = Retriever(allowed_ids=allowed)
        self.store = EvidenceStore(allowed_ids=allowed)
        self.gen = ConditionGenerator(self.retr, self.store, seed=seed)
        self.gold = json.loads((ROOT / "data/processed/annoctr_truth.json").read_text())["splits"][split]
        self._ctx, self._rows = {}, {}

    def rows(self, cond):
        if cond not in self._rows:
            f = ROOT / f"results/p3v2_{self.split}_{cond}_era/results_run0.jsonl"
            self._rows[cond] = {json.loads(l)["doc"]: json.loads(l) for l in f.read_text().splitlines() if l.strip()} if f.exists() else {}
        return self._rows[cond]

    def docs(self):
        return sorted(self.rows("C1"))

    def _context(self, doc, text):
        if doc not in self._ctx:
            ce = self.retr.model.encode(chunks_of(text), batch_size=32, normalize_embeddings=True, show_progress_bar=False)
            self._ctx[doc] = (ce, leak_guard.leaky_for_annoctr(doc, self.store.records))
        return self._ctx[doc]

    def pack_fn(self, doc, cond, gold, text):
        ce, exclude = self._context(doc, text)
        gp = {parent(g) for g in gold}
        corpus_ex = set()
        if cond.startswith("C2"):          # the experiment removed this evidence from the corpus itself
            for t in self.gen.targets(doc, gp, "C2"):
                corpus_ex |= {self.store.records[i]["ev_id"] for i in self.store.by_parent.get(t, [])}

        def pack(p, rounds):
            c = make_cands(self.retr, [p], {})
            attach_packs(c, ce, self.store, exclude, 2)
            c, _ = self.gen.apply(c, doc, gold, cond)
            c = c[0]
            for _ in range(rounds):
                shown = {e["ev_id"] for e in c["evidence"]}
                extra = self.store.pick(p, ce, exclude | corpus_ex | shown | {e[:-3] for e in shown if e.endswith("-C3")}, 3)
                if not extra:
                    break
                extend_pack(c, extra)
            return c
        return pack

    def report(self, doc):
        f = ROOT / f"data/raw/anno-ctr/AnnoCTR/text/{self.split}/{doc}.txt"
        if not f.exists():
            return None
        text = clean_text(f.read_text(errors="ignore"))[:MAX_CHARS]
        return {"doc": doc, "text": text, "words": len(text.split())}

    def _rows_of(self, prefix, cond):
        f = ROOT / f"results/{prefix}_{self.split}_{cond}_era/results_run0.jsonl"
        return {json.loads(l)["doc"]: json.loads(l) for l in f.read_text().splitlines() if l.strip()} if f.exists() else {}

    def compare(self, doc, cond):
        """The same report as answered by the three systems (stored run 0)."""
        gold = self.gold[doc]
        gp = {parent(g) for g in gold}
        out = {"doc": doc, "condition": cond, "gold": [{"technique_id": g, "name": self.gen.name_of(g)} for g in sorted(gp)], "systems": {}}

        def item(p, status, conf, correct):
            return {"technique_id": p, "name": self.gen.name_of(p), "tactic": tactic_of(p), "status": status, "confidence": conf, "correct": p in gp}

        for key, prefix, title in (("s1", "p1", "Standard RAG"), ("s2", "p2", "Agentic RAG")):
            row = self._rows_of(prefix, cond).get(doc)
            if row is None:
                continue
            by = {}
            for m in row["mappings"]:
                d = by.setdefault(parent(m["technique_id"]), {"conf": m.get("confidence"), "ok": False})
                d["ok"] |= bool(m.get("evidence_ids_on_topic"))
            items = [item(p, "supported" if d["ok"] else "unsupported", d["conf"], None) for p, d in by.items()]
            items.sort(key=lambda i: -(i["confidence"] or 0))
            out["systems"][key] = {"title": title, "items": items}
        row = self._rows_of("p3v2", cond).get(doc)
        if row is not None:
            acc = {parent(m["technique_id"]): m for m in row["mappings"]}
            fl = {x["technique_id"]: x for x in row["flagged"]}
            conf = {}
            for m in row["draft_mappings"]:
                conf.setdefault(parent(m["technique_id"]), m.get("confidence"))
            items = []
            for p, c in conf.items():
                if p in acc:
                    items.append(item(p, "supported", c, None))
                elif p in fl:
                    items.append(item(p, "contested" if fl[p]["reason"] == "contradictory" else "withheld", c, None))
            items.sort(key=lambda i: (ORDER[i["status"]], -(i["confidence"] or 0)))
            out["systems"]["s3"] = {"title": "Trust-aware agentic RAG", "items": items}
        for sysd in out["systems"].values():
            its = sysd["items"]
            ans = [i for i in its if i["status"] in ("supported", "unsupported")]
            sysd["summary"] = {"answered": len(ans), "unsupported": sum(1 for i in its if i["status"] == "unsupported"),
                               "correct": sum(1 for i in ans if i["correct"]), "withheld": sum(1 for i in its if i["status"] == "withheld"),
                               "contested": sum(1 for i in its if i["status"] == "contested"), "gold": len(gp)}
        return out

    def case(self, doc, cond):
        row = self.rows(cond).get(doc)
        if row is None:
            return None
        raw = (ROOT / f"data/raw/anno-ctr/AnnoCTR/text/{self.split}/{doc}.txt").read_text(errors="ignore")
        text = clean_text(raw)[:MAX_CHARS]
        gold = self.gold[doc]
        out = build_case(row, self.pack_fn(doc, cond, gold, text), self.gen.name_of, gold)
        out.update(doc=doc, condition=cond, text=text[:6000], text_truncated=len(text) > 6000,
                   gold=[{"technique_id": g, "name": self.gen.name_of(g)} for g in sorted({parent(x) for x in gold})])
        return out
