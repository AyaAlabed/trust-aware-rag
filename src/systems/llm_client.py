"""One place for every LLM call: caching, retries and logging."""
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv()
ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / "results" / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
_client = None


def _get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def call_llm(system, user, model, max_tokens, run_idx, log_path, tag):
    """Call the model. Same (model, prompts, run_idx) is served from the cache,
    so a finished experiment can be re-analysed without paying again.
    run_idx separates repeated runs of the same input."""
    key = hashlib.sha256(
        json.dumps([model, system, user, max_tokens, run_idx]).encode()
    ).hexdigest()
    cache_file = CACHE_DIR / f"{key}.json"
    if cache_file.exists():
        rec = json.loads(cache_file.read_text())
        if rec.get("stop_reason") != "max_tokens":   # cut-off answers are redone
            rec["cached"] = True
            return rec

    start = time.time()
    limit = max_tokens
    retried = False
    while True:
        resp = None
        for attempt in range(5):
            try:
                resp = _get_client().messages.create(
                    model=model, max_tokens=limit, system=system,
                    messages=[{"role": "user", "content": user}],
                )
                break
            except anthropic.APIError as e:
                status = getattr(e, "status_code", None)
                if status not in (None, 429, 500, 502, 503, 529) or attempt == 4:
                    raise
                time.sleep(2 ** attempt * 2)
        if resp.stop_reason == "max_tokens" and limit < 16000:
            limit = min(limit * 2, 16000)   # answer was cut off: retry with a larger limit
            retried = True
            continue
        break

    rec = {
        "text": "".join(b.text for b in resp.content if b.type == "text"),
        "model_returned": resp.model,
        "stop_reason": resp.stop_reason,
        "input_tokens": resp.usage.input_tokens,
        "output_tokens": resp.usage.output_tokens,
        "latency_s": round(time.time() - start, 2),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "sdk_version": anthropic.__version__,
        "cache_key": key,
        "output_limit_used": limit,
        "retried_after_cutoff": retried,
        "tag": tag,
        "run_idx": run_idx,
        "cached": False,
    }
    cache_file.write_text(json.dumps(rec))
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a") as f:
        f.write(json.dumps({k: v for k, v in rec.items() if k != "text"}) + "\n")
    return rec
