import json
import re
from datetime import date
from pathlib import Path

import numpy as np
import sentence_transformers
from sentence_transformers import SentenceTransformer

MODEL_NAME = "BAAI/bge-small-en-v1.5"

techs = json.loads(Path("data/processed/techniques.json").read_text())

LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
CITE = re.compile(r"\(Citation:[^)]*\)")

def clean(text):
    text = CITE.sub("", text)
    text = LINK.sub(r"\1", text)
    return re.sub(r"\s+", " ", text).strip()

texts = [f"{t['name']}. {clean(t['description'])}" for t in techs]

model = SentenceTransformer(MODEL_NAME)
emb = model.encode(texts, batch_size=32, normalize_embeddings=True,
                   show_progress_bar=True)

np.save("data/processed/technique_embeddings.npy", emb)

meta = {
    "model": MODEL_NAME,
    "embedding_dim": int(emb.shape[1]),
    "num_techniques": len(techs),
    "max_seq_length": model.max_seq_length,
    "sentence_transformers_version": sentence_transformers.__version__,
    "attack_version": json.loads(Path("configs/attack_version.json").read_text())["attack_version"],
    "built_on": date.today().isoformat(),
    "text_format": "name. description (citations and markdown links removed)",
}
Path("configs/retrieval_index.json").write_text(json.dumps(meta, indent=2))
print(meta)
