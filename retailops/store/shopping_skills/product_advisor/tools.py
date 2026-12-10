"""Grounded recommendations with existing catalog scope rules."""
from retailops.store import shopping_scope
from ..budget_planner.tools import within


def candidates(search, db, scope, minimum, maximum):
    return shopping_scope.candidates(search, db, scope, minimum, maximum)


def eligible(row, scope, minimum, maximum):
    return (row['can_order'] and within(row, minimum, maximum)
            and (not scope or shopping_scope.matches(row, scope)))
