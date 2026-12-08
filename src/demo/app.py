"""Trust-Aware Agentic RAG demo server.
Usage: python src/demo/app.py        then open http://127.0.0.1:8000
Recorded runs replay the project's stored experiments (no API calls). Live mode is OFF unless you start with DEMO_LIVE=1:
it calls the paid API and is capped at 10 runs per start. The server only listens on 127.0.0.1, so nobody else on the
network can use your API key."""
import os
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT / "src", ROOT / "src/data", HERE):
    sys.path.insert(0, str(_p))
import uvicorn  # noqa: E402
from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402
from replay import Replay, build_case, parent  # noqa: E402
from live_tools import capabilities, make_router  # noqa: E402
import stats  # noqa: E402

SPLIT = os.environ.get("DEMO_SPLIT", "test")
LIVE = os.environ.get("DEMO_LIVE") == "1"
LIVE_CAP, LIVE_CHARS = 10, 20000
PRICE_IN, PRICE_OUT = 0.10 / 1e6, 0.50 / 1e6      # dollars per token: assumed Haiku 5.5 prices, so only an estimate
CONDITIONS = ("C1", "C2", "C3S")
STATE = {"replay": None, "live": None, "live_runs": 0, "evaluation": None, "overview": None}
LOCK = threading.Lock()


def analyses(rp):
    rows = rp.rows("C1")
    out = []
    for doc in rp.docs():
        r = rows[doc]
        draft = {parent(m["technique_id"]) for m in r["draft_mappings"]}
        acc = {parent(m["technique_id"]) for m in r["mappings"]}
        con = sum(1 for x in r["flagged"] if x["reason"] == "contradictory")
        out.append({"doc": doc, "proposed": len(draft), "answered": len(acc), "abstained": len(r["flagged"]) - con, "contested": con,
                    "passed": (len(acc) / len(draft)) if draft else None})
    return out


def build_overview(rp, ev):
    ds = ev["datasets"]
    n = lambda k: ((ds.get(k, {}).get("conditions", {}).get("C1") or {}).get("n_reports") or 0)
    sc = {r["id"]: r for r in ev["scorecard"]}
    example = None
    for doc in rp.docs():
        case = rp.case(doc, "C1")
        ok = [i for i in case["systems"]["s3"]["items"] if i["status"] == "supported" and i["criteria"]]
        if ok:
            i = max(ok, key=lambda x: x["confidence"] or 0)
            example = {"doc": doc, "technique_id": i["technique_id"], "name": i["name"], "tactic": i["tactic"], "confidence": i["confidence"],
                       "reliability": i["criteria"].get("reliability"), "verdict": i["criteria"].get("verdict")}
            break
    return {"n_test": n("test"), "n_tram": n("tram"), "scorecard": {k: sc[k] for k in ("p1l", "p2u", "p3d", "p3a", "p2f") if k in sc},
            "example": example, "analyses": analyses(rp)}


@asynccontextmanager
async def lifespan(app):
    t0 = time.time()
    print("Loading the retrieval models and the evidence corpus (about 20 seconds) ...")
    STATE["replay"] = Replay(SPLIT)
    print("Computing the results shown on the Dashboard, Comparison and Evaluation pages ...")
    try:
        STATE["evaluation"] = stats.evaluation()
        STATE["overview"] = stats.clean(build_overview(STATE["replay"], STATE["evaluation"]))
    except Exception as e:                              # a missing results folder must not stop the server
        print("  Could not compute the results pages:", repr(e))
        STATE["evaluation"], STATE["overview"] = {"datasets": {}, "error": repr(e)}, {"error": repr(e), "analyses": []}
    print(f"Ready in {time.time() - t0:.0f} s: {len(STATE['replay'].docs())} reports, live mode {'ON' if LIVE else 'off'}. Open http://127.0.0.1:8000")
    yield


