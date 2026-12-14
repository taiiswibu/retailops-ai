"""Optional local multilingual E5 retrieval. Cache vectors, never prices or orders."""
from collections import OrderedDict
from hashlib import sha256
import logging
import os
from pathlib import Path
from threading import RLock
from time import monotonic, perf_counter

import numpy as np

log = logging.getLogger(__name__)
DIMENSION = 384
MAX_DOCS = 1000
MODEL_NAME = "intfloat/multilingual-e5-small"


def document(row):
    # Published public metadata only; free-text descriptions may contain instructions.
    return " | ".join(str(row.get(k) or "")[:240] for k in
                      ("name_vi", "name", "brand", "category", "package"))


def rrf(lexical, semantic, k=60):
    scores = {}
    for ranked in (lexical, semantic):
        for i, pid in enumerate(dict.fromkeys(ranked), 1):
            scores[pid] = scores.get(pid, 0.0) + 1.0 / (k + i)
    return sorted(scores, key=lambda pid: (-scores[pid], str(pid)))


class E5Encoder:
    """Load only explicitly provisioned model files, never download on requests."""
    def __init__(self, directory):
        from tokenizers import Tokenizer
        import onnxruntime as ort
        directory = Path(directory)
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=128)
        pad_id = self.tokenizer.token_to_id("<pad>")
        if pad_id is None:
            raise ValueError("Missing E5 padding token")
        self.tokenizer.enable_padding(pad_id=pad_id, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(directory / "model.onnx"),
                                            sess_options=options, providers=["CPUExecutionProvider"])
        self.inputs = {item.name for item in self.session.get_inputs()}

    def __call__(self, texts):
        encoded = self.tokenizer.encode_batch(texts)
        values = {
            "input_ids": np.asarray([e.ids for e in encoded], dtype=np.int64),
            "attention_mask": np.asarray([e.attention_mask for e in encoded], dtype=np.int64),
            "token_type_ids": np.asarray([e.type_ids for e in encoded], dtype=np.int64),
        }
        if not self.inputs <= values.keys():
            raise ValueError("Unexpected E5 inputs")
        hidden = self.session.run(None, {k: values[k] for k in self.inputs})[0]
        if hidden.ndim != 3 or hidden.shape[-1] != DIMENSION:
            raise ValueError("Expected E5 last_hidden_state")
        mask = values["attention_mask"][..., None]
        return (hidden * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)


class HybridIndex:
    def __init__(self, encode, clock=monotonic):
        self.encode = encode
        self.clock = clock
        self.docs = OrderedDict()
        self.queries = OrderedDict()
        self.lock = RLock()

    def _vectors(self, texts):
        vectors = np.asarray(self.encode(texts), dtype=np.float32)
        if vectors.shape != (len(texts), DIMENSION) or not np.isfinite(vectors).all():
            raise ValueError("Invalid embedding dimensions or values")
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if np.any(norms <= 0):
            raise ValueError("Zero embedding")
        return vectors / norms

    def rank(self, query, candidates, lexical_ids, minimum_similarity=0.80):
        """Exact cosine over eligible rows; RRF, bounded per-query/doc RAM caches."""
        start = perf_counter()
        with self.lock:
            records = [(str(row["id"]), document(row)) for row in candidates]
            keys = [sha256(text.encode()).hexdigest() for _, text in records]
            missing = {}
            for key, (_, text) in zip(keys, records):
                if key not in self.docs:
                    missing[key] = text
                else:
                    self.docs.move_to_end(key)
            entries = list(missing.items())
            for i in range(0, len(entries), 16):
                part = entries[i:i + 16]
                vectors = self._vectors(["passage: " + text for _, text in part])
                for (key, _), vector in zip(part, vectors):
                    self.docs[key] = vector
            key = sha256(query.strip().casefold().encode()).hexdigest()
            cached = self.queries.get(key)
            hit = bool(cached and self.clock() - cached[0] < 300)
            if hit:
                vector = cached[1]
            else:
                vector = self._vectors(["query: " + query.strip().casefold()])[0]
                self.queries[key] = (self.clock(), vector)
            self.queries.move_to_end(key)
            while len(self.queries) > 256:
                self.queries.popitem(last=False)
            scores = np.stack([self.docs[k] for k in keys]) @ vector
            ranked = sorted(zip(records, scores), key=lambda item: (-float(item[1]), item[0][0]))
            semantic = [pid for (pid, _), score in ranked[:10] if score >= minimum_similarity]
            while len(self.docs) > MAX_DOCS:
                self.docs.popitem(last=False)
            allowed = {pid for pid, _ in records}
            ids = rrf([str(pid) for pid in lexical_ids if str(pid) in allowed], semantic)[:5]
            return ids, {"mode": "hybrid" if semantic else "keyword",
                         "model": MODEL_NAME, "semantic_matches": len(semantic),
                         "query_cache_hit": hit, "embedded_documents": len(missing),
                         "retrieval_ms": round((perf_counter() - start) * 1000)}


_loader_lock = RLock()
_index = None
_index_path = None
_retry_after = 0.0


def configured_index():
    global _index, _index_path, _retry_after
    path = os.getenv("RETAILOPS_RAG_MODEL_DIR", "").strip()
    if not path:
        return None
    with _loader_lock:
        if _index_path != path:
            _index, _index_path, _retry_after = None, path, 0.0
        if _index is None and monotonic() >= _retry_after:
            try:
                _index = HybridIndex(E5Encoder(path))
            except Exception as exc:
                _retry_after = monotonic() + 60
                log.warning("Shopping embedding unavailable: %s", type(exc).__name__)
        return _index


def retrieve(search, db, query, lexical, maximum, in_stock=True, predicate=None, index=None):
    """Semantic recommendations only; strict named lookup/cart stays on original path."""
    if not query.strip():
        return lexical, {"mode": "keyword", "reason": "empty_query"}
    index = index if index is not None else configured_index()
    if index is None:
        return lexical, {"mode": "keyword", "reason": "embedding_unavailable"}
    # Database exceptions propagate to the normal API error handler, not silently swallowed.
    candidates = []
    offset = 0
    while True:
        page = search(db, q="", budget=maximum, limit=100, offset=offset)
        candidates.extend(row for row in page if (not in_stock or row["can_order"])
                          and (predicate is None or predicate(row)))
        offset += len(page)
        if len(page) < 100:
            break
        if offset >= MAX_DOCS:
            return lexical, {"mode": "keyword", "reason": "catalog_limit"}
    if not candidates:
        return [], {"mode": "keyword", "reason": "no_eligible_products"}
    try:
        ids, trace = index.rank(query, candidates, [r["id"] for r in lexical])
    except Exception as exc:
        log.warning("Shopping embedding inference failed: %s", type(exc).__name__)
        return lexical, {"mode": "keyword", "reason": "embedding_failed"}
    fresh = {str(row["id"]): row for row in candidates}
    return [fresh[pid] for pid in ids], trace
