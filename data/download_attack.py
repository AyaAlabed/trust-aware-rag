import json
from datetime import date
from pathlib import Path

import requests

URL = (
    "https://raw.githubusercontent.com/mitre-attack/attack-stix-data/"
    "master/enterprise-attack/enterprise-attack.json"
)
RAW_PATH = Path("data/raw/enterprise-attack.json")
META_PATH = Path("configs/attack_version.json")

RAW_PATH.parent.mkdir(parents=True, exist_ok=True)
META_PATH.parent.mkdir(parents=True, exist_ok=True)

response = requests.get(URL, timeout=120)
response.raise_for_status()
RAW_PATH.write_bytes(response.content)

bundle = json.loads(response.content)
collection = next(
    (o for o in bundle["objects"] if o["type"] == "x-mitre-collection"), {}
)

meta = {
    "source_url": URL,
    "download_date": date.today().isoformat(),
    "attack_version": collection.get("x_mitre_version", "unknown"),
    "collection_name": collection.get("name", "unknown"),
    "num_objects": len(bundle["objects"]),
}
META_PATH.write_text(json.dumps(meta, indent=2))
print(meta)