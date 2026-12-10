"""Small, deterministic constraints for the conversational shopping agent.

Scope and budget are customer constraints, not model guesses. Product
classification uses published metadata only; unknowns are not recommendations.
No product IDs, synthetic inventory or commercial promises are embedded here.
"""
import re
import unicodedata
from decimal import Decimal

SCOPES = ('food', 'quick_food', 'drink', 'soda')


def fold(value):
    return ''.join(c for c in unicodedata.normalize('NFD', str(value or '').casefold())
                   if unicodedata.category(c) != 'Mn').replace('đ', 'd')


def has(value, words):
    return any(re.search(r'(?<!\w)' + re.escape(word) + r'(?!\w)', value) for word in words)


QUICK = ('mi an lien', 'mi goi', 'mi ly', 'mi tom', 'instant noodles',
         'instant noodle', 'cup noodles', 'pho an lien', 'bun an lien', 'chao an lien',
         'hu tieu an lien', 'thuc pham an lien', 'do an lien', 'ready to eat',
         'ready meal', 'prepared meals', 'instant porridge', 'snack', 'snacks',
         'do an nhe', 'banh quy', 'banh mi', 'banh bong lan', 'banh snack',
         'khoai tay chien', 'potato chips', 'biscuits', 'cookies', 'crackers',
         'rice crackers', 'wafer', 'wafers', 'sandwich', 'cake', 'cakes',
         'banh keo', 'hat say', 'trai cay say', 'dried fruits', 'nuts')
DRINK = ('do uong', 'nuoc uong', 'nuoc giai khat', 'nuoc ngot', 'nuoc co ga',
         'nuoc suoi', 'nuoc loc', 'tra', 'tea', 'coffee', 'ca phe', 'beverage',
         'beverages', 'drink', 'drinks', 'soft drink', 'soft drinks', 'soda',
         'juice', 'nuoc ep', 'sua', 'milk', 'energy drink', 'energy drinks',
         'nuoc tang luc', 'pepsi', 'coca cola', '7up', 'monster')
SODA = ('nuoc ngot', 'nuoc co ga', 'soft drink', 'soft drinks', 'soda',
        'carbonated drinks', 'pepsi', 'coca cola', '7up', 'fanta', 'sprite')
INGREDIENT = ('gia vi', 'sauce', 'sauces', 'xot', 'sot', 'condiment',
              'condiments', 'dau an', 'cooking oil', 'bot mi', 'flour',
              'nuoc mam', 'nuoc tuong', 'pasta sauce', 'raw ingredients')
FOOD = QUICK + ('thuc pham', 'food', 'foods', 'banh', 'mi', 'noodles',
                'pasta', 'gao', 'rice', 'cereal', 'cereals', 'ngu coc',
                'chocolate', 'socola', 'keo', 'candy', 'fruit', 'trai cay',
                'thit', 'ca hop', 'canned fish', 'yogurt', 'sua chua')


def explicit_scope(message, previous=None):
    q = fold(message)
    # Positive food correction wins over the excluded drink words.
    if has(q, ('do an nhanh', 'mon an nhanh', 'do an lien', 'an lien',
               'fast food', 'an nhe')):
        return 'quick_food'
    if (has(q, ('do an', 'mon an', 'thuc pham', 'doi bung', 'an gi', 'an ngon'))
            or re.search(r'\bmon nao\b.{0,25}\ban\b', q)):
        return previous if previous == 'quick_food' else 'food'
    if has(q, ('nuoc ngot', 'nuoc co ga', 'soda')):
        return 'soda'
    if has(q, ('do uong', 'nuoc uong', 'khat nuoc', 'uong gi')):
        return 'drink'
    return None


def budget_refinement(residual, maximum):
    """A stated price plus conversational filler is not a fresh product query."""
    if maximum is None:
        return False
    q = fold(residual).strip(' ?.!,;:')
    return bool(re.fullmatch(r'(?:(?:thoi|nhe|nha|a|ha|do|vay|ngan sach|khoang|tam|tui|toi|minh|em|chi|co)\s*)*', q))


