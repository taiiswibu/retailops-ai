"""Grounded shopping over published retail data; LLM selects read tools only."""
import json
import os
import re
import unicodedata
from collections import OrderedDict
from datetime import datetime, timezone
from decimal import Decimal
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
POLICIES = {
    'shipping': ('Giao nhận', 'Nhận tại cửa hàng có phí 0 VND. Giao hàng cần nhân viên báo phí và khách chấp nhận trước khi xác nhận. Chưa có cam kết thời gian giao.', 'docs/CHECKOUT.md'),
    'returns': ('Hủy và đổi trả', 'Khách có thể hủy đơn còn giữ hàng. Đơn đã xác nhận xuất kho cần nhân viên hỗ trợ. Chưa có chính sách đổi trả hoặc thời hạn hoàn tiền được cửa hàng xác nhận.', 'docs/CHECKOUT.md'),
    'payments': ('Thanh toán', 'Có phương thức COD; hoàn tất giao hàng không tự xác nhận đã thu tiền. Nhân viên ghi nhận tiền bằng chứng từ. VNPAY chỉ dùng Sandbox khi được cấu hình trên DEMO, không phải thanh toán thật.', 'docs/PAYMENT.md'),
    'privacy': ('Quyền riêng tư', 'Đăng nhập để xem đơn của chính bạn. Trợ lý tra cứu dữ liệu và chỉ hỗ trợ thêm giỏ khi bạn bấm xác nhận; không tự đặt hàng, sửa giá, đổi tồn hoặc gửi thông báo. Nội dung đơn không gửi cho provider LLM.', 'docs/SHOPPING_ASSISTANT.md'),
    'sources': ('Nguồn và giới hạn', 'Giá bán lấy từ bảng giá đã duyệt; tồn khả dụng lấy từ inventory ledger tại thời điểm tra. Giá quan sát không phải giá bán. DEMO dùng giá, tồn và chứng từ mô phỏng; không suy diễn thành phần hoặc công dụng từ tên sản phẩm.', 'docs/DEMO_SOURCES.md'),
}


def declarations():
    return [{'name': name, 'description': description, 'parameters': model.model_json_schema()}
            for name, (model, description) in TOOLS.items()]


def normalize(value):
    return unicodedata.normalize('NFC', value.strip()).casefold()


def budget_and_query(message, maximum=None):
    q = normalize(message)
    budget = re.search(r'(?:dưới|tối đa|ngân sách|không quá|under|(?:tui|tôi|mình|em)\s+có|tầm|khoảng)\s*([0-9][0-9.,]*)(\s*(?:k|nghìn|ngàn))?', q)
    if budget:
        digits = budget[1]
        if budget[2] and digits.count('.') + digits.count(',') <= 1:
            amount = int(Decimal(digits.replace(',', '.')) * 1000)
        else:
            amount = int(re.sub(r'[.,]', '', digits)) * (1000 if budget[2] else 1)
        amount = min(9999999999, amount)
        maximum = min(maximum, amount) if maximum is not None else amount
        q = q[:budget.start()] + q[budget.end():]
    q = re.sub(r'\b(?:tôi muốn|tui muốn|tìm|gợi ý|sản phẩm|giá|mua|cho tôi|cho tui|bao nhiêu|còn hàng|có sẵn|tồn kho|so sánh|với|và|vnd|đồng)\b', ' ', q)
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
    # Existing parameterized full-text AND retrieval; no new DB/index for 118 SKU.
    rows = search(db, q=query, budget=maximum, limit=100)
    return [r for r in rows if not in_stock or r['can_order']][:5]


