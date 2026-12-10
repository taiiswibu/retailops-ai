"""Conservative editorial translations; unknown identity/units remain missing."""
import re
import unicodedata

# Translations of literal source names, not new supplier claims or marketing copy.
TRANSLATIONS = {
    'strawberry ice cream': 'Kem dâu tây',
    'chickn salad and eggs': 'Salad gà và trứng',
    'whole milk 3.5%': 'Sữa nguyên kem 3,5%',
    'zero sugar': 'Không đường',
    'mixed beans & dried fruit': 'Hỗn hợp hạt và trái cây sấy',
    'korean potato biscuit (농심 포테토칩)': 'Bánh khoai tây Hàn Quốc (농심 포테토칩)',
    'stax spicy lobster': 'Stax vị tôm hùm cay',
    'almond milk original': 'Sữa hạnh nhân vị nguyên bản',
    'hao hao mi tom chua cay (hot sour shrimp flavor noodle)': 'Mì Hảo Hảo vị tôm chua cay',
    'ginseng sting energy drink': 'Nước tăng lực Sting nhân sâm',
    'rasberry': 'Vị mâm xôi',
    'oolong tea+': 'Trà ô long Tea+',
    'cholimex tomato sauce': 'Xốt cà chua Cholimex',
    'non sweetened milk': 'Sữa không đường',
    'blueberry yogurt (less sugar)': 'Sữa chua việt quất ít đường',
    'green farm mix coffee blossom honey yoghurt granola and dried fruits': 'Sữa chua Green Farm Mix mật ong hoa cà phê, granola và trái cây sấy',
    'plant milk 9 seeds': 'Sữa thực vật 9 loại hạt',
    'plant milk high protein zero sugar': 'Sữa thực vật giàu đạm không đường',
    'processed cheese': 'Phô mai chế biến',
    'crunchy crackers': 'Bánh quy giòn',
    'tiger-beer-330ml-vietnam': 'Bia Tiger 330 ml (Việt Nam)',
    'strawberry milk': 'Sữa dâu tây',
    'nutrimilk milk, whole': 'Sữa nguyên kem NutriMilk',
    'cocacola zero sugar': 'Coca-Cola không đường',
    'coca light': 'Coca-Cola Light',
    'schweppes soda water': 'Nước soda Schweppes',
    'peanut butter creamy': 'Bơ đậu phộng mịn',
    'peanut butter': 'Bơ đậu phộng',
    'crunchy peanut butter': 'Bơ đậu phộng giòn',
    'yagurt, no sugar': 'Sữa chua không đường',
    'macadamia milk': 'Sữa hạt mắc ca',
    'bia hanoi': 'Bia Hà Nội',
    'clasic chocolate vani': 'Vị sô cô la và vani (Clasic)',
    'soy sauce': 'Nước tương',
    'bơ thực vật trường an': 'Bơ thực vật Tường An',
    'boom jelly - peach': 'Thạch Boom Jelly vị đào',
    'toonies snack cheese favor': 'Snack Toonies vị phô mai',
    'spice-free noodles': 'Mì không gia vị',
    'đậu phộng da cá chese flavor': 'Đậu phộng da cá vị phô mai',
    'wavy texas tenderloin steak favor': 'Khoai tây lát gợn sóng vị thăn bò nướng Texas',
    'trà dào & hat chia': 'Trà đào và hạt chia Fuze Tea',
    'chili sauce': 'Tương ớt',
    'nuoc tuong': 'Nước tương',
    'milk': 'Sữa',
    'yahourt nature': 'Sữa chua nguyên vị',
    'himalayan pink salt': 'Muối hồng Himalaya',
    'sliced kimchi': 'Kim chi cắt lát',
    'nabati wafer cheese cream wafer': 'Bánh xốp Nabati nhân kem phô mai',
}
BRANDS = {'vinamilk': 'Vinamilk', 'kinh do': 'Kinh Đô',
          'cholimex': 'Cholimex', 'chin-su': 'CHIN-SU', 'chin-su foods': 'CHIN-SU',
          'th true milk': 'TH true MILK', 'th -true milk': 'TH true MILK',
          'pepsico inc.': 'PepsiCo', 'coco xim': 'Cocoxim'}


