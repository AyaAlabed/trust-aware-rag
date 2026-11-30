"""Adds evaluator v3 to src/systems/system3.py: a report-support check.
v3 asks the Evidence Evaluation Agent one more question: does the report itself STATE that the attacker
did this, or only suggest it (possible, suspected, unconfirmed, under investigation)?
Techniques that the report does not assert are flagged ("unconfirmed") instead of accepted.
Use it with:  --evaluator v3     (v1 and v2 behave exactly as before)"""
from pathlib import Path

p = Path("src/systems/system3.py")
s = p.read_text()
if "EVAL_SYSTEM_V3" in s:
    raise SystemExit("already patched")


def sub(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit(f"anchor not found exactly once ({s.count(old)}): {old[:70]}")
    s = s.replace(old, new)


V3_BLOCK = '''_V2_FORMAT = 'Respond with JSON only: {"evaluations": [{"technique_id": "T1059", "verdict": "sufficient", "consistent": true, "supporting_tags": ["T1059#1"], "conflicting_tags": [], "reason": "at most 20 words"}]}'
_V3_FORMAT = ('Also judge "report_support" from the report quotation alone: "yes" if the quotation states that the attacker actually did this; '
              '"no" if the quotation only says it is possible, suspected, likely, unconfirmed, unknown or under investigation, or if it does not describe this behaviour. '
              'Respond with JSON only: {"evaluations": [{"technique_id": "T1059", "verdict": "sufficient", "consistent": true, "report_support": "yes", "supporting_tags": ["T1059#1"], "conflicting_tags": [], "reason": "at most 20 words"}]}')
assert _V2_FORMAT in EVAL_SYSTEM_V2, "the v2 evaluator prompt changed; update _V2_FORMAT"
EVAL_SYSTEM_V3 = EVAL_SYSTEM_V2.replace(_V2_FORMAT, _V3_FORMAT)


def build_eval_prompt(items):'''
sub("def build_eval_prompt(items):", V3_BLOCK)
sub('"consistent": bool(it.get("consistent", True)),',
    '"consistent": bool(it.get("consistent", True)),\n                 "report_support": "no" if str(it.get("report_support", "yes")).strip().lower() == "no" else "yes",')
sub('EVAL_SYSTEM_V2 if evaluator == "v2" else EVAL_SYSTEM,', 'EVAL_SYSTEM_V3 if evaluator == "v3" else (EVAL_SYSTEM_V2 if evaluator == "v2" else EVAL_SYSTEM),')
sub('conflict = evaluator == "v2" and bool(ev.get("conflicting_tags"))',
    'conflict = evaluator in ("v2", "v3") and bool(ev.get("conflicting_tags"))\n        unasserted = evaluator == "v3" and ev.get("report_support") == "no"')
sub('ev["reliability"] >= CFG["min_reliability"] and not conflict)', 'ev["reliability"] >= CFG["min_reliability"] and not conflict and not unasserted)')
sub('or not ev["consistent"] or conflict else "weak"', 'or not ev["consistent"] or conflict else ("unconfirmed" if unasserted else "weak")')
sub('"why": ev["reason"],', '"why": ev["reason"], "report_support": ev.get("report_support"),')
sub('ap.add_argument("--evaluator", default="v1", choices=["v1", "v2"])', 'ap.add_argument("--evaluator", default="v1", choices=["v1", "v2", "v3"])')
p.write_text(s)
print("patched OK: evaluator v3 added")
