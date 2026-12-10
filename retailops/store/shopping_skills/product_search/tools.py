"""Read published products through the existing parameterized catalog query."""
from ..budget_planner.tools import within


def retrieve(search, db, query, maximum, in_stock=True):
    rows = search(db, q=query, budget=maximum, limit=100)
    return [r for r in rows if not in_stock or r['can_order']][:5]


def read(search, db, ids, maximum=None):
    rows = [r for pid in dict.fromkeys(ids) for r in search(db, product_id=pid, limit=1)]
    return [row for row in rows if within(row, maximum=maximum)]