app = FastAPI(title="Trust-Aware Agentic RAG demo", lifespan=lifespan)
app.include_router(make_router(lambda: LIVE))      # live mode only: read uploaded files and web pages
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")


class LiveRequest(BaseModel):
    text: str


@app.get("/")
def index():
    return FileResponse(HERE / "static/index.html")


@app.get("/api/info")
def info():
    rp = STATE["replay"]
    return {"split": SPLIT, "live": LIVE, "live_cap": LIVE_CAP, "live_chars": LIVE_CHARS,
            "conditions": [c for c in CONDITIONS if rp.rows(c)], "docs": [{"doc": d} for d in rp.docs()], "extract": capabilities()}


@app.get("/api/overview")
def overview():
    return STATE["overview"]


@app.get("/api/evaluation")
def evaluation():
    return STATE["evaluation"]


@app.get("/api/report")
def report(doc: str):
    with LOCK:
        out = STATE["replay"].report(doc)
    if out is None:
        raise HTTPException(404, "Unknown report.")
    return out


@app.get("/api/compare")
def compare(doc: str, condition: str = "C1"):
    if condition not in CONDITIONS:
        raise HTTPException(400, "Unknown condition.")
    with LOCK:
        try:
            out = STATE["replay"].compare(doc, condition)
        except KeyError:
            raise HTTPException(404, "Unknown report.")
    if not out["systems"]:
        raise HTTPException(404, "No stored results for this report and scenario.")
    return stats.clean(out)


@app.get("/api/case")
def case(doc: str, condition: str = "C1"):
    if condition not in CONDITIONS:
        raise HTTPException(400, "Unknown condition.")
    with LOCK:
        out = STATE["replay"].case(doc, condition)
    if out is None:
        raise HTTPException(404, "No stored result for this report and condition.")
    return out


def live_engine():
    if STATE["live"] is None:
        import systems.system3 as s3
        from evaluation.conditions import ConditionGenerator
        from retrieval.evidence import EvidenceStore
        from retrieval.retriever import Retriever
        retr, store = Retriever(), EvidenceStore()
        gen = ConditionGenerator(retr, store)
        s3.rc.CTX["gen"], s3.rc.CTX["cond"] = gen, "C1"
        STATE["live"] = (s3, retr, store, gen, {r["ev_id"]: i for i, r in enumerate(store.records)})
    return STATE["live"]


@app.post("/api/live")
def live(req: LiveRequest):
    if not LIVE:
        raise HTTPException(403, "Live mode is off. Start the server with DEMO_LIVE=1 to enable it.")
    text = req.text.strip()
    if len(text) < 200:
        raise HTTPException(400, "Paste a report of at least 200 characters.")
    with LOCK:
        if STATE["live_runs"] >= LIVE_CAP:
            raise HTTPException(429, f"Live runs are capped at {LIVE_CAP} per server start, to protect your API budget.")
        s3, retr, store, gen, row_map = live_engine()
        STATE["live_runs"] += 1
        doc = f"live-{STATE['live_runs']}"
        s3.rc.CTX.update(doc=doc, gold=[], planted=[])
        r = s3.run_system3(retr, store, gen, row_map, doc, text[:LIVE_CHARS], [], "C1", 0, 60, "claude-haiku-5-5",
                           ROOT / "results/demo_live_calls.jsonl", evaluator="v2")
        if not r.get("parse_ok"):
            raise HTTPException(502, "The model returned an answer the system could not read. Try again.")
        cands = {c["id"]: c for c in s3.CAP["cands"]}
        out = build_case(r, lambda p, rounds: cands.get(p, {"evidence": []}), gen.name_of, None)
    cost = r["input_tokens"] * PRICE_IN + r["output_tokens"] * PRICE_OUT
    out.update(doc=doc, condition="C1", text=text[:6000], text_truncated=len(text) > 6000, gold=None,
               cost_estimate=round(cost, 4), live_runs_left=LIVE_CAP - STATE["live_runs"])
    return out


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
