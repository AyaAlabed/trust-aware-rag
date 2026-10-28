"""Build the evidence corpus from ATT&CK: technique definitions and procedure examples,
each with provenance (who said it, which source it cites, which year)."""
import collections
import json
import re
import statistics
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
CITE = re.compile(r"\(Citation:[^)]*\)")
CITE_NAMES = re.compile(r"\(Citation:\s*([^)]*)\)")
YEAR = re.compile(r"\((\d{4})")


def clean(text):
    t = re.sub(r"\s+", " ", LINK.sub(r"\1", CITE.sub("", text))).strip()
    return t.replace(" .", ".")


def attack_id(o):
    for ref in o.get("external_references", []):
        if ref.get("source_name") == "mitre-attack":
            return ref.get("external_id")


def src_record(e):
    url = e.get("url")
    cit = e.get("description") or ""
    y = YEAR.search(cit)
    domain = urlparse(url).netloc.lower() if url else None
    if domain and domain.startswith("www."):
        domain = domain[4:]
    return {"name": e.get("source_name"), "citation": cit, "url": url,
            "domain": domain, "year": int(y.group(1)) if y else None}


def main():
    bundle = json.loads((ROOT / "data/raw/enterprise-attack.json").read_text())
    objs = bundle["objects"]
    by = {o["id"]: o for o in objs}

    def live(o):
        return not o.get("revoked", False) and not o.get("x_mitre_deprecated", False)

    techs = {o["id"]: o for o in objs if o["type"] == "attack-pattern" and live(o)}
    records = []
    for sid, t in techs.items():
        tid = attack_id(t)
        records.append({
            "technique_id": tid, "parent_id": tid.split(".")[0], "kind": "definition",
            "text": clean(t.get("description", "")), "actor_type": None, "actor_name": None,
            "sources": [{"name": "MITRE ATT&CK", "citation": "MITRE ATT&CK technique page",
                         "url": "https://attack.mitre.org/techniques/" + tid.replace(".", "/"),
                         "domain": "attack.mitre.org", "year": int(t["modified"][:4])}],
            "modified": t["modified"][:10], "stix_id": sid})
    for r in objs:
        if not (r["type"] == "relationship" and r["relationship_type"] == "uses" and live(r)):
            continue
        t, a = techs.get(r["target_ref"]), by.get(r["source_ref"])
        if t is None or a is None or not live(a) or not r.get("description"):
            continue
        refs = {e.get("source_name"): e for e in (r.get("external_references") or [])}
        names = list(dict.fromkeys(n.strip() for n in CITE_NAMES.findall(r["description"])))
        srcs = [src_record(refs[n]) for n in names if n in refs]
        if not srcs:   # citation names with parentheses etc.: fall back to all listed references
            srcs = [src_record(e) for n, e in refs.items() if n != "mitre-attack"]
        tid = attack_id(t)
        records.append({
            "technique_id": tid, "parent_id": tid.split(".")[0], "kind": "procedure_example",
            "text": clean(r["description"]), "actor_type": a["type"], "actor_name": a.get("name"),
            "sources": srcs, "modified": r["modified"][:10], "stix_id": r["id"]})

    records.sort(key=lambda x: (x["technique_id"], x["kind"] != "definition",
                                x["actor_name"] or "", x["stix_id"]))
    for i, rec in enumerate(records):
        rec["ev_id"] = f"EV{i:06d}"
    out = ROOT / "data/processed/evidence.jsonl"
    out.write_text("\n".join(json.dumps(r) for r in records) + "\n")

    version = next((o.get("x_mitre_version") for o in objs if o["type"] == "x-mitre-collection"), None)
    procs = [r for r in records if r["kind"] == "procedure_example"]
    per = collections.Counter(r["technique_id"] for r in procs)
    all_ids = [t for t in {r["technique_id"] for r in records}]
    counts = [per.get(t, 0) for t in all_ids]
    years = [s["year"] for r in procs for s in r["sources"] if s["year"]]
    n_src = sum(len(r["sources"]) for r in procs)
    domains = collections.Counter(s["domain"] for r in procs for s in r["sources"] if s["domain"])
    meta = {"attack_version": version, "built_on": date.today().isoformat(),
            "n_records": len(records), "n_definitions": len(records) - len(procs),
            "n_procedure_examples": len(procs)}
    (ROOT / "configs/evidence_corpus.json").write_text(json.dumps(meta, indent=2))

    print(meta)
    print("techniques with >=1 procedure example:", sum(1 for c in counts if c), "of", len(counts),
          "| median examples per technique:", statistics.median(counts),
          "| max:", max(counts))
    print("procedure examples with >=1 source:", sum(1 for r in procs if r["sources"]), "of", len(procs),
          "| source citations:", n_src, "| with a parsed year:", len(years))
    if years:
        ys = sorted(years)
        print("citation years: min", ys[0], "| median", ys[len(ys) // 2], "| max", ys[-1],
              "| share 2023 or later:", round(sum(1 for y in ys if y >= 2023) / len(ys), 3))
    print("distinct source domains:", len(domains))
    print("top domains:", domains.most_common(10))
    print("by actor type:", dict(collections.Counter(r["actor_type"] for r in procs)))
    print("saved:", out)


if __name__ == "__main__":
    main()
