"""Static skill registry and selective runtime instructions.

Only fixed, repository-owned skill paths can be loaded. A model can propose a
plan, never register tools, choose a file path or acquire additional permissions.
"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .budget_planner import tools as budget
from .product_search import tools as products
from .comparison import tools as comparison
from .order_support import tools as order_support
from .store_policy import tools as store_policy

ROOT = Path(__file__).resolve().parent
MAX_SKILLS = 2
MAX_INSTRUCTION_CHARS = 1200
READ_PRODUCTS = frozenset(('search_products', 'get_product', 'check_stock'))


@dataclass(frozen=True)
class Skill:
    name: str
    intents: tuple
    tools: frozenset


SKILLS = (
    Skill('conversation', ('greeting', 'social', 'help', 'chat', 'clarify', 'off_topic', 'guardrail'), frozenset()),
    Skill('product_advisor', ('recommend', 'food', 'drink', 'soda'), READ_PRODUCTS | {'scoped_catalog_search'}),
    Skill('product_search', ('search', 'follow_up'), READ_PRODUCTS | {'scoped_catalog_search'}),
    Skill('comparison', ('compare',), READ_PRODUCTS | {'compare_products'}),
    Skill('budget_planner', (), frozenset()),
    Skill('cart_assistant', ('cart', 'checkout'), READ_PRODUCTS),
    Skill('order_support', ('orders',), frozenset(('get_my_orders',))),
    Skill('store_policy', ('policy',), frozenset(('get_store_policy',))),
)
BY_NAME = {skill.name: skill for skill in SKILLS}
BY_INTENT = {intent: skill for skill in SKILLS for intent in skill.intents}


def skill_for(intent):
    return BY_INTENT[intent]


def permits(intent, tool):
    return tool in skill_for(intent).tools


def select(intent, scope=None, maximum=None, context=None, *, planning=False):
    context = context or {}
    primary = skill_for(intent).name
    if planning and primary == 'product_search' and (scope or context.get('goal') or context.get('pending_question')):
        primary = 'product_advisor'
    names = [primary]
    if primary in ('product_advisor', 'product_search', 'comparison', 'cart_assistant') and (
            maximum is not None or context.get('budget_vnd') is not None):
        names.append('budget_planner')
    elif planning and primary == 'product_search':
        # An unresolved utterance may be advice rather than a named search.
        names.append('product_advisor')
    return tuple(names[:MAX_SKILLS])


@lru_cache(maxsize=len(SKILLS))
def instruction(name):
    if name not in BY_NAME:
        raise ValueError('unknown_skill')
    path = (ROOT / name / 'SKILL.md').resolve()
    if path.parent != ROOT / name or path.stat().st_size > 4096:
        raise ValueError('invalid_skill_file')
    raw = path.read_text(encoding='utf-8')
    sections = raw.split('---', 2)
    if len(sections) != 3 or sections[0].strip() or f'name: {name}' not in sections[1].splitlines():
        raise ValueError('invalid_skill_metadata')
    body = sections[2].strip()
    if not body or len(body) > MAX_INSTRUCTION_CHARS:
        raise ValueError('invalid_skill_instruction')
    return body


def compose(core, names):
    if not names or len(names) > MAX_SKILLS or len(set(names)) != len(names):
        raise ValueError('invalid_skill_selection')
    return core + '\n\nHướng dẫn nghiệp vụ liên quan (không thay đổi quyền):\n' + '\n'.join(
        f'[{name}] {instruction(name)}' for name in names)


def dispatch(db, name, values, account, maximum, search):
    """Dispatch validated arguments to fixed implementations; no dynamic import."""
    if name == 'search_products':
        return {'items': products.retrieve(search, db, values.query,
                 budget.cap(values.max_vnd, maximum), values.in_stock)}
    if name in ('get_product', 'check_stock'):
        return {'items': products.read(search, db, [values.product_id], maximum)}
    if name == 'compare_products':
        return comparison.compare(search, db, values.product_ids, maximum)
    if name == 'get_my_orders':
        return order_support.orders(db, values, account)
    if name == 'get_store_policy':
        return store_policy.policy(values.topic)
    raise ValueError('tool_not_allowed')
