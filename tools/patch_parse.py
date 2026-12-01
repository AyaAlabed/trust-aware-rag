"""Makes parse_v2 in src/systems/pack_systems.py tolerant of replies that are almost JSON.

Problem found on the stronger model: 15 of 56 first-round replies were not valid JSON, so those reports ended with
no answers.  parse_v2 now tries the old strict reading first (so replies that already worked give exactly the same
result).  Only if that fails does it recover the mappings with a tolerant reader (for example when evidence_quote
contains double quotes that were not escaped).  Quotes are still checked against the report afterwards."""
from pathlib import Path

p = Path("src/systems/pack_systems.py")
s = p.read_text()
if "_parse_v2_strict" in s:
    raise SystemExit("already patched")
for anchor in ("def parse_v2(text):", "def check_evidence_ids(mappings, cands):"):
    if s.count(anchor) != 1:
        raise SystemExit(f"anchor not found exactly once ({s.count(anchor)}): {anchor}")
NEW = '''_LENIENT_ITEM = re.compile(r'\\{\\s*"technique_id"\\s*:\\s*"(?P<tid>[^"]+)"\\s*,\\s*"evidence_quote"\\s*:\\s*"(?P<q>.*?)"\\s*,\\s*"evidence_ids"\\s*:\\s*\\[(?P<ids>[^\\]]*)\\]\\s*,\\s*"confidence"\\s*:\\s*(?P<c>[0-9.]+)\\s*\\}', re.DOTALL)


def parse_v2(text):
    """Strict reading first (unchanged). If the reply is not valid JSON, recover the mappings with a tolerant reader."""
    out, ok = _parse_v2_strict(text)
    if ok:
        return out, ok
    rec = []
    for m in _LENIENT_ITEM.finditer(text):
        try:
            conf = min(1.0, max(0.0, float(m.group("c"))))
        except ValueError:
            conf = 0.0
        rec.append({"technique_id": m.group("tid").strip(), "evidence_quote": m.group("q"),
                    "evidence_ids": re.findall(r'"([^"]+)"', m.group("ids")), "confidence": conf})
    return (rec, True) if rec else ([], False)


'''
s = s.replace("def parse_v2(text):", "def _parse_v2_strict(text):")
s = s.replace("def check_evidence_ids(mappings, cands):", NEW + "def check_evidence_ids(mappings, cands):")
p.write_text(s)
print("patched OK: parse_v2 is now tolerant")
