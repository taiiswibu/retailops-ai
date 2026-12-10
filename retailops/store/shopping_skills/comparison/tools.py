"""Read and compare only explicit, already validated product references."""
from ..product_search.tools import read


def compare(search, db, ids, maximum):
    return {'items': read(search, db, ids, maximum)}


def cheapest(rows):
    priced = [row for row in rows if row['sale_vnd'] is not None]
    return min(priced, key=lambda row: row['sale_vnd']) if priced else None
