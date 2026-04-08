"""
Veri Temizleme ve Ön İşleme Modülü
HTML tag temizliği, boşluk normalizasyonu, özel karakter temizliği,
metin normalizasyonu ve reklam/alakasız içerik temizliği.
"""
import re
import unicodedata


# Common ad/irrelevant patterns found in Turkish news sites
AD_PATTERNS = [
    r'(?i)reklam\s*alanı',
    r'(?i)sponsorlu\s*içerik',
    r'(?i)google\s*ads',
    r'(?i)advertisement',
    r'(?i)haber\s*devam\s*ediyor',
    r'(?i)ilgili\s*haberler',
    r'(?i)bir\s*yorum\s*yapın',
    r'(?i)yorum\s*yap',
    r'(?i)paylaş',
    r'(?i)tweet',
    r'(?i)whatsapp',
    r'(?i)facebook',
    r'(?i)instagram',
    r'(?i)bu\s*haberi\s*paylaş',
    r'(?i)haberi\s*paylaş',
    r'(?i)editör',
    r'(?i)kaynak\s*göster',
    r'(?i)devamını\s*oku',
    r'(?i)okumaya\s*devam\s*et',
    r'(?i)tüm\s*hakları\s*saklıdır',
    r'(?i)copyright',
    r'(?i)çerez\s*politikası',
    r'(?i)gizlilik\s*politikası',
    r'(?i)künye',
    r'(?i)iletişim',
]

# Patterns to remove from within text
INLINE_PATTERNS = [
    r'\[Reklam\]',
    r'\(Reklam\)',
    r'Sponsorlu İçerik',
    r'REKLAM',
]


def remove_html_tags(text: str) -> str:
    """HTML etiketlerini temizle."""
    if not text:
        return ""
    # Remove script and style elements entirely
    text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
    # Remove HTML comments
    text = re.sub(r'<!--.*?-->', '', text, flags=re.DOTALL)
    # Remove all remaining HTML tags
    text = re.sub(r'<[^>]+>', ' ', text)
    # Decode HTML entities
    text = text.replace('&nbsp;', ' ')
    text = text.replace('&amp;', '&')
    text = text.replace('&lt;', '<')
    text = text.replace('&gt;', '>')
    text = text.replace('&quot;', '"')
    text = text.replace('&#39;', "'")
    return text


def normalize_whitespace(text: str) -> str:
    """Fazla boşlukları temizle."""
    if not text:
        return ""
    # Replace multiple whitespace with single space
    text = re.sub(r'\s+', ' ', text)
    # Remove leading/trailing whitespace
    text = text.strip()
    return text


def remove_special_characters(text: str) -> str:
    """Gereksiz özel karakterleri temizle (Türkçe karakterleri koruyarak)."""
    if not text:
        return ""
    # Keep Turkish chars, alphanumeric, basic punctuation
    # Turkish specific chars: çÇğĞıİöÖşŞüÜ
    text = re.sub(r'[^\w\sçÇğĞıİöÖşŞüÜ.,;:!?\-\'\"()/&%]', ' ', text)
    return text


def normalize_text(text: str) -> str:
    """Metin normalizasyonu: Unicode normalization, lowercase for processing."""
    if not text:
        return ""
    # Unicode NFC normalization (compose characters)
    text = unicodedata.normalize('NFC', text)
    return text


def remove_ads_and_irrelevant(text: str) -> str:
    """Reklam ve alakasız bölümleri temizle."""
    if not text:
        return ""
    lines = text.split('\n')
    cleaned_lines = []
    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue
        # Skip lines matching ad patterns
        is_ad = False
        for pattern in AD_PATTERNS:
            if re.search(pattern, line_stripped):
                is_ad = True
                break
        if not is_ad:
            # Remove inline ad text
            for pattern in INLINE_PATTERNS:
                line_stripped = re.sub(pattern, '', line_stripped, flags=re.IGNORECASE)
            if line_stripped.strip():
                cleaned_lines.append(line_stripped)
    return '\n'.join(cleaned_lines)


def clean_text(text: str) -> str:
    """Tam metin temizleme pipeline - tüm adımları sırasıyla uygular."""
    if not text:
        return ""
    text = remove_html_tags(text)
    text = normalize_text(text)
    text = remove_special_characters(text)
    text = remove_ads_and_irrelevant(text)
    text = normalize_whitespace(text)
    return text


def clean_title(title: str) -> str:
    """Haber başlığını temizle."""
    if not title:
        return ""
    title = remove_html_tags(title)
    title = normalize_text(title)
    title = normalize_whitespace(title)
    return title
