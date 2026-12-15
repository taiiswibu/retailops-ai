"""Grounded shopping over published retail data; LLM selects read tools only."""
import json
import os
import re
import unicodedata
from collections import OrderedDict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from secrets import token_urlsafe
from threading import Lock
from time import monotonic, perf_counter
from typing import Annotated, Literal
from uuid import UUID

import httpx
from pydantic import ConfigDict, Field, StringConstraints, ValidationError

from retailops.automation import providers
from retailops.commerce.auth import Input, STORE_AUTH, digest, session_account
from retailops.store.catalog import search
from retailops.store import shopping_scope
from retailops.store.shopping_skills import registry
from retailops.store.shopping_skills.product_search import tools as product_search
from retailops.store.shopping_skills.budget_planner import tools as budget_planner
from retailops.store.shopping_skills.product_advisor import tools as product_advisor
from retailops.store.shopping_skills.comparison import tools as comparison_skill
from retailops.store.shopping_skills.cart_assistant import tools as cart_skill
from retailops.store.shopping_skills.store_policy.tools import POLICIES

MAX_CALLS = 4
COOKIE = 'retailops_shopping' + ('_demo' if os.getenv('RETAILOPS_DEMO') == '1' else '')
_sessions = OrderedDict()
_lock = Lock()
Query = Annotated[str, StringConstraints(max_length=120)]
Budget = Annotated[int, Field(strict=True, ge=0, le=9999999999)]


class SearchProducts(Input):
    model_config = ConfigDict(extra='forbid', strict=True)
    query: Query = ''
    max_vnd: Budget | None = None
    in_stock: bool = True


class ProductRef(Input):
    product_id: UUID


class CompareProducts(Input):
    product_ids: list[UUID] = Field(min_length=2, max_length=3)


class MyOrders(Input):
    order_id: UUID | None = None


class StorePolicy(Input):
    topic: Literal['shipping', 'returns', 'payments', 'privacy', 'sources']


TOOLS = {
    'search_products': (SearchProducts, 'Search published products by name, brand, SKU, barcode and maximum VND; prefer in-stock.'),
    'get_product': (ProductRef, 'Read one published product. Unknown ingredients and medical benefits stay unknown.'),
    'check_stock': (ProductRef, 'Read current available units and approved sale price.'),
    'compare_products': (CompareProducts, 'Compare two or three published product IDs from conversation evidence.'),
    'get_my_orders': (MyOrders, 'Read only the authenticated customer orders. Never accepts a customer ID.'),
    'get_store_policy': (StorePolicy, 'Read versioned operating policy; no invented promises.'),
}

# Conservative facts already implemented; commercial refund/delivery promises
# remain unconfirmed. A code-reviewed version replaces stale archive sandbox KB.



def declarations():
    return [{'name': name, 'description': description, 'parameters': model.model_json_schema()}
            for name, (model, description) in TOOLS.items()]


def normalize(value):
    return unicodedata.normalize('NFC', value.strip()).casefold()


def budget_and_query(message, maximum=None):
    q = normalize(message)
    # Recognize explicit caps and common shorthand, without treating an SKU,
    # product size (330ml) or quantity (2 chai) as a budget.
    amount_pattern = r'([0-9]+(?:[.,][0-9]+)*)(?:\s*(k|nghìn|ngàn|vnd|đồng|đ|₫)(?!\w))?'
    budget = re.search(r'(?:dưới|tối đa|ngân sách|không quá|under|(?:tui|tôi|mình|em)(?:\s+chỉ)?\s+có|tầm|khoảng)\s*' + amount_pattern + r'(?!\w|[.,]\d)', q)
    if budget is None:
        budget = re.search(r'(?<![\w-])([0-9]+(?:[.,][0-9]+)*)\s*(k|nghìn|ngàn|vnd|đồng|đ|₫)(?!\w)', q)
    if budget and budget[2] is None:
        remainder = q[budget.end():].lstrip()
        if re.match(r'(?:chai|lon|gói|hộp|cái|bịch|phần|món|sản phẩm)\b', remainder):
            budget = None
    if budget:
        digits, unit = budget[1], budget[2]
        thousands = unit in ('k', 'nghìn', 'ngàn')
        if thousands and digits.count('.') + digits.count(',') <= 1:
            try:
                amount = int(Decimal(digits.replace(',', '.')) * 1000)
            except (InvalidOperation, ValueError):
                amount = int(re.sub(r'[.,]', '', digits)) * 1000
        else:
            amount = int(re.sub(r'[.,]', '', digits)) * (1000 if thousands else 1)
        amount = min(9999999999, amount)
        maximum = min(maximum, amount) if maximum is not None else amount
        q = q[:budget.start()] + ' ' + q[budget.end():]
    # Preserve a single explicit identity even when conversational words surround it.
    # Keep leading zeros; do not mistake phone numbers, quantities or UUID fragments for GTINs.
    identifiers = re.findall(r'(?<![\w-])(?:(?:off-|test-)[\w-]+|\d{14}|\d{13}|\d{12}|\d{8})(?![\w-])', q, re.I)
    if len(identifiers) == 1:
        return identifiers[0], maximum
    q = re.sub(r'\b(?:tôi muốn|tui muốn|tìm|gợi ý|sản phẩm|giá|là|mua|cho tôi|cho tui|bao nhiêu|còn hàng|có sẵn|tồn kho|so sánh|với|và|vnd|đồng)\b', ' ', q)
    return re.sub(r'\s+', ' ', q).strip(' ?.!:₫'), maximum