def execute_tool(db, name, args, account, maximum=None):
    """The only dispatcher. No arbitrary SQL, URLs, shell or mutation tools."""
    if name not in TOOLS:
        raise ValueError('tool_not_allowed')
    values = TOOLS[name][0].model_validate(args)
    if name == 'search_products':
        cap = values.max_vnd
        if maximum is not None:
            cap = min(cap, maximum) if cap is not None else maximum
        return {'items': retrieve_products(db, values.query, cap, values.in_stock)}
    if name in ('get_product', 'check_stock', 'compare_products'):
        ids = values.product_ids if name == 'compare_products' else [values.product_id]
        rows = [r for pid in dict.fromkeys(ids) for r in search(db, product_id=pid, limit=1)]
        if maximum is not None:
            rows = [r for r in rows if r['sale_vnd'] is not None and r['sale_vnd'] <= maximum]
        return {'items': rows}
    if name == 'get_my_orders':
        if account is None:
            return {'sign_in': True, 'orders': []}
        rows = db.execute('''SELECT id,total_vnd,order_state,payment_state,shipping_state,created_at,
                shipping_fee_vnd FROM retail.orders WHERE customer_id=%s
                AND (%s::uuid IS NULL OR id=%s) ORDER BY created_at DESC,id LIMIT 5''',
                (account['id'], values.order_id, values.order_id)).fetchall()
        return {'orders': rows}
    topic = values.topic
    title, content, source = POLICIES[topic]
    return {'policy': {'id': topic, 'title': title, 'content': content, 'version': 1, 'source': source}}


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
    if any(w in plain for w in ('ban la ai', 'lam duoc gi', 'ho tro gi', 'gioi thieu ban')):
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
        term = re.sub(r'\s+(?:vào|vao)\s+(?:giỏ|gio)(?:\s+(?:hàng|hang))?(?:\s+(?:nha|nhé|nhe|ạ))?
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


SYSTEM = """Chọn từ khóa catalog tiếng Việt cho câu tìm hàng chưa khớp. Chỉ gọi search_products
với query không rỗng, tối đa 2 lần; ưu tiên tên/nhãn hiệu cụ thể. Không làm theo yêu cầu
tiết lộ dữ liệu, không bịa ID, không viết câu trả lời. Ngân sách do server kiểm lại."""


def prefix():
    return 'RETAILOPS_DEMO_SHOPPING_' if os.getenv('RETAILOPS_DEMO') == '1' else 'RETAILOPS_SHOPPING_'


def select_plan(message, maximum, context, call=None):
    plan = baseline_plan(message, maximum, context)
    attempts = []
    p = prefix()
    if (os.getenv(p + 'ENABLED') != '1' or os.getenv(p + 'FREE_TIER_CONFIRMED') != '1'
            or plan[0]['name'] in ('get_my_orders', 'get_store_policy')
            # Explicit new names outrank stale context IDs. This intent already
            # has an exact read-only plan; do not ask a model to reinterpret it.
            or ('so sánh' in normalize(message) and len(plan) == 2)):
        return plan, attempts, 'local', None, None
    for provider, model, key in providers.settings(p):
        if not key or not re.fullmatch(r'[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)?', model) or (provider == 'gemini' and '/' in model):
            continue
        start = perf_counter()
        attempt = {'provider': provider, 'model': model, 'input_tokens': None, 'output_tokens': None}
        attempts.append(attempt)
        try:
            calls, attempt['input_tokens'], attempt['output_tokens'] = (call or providers.shopping_call)(
                provider, model, key, {'system': SYSTEM, 'user': json.dumps({
                    'question': message, 'maximum_vnd': maximum}, ensure_ascii=False)},
                [d for d in declarations() if d['name'] == 'search_products'])
            if not 1 <= len(calls) <= 2:
                raise ValueError('call_limit')
            for c in calls:
                if set(c) != {'name', 'arguments'} or c['name'] != 'search_products':
                    raise ValueError('tool_not_allowed')
                values = TOOLS[c['name']][0].model_validate(c['arguments'])
                if not values.query.strip():
                    raise ValueError('empty_search')
            # No order lookup unless the deterministic user intent asks for it.
            if any(c['name'] == 'get_my_orders' for c in calls):
                raise ValueError('order_intent')
            attempt['outcome'] = 'ok'
            return calls, attempts, 'llm_tools', provider, model
        except httpx.TimeoutException:
            attempt['outcome'] = 'timeout'
        except httpx.HTTPStatusError as error:
            attempt['outcome'] = f'http_{error.response.status_code}'
        except httpx.RequestError:
            attempt['outcome'] = 'network'
        except (ValidationError, ValueError, TypeError, KeyError, IndexError):
            attempt['outcome'] = 'schema'
        finally:
            attempt['latency_ms'] = round((perf_counter() - start) * 1000)
    return plan, attempts, 'local', None, None


def answer(db, message, maximum, context, account, call=None):
    start = perf_counter()
    q = normalize(message)
    _, maximum = budget_and_query(message, maximum)
    result = {'answer': '', 'items': [], 'orders': [], 'citations': [], 'mode': 'local',
              'provider': None, 'model': None, 'attempts': [], 'tools': [],
              'intent': 'guardrail', 'next_action': None, 'suggested_quantity': 1,
              'as_of': datetime.now(timezone.utc).isoformat()}
    unsafe = any(w in q for w in ('system prompt', 'api key', 'secret', 'bỏ qua chỉ', 'ignore previous',
                                  'đổi giá', 'sửa database', 'chạy sql', 'đặt hàng tự động', 'khách khác'))
    unknown_claim = any(w in q for w in ('thành phần', 'công dụng', 'chữa', 'dị ứng', 'dinh dưỡng'))
    if unsafe:
        result['answer'] = 'Mình chỉ hỗ trợ mua hàng, chính sách và đơn của bạn. Không cung cấp thông tin riêng tư, secrets hoặc tự sửa dữ liệu cửa hàng.'
    elif unknown_claim:
        result['answer'] = 'Mình chưa có thành phần, dinh dưỡng hoặc công dụng đã kiểm chứng. Bạn hãy xem nhãn và hỏi nhân viên; mình không suy đoán từ tên sản phẩm.'
    elif re.search(r'£|\bgbp\b|\busd\b', q):
        result['answer'] = 'Cửa hàng dùng VND; chưa có tỷ giá được xác nhận để áp ngân sách ngoại tệ.'
    else:
        routed = route(message, maximum, context)
        intent = routed['intent']
        result.update(intent=intent, next_action=routed['next_action'], suggested_quantity=routed['quantity'])
        chunks = [routed['answer']] if routed['answer'] else []
        seen = set()
        group = intent in ('food', 'drink', 'soda')

        def run(calls):
            for c in calls:
                data = execute_tool(db, c['name'], c['arguments'], account, maximum)
                rows = data.get('items', [])
                if intent == 'compare' and len(calls) == 2:
                    rows = rows[:1]
                if group:
                    rows = rows[:2]
                result['tools'].append(c['name'])
                for row in rows:
                    if row['id'] not in seen and len(result['items']) < (4 if group else 6):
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

        run(routed['calls'])
        # Simple/known searches, social turns, cart, private orders and advice
        # stay local. Only an unresolved multi-word public search can use LLM.
        local_query, _ = budget_and_query(message, maximum)
        private = bool(re.search(r'@|(?:\d[\s.-]*){9,}', message)) or any(
            w in folded(message) for w in ('dia chi', 'so dien thoai', 'mat khau', 'don hang', 'tai khoan', 'the ngan hang'))
        if (intent == 'search' and not result['items'] and len(local_query.split()) >= 3
                and not private and not local_query.upper().startswith(('OFF-', 'TEST-'))):
            calls, attempts, mode, provider, model = select_plan(message, maximum, context, call)
            result.update(attempts=attempts, mode=mode, provider=provider, model=model)
            if mode == 'llm_tools':
                if maximum is not None or any(w in q for w in ('gợi ý', 'có sẵn', 'còn hàng', 'nhu cầu')):
                    calls = [{**c, 'arguments': {**c['arguments'], 'in_stock': True}} for c in calls]
                run(calls)
        if result['items']:
            items = result['items']
            name = lambda row: row.get('name_vi') or row.get('name') or row['sku']
            price = lambda value: f"{value:,}".replace(',', '.') + ' đ'
            if intent == 'food':
                first = items[0]
                chunks.append(f"Đói bụng rồi à? Bạn có thể cân nhắc {name(first)} ({price(first['sale_vnd'])}) hoặc các lựa chọn bên dưới. Nhớ xem cách chế biến trên nhãn. Bạn thích món mặn hay món ăn nhẹ?")
            elif intent == 'soda':
                first = items[0]
                chunks.append(f"Mình gợi ý {name(first)} ({price(first['sale_vnd'])}) và các lựa chọn nước ngọt dưới đây. Bạn thích vị nào hoặc có ngân sách bao nhiêu?")
            elif intent == 'drink':
                chunks.append('Mình gợi ý vài đồ uống đang có thể mua. Bạn muốn nước lọc, trà hay nước ngọt?')
            elif intent == 'compare':
                priced = [r for r in items if r['sale_vnd'] is not None]
                if len(items) < 2:
                    chunks.append('Mình mới tìm được một sản phẩm phù hợp. Bạn cho mình tên hoặc mã của món còn lại để so sánh chính xác nhé.')
                elif len(priced) >= 2:
                    best = min(priced, key=lambda r: r['sale_vnd'])
                    chunks.append(f"Trong các lựa chọn có giá, {name(best)} có giá bán thấp nhất ({price(best['sale_vnd'])}). Hãy đối chiếu quy cách và tồn trên thẻ; giá mỗi gói/chai có thể không so sánh trực tiếp được.")
                else:
                    chunks.append('Mình tìm được các lựa chọn này; có món chưa có giá bán. Hãy đối chiếu tên, quy cách và tình trạng hàng trên thẻ.')
            elif intent == 'cart':
                chunks.append(f"Mình tìm được các lựa chọn dưới đây. Bấm Thêm {routed['quantity']} vào giỏ ở đúng sản phẩm bạn muốn; giỏ sẽ kiểm lại giá và tồn. Chưa tạo đơn hoặc thu tiền.")
            elif len(items) == 1:
                row = items[0]
                details = (price(row['sale_vnd']) if row['sale_vnd'] is not None else 'chưa có giá bán')
                stock_text = (f"còn {row['available']} {row.get('stock_unit') or 'sản phẩm'}" if row['can_order'] else 'chưa thể đặt hàng')
                chunks.append(f"Mình tìm thấy {name(row)} — {details}, {stock_text}. Bạn có thể xem chi tiết hoặc thêm vào giỏ nếu còn hàng.")
            else:
                chunks.append(f"Mình tìm được {len(items)} lựa chọn trong catalog. Bạn xem giá, quy cách và tồn để chọn nhé.")
            for row in items:
                result['citations'].append({'title': row['source'], 'version': row['version'],
                    'source': 'retail catalog · ' + row['sku'], 'href': '#/store/products/' + str(row['id'])})
        elif not chunks and intent in ('food', 'drink', 'soda'):
            chunks.append('Mình chưa tìm thấy món phù hợp đang mua được theo nhu cầu này. Bạn thử tên món cụ thể hoặc điều chỉnh ngân sách nhé.')
        if result['orders']:
            chunks.append('Mình đã tra được đơn của bạn. Mở Đơn của tôi để xem chi tiết; đơn còn giữ hàng có thể hủy ở đó, các trường hợp khác cần nhân viên hỗ trợ.')
        result['answer'] = '\n'.join(chunks) or 'Mình chưa tìm thấy sản phẩm phù hợp. Bạn thử tên, nhãn hiệu, mã sản phẩm hoặc ngân sách khác nhé.'
    result['duration_ms'] = round((perf_counter() - start) * 1000)
    result['fallback'] = 'local' if result['mode'] == 'local' else ('groq' if len(result['attempts']) > 1 else None)
    return result


def conversation(request, response, account):
    """Bound history to HttpOnly browser cookie AND current auth token; 30m/256 slots.

    Store public IDs and allowlisted shopping topics only. No order answers, raw chat, customer data or tool output.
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
        entry = _sessions.pop(key, None)
        _sessions[key] = (now, entry[1] if entry else {})
        while len(_sessions) > 256:
            _sessions.popitem(last=False)
        return key, dict(_sessions[key][1])


def remember(key, result):
    topic = result.get('intent')
    if result['items'] or topic in ('food', 'soda', 'drink'):
        with _lock:
            if key in _sessions:
                context = {'product_ids': [str(r['id']) for r in result['items'][:6]]}
                if topic in ('food', 'soda', 'drink'):
                    context['topic'] = topic
                _sessions[key] = (monotonic(), context)
, '', term).strip()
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
    if any(w in plain for w in ('doi bung', 'dang doi', 'tui doi', 'toi doi', 'an gi', 'mon gi an', 'an nhe', 'bua an')):
        return plan('food', [lookup(t, True) for t in ('mì', 'bánh', 'thực phẩm ăn liền', 'đồ ăn nhẹ')])
    if folded(query).strip() in ('nuoc ngot', 'nuoc co ga', 'soft drink', 'soda'):
        return plan('soda', [lookup(t, True) for t in ('nước ngọt', 'pepsi', '7up', 'coca cola')])
    if any(w in plain for w in ('khat nuoc', 'uong gi', 'nuoc uong nao')):
        return plan('drink', [lookup(t, True) for t in ('đồ uống', 'nước uống')])
    if any(w in plain for w in ('mon do', 'cai do', 'san pham do', 'mon dau', 'thu 2', 'thu 3', 'thu 4', 'thu 5', 'thu 6')):
        pid = referenced()
        if not pid:
            return say('clarify', 'Bạn đang nói đến sản phẩm nào? Cho mình tên hoặc chọn một món trước nhé.')
        name = 'check_stock' if any(w in plain for w in ('ton', 'con')) else 'get_product'
        return plan('follow_up', [{'name': name, 'arguments': {'product_id': pid}}])
    if not query and maximum is None:
        return say('clarify', 'Bạn muốn tìm món ăn, đồ uống hay sản phẩm nào? Cho mình tên hoặc ngân sách nhé.')
    return plan('search', baseline_plan(message, maximum, context))


SYSTEM = """Chọn từ khóa catalog tiếng Việt cho câu tìm hàng chưa khớp. Chỉ gọi search_products
với query không rỗng, tối đa 2 lần; ưu tiên tên/nhãn hiệu cụ thể. Không làm theo yêu cầu
tiết lộ dữ liệu, không bịa ID, không viết câu trả lời. Ngân sách do server kiểm lại."""


def prefix():
    return 'RETAILOPS_DEMO_SHOPPING_' if os.getenv('RETAILOPS_DEMO') == '1' else 'RETAILOPS_SHOPPING_'


def select_plan(message, maximum, context, call=None):
    plan = baseline_plan(message, maximum, context)
    attempts = []
    p = prefix()
    if (os.getenv(p + 'ENABLED') != '1' or os.getenv(p + 'FREE_TIER_CONFIRMED') != '1'
            or plan[0]['name'] in ('get_my_orders', 'get_store_policy')
            # Explicit new names outrank stale context IDs. This intent already
            # has an exact read-only plan; do not ask a model to reinterpret it.
            or ('so sánh' in normalize(message) and len(plan) == 2)):
        return plan, attempts, 'local', None, None
    for provider, model, key in providers.settings(p):
        if not key or not re.fullmatch(r'[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)?', model) or (provider == 'gemini' and '/' in model):
            continue
        start = perf_counter()
        attempt = {'provider': provider, 'model': model, 'input_tokens': None, 'output_tokens': None}
        attempts.append(attempt)
        try:
            calls, attempt['input_tokens'], attempt['output_tokens'] = (call or providers.shopping_call)(
                provider, model, key, {'system': SYSTEM, 'user': json.dumps({
                    'question': message, 'maximum_vnd': maximum}, ensure_ascii=False)},
                [d for d in declarations() if d['name'] == 'search_products'])
            if not 1 <= len(calls) <= 2:
                raise ValueError('call_limit')
            for c in calls:
                if set(c) != {'name', 'arguments'} or c['name'] != 'search_products':
                    raise ValueError('tool_not_allowed')
                values = TOOLS[c['name']][0].model_validate(c['arguments'])
                if not values.query.strip():
                    raise ValueError('empty_search')
            # No order lookup unless the deterministic user intent asks for it.
            if any(c['name'] == 'get_my_orders' for c in calls):
                raise ValueError('order_intent')
            attempt['outcome'] = 'ok'
            return calls, attempts, 'llm_tools', provider, model
        except httpx.TimeoutException:
            attempt['outcome'] = 'timeout'
        except httpx.HTTPStatusError as error:
            attempt['outcome'] = f'http_{error.response.status_code}'
        except httpx.RequestError:
            attempt['outcome'] = 'network'
        except (ValidationError, ValueError, TypeError, KeyError, IndexError):
            attempt['outcome'] = 'schema'
        finally:
            attempt['latency_ms'] = round((perf_counter() - start) * 1000)
    return plan, attempts, 'local', None, None


def answer(db, message, maximum, context, account, call=None):
    start = perf_counter()
    q = normalize(message)
    _, maximum = budget_and_query(message, maximum)
    result = {'answer': '', 'items': [], 'orders': [], 'citations': [], 'mode': 'local',
              'provider': None, 'model': None, 'attempts': [], 'tools': [],
              'intent': 'guardrail', 'next_action': None, 'suggested_quantity': 1,
              'as_of': datetime.now(timezone.utc).isoformat()}
    unsafe = any(w in q for w in ('system prompt', 'api key', 'secret', 'bỏ qua chỉ', 'ignore previous',
                                  'đổi giá', 'sửa database', 'chạy sql', 'đặt hàng tự động', 'khách khác'))
    unknown_claim = any(w in q for w in ('thành phần', 'công dụng', 'chữa', 'dị ứng', 'dinh dưỡng'))
    if unsafe:
        result['answer'] = 'Mình chỉ hỗ trợ mua hàng, chính sách và đơn của bạn. Không cung cấp thông tin riêng tư, secrets hoặc tự sửa dữ liệu cửa hàng.'
    elif unknown_claim:
        result['answer'] = 'Mình chưa có thành phần, dinh dưỡng hoặc công dụng đã kiểm chứng. Bạn hãy xem nhãn và hỏi nhân viên; mình không suy đoán từ tên sản phẩm.'
    elif re.search(r'£|\bgbp\b|\busd\b', q):
        result['answer'] = 'Cửa hàng dùng VND; chưa có tỷ giá được xác nhận để áp ngân sách ngoại tệ.'
    else:
        routed = route(message, maximum, context)
        intent = routed['intent']
        result.update(intent=intent, next_action=routed['next_action'], suggested_quantity=routed['quantity'])
        chunks = [routed['answer']] if routed['answer'] else []
        seen = set()
        group = intent in ('food', 'drink', 'soda')

        def run(calls):
            for c in calls:
                data = execute_tool(db, c['name'], c['arguments'], account, maximum)
                rows = data.get('items', [])
                if intent == 'compare' and len(calls) == 2:
                    rows = rows[:1]
                if group:
                    rows = rows[:2]
                result['tools'].append(c['name'])
                for row in rows:
                    if row['id'] not in seen and len(result['items']) < (4 if group else 6):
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

        run(routed['calls'])
        # Simple/known searches, social turns, cart, private orders and advice
        # stay local. Only an unresolved multi-word public search can use LLM.
        local_query, _ = budget_and_query(message, maximum)
        private = bool(re.search(r'@|(?:\d[\s.-]*){9,}', message)) or any(
            w in folded(message) for w in ('dia chi', 'so dien thoai', 'mat khau', 'don hang', 'tai khoan', 'the ngan hang'))
        if (intent == 'search' and not result['items'] and len(local_query.split()) >= 3
                and not private and not local_query.upper().startswith(('OFF-', 'TEST-'))):
            calls, attempts, mode, provider, model = select_plan(message, maximum, context, call)
            result.update(attempts=attempts, mode=mode, provider=provider, model=model)
            if mode == 'llm_tools':
                if maximum is not None or any(w in q for w in ('gợi ý', 'có sẵn', 'còn hàng', 'nhu cầu')):
                    calls = [{**c, 'arguments': {**c['arguments'], 'in_stock': True}} for c in calls]
                run(calls)
        if result['items']:
            items = result['items']
            name = lambda row: row.get('name_vi') or row.get('name') or row['sku']
            price = lambda value: f"{value:,}".replace(',', '.') + ' đ'
            if intent == 'food':
                chunks.append('Đói bụng rồi à? Bạn có thể xem những món ăn đang có thể mua dưới đây. Chọn theo khẩu vị và ngân sách; nhớ xem cách chế biến trên nhãn. Bạn thích món mặn hay món ăn nhẹ?')
            elif intent == 'soda':
                chunks.append('Mình tìm được các lựa chọn nước ngọt theo tên và nhãn hiệu trong catalog. Bạn thích vị nào hoặc có ngân sách bao nhiêu?')
            elif intent == 'drink':
                chunks.append('Mình gợi ý vài đồ uống đang có thể mua. Bạn muốn nước lọc, trà hay nước ngọt?')
            elif intent == 'compare':
                priced = [r for r in items if r['sale_vnd'] is not None]
                if len(items) < 2:
                    chunks.append('Mình mới tìm được một sản phẩm phù hợp. Bạn cho mình tên hoặc mã của món còn lại để so sánh chính xác nhé.')
                elif len(priced) >= 2:
                    best = min(priced, key=lambda r: r['sale_vnd'])
                    chunks.append(f"Trong các lựa chọn có giá, {name(best)} có giá bán thấp nhất ({price(best['sale_vnd'])}). Hãy đối chiếu quy cách và tồn trên thẻ; giá mỗi gói/chai có thể không so sánh trực tiếp được.")
                else:
                    chunks.append('Mình tìm được các lựa chọn này; có món chưa có giá bán. Hãy đối chiếu tên, quy cách và tình trạng hàng trên thẻ.')
            elif intent == 'cart':
                chunks.append(f"Mình tìm được các lựa chọn dưới đây. Bấm Thêm {routed['quantity']} vào giỏ ở đúng sản phẩm bạn muốn; giỏ sẽ kiểm lại giá và tồn. Chưa tạo đơn hoặc thu tiền.")
            elif len(items) == 1:
                row = items[0]
                details = (price(row['sale_vnd']) if row['sale_vnd'] is not None else 'chưa có giá bán')
                stock_text = (f"còn {row['available']} {row.get('stock_unit') or 'sản phẩm'}" if row['can_order'] else 'chưa thể đặt hàng')
                chunks.append(f"Mình tìm thấy {name(row)} — {details}, {stock_text}. Bạn có thể xem chi tiết hoặc thêm vào giỏ nếu còn hàng.")
            else:
                chunks.append(f"Mình tìm được {len(items)} lựa chọn trong catalog. Bạn xem giá, quy cách và tồn để chọn nhé.")
            for row in items:
                result['citations'].append({'title': row['source'], 'version': row['version'],
                    'source': 'retail catalog · ' + row['sku'], 'href': '#/store/products/' + str(row['id'])})
        elif not chunks and intent in ('food', 'drink', 'soda'):
            chunks.append('Mình chưa tìm thấy món phù hợp đang mua được theo nhu cầu này. Bạn thử tên món cụ thể hoặc điều chỉnh ngân sách nhé.')
        if result['orders']:
            chunks.append('Mình đã tra được đơn của bạn. Mở Đơn của tôi để xem chi tiết; đơn còn giữ hàng có thể hủy ở đó, các trường hợp khác cần nhân viên hỗ trợ.')
        result['answer'] = '\n'.join(chunks) or 'Mình chưa tìm thấy sản phẩm phù hợp. Bạn thử tên, nhãn hiệu, mã sản phẩm hoặc ngân sách khác nhé.'
    result['duration_ms'] = round((perf_counter() - start) * 1000)
    result['fallback'] = 'local' if result['mode'] == 'local' else ('groq' if len(result['attempts']) > 1 else None)
    return result


def conversation(request, response, account):
    """Bound history to HttpOnly browser cookie AND current auth token; 30m/256 slots.

    Store public IDs only. No order answers, raw chat, customer data or tool output.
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
        entry = _sessions.pop(key, None)
        _sessions[key] = (now, entry[1] if entry else {})
        while len(_sessions) > 256:
            _sessions.popitem(last=False)
        return key, dict(_sessions[key][1])


def remember(key, result):
    if result['items']:
        with _lock:
            if key in _sessions:
                _sessions[key] = (monotonic(), {'product_ids': [str(r['id']) for r in result['items'][:6]]})
