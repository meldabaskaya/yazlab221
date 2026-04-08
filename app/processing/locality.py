"""
Kocaeli yerelliği doğrulama modülü.

Amaç:
  - Yerel haber sitelerinde yer alan ulusal/genel haberleri elemek
  - Sadece Kocaeli ile ilişkili içeriklerin veri setine girmesini sağlamak
"""
from app.processing.location_extractor import KOCAELI_DISTRICTS, DISTRICT_NEIGHBORHOODS


LOCAL_KEYWORDS = {
    "kocaeli",
    "izmit körfezi",
    "büyükşehir belediyesi",
    "kocaeli büyükşehir",
    "seka",
    "kocaelispor",
}


def is_kocaeli_local_news(article: dict) -> bool:
    """
    Haberin Kocaeli yerel bağlamında olup olmadığını heuristik olarak belirle.

    Kabul koşulları:
      - Kocaeli/district/neighborhood bilgisi çıkarılmışsa
      - Başlık veya içerikte Kocaeli'ye özgü güçlü bir yer ifadesi geçiyorsa
    """
    if article.get("district") or article.get("neighborhood") or article.get("street"):
        return True

    text = f"{article.get('title', '')} {article.get('content', '')}".lower()

    if any(keyword in text for keyword in LOCAL_KEYWORDS):
        return True

    if any(district.lower() in text for district in KOCAELI_DISTRICTS):
        return True

    for neighborhoods in DISTRICT_NEIGHBORHOODS.values():
        for neighborhood in neighborhoods:
            if neighborhood.lower() in text:
                return True

    return False