def scope_only(message, residual, scope, maximum, previous):
    """Broad category/refinement, not a particular named item or complex task."""
    q = fold(residual).strip(' ?.!,;:')
    original = fold(message)
    if not scope:
        return False
    if budget_refinement(residual, maximum):
        return True
    if has(original, ('so sanh', 'them vao gio', 'dat hang', 'huy don',
                      'khong duong', 'an chay', 'di ung', 'khong thich', 'khong an')):
        return False
    q = re.sub(r'^(?:doi sang|chuyen sang|muon doi sang|thay bang|gio tim|cho tui|cho minh)\s+', '', q)
    if re.fullmatch(r'(?:do an|mon an)(?: nhanh| lien| nhe)?(?:\s+(?:thoi|nhe|nha))?', q):
        return True
    if re.fullmatch(r'(?:do an|mon an|thuc pham)\s+chu khong phai\s+(?:nuoc uong|do uong)', q):
        return True
    if re.fullmatch(r'(?:do uong|nuoc uong|nuoc ngot|nuoc co ga)(?:\s+(?:thoi|nhe|nha))?', q):
        return True
    # A price range can leave a generic phrase such as "ngân sách".
    if maximum is not None and re.fullmatch(r'(?:do an nhanh|mon an nhanh|do an|mon an|do uong|nuoc ngot)(?:\s+(?:ngan sach|thoi|nhe|nha))*', q):
        return True
    return False


def price_range(message):
    q = fold(message)
    number = r'(\d+(?:[.,]\d+)*)'
    unit = r'(k|nghin|ngan|vnd|dong|d|₫)'
    m = re.search(number + r'\s*' + unit + r'?\s*(?:-|–|—|den|toi)\s*' +
                  number + r'\s*' + unit + r'(?!\w)', q)
    if not m:
        return None
    def amount(value, suffix):
        if suffix in ('k', 'nghin', 'ngan'):
            if value.count('.') + value.count(',') <= 1:
                return int(Decimal(value.replace(',', '.')) * 1000)
            return int(re.sub(r'[.,]', '', value)) * 1000
        return int(re.sub(r'[.,]', '', value))
    lo, hi = amount(m[1], m[2] or m[4]), amount(m[3], m[4])
    if not 0 <= lo <= hi <= 9999999999:
        return None
    # Same offsets are not safe after accent normalization. Return matched
    # folded range, and let the caller remove budget-only words separately.
    return lo, hi, m[0]


def matches(row, scope):
    name = fold(' '.join(str(row.get(k) or '') for k in ('name', 'name_vi')))
    category = fold(row.get('category'))
    text = name + ' ' + category
    if scope == 'soda':
        return has(text, SODA)
    if scope == 'drink':
        return has(text, DRINK) and not has(text, ('sua chua', 'yogurt'))
    # A food category may be broad; beverage/ingredient exclusions take
    # precedence, except yogurt which is not ordinary drinking milk.
    if (has(text, DRINK) and not has(text, ('sua chua', 'yogurt'))) or has(text, INGREDIENT):
        return False
    if scope == 'quick_food':
        return has(text, QUICK)
    if scope == 'food':
        return has(text, FOOD)
    return True


def candidates(search, db, scope, minimum, maximum):
    """Scan bounded public catalog pages, not only the first cheap products."""
    result = []
    for offset in range(0, 1000, 100):
        rows = search(db, q='', budget=maximum, limit=100, offset=offset)
        result.extend(row for row in rows if row['can_order'] and row['sale_vnd'] is not None
                      and (minimum is None or row['sale_vnd'] >= minimum)
                      and (maximum is None or row['sale_vnd'] <= maximum)
                      and matches(row, scope))
        if len(rows) < 100:
            break
    return sorted(result, key=lambda row: (row['sale_vnd'], str(row['id'])))[:6]