def clean(value):
    return ' '.join(unicodedata.normalize('NFC', value).split()) if value else None


def package(value, original_name):
    value = clean(value)
    if not value:
        match = re.search(r'(?<!\w)(\d+(?:[.,]\d+)?\s*(?:ml|cl|kg|g|l))\b', original_name, re.I)
        value = match.group(1) if match else None
    if not value or re.fullmatch(r'\d+(?:[.,]\d+)?', value):
        return None  # A bare 135/320/63 does not establish a unit.
    value = re.sub(r'(?i)\b(?:grams?|gr)\b', 'g', value)
    value = re.sub(r'(?i)(\d)\s*(ml|cl|kg|g|l)\b', lambda m: m[1]+' '+m[2].lower(), value)
    value = re.sub(r'(?<=\d)\s*[xX×]\s*(?=\d)', ' × ', value)
    value = value.replace('hop', 'hộp')
    value = re.sub(r'(\d)(hộp)', r'\1 \2', value)
    return value


def editorial(row):
    original = clean(row['name'])
    name_vi = TRANSLATIONS.get(original.casefold(), clean(row.get('name_vi')))
    origin = 'editorial_translation' if original.casefold() in TRANSLATIONS else ('source' if name_vi else None)
    if row.get('name_vi_origin') == 'editorial_translation' and row.get('name_vi'):
        name_vi, origin = clean(row['name_vi']), 'editorial_translation'
    if not name_vi and any(word in original.casefold() for word in ('nước ', 'sữa ', 'bánh ', 'mì ', 'mỳ ', 'đậu ', 'trà ', 'dầu ', 'lẩu ', 'snack vị ')):
        name_vi, origin = original, 'source'
    brand = clean(row.get('brand'))
    if brand:
        # Preserve a declared list; canonicalize aliases without inventing missing brands.
        brand = ', '.join(dict.fromkeys(BRANDS.get(x.strip().casefold(), x.strip()) for x in brand.split(',')))
    category = row.get('category')
    words = (original+' '+(name_vi or '')).casefold()
    if re.search(r'\b(?:tea|trà|soda|bia|energy drink|nước uống|nước lọc)\b', words):
        category = 'Đồ uống'
    elif any(word in words for word in ('peanut butter', 'bơ hạt')):
        category = 'Bơ hạt và mứt'
    elif any(word in words for word in ('crackers', 'biscuit', 'snack', 'wafer', 'thạch ', 'bánh ', 'đậu phộng', 'khoai tây')):
        category = 'Bánh kẹo và đồ ăn nhẹ'
    elif any(word in words for word in ('plant milk', 'sữa thực vật', 'almond milk', 'sữa hạt', 'sữa yến mạch')):
        category = 'Đồ uống thực vật'
    elif any(word in words for word in ('sữa', 'milk', 'yoghurt', 'yogurt', 'yahourt', 'yagurt', 'cheese', 'phô mai', 'ice cream')):
        category = 'Sữa và sản phẩm từ sữa'
    elif any(word in words for word in ('noodles', 'mì ', 'mỳ ')):
        category = 'Thực phẩm ăn liền'
    elif any(word in words for word in ('sauce', 'nước tương', 'salt', 'tương ớt')):
        category = 'Gia vị và nước xốt'
    elif any(word in words for word in ('kimchi', 'salad')):
        category = 'Thực phẩm chế biến'
    elif 'mixed beans' in words:
        category = 'Hạt và trái cây sấy'
    elif 'dầu ' in words:
        category = 'Dầu ăn'
    return {'name_vi': name_vi, 'brand': brand, 'category': category,
            'package': package(row.get('package'), original)}, origin