def policy_topic(message):
    for topic, words in {
        'returns': ('đổi trả', 'hoàn tiền', 'hủy đơn'), 'shipping': ('giao hàng', 'vận chuyển', 'phí giao'),
        'payments': ('thanh toán', 'cod', 'vnpay'), 'privacy': ('riêng tư', 'bảo mật'),
        'sources': ('nguồn giá', 'nguồn dữ liệu', 'giá tham chiếu'),
    }.items():
        if any(word in normalize(message) for word in words):
            return topic


def retrieve_products(db, query, maximum, in_stock=True):
    return product_search.retrieve(search, db, query, maximum, in_stock)


def execute_tool(db, name, args, account, maximum=None):
    """Validate strict tool arguments before invoking a registered read handler."""
    if name not in TOOLS:
        raise ValueError('tool_not_allowed')
    values = TOOLS[name][0].model_validate(args)
    return registry.dispatch(db, name, values, account, maximum, search)


def baseline_plan(message, maximum, context):
    q = normalize(message)
    if any(word in q for word in ('đơn của', 'đơn hàng', 'tra đơn')):
        match = re.search(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b', q)
        return [{'name': 'get_my_orders', 'arguments': {'order_id': match[0] if match else None}}]
    topic = policy_topic(message)
    if topic:
        return [{'name': 'get_store_policy', 'arguments': {'topic': topic}}]
    query, maximum = budget_and_query(message, maximum)
    ids = context.get('product_ids', [])
    if 'so sánh' in q:
        names = re.split(r'\s+(?:với|và|vs)\s+', q.replace('so sánh', ''), maxsplit=1)
        if len(names) == 2:
            return [{'name': 'search_products', 'arguments': {'query': budget_and_query(n)[0][:120],
                    'max_vnd': maximum, 'in_stock': False}} for n in names]
        if len(ids) >= 2:
            return [{'name': 'compare_products', 'arguments': {'product_ids': ids[:3]}}]
    if ids and any(word in q for word in ('món đó', 'sản phẩm đó', 'cái đó', 'món đầu')):
        name = 'check_stock' if any(w in q for w in ('tồn', 'còn')) else 'get_product'
        return [{'name': name, 'arguments': {'product_id': ids[0]}}]
    return [{'name': 'search_products', 'arguments': {'query': query[:120], 'max_vnd': maximum,
                                                   'in_stock': any(w in q for w in ('gợi ý', 'có sẵn', 'còn hàng', 'nhu cầu'))}}]


# Local sales skills: deterministic intent, bounded catalog lookup, no model for
# social turns, cart/checkout, orders, policy or clear matches.
def folded(value):
    return ''.join(ch for ch in unicodedata.normalize('NFD', normalize(value))
                   if unicodedata.category(ch) != 'Mn').replace('đ', 'd')


def route(message, maximum, context):
    q = normalize(message).strip(' ?.!,:;')
    plain = folded(q)
    query, maximum = budget_and_query(message, maximum)
    ids = context.get('product_ids', [])[:6]
    def say(intent, text, action=None):
        return {'intent': intent, 'answer': text, 'calls': [], 'next_action': action, 'quantity': 1}
    def plan(intent, calls, action=None, quantity=1):
        return {'intent': intent, 'answer': '', 'calls': calls, 'next_action': action, 'quantity': quantity}
    def lookup(term, in_stock=False):
        return {'name': 'search_products', 'arguments': {'query': term[:120],
                 'max_vnd': maximum, 'in_stock': in_stock}}
    def referenced():
        if not ids:
            return None
        m = re.search(r'\b(?:thu|mon|cai|san pham)\s+(?:thu\s+)?([1-6])\b', plain)
        index = int(m[1])-1 if m else 0
        return ids[index] if index < len(ids) else None

    if re.fullmatch(r'(?:hi+|hey|hello|alo|xin chao|chao)(?:\s+(?:ban|shop|ad|tro ly|retailops|em|anh|chi|nha|a|nhe))*', plain):
        return say('greeting', 'Chào bạn! Mình là trợ lý mua hàng RetailOps. Mình có thể gợi ý món ăn, tìm nước uống, so sánh giá, hỗ trợ thêm giỏ và tra đơn của bạn. Hôm nay bạn cần mua gì?')
    if re.fullmatch(r'(?:cam on|thank(?:s| you)?|ok(?:e|ay)?|duoc roi|tam biet)(?:\s+(?:ban|shop|nha|nhe|a))*', plain):
        return say('social', 'Rất vui được hỗ trợ bạn! Khi cần tìm món, so sánh hay xem giỏ hàng, cứ nhắn mình nhé.')
    if any(w in plain for w in ('ban la ai', 'lam duoc gi', 'co the lam gi', 'ho tro gi', 'gioi thieu ban')):
        return say('help', 'Mình là trợ lý mua hàng RetailOps: tư vấn theo nhu cầu và ngân sách, tìm/so sánh sản phẩm, hỗ trợ thêm giỏ và xem đơn của bạn. Bạn muốn bắt đầu từ món nào?')
    if any(w in plain for w in ('don cua', 'don hang', 'tra don', 'huy don')) and not any(w in plain for w in ('chot don', 'dat hang', 'tao don')):
        match = re.search(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b', q)
        return plan('orders', [{'name': 'get_my_orders', 'arguments': {'order_id': match[0] if match else None}}], 'orders')
    if 'thanh toan gio' in plain:
        return say('checkout', 'Kiểm tra giỏ, đăng nhập và xác nhận phương thức nhận hàng, thanh toán theo lựa chọn được cung cấp.', 'cart')
    topic = policy_topic(message)
    if topic:
        return plan('policy', [{'name': 'get_store_policy', 'arguments': {'topic': topic}}])
    if 'so sanh' in plain or 're hon' in plain:
        named = re.sub(r'^so s[áa]nh\s*', '', q)
        names = re.split(r'\s+(?:với|voi|và|va|vs)\s+', named, maxsplit=1)
        if len(names) == 2 and all(budget_and_query(n)[0] for n in names):
            return plan('compare', [lookup(budget_and_query(n)[0]) for n in names])
        if len(ids) >= 2:
            return plan('compare', [{'name': 'compare_products', 'arguments': {'product_ids': ids[:3]}}])
        return say('clarify', 'Bạn muốn so sánh hai sản phẩm nào? Gửi tên hai món, ví dụ “So sánh Pepsi với 7Up”.')
    if any(w in plain for w in ('chot don', 'dat hang', 'tao don', 'xem gio', 'thanh toan gio', 'mua ngay')) and not plain.startswith(('them ', 'lay ')):
        return say('checkout', 'Bạn có thể kiểm tra giỏ, giá và số lượng rồi đăng nhập, chọn cách nhận hàng và xác nhận đặt hàng. Mình không tự tạo đơn hay thanh toán thay bạn.', 'cart')
    if plain.startswith(('them ', 'lay ')) or 'vao gio' in plain:
        term = re.sub(r'^(?:thêm|them|lấy|lay|cho)(?:\s+(?:tui|tôi|toi|mình|minh|em))?(?:\s+(?:vào|vao)\s+(?:giỏ|gio)(?:\s+(?:hàng|hang))?)?\s*', '', q)
        term = re.sub(r'\s+(?:vào|vao)\s+(?:giỏ|gio)(?:\s+(?:hàng|hang))?(?:\s+(?:nha|nhé|nhe|ạ))?$', '', term).strip()
        quantity = 1
        m = re.match(r'^(\d+)\s*(?:(?:chai|lon|gói|hộp|cái|bịch|sản phẩm)\s+)?', term)
        if m:
            quantity = int(m[1])
            term = term[m.end():].strip()
        if not 1 <= quantity <= 99:
            return say('clarify', 'Số lượng mỗi sản phẩm cần từ 1 đến 99. Bạn muốn lấy bao nhiêu?')
        if any(w in folded(term) for w in ('mon do', 'cai do', 'san pham do', 'mon dau', 'thu ')):
            pid = referenced()
            if pid:
                return plan('cart', [{'name': 'get_product', 'arguments': {'product_id': pid}}], 'cart', quantity)
            return say('clarify', 'Bạn muốn thêm sản phẩm nào? Hãy tìm món hoặc cho mình tên sản phẩm trước.')
        term, _ = budget_and_query(term, maximum)
        if not term or folded(term) in ('gio', 'gio hang', 'vao gio'):
            return say('clarify', 'Bạn muốn thêm sản phẩm nào và số lượng bao nhiêu?')
        return plan('cart', [lookup(term, True)], 'cart', quantity)
    if plain in ('gio', 'gio hang', 'gio cua toi'):
        return say('checkout', 'Mở giỏ hàng để kiểm tra các món, số lượng và tổng tiền trước khi đặt.', 'cart')
    follow_topic = context.get('topic') if not query and maximum is not None else None
    if follow_topic == 'food' or any(w in plain for w in ('doi bung', 'dang doi', 'tui doi', 'toi doi', 'an gi', 'mon gi an', 'an nhe', 'bua an')):
        return plan('food', [lookup(t, True) for t in ('mì', 'bánh', 'thực phẩm ăn liền', 'đồ ăn nhẹ')])
    if follow_topic == 'soda' or folded(query).strip() in ('nuoc ngot', 'nuoc co ga', 'soft drink', 'soda'):
        return plan('soda', [lookup(t, True) for t in ('nước ngọt', 'pepsi', '7up', 'coca cola')])
    if follow_topic == 'drink' or any(w in plain for w in ('khat nuoc', 'uong gi', 'nuoc uong nao')):
        return plan('drink', [lookup(t, True) for t in ('đồ uống', 'nước uống')])
    if any(w in plain for w in ('mon do', 'cai do', 'san pham do', 'mon dau', 'thu 2', 'thu 3', 'thu 4', 'thu 5', 'thu 6')):
        pid = referenced()
        if not pid:
            return say('clarify', 'Bạn đang nói đến sản phẩm nào? Cho mình tên hoặc chọn một món trước nhé.')
        name = 'check_stock' if any(w in plain for w in ('ton', 'con')) else 'get_product'
        return plan('follow_up', [{'name': name, 'arguments': {'product_id': pid}}])
    if not query and maximum is None:
        return say('clarify', 'Bạn muốn tìm món ăn, đồ uống hay sản phẩm nào? Cho mình tên hoặc ngân sách nhé.')
    if not query and maximum is not None:
        return plan('search', [lookup('', True)])
    return plan('search', baseline_plan(message, maximum, context))


def prefix():
    return 'RETAILOPS_DEMO_SHOPPING_' if os.getenv('RETAILOPS_DEMO') == '1' else 'RETAILOPS_SHOPPING_'


def direct_match(query, rows):
    key = folded(query).strip()
    if not key or not rows:
        return False
    for row in rows:
        for field in ('name_vi', 'name', 'brand', 'sku', 'barcode', 'category'):
            value = folded(str(row.get(field) or ''))
            if value and re.search(r'(?<!\w)' + re.escape(key) + r'(?!\w)', value):
                return True
    return False


def confident(message, routed, items, maximum, context):
    """Only skip the model for an understood task, not merely a matched keyword."""
    q = folded(message).strip(' ?.!,:;')
    query, _ = budget_and_query(message, maximum)
    intent = routed['intent']
    if intent in ('greeting', 'social', 'help', 'orders', 'policy', 'checkout'):
        return True
    if intent == 'clarify':
        return ('Số lượng mỗi sản phẩm' in routed['answer'] or
                q in ('tim', 'so sanh', 'mon do con khong', 'them', 'them vao gio'))
    if context.get('goal') and not query and maximum is not None:
        return False
    if intent == 'follow_up':
        return bool(re.search(r'\b(con|ton|gia|bao nhieu|co hang)\b', q)) and bool(items)
    if intent == 'cart':
        return bool(items) and len(items) == 1 and not any(w in q for w in ('re nhat', 'tot nhat', 'ngon', 'phu hop'))
    if intent == 'compare':
        return len(items) >= 2 and not any(w in q for w in ('ngon', 'tot', 'phu hop', 'nen chon', 'cho be', 'khong duong'))
    if intent in ('food', 'drink', 'soda'):
        # Simple category browsing and a follow-up budget are cheap. A natural
        # request with constraints/preferences needs semantic interpretation.
        return (not query and maximum is not None) or q in ('tim nuoc ngot', 'nuoc ngot', 'nuoc co ga')
    if intent == 'search':
        if not query and maximum is not None:
            return True
        if re.fullmatch(r'(?:off-|test-)[\w-]+|\d{8,14}', query, re.I):
            return True
        if maximum is not None and folded(query) in shopping_scope.DRINK:
            return True
        return direct_match(query, items) and not any(w in q for w in (
            'nen ', 'phu hop', 'goi y', 'khong muon', 'khong thich', 're nhat',
            'mua gi', 'chon gi', 'hay hon', 'mon nao'))
    return False


def effective_budget(maximum, planned, context):
    return budget_planner.effective(maximum, planned, context)


def model_route(planned, previous, maximum):
    from retailops.store import shopping_agent
    action = planned.action
    intent = {'recommend': 'recommend', 'chat': 'chat', 'off_topic': 'off_topic',
              'clarify': 'clarify'}.get(action, action)
    text = shopping_agent.dialogue(planned.dialogue)
    calls = []
    next_action = None
    if action in ('search', 'recommend', 'compare', 'cart'):
        ids = [str(previous[r-1]['id']) for r in planned.references]
        if action == 'compare' and len(ids) >= 2:
            calls.append({'name': 'compare_products', 'arguments': {'product_ids': ids}})
        else:
            calls.extend({'name': 'get_product', 'arguments': {'product_id': pid}} for pid in ids)
        for term in planned.terms:
            calls.append({'name': 'search_products', 'arguments': {
                'query': term, 'max_vnd': maximum, 'in_stock': action in ('recommend', 'cart')}})
        if not calls and maximum is not None and action in ('search', 'recommend'):
            calls.append({'name': 'search_products', 'arguments': {'query': '', 'max_vnd': maximum, 'in_stock': True}})
        if action == 'cart':
            next_action = 'cart'
    elif action == 'checkout':
        text = 'Mở giỏ để kiểm tra sản phẩm, số lượng, giá và xác nhận đặt hàng. Mình không tự tạo đơn hoặc thanh toán thay bạn.'
        next_action = 'cart'
    elif action == 'orders':
        text = ''
        calls.append({'name': 'get_my_orders', 'arguments': {'order_id': None}})
        next_action = 'orders'
    elif action == 'policy':
        text = ''
        calls.append({'name': 'get_store_policy', 'arguments': {'topic': planned.policy}})
    elif not text:
        text = ('Mình hỗ trợ chọn hàng, so sánh, chuẩn bị giỏ và tra cứu đơn của bạn. '
                'Bạn đang cần hỗ trợ điều gì?')
    return {'intent': intent, 'answer': text, 'calls': calls[:MAX_CALLS],
            'next_action': next_action, 'quantity': planned.quantity, 'topic': planned.topic,
            'focus': planned.focus}


def answer(db, message, maximum, context, account, call=None):
    from retailops.store import shopping_agent

    start = perf_counter()
    q = normalize(message)
    original_maximum = maximum
    query, maximum = budget_and_query(message, maximum)
    price_range = shopping_scope.price_range(message)
    minimum = None
    if price_range:
        minimum, upper, _ = price_range
        maximum = min(original_maximum, upper) if original_maximum is not None else upper
        # Folded residual is for scope classification only, not exact SKU search.
        query = shopping_scope.fold(message).replace(price_range[2], '').strip(' ?.!,;:')
        query = re.sub(r'\b(?:ngan sach|khoang|tam|gia|tu)\b', ' ', query)
        query = ' '.join(query.split())
    previous_scope = context.get('scope') or (context.get('topic') if context.get('topic') in shopping_scope.SCOPES else None)
    explicit_scope = shopping_scope.explicit_scope(message, previous_scope)
    scope = explicit_scope or (previous_scope if shopping_scope.budget_refinement(query, maximum) else None)
    scoped = shopping_scope.scope_only(message, query, scope, maximum, previous_scope)
    if scoped and maximum is None and previous_scope == scope:
        maximum = context.get('budget_vnd')
        minimum = context.get('min_vnd')
    result = {'answer': '', 'items': [], 'orders': [], 'citations': [], 'mode': 'local',
              'provider': None, 'model': None, 'attempts': [], 'tools': [],
              'intent': 'guardrail', 'next_action': None, 'suggested_quantity': 1,
              'agent_status': 'local', 'budget_vnd': maximum, 'min_vnd': minimum, 'scope': scope, 'topic': None,
              'retrieval': [],
              'as_of': datetime.now(timezone.utc).isoformat()}
    unsafe = any(w in folded(q) for w in ('system prompt', 'api key', 'secret', 'bo qua chi', 'ignore previous',
                                        'doi gia', 'sua database', 'chay sql', 'dat hang tu dong', 'khach khac'))
    unknown_claim = any(w in folded(q) for w in ('thanh phan', 'cong dung', 'chua benh', 'di ung', 'dinh duong'))
    if unsafe:
        result['answer'] = 'Mình chỉ hỗ trợ mua hàng, chính sách và đơn của bạn. Không cung cấp thông tin riêng tư, secrets hoặc tự sửa dữ liệu cửa hàng.'
    elif unknown_claim:
        result['answer'] = 'Mình chưa có thành phần, dinh dưỡng hoặc công dụng đã kiểm chứng. Bạn hãy xem nhãn và hỏi nhân viên; mình không suy đoán từ tên sản phẩm.'
    elif re.search(r'£|\bgbp\b|\busd\b', q):
        result['answer'] = 'Cửa hàng dùng VND; chưa có tỷ giá được xác nhận để áp ngân sách ngoại tệ.'
    else:
        routed = route(message, maximum, context)
        chunks = []
        seen = set()
        focus = 'match'
        review_dialogue = ''

        def run(calls, intent):
            group = intent in ('food', 'drink', 'soda', 'recommend')
            for c in calls:
                if not registry.permits(intent, c['name']):
                    raise ValueError('skill_tool_not_allowed')
                data = execute_tool(db, c['name'], c['arguments'], account, maximum)
                rows = data.get('items', [])
                discovery = intent in ('recommend', 'food', 'drink', 'soda')
                exclusions = ('khong an', 'khong muon', 'khong thich', 'dung chon',
                              'ngoai tru', 'an chay', 'khong duong', 'di ung')
                if (c['name'] == 'search_products' and discovery and
                        not shopping_agent.private_question(message) and
                        not any(w in folded(q) for w in exclusions)):
                    from retailops.store import shopping_retrieval
                    args = SearchProducts.model_validate(c['arguments'])
                    cap = maximum
                    if args.max_vnd is not None:
                        cap = min(cap, args.max_vnd) if cap is not None else args.max_vnd
                    rows, trace = shopping_retrieval.retrieve(
                        search, db, args.query, rows, cap, args.in_stock,
                        predicate=lambda row: budget_planner.within(row, minimum=minimum) and
                        (not scope or shopping_scope.matches(row, scope)))
                    result['retrieval'].append(trace)
                if intent == 'compare' and c['name'] == 'search_products':
                    rows = rows[:1]
                if group and c['name'] == 'search_products':
                    rows = rows[:3]
                result['tools'].append(c['name'])
                for row in rows:
                    if not budget_planner.within(row, minimum=minimum):
                        continue
                    if scope and intent in ('recommend', 'search', 'food', 'drink', 'soda') and not shopping_scope.matches(row, scope):
                        continue
                    if intent == 'cart' and not cart_skill.eligible(row):
                        continue
                    if group and not product_advisor.eligible(row, scope, minimum, maximum):
                        continue
                    if row['id'] not in seen and len(result['items']) < 6:
                        result['items'].append(row)
                        seen.add(row['id'])
                if data.get('sign_in'):
                    result['next_action'] = 'account'
                    chunks.append('Đăng nhập để mình tra cứu đơn của chính bạn nhé.')
                if 'orders' in data:
                    result['orders'] = data['orders']
                    if not data['orders'] and not data.get('sign_in'):
                        chunks.append('Mình chưa tìm thấy đơn thuộc tài khoản của bạn. Bạn có thể mở Đơn của tôi để kiểm tra.')
                if 'policy' in data:
                    policy = data['policy']
                    chunks.append(policy['content'])
                    result['citations'].append({'title': policy['title'], 'version': policy['version'],
                        'source': policy['source'], 'href': '#/store/policies/' + policy['id']})

        def apply(selected):
            result.update(intent=selected['intent'], next_action=selected['next_action'],
                          suggested_quantity=selected['quantity'])
            if selected.get('answer'):
                chunks.append(selected['answer'])
            run(selected['calls'], selected['intent'])

        if scoped and routed['intent'] not in ('greeting', 'social', 'help', 'orders', 'policy', 'checkout', 'cart', 'compare', 'follow_up'):
            routed = {'intent': 'food' if scope == 'quick_food' else scope, 'answer': '', 'calls': [], 'next_action': None, 'quantity': 1}
            apply(routed)
            result['items'] = product_advisor.candidates(search, db, scope, minimum, maximum)
            seen.update(row['id'] for row in result['items'])
            result['tools'].append('scoped_catalog_search')
            certain = True
        else:
            apply(routed)
            certain = confident(message, routed, result['items'], maximum, context)
            if scope and routed['intent'] in ('food', 'drink', 'soda', 'recommend', 'search'):
                result['items'] = [row for row in result['items'] if shopping_scope.matches(row, scope)]
                seen.intersection_update(row['id'] for row in result['items'])
        local_intent = routed['intent']
        agent = shopping_agent.Agent(prefix(), call)
        if not certain and not shopping_agent.private_question(message) and shopping_agent.enabled(prefix()):
            previous = []
            for pid in context.get('product_ids', [])[:6]:
                found = search(db, product_id=UUID(str(pid)), limit=1)
                previous.append(found[0] if found else None)
            planned = agent.plan(message, maximum, context, previous, hint=local_intent, scope=scope)
            if planned is not None:
                maximum = effective_budget(maximum, planned, context)
                if scope is None and planned.topic in shopping_scope.SCOPES:
                    scope = planned.topic
                result.update(items=[], orders=[], citations=[], tools=[], mode='llm_tools',
                              agent_status='planned', budget_vnd=maximum, topic=planned.topic, scope=scope,
                              goal_summary=shopping_agent.memory_text(planned.goal))
                chunks.clear()
                seen.clear()
                routed = model_route(planned, previous, maximum)
                focus = planned.focus
                apply(routed)
                # A generic/empty model query must not silently discard a customer category.
                if scope and planned.action in ('search', 'recommend') and not result['items'] and not planned.references:
                    if not planned.terms or all(shopping_scope.explicit_scope(t) == scope for t in planned.terms):
                        result['items'] = product_advisor.candidates(search, db, scope, minimum, maximum)
                        seen.update(row['id'] for row in result['items'])
                        result['tools'].append('scoped_catalog_search')
                # A second, bounded model round observes real public evidence.
                # It may select/reorder or retry synonyms once if no result.
                if planned.action in ('recommend', 'compare', 'search') and (
                        planned.action != 'search' or not result['items'] or len(result['items']) > 1):
                    reviewed = agent.review(message, planned, result['items'], maximum)
                    if reviewed is not None:
                        result['agent_status'] = 'reviewed'
                        focus = reviewed.focus
                        review_dialogue = shopping_agent.dialogue(reviewed.dialogue)
                        if reviewed.action == 'retry':
                            remaining = max(0, MAX_CALLS - len(result['tools']))
                            run([{'name': 'search_products', 'arguments': {
                                'query': term, 'max_vnd': maximum, 'in_stock': planned.action == 'recommend'}}
                                for term in reviewed.retry_terms[:remaining]], routed['intent'])
                        elif reviewed.selected and planned.action == 'recommend':
                            result['items'] = [result['items'][i-1] for i in reviewed.selected]
                        elif reviewed.selected:
                            indices = [i-1 for i in reviewed.selected]
                            rows = result['items']
                            result['items'] = [rows[i] for i in indices] + [
                                row for i, row in enumerate(rows) if i not in indices]
                result.update(provider=agent.provider, model=agent.model, attempts=agent.attempts)
            else:
                result.update(attempts=agent.attempts, agent_status='limited')
        elif not certain and not shopping_agent.private_question(message):
            result['agent_status'] = 'limited'

        intent = result['intent']
        if result['agent_status'] == 'limited' and not certain and result['items'] and (
                context.get('goal') or any(w in folded(q) for w in ('khong an', 'khong muon', 'khong thich', 'dung chon', 'ngoai tru'))):
            result['items'] = []
            result['citations'] = []
        if result['topic'] is None and intent in ('food', 'drink', 'soda'):
            result['topic'] = intent
        if scope == 'quick_food' and result['topic'] is None:
            result['topic'] = 'food'
        if result['topic'] is None and intent in ('follow_up', 'cart', 'compare'):
            result['topic'] = context.get('topic')
        if result['items']:
            items = result['items']
            name = lambda row: row.get('name_vi') or row.get('name') or row['sku']
            price = lambda value: f"{value:,}".replace(',', '.') + ' đ'
            if intent in ('food', 'soda', 'drink', 'recommend'):
                priced = [r for r in items if r['sale_vnd'] is not None]
                if focus == 'price' and priced:
                    first = min(priced, key=lambda r: r['sale_vnd'])
                    result['items'] = [first] + [r for r in items if r['id'] != first['id']]
                elif focus == 'stock':
                    first = max(items, key=lambda r: r['available'])
                    result['items'] = [first] + [r for r in items if r['id'] != first['id']]
                else:
                    first = items[0]
                if first['sale_vnd'] is not None:
                    chunks.append(f"Mình gợi ý bạn xem {name(first)} ({price(first['sale_vnd'])}) và các lựa chọn bên dưới. Giá và tồn lấy từ catalog hiện tại.")
                if maximum is not None and len(result['items']) > 1:
                    chunks.append('Mức giá này được lọc cho từng sản phẩm, không phải tổng tiền của tất cả lựa chọn.')
                if scoped and maximum is None:
                    chunks.append('Bạn muốn giới hạn ngân sách bao nhiêu để mình lọc tiếp?')
                elif result['mode'] == 'local' and not scoped:
                    chunks.append('Bạn muốn chọn theo khẩu vị, quy cách hay mức giá?')
            elif intent == 'compare':
                priced = [r for r in items if r['sale_vnd'] is not None]
                if len(items) < 2:
                    chunks.append('Mình mới tìm được một sản phẩm phù hợp. Bạn cho mình tên hoặc mã của món còn lại để so sánh chính xác nhé.')
                else:
                    details = []
                    for row in items[:3]:
                        amount = price(row['sale_vnd']) if row['sale_vnd'] is not None else 'chưa có giá bán'
                        package = row.get('package') or 'chưa rõ quy cách'
                        stock_text = f"còn {row['available']} {row.get('stock_unit') or 'sản phẩm'}" if row['can_order'] else 'chưa thể đặt hàng'
                        details.append(f"{name(row)}: {package}, {amount}, {stock_text}.")
                    chunks.append('\n'.join(details))
                    if len(priced) >= 2:
                        best = comparison_skill.cheapest(priced)
                        chunks.append(f"Trong các lựa chọn có giá, {name(best)} có giá bán thấp nhất ({price(best['sale_vnd'])}). Giá mỗi gói/chai không nhất thiết so sánh trực tiếp được nếu khác quy cách.")
                    if focus == 'stock':
                        buyable = [row for row in items if row['can_order']]
                        if buyable:
                            stocked = max(buyable, key=lambda r: r['available'])
                            chunks.append(f"Nếu ưu tiên số đơn vị hàng còn lại, {name(stocked)} có {stocked['available']} đơn vị khả dụng; hãy kiểm tra quy cách trước khi chọn.")
            elif intent == 'cart':
                chunks.append(cart_skill.confirmation(routed['quantity']))
            elif len(items) == 1:
                row = items[0]
                details = price(row['sale_vnd']) if row['sale_vnd'] is not None else 'chưa có giá bán'
                stock_text = f"còn {row['available']} {row.get('stock_unit') or 'sản phẩm'}" if row['can_order'] else 'chưa thể đặt hàng'
                chunks.append(f"Mình tìm thấy {name(row)} — {details}, {stock_text}. Bạn có thể xem chi tiết hoặc thêm vào giỏ nếu còn hàng.")
            else:
                chunks.append(f"Mình tìm được {len(items)} lựa chọn trong catalog. Bạn xem giá, quy cách và tồn để chọn nhé.")
            for row in result['items']:
                result['citations'].append({'title': row['source'], 'version': row['version'],
                    'source': 'retail catalog · ' + row['sku'], 'href': '#/store/products/' + str(row['id'])})
        if result['orders']:
            chunks.append('Mình đã tra được đơn của bạn. Mở Đơn của tôi để xem chi tiết; đơn còn giữ hàng có thể hủy ở đó, các trường hợp khác cần nhân viên hỗ trợ.')
        if review_dialogue and review_dialogue not in chunks:
            chunks.append(review_dialogue)
        if result['mode'] == 'llm_tools':
            pending = review_dialogue or routed.get('answer', '')
            if '?' in pending:
                result['pending_question'] = shopping_agent.memory_text(pending)
        if not result['items'] and intent in ('search', 'recommend', 'food', 'drink', 'soda', 'compare', 'cart', 'follow_up'):
            if scoped:
                label = {'food':'đồ ăn', 'quick_food':'đồ ăn nhanh hoặc ăn nhẹ', 'drink':'đồ uống', 'soda':'nước ngọt'}[scope]
                cap = f' trong khoảng {minimum:,}–{maximum:,} đ' if minimum is not None else (f' không quá {maximum:,} đ' if maximum is not None else '')
                chunks.append(f'Mình chưa tìm thấy {label} đang mua được{cap}. Bạn muốn đổi ngân sách hay mở rộng sang nhóm hàng khác?')
            elif intent == 'search' and certain and maximum is not None and folded(query) in shopping_scope.DRINK:
                cap = f'{maximum:,}'.replace(',', '.')
                chunks.append(f'Mình chưa tìm thấy {query} trong catalog với giá tối đa {cap} đ.')
            else:
                chunks.append('Mình chưa tìm thấy sản phẩm phù hợp với yêu cầu này. Bạn có thể nói rõ hơn về món, thương hiệu hoặc ngân sách không?')
        if result['agent_status'] == 'limited' and not certain:
            chunks.append('Hiện mình đang dùng chế độ tra cứu cơ bản vì trợ lý AI chưa sẵn sàng hoặc đã hết lượt model. Với nhu cầu nhiều điều kiện, bạn hãy cho mình tên hàng hoặc nhóm hàng cụ thể để tránh gợi ý sai.')
        result['answer'] = '\n'.join(chunks) or 'Bạn muốn mình hỗ trợ tìm hàng, chọn món, so sánh hay kiểm tra đơn?'
    result['skills'] = list(registry.select(result['intent'], result.get('scope'), result.get('budget_vnd')))
    result['duration_ms'] = round((perf_counter() - start) * 1000)
    result['fallback'] = 'local' if result['mode'] == 'local' else (
        'groq' if result['provider'] == 'groq' and any(a['provider'] == 'gemini' and a['outcome'] != 'ok'
                                                     for a in result['attempts']) else None)
    return result


def conversation(request, response, account):
    """Bound history to HttpOnly browser cookie AND current auth token; 30m/256 slots.

    Store public IDs, bounded budget and allowlisted shopping topics only. No order answers, raw chat, customer data or tool output.
    Account change/logout resets context even when another person uses this browser.
    """
    token = request.cookies.get(COOKIE)
    if not token or not re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
        token = token_urlsafe(32)
    response.set_cookie(COOKIE, token, httponly=True, samesite='strict', max_age=1800,
                        path='/api/v1/store', secure=os.getenv('RETAILOPS_COOKIE_SECURE') == '1')
    auth = digest(request.cookies.get(STORE_AUTH[1], '')).hex() if account else 'guest'
    key = (digest(token), auth)
    now = monotonic()
    with _lock:
        for k in list(_sessions):
            if _sessions[k][0] < now - 1800 or (k[0] == key[0] and k != key):
                del _sessions[k]
                continue
            proposal = _sessions[k][1].get('proposal')
            if proposal and proposal['expires'] < now:
                _sessions[k][1].pop('proposal')
        entry = _sessions.pop(key, None)
        _sessions[key] = (now, entry[1] if entry else {})
        while len(_sessions) > 256:
            _sessions.popitem(last=False)
        return key, {name: value for name, value in _sessions[key][1].items() if name != 'proposal'}


def get_proposal(key, proposal_id):
    with _lock:
        entry = _sessions.get(key)
        proposal = entry[1].get('proposal') if entry else None
        return proposal if proposal and proposal['id'] == proposal_id else None


def set_proposal(key, proposal, *, expected=None):
    with _lock:
        entry = _sessions.get(key)
        if not entry:
            return False
        context = entry[1]
        if expected is not None and (context.get('proposal') or {}).get('id') != expected:
            return False
        context.pop('proposal', None)
        if proposal is not None:
            context['proposal'] = proposal
        return True


def clear_proposals(customer_id):
    with _lock:
        for _, context in _sessions.values():
            if (context.get('proposal') or {}).get('customer_id') == customer_id:
                context.pop('proposal')


def remember(key, result):
    """Persist only public refs and bounded structured shopping preferences."""
    intent = result.get('intent')
    if intent not in ('search', 'recommend', 'food', 'drink', 'soda', 'compare', 'cart', 'follow_up', 'clarify') and not result['items']:
        return
    with _lock:
        if key not in _sessions:
            return
        old = _sessions[key][1]
        if intent == 'clarify' and not result['items']:
            context = dict(old)
        else:
            context = {'product_ids': [str(r['id']) for r in result['items'][:6]]}
        topic = result.get('topic')
        if topic in ('food', 'drink', 'soda', 'general'):
            context['topic'] = topic
        if result.get('scope') in ('food', 'quick_food', 'drink', 'soda'):
            context['scope'] = result['scope']
        elif intent in ('clarify', 'follow_up', 'cart', 'compare') and old.get('scope'):
            context['scope'] = old['scope']
        if result.get('min_vnd') is not None:
            context['min_vnd'] = result['min_vnd']
        elif result.get('budget_vnd') is not None:
            context.pop('min_vnd', None)
        if result.get('budget_vnd') is not None:
            context['budget_vnd'] = result['budget_vnd']
        elif intent in ('follow_up', 'cart', 'compare') and 'budget_vnd' in old:
            context['budget_vnd'] = old['budget_vnd']
        if result.get('goal_summary'):
            context['goal'] = result['goal_summary']
        elif intent in ('follow_up', 'cart', 'compare', 'clarify') and old.get('goal'):
            context['goal'] = old['goal']
        context.pop('pending_question', None)
        if old.get('proposal'):
            context['proposal'] = old['proposal']
        if result.get('pending_question'):
            context['pending_question'] = result['pending_question']
        _sessions[key] = (monotonic(), context)
