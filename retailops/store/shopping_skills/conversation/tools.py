"""Bounded dialogue and heuristic privacy screening for provider requests."""
import re
from retailops.store.shopping_scope import fold as folded


def private_question(message):
    q = folded(message)
    return bool(re.search(r'@|(?:\d[\s.-]*){9,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', q)) or any(
        word in q for word in ('dia chi', 'so dien thoai', 'mat khau', 'don hang', 'don cua', 'tra don',
                               'tai khoan', 'the ngan hang', 'cccd', 'can cuoc', 'ma otp', 'api key', 'sdt', 'password', 'ma don'))


def dialogue(value):
    """Only bounded non-authoritative conversational prose, not factual evidence.

    Reject obvious transactional/medical/price/link claims. Semantic guarantees
    for arbitrary model prose are not possible; all product facts remain cards.
    """
    q = folded(value)
    if (not value or re.search(r'\d|https?://|www\.|[<>@]', value, re.I)
            or any(w in q for w in ('da dat', 'da huy', 'da thanh toan', 'da them', 'da tao don',
                                   'mien phi', 'dam bao', 'cam ket', 'chua benh', 'tri benh',
                                   'thanh phan', 'dinh duong', 'cong dung', 'mat khau', 'api key'))):
        return ''
    return value


def memory_text(value):
    return dialogue(value)[:120] if not private_question(value) else ''

