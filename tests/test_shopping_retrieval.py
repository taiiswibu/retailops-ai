"""Small pure retrieval tests; no provider, database or real model downloads."""
import numpy as np

from retailops.store.shopping_retrieval import HybridIndex, retrieve, rrf


def encoder(texts):
    vectors = np.zeros((len(texts), 384), dtype=np.float32)
    for i, text in enumerate(texts):
        vectors[i, 0 if "bánh" in text.lower() or text.startswith("query:") else 1] = 1
    return vectors


def product(pid, name, price=10000, available=10):
    return {"id": pid, "name_vi": name, "sale_vnd": price,
            "available": available, "can_order": available > 0}


def test_rrf_prefers_overlap():
    assert rrf(["a", "b"], ["b", "c"])[0] == "b"


def test_cache_and_incremental_document_update():
    index = HybridIndex(encoder)
    rows = [product("a", "bánh"), product("b", "trà")]
    ids, trace = index.rank("ăn nhẹ", rows, [])
    assert ids == ["a"] and trace["embedded_documents"] == 2
    _, trace = index.rank("ăn nhẹ", rows, [])
    assert trace["query_cache_hit"] and trace["embedded_documents"] == 0
    rows[0] = product("a", "bánh gạo", 12000)
    _, trace = index.rank("ăn nhẹ", rows, [])
    assert trace["query_cache_hit"] and trace["embedded_documents"] == 1


def test_filters_and_refresh_price_stock():
    rows = [product("a", "bánh"), product("b", "bánh", 40000)]
    def search(db, **kwargs):
        return [r for r in rows if r["sale_vnd"] <= kwargs["budget"]]
    index = HybridIndex(encoder)
    result, trace = retrieve(search, None, "ăn nhẹ", [], 20000, index=index)
    assert [r["id"] for r in result] == ["a"] and trace["mode"] == "hybrid"
    rows[0] = product("a", "bánh", 12000, 2)
    result, trace = retrieve(search, None, "ăn nhẹ", [], 20000, index=index)
    assert result[0]["sale_vnd"] == 12000 and result[0]["available"] == 2
    assert trace["query_cache_hit"] and trace["embedded_documents"] == 0
    rows[0] = product("a", "bánh", 12000, 0)
    result, _ = retrieve(search, None, "ăn nhẹ", [], 20000, index=index)
    assert not result


def test_no_model_fallback(monkeypatch):
    monkeypatch.delenv("RETAILOPS_RAG_MODEL_DIR", raising=False)
    rows = [product("a", "bánh")]
    def forbidden(*args, **kwargs):
        raise AssertionError("No extra catalog reads when model disabled")
    result, trace = retrieve(forbidden, None, "ăn nhẹ", rows, None)
    assert result == rows and trace["reason"] == "embedding_unavailable"
