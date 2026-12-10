"""Bounded downloads and actual pixel decoding for approved image hosts."""
from hashlib import sha256
from datetime import datetime, timedelta, timezone
import re
from io import BytesIO
import os
from urllib.parse import urlsplit

import httpx
from PIL import Image, UnidentifiedImageError

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000
FORMATS = {'JPEG': 'image/jpeg', 'PNG': 'image/png', 'WEBP': 'image/webp'}


def cached_image_proof(row, url, *, now=None):
    """Reuse a recent byte proof only for the identical URL; never refresh its age."""
    checked = row.get('image_checked_at')
    now = now or datetime.now(timezone.utc)
    if (not url or url != row.get('image_url') or not checked or not checked.tzinfo
            or not timedelta(0) <= now - checked <= timedelta(days=7)
            or not re.fullmatch(r'[a-f0-9]{64}', row.get('image_sha256') or '')
            or not row.get('image_width') or not row.get('image_height')
            or min(row['image_width'], row['image_height']) <= 0
            or not 0 < row['image_width'] * row['image_height'] <= MAX_PIXELS):
        return None
    return {'url': url, 'sha256': row['image_sha256'], 'width': row['image_width'],
            'height': row['image_height'], 'checked_at': checked.isoformat(), 'cached': True}


class ImageCheckError(ValueError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def decode_image(content, content_type):
    if not content or len(content) > MAX_BYTES:
        raise ImageCheckError('Ảnh trống hoặc vượt 5 MiB')
    try:
        with Image.open(BytesIO(content)) as image:
            width, height = image.size
            media_type = FORMATS.get(image.format)
            if not media_type or content_type.split(';')[0].strip().lower() != media_type:
                raise ImageCheckError('Định dạng ảnh không khớp nội dung')
            if width < 1 or height < 1 or width * height > MAX_PIXELS:
                raise ImageCheckError('Kích thước ảnh vượt giới hạn')
            image.verify()
        with Image.open(BytesIO(content)) as image:
            image.load()  # verify() alone does not decode all pixels, especially JPEG.
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        raise ImageCheckError('Không giải mã được nội dung ảnh') from error
    return {'sha256': sha256(content).hexdigest(), 'width': width, 'height': height,
            'bytes': len(content), 'content_type': media_type}


def check_image(url, *, client=None):
    parsed = urlsplit(url)
    allowed = {'images.openfoodfacts.org', *os.getenv('RETAILOPS_IMAGE_HOSTS', '').split()}
    if (parsed.scheme != 'https' or parsed.hostname not in allowed or parsed.username or parsed.password
            or parsed.port not in (None, 443) or parsed.fragment):
        raise ImageCheckError('Máy chủ ảnh chưa được duyệt')
    def download(connection):
        with connection.stream('GET', url) as response:
            if response.status_code != 200:
                raise ImageCheckError(f'Nguồn ảnh trả HTTP {response.status_code}; không tự theo redirect', response.status_code)
            data = bytearray()
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data) > MAX_BYTES:
                    raise ImageCheckError('Ảnh vượt 5 MiB')
            return decode_image(bytes(data), response.headers.get('content-type', '')) | {'url': url}
    if client is not None:
        return download(client)
    with httpx.Client(timeout=10, follow_redirects=False, trust_env=False,
                      headers={'User-Agent': 'RetailOpsAI-Portfolio/0.5 image-quality'}) as connection:
        return download(connection)
