import json
import re
from pathlib import Path

import chromadb
from rank_bm25 import BM25Okapi

from ingest import COLLECTION, DB_DIR, OPEN_END, embed_text, to_day

ROLE_LEVELS = {
    "employee": ["PUBLIC"],
    "manager": ["PUBLIC"],
    "hr": ["PUBLIC", "HR_ONLY"],
}
SEARCHABLE = ["PUBLIC", "HR_ONLY"]
MODES = ["dense", "keyword", "hybrid", "hybrid_no_dates"]
BLOCK_MIN_SIMILARITY = 0.45

STOPWORDS = set("a an the is are was were be of to in on for and or by with what how much many does do did "
                "can could should would i my me we our an at as it its this that from per under".split())


def allowed_levels(role):
    return ROLE_LEVELS.get((role or "").strip().lower(), ["PUBLIC"])


def tokenize(text):
    return [w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS]


class PolicySearch:
    def __init__(self, db_dir=DB_DIR, embed_fn=None):
        db_dir = Path(db_dir)
        if not (db_dir / "chunks.json").exists():
            raise SystemExit(f"No index found in {db_dir}/. Run: python ingest.py")
        self.chunks = json.loads((db_dir / "chunks.json").read_text(encoding="utf-8"))
        self.by_id = {c["chunk_id"]: c for c in self.chunks}
        client = chromadb.PersistentClient(path=str(db_dir))
        options = {"name": COLLECTION}
        if embed_fn:
            options["embedding_function"] = embed_fn
        self.collection = client.get_collection(**options)
        self.bm25 = BM25Okapi([tokenize(embed_text(c)) for c in self.chunks])

    def usable(self, chunk, levels, day):
        if chunk["visibility"] not in levels:
            return False
        if day is None:
            return True
        end = to_day(chunk["effective_to"]) if chunk["effective_to"] else OPEN_END
        return to_day(chunk["effective_from"]) <= day <= end

    def dense(self, query, levels, day, k):
        rules = [{"visibility": {"$in": levels}}]
        if day is not None:
            rules += [{"start_day": {"$lte": day}}, {"end_day": {"$gte": day}}]
        where = rules[0] if len(rules) == 1 else {"$and": rules}
        found = self.collection.query(query_texts=[query], n_results=k, where=where)
        ids, distances = found["ids"][0], found["distances"][0]
        return [(self.by_id[i], round(1 - d, 4)) for i, d in zip(ids, distances)]

    def keyword(self, query, levels, day, k):
        scores = self.bm25.get_scores(tokenize(query))
        ranked = sorted(zip(self.chunks, scores), key=lambda pair: pair[1], reverse=True)
        return [(c, round(float(s), 4)) for c, s in ranked if s > 0 and self.usable(c, levels, day)][:k]

    def rank(self, query, levels, day, k, mode):
        if mode == "dense":
            return self.dense(query, levels, day, k)
        if mode == "keyword":
            return self.keyword(query, levels, day, k)
        fused = {}
        for hits in (self.dense(query, levels, day, k * 3), self.keyword(query, levels, day, k * 3)):
            for position, (chunk, _) in enumerate(hits):
                fused[chunk["chunk_id"]] = fused.get(chunk["chunk_id"], 0) + 1 / (60 + position)
        best = sorted(fused.items(), key=lambda pair: pair[1], reverse=True)[:k]
        return [(self.by_id[i], round(s, 4)) for i, s in best]

    def search(self, query, role="employee", as_of=None, k=6, mode="hybrid"):
        day = to_day(as_of) if as_of and mode != "hybrid_no_dates" else None
        hits = self.rank(query, allowed_levels(role), day, k, mode)
        return [{**chunk, "score": score} for chunk, score in hits]

    def blocked_hit(self, query, role="employee", as_of=None):
        levels = allowed_levels(role)
        if set(SEARCHABLE) <= set(levels):
            return None
        day = to_day(as_of) if as_of else None
        for mode, minimum in (("keyword", 0), ("dense", BLOCK_MIN_SIMILARITY)):
            top = self.rank(query, SEARCHABLE, day, 1, mode)
            if top and top[0][1] > minimum and top[0][0]["visibility"] not in levels:
                return top[0][0]
        return None
