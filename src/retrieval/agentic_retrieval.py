"""Multi-query retrieval helpers for the agentic systems (Systems 2 and 3)."""
import numpy as np

from retrieval.retriever import short_desc


def _matrix(retr, texts):
    """(texts x parents) matrix: best cosine similarity of each text to each parent technique."""
    e = retr.model.encode(texts, batch_size=32, normalize_embeddings=True,
                          show_progress_bar=False)
    S = e @ retr.emb.T
    parents = list(retr.groups)
    M = np.stack([S[:, retr.groups[p]].max(axis=1) for p in parents], axis=1)
    return parents, M


def first_round(retr, chunks, queries, k, query_share=0.5, per_query=3):
    """Half of the k slots go to the planner's queries (round-robin over queries),
    the rest to the best report-chunk matches. Returns (ordered parent ids, scores)."""
    parents, M = _matrix(retr, chunks + queries)
    nc = len(chunks)
    chunk_rank = [parents[i] for i in np.argsort(-M[:nc].max(axis=0))]
    picks = []
    cap = int(k * query_share) if queries else 0
    qranks = [[parents[i] for i in np.argsort(-M[nc + q])] for q in range(len(queries))]
    for r in range(per_query):
        for qr in qranks:
            if len(picks) < cap and qr[r] not in picks:
                picks.append(qr[r])
    final = list(picks)
    for p in chunk_rank:
        if len(final) >= k:
            break
        if p not in final:
            final.append(p)
    return final, dict(zip(parents, M.max(axis=0).tolist()))


def add_followups(retr, current, queries, k, scores, per_query=3, max_new=10):
    """Add up to max_new parents found by follow-up queries; drop the lowest-ranked
    current ones so the list stays at k."""
    parents, M = _matrix(retr, queries)
    per_q = []
    for q in range(len(queries)):
        ranked = [parents[i] for i in np.argsort(-M[q])]
        per_q.append([p for p in ranked if p not in current][:per_query])
    new = []
    for r in range(per_query):
        for picks in per_q:
            if len(new) < max_new and r < len(picks) and picks[r] not in new:
                new.append(picks[r])
    scores = dict(scores)
    for i, p in enumerate(parents):
        scores[p] = max(scores.get(p, 0.0), float(M[:, i].max()))
    return current[: k - len(new)] + new, scores


def make_cands(retr, parent_ids, scores):
    """Candidate dicts (technique + its sub-technique names), in the given order."""
    out = []
    for p in parent_ids:
        js = retr.groups[p]
        head = next((retr.techs[j] for j in js if "." not in retr.techs[j]["id"]),
                    retr.techs[js[0]])
        subs = sorted(({"id": retr.techs[j]["id"], "name": retr.techs[j]["name"]}
                       for j in js if "." in retr.techs[j]["id"]),
                      key=lambda s: s["id"])
        out.append({"id": p, "name": head["name"],
                    "description": short_desc(head["description"]),
                    "subs": subs, "score": round(float(scores.get(p, 0.0)), 4)})
    return out
