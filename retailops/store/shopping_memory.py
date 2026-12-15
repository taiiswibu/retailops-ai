"""Opt-in shopping preferences; one shared public vector per product.

No raw messages, order history, account embedding, automatic profiling, or
provider calls. A bounded explicit recommendation path complements Hybrid RAG.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from uuid import UUID

import numpy as np
from fastapi import APIRouter, HTTPException, Request, Response
from psycopg.rows import dict_row
from pydantic import Field

from retailops.commerce.auth import DB, Input, STORE_AUTH, rate_limit
from retailops.store.catalog import search
from retailops.store.operations import Customer, WRITE
from retailops.store import conversation_memory, shopping, shopping_retrieval as retrieval

router = APIRouter(prefix="/api/v1/store/memory", tags=["shopping memory"])
MAX_PREFS = 20
RECENT = 5
MAX_CATALOG = 1000
TOP = 5
MODEL_KEY = retrieval.MODEL_NAME + "@8d923955b027282ba975c0a4c825486c9ca4c490"


class Settings(Input):
    enabled: bool = Field(strict=True)


class Favorite(Input):
    product_id: UUID


class Recommendation(Input):
    max_vnd: int | None = Field(default=None, strict=True, ge=0, le=9999999999)


class Decision(Input):
    accepted: bool = Field(strict=True)


def lock_customer(db, uid):
    db.execute("SELECT id FROM retail.customers WHERE id=%s FOR UPDATE", (uid,))


def active(db, uid):
    return db.execute("SELECT 1 FROM retail.shopping_memory_settings WHERE customer_id=%s", (uid,)).fetchone() is not None


def preferences(db, uid, limit=MAX_PREFS):
    return db.execute("""
        SELECT f.product_id AS id, f.saved_at, r.name, r.name_vi, r.package,
               b.name AS brand, c.name AS category, r.brand_id, r.category_id
        FROM retail.shopping_preferences f
        JOIN retail.products p ON p.id=f.product_id
        LEFT JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.published_version
        LEFT JOIN retail.brands b ON b.id=r.brand_id
        LEFT JOIN retail.categories c ON c.id=r.category_id
        WHERE f.customer_id=%s
        ORDER BY f.saved_at DESC,f.product_id LIMIT %s
    """, (uid, limit)).fetchall()


def snapshot(db, uid):
    # No account identifier or vector is returned.
    enabled = active(db, uid)
    return {"enabled": enabled, "limit": MAX_PREFS,
            "items": preferences(db, uid) if enabled else [],
            "conversation_limit": conversation_memory.LIMIT,
            "conversation_items": [conversation_memory.describe(row) for row in conversation_memory.saved(db, uid)] if enabled else []}


@router.get("")
def read(db: DB, account: Customer):
    return snapshot(db, account["id"])


@router.put("", dependencies=WRITE)
def settings(body: Settings, db: DB, account: Customer):
    uid = account["id"]
    rate_limit(db, f"memory-write:{uid}", 30, scope=STORE_AUTH)
    with db.transaction():
        lock_customer(db, uid)
        if body.enabled:
            db.execute("""INSERT INTO retail.shopping_memory_settings(customer_id)
                VALUES (%s) ON CONFLICT DO NOTHING""", (uid,))
        else:
            # Cascade removes personal product links, not shared public vectors.
            db.execute("DELETE FROM retail.shopping_memory_settings WHERE customer_id=%s", (uid,))
            shopping.clear_proposals(uid)
        return snapshot(db, uid)


@router.post("/preferences", dependencies=WRITE)
def save(body: Favorite, db: DB, account: Customer):
    uid = account["id"]
    rate_limit(db, f"memory-write:{uid}", 30, scope=STORE_AUTH)
    with db.transaction():
        lock_customer(db, uid)
        if not active(db, uid):
            raise HTTPException(409, "Bật bộ nhớ cá nhân trước khi lưu sở thích")
        if not search(db, product_id=body.product_id, limit=1):
            raise HTTPException(404, "Sản phẩm không còn được công bố")
        existing = db.execute("""SELECT 1 FROM retail.shopping_preferences
            WHERE customer_id=%s AND product_id=%s""", (uid, body.product_id)).fetchone()
        if not existing and db.execute("""SELECT count(*) AS n FROM retail.shopping_preferences
            WHERE customer_id=%s""", (uid,)).fetchone()["n"] >= MAX_PREFS:
            raise HTTPException(409, "Tối đa 20 sở thích; hãy xóa một mục trước khi lưu thêm")
        db.execute("""INSERT INTO retail.shopping_preferences(customer_id,product_id)
            VALUES (%s,%s) ON CONFLICT(customer_id,product_id) DO UPDATE SET saved_at=now()""",
                   (uid, body.product_id))
        return snapshot(db, uid)


@router.delete("/preferences/{product_id}", dependencies=WRITE)
def remove(product_id: UUID, db: DB, account: Customer):
    uid = account["id"]
    rate_limit(db, f"memory-write:{uid}", 30, scope=STORE_AUTH)
    with db.transaction():
        lock_customer(db, uid)
        db.execute("""DELETE FROM retail.shopping_preferences
            WHERE customer_id=%s AND product_id=%s""", (uid, product_id))
        return snapshot(db, uid)


@router.delete("/preferences", dependencies=WRITE)
def clear(db: DB, account: Customer):
    uid = account["id"]
    rate_limit(db, f"memory-write:{uid}", 30, scope=STORE_AUTH)
    with db.transaction():
        lock_customer(db, uid)
        db.execute("DELETE FROM retail.shopping_preferences WHERE customer_id=%s", (uid,))
        return snapshot(db, uid)


@router.post("/conversation/{proposal_id}/decision", dependencies=WRITE)
def decide(proposal_id: UUID, body: Decision, request: Request, response: Response, db: DB, account: Customer):
    uid = account["id"]
    rate_limit(db, f"memory-write:{uid}", 30, scope=STORE_AUTH)
    key, _ = shopping.conversation(request, response, account)
    conversation_memory.decide(db, uid, key, proposal_id, body.accepted)
    return snapshot(db, uid)


@router.delete("/conversation/{item_id}", dependencies=WRITE)
def remove_conversation(item_id: UUID, db: DB, account: Customer):
    uid = account["id"]
    rate_limit(db, f"memory-write:{uid}", 30, scope=STORE_AUTH)
    with db.transaction():
        lock_customer(db, uid)
        db.execute("DELETE FROM retail.shopping_conversation_preferences WHERE customer_id=%s AND id=%s", (uid, item_id))
        return snapshot(db, uid)


@router.delete("/items", dependencies=WRITE)
def clear_all(db: DB, account: Customer):
    uid = account["id"]
    rate_limit(db, f"memory-write:{uid}", 30, scope=STORE_AUTH)
    with db.transaction():
        lock_customer(db, uid)
        db.execute("DELETE FROM retail.shopping_preferences WHERE customer_id=%s", (uid,))
        db.execute("DELETE FROM retail.shopping_conversation_preferences WHERE customer_id=%s", (uid,))
        db.execute("UPDATE retail.shopping_memory_settings SET enabled_at=clock_timestamp() WHERE customer_id=%s", (uid,))
        shopping.clear_proposals(uid)
        return snapshot(db, uid)


def fingerprint(row):
    return sha256(retrieval.document(row).encode()).hexdigest()


def catalog_batch(db, maximum=None):
    # One bounded catalog query; this is not an ANN or full-catalog guarantee.
    return search(db, budget=maximum, priced_only=maximum is not None, limit=MAX_CATALOG)


def refresh_embeddings(db, index):
    """Operator-invoked incremental batch; no embedding inference on user requests."""
    rows = catalog_batch(db)
    prior = {row["product_id"]: row["content_hash"] for row in db.execute(
        "SELECT product_id,content_hash FROM retail.shopping_product_embeddings WHERE model_key=%s",
        (MODEL_KEY,)).fetchall()}
    documents = [(row, fingerprint(row)) for row in rows]
    changed = [(row, digest) for row, digest in documents if prior.get(row["id"]) != digest]
    for start in range(0, len(changed), 16):
        batch = changed[start:start+16]
        with index.lock:
            vectors = index._vectors(["passage: " + retrieval.document(row) for row, _ in batch])
        with db.transaction():
            for (row, digest), vector in zip(batch, vectors):
                db.execute("""INSERT INTO retail.shopping_product_embeddings(product_id,model_key,content_hash,embedding)
                    VALUES (%s,%s,%s,%s::real[]) ON CONFLICT(product_id) DO UPDATE SET
                    model_key=excluded.model_key,content_hash=excluded.content_hash,
                    embedding=excluded.embedding,updated_at=now()""",
                    (row["id"], MODEL_KEY, digest, vector.tolist()))
    return {"scanned": len(rows), "updated": len(changed), "cap": MAX_CATALOG}


def semantic_scores(db, candidates, favorites):
    """Load only valid shared embeddings for the bounded candidate/favorite sets."""
    candidate_hashes = {row["id"]: fingerprint(row) for row in candidates}
    favorite_hashes = {row["id"]: fingerprint(row) for row in favorites}
    # A publish between the two catalog reads can yield two revisions of one SKU.
    # Skip that SKU for semantic scoring until both reads see the same revision.
    for pid in candidate_hashes.keys() & favorite_hashes.keys():
        if candidate_hashes[pid] != favorite_hashes[pid]:
            del candidate_hashes[pid]
            del favorite_hashes[pid]
    left, right = list(candidate_hashes), list(favorite_hashes)
    if not left or not right:
        return {}, "metadata"
    expected = candidate_hashes | favorite_hashes
    matching = """FROM retail.shopping_product_embeddings e
        JOIN unnest(%s::uuid[],%s::text[]) AS x(id,h)
          ON x.id=e.product_id AND x.h=e.content_hash
        WHERE e.model_key=%s"""
    parameters = (list(expected), list(expected.values()), MODEL_KEY)
    # pgvector is optional and must be installed by the operator in public.
    has_vector = db.execute("""SELECT 1 FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace
        WHERE e.extname='vector' AND n.nspname='public'""").fetchone()
    if has_vector:
        scores = db.execute(f"""WITH valid AS (
            SELECT e.product_id, e.embedding::public.vector(384) AS v {matching}
        )
        SELECT a.product_id, max(1-public.cosine_distance(a.v,b.v)) AS score
        FROM valid a CROSS JOIN valid b
        WHERE a.product_id=ANY(%s::uuid[]) AND b.product_id=ANY(%s::uuid[])
        GROUP BY a.product_id""", (*parameters, left, right)).fetchall()
        scores = {r["product_id"]: float(r["score"]) for r in scores if r["score"] is not None}
        return scores, "pgvector" if scores else "metadata"
    rows = db.execute(f"SELECT e.product_id, array_send(e.embedding) AS packed {matching}",
                      parameters, binary=True).fetchall()
    if not rows:
        return {}, "metadata"
    # PostgreSQL binary real[] uses a 20-byte header for a one-dimensional array,
    # then a four-byte element length before each network-order float. Migration
    # 020 constrains the shape and rejects null elements.
    elements = np.dtype([("length", ">i4"), ("value", ">f4")])
    matrix = np.stack([np.frombuffer(row["packed"], dtype=elements, offset=20,
                                    count=retrieval.DIMENSION)["value"] for row in rows]).astype(np.float32)
    norms = np.linalg.norm(matrix, axis=1)
    usable = {row["product_id"]: i for i, row in enumerate(rows) if np.isfinite(norms[i]) and norms[i] > 0}
    left = [pid for pid in left if pid in usable]
    right = [pid for pid in right if pid in usable]
    if not left or not right:
        return {}, "metadata"
    a, b = ([usable[pid] for pid in ids] for ids in (left, right))
    scores = np.einsum("ij,kj->ik", matrix[a] / norms[a, None], matrix[b] / norms[b, None])
    return dict(zip(left, scores.max(axis=1).tolist())), "numpy"


def rank(candidates, favorites, semantic):
    liked = {r["id"] for r in favorites}
    brands = {r["brand_id"] for r in favorites if r.get("brand_id")}
    categories = {r["category_id"] for r in favorites if r.get("category_id")}
    scored = []
    for row in candidates:
        if not row["can_order"] or row["sale_vnd"] is None:
            continue
        sim = semantic.get(row["id"], 0)
        score = (2.0 * (row["id"] in liked) + 0.4 * (row.get("category_id") in categories)
                 + 0.25 * (row.get("brand_id") in brands) + (0.5 * sim if sim >= 0.8 else 0))
        if score > 0:
            scored.append((score, row))
    return [row for _, row in sorted(scored, key=lambda pair: (-pair[0], str(pair[1]["id"])))[:TOP]]


@router.post("/recommendations", dependencies=WRITE)
def recommend(body: Recommendation, db: DB, account: Customer):
    uid = account["id"]
    rate_limit(db, f"memory-recommend:{uid}", 15, scope=STORE_AUTH)
    if not active(db, uid):
        raise HTTPException(409, "Bật bộ nhớ cá nhân trước khi yêu cầu gợi ý")
    favorites = [r for r in preferences(db, uid, RECENT) if r["name"] is not None]
    items, engine = [], "metadata"
    if favorites:
        candidates = [r for r in catalog_batch(db, body.max_vnd)
                      if r["can_order"] and r["sale_vnd"] is not None
                      and (body.max_vnd is None or r["sale_vnd"] <= body.max_vnd)]
        scores, engine = semantic_scores(db, candidates, favorites)
        items = rank(candidates, favorites, scores)
    if not favorites:
        answer = "Bạn chưa có sở thích đã lưu. Hãy chọn Lưu sở thích ở sản phẩm bạn quan tâm."
    elif not items:
        answer = "Chưa có sản phẩm phù hợp đang bán trong ngân sách này."
    else:
        answer = "Đây là sản phẩm phù hợp với các sở thích gần đây bạn đã chủ động lưu. Giá và tồn được đọc từ catalog hiện tại."
    return {"answer": answer, "items": items, "orders": [], "citations": [],
            "mode": "local", "provider": None, "model": None, "fallback": None,
            "as_of": datetime.now(timezone.utc).isoformat(),
            "personalization": {"engine": engine, "memories_used": len(favorites)}}


def main():
    parser = argparse.ArgumentParser(description="Refresh shared public catalog embeddings")
    parser.add_argument("--refresh", action="store_true", required=True)
    parser.parse_args()
    index = retrieval.configured_index()
    if index is None:
        raise SystemExit("Configure the pinned local E5 ONNX model before refreshing.")
    from retailops.load import connect
    with connect() as db:
        db.autocommit = True
        db.row_factory = dict_row
        print(refresh_embeddings(db, index))


if __name__ == "__main__":
    main()
