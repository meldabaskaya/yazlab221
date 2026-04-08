"""
Haber Türü Sınıflandırma Modülü
Anahtar kelime tabanlı sınıflandırma - 5 kategori.
Öncelik sırası: Yangın > Trafik Kazası > Hırsızlık > Elektrik Kesintisi > Kültürel Etkinlikler

NOT: Substring eşleşme kullanılır. "kaza" gibi belirsiz kelimeler yerine
"trafik kazası", "kazada" gibi spesifik formlar kullanılır.
"kazandı", "kazanan" gibi spor kelimelerini yakalamamak için
"kaza" tek başına listede YER ALMAZ.
"""

# Kategoriler ve anahtar kelimeler
CATEGORY_KEYWORDS = {
    "Yangın": [
        "yangın", "yanıyor", "yandı", "alevler", "alev aldı", "alev alev",
        "itfaiye", "söndürme", "söndürüldü", "kül oldu", "tutuştu",
        "duman", "orman yangını", "ev yangını",
        "fabrika yangını", "araç yangını", "kundaklama", "kundak",
        "yanarak", "yanmış", "yangın çıktı", "yangın söndürme",
        "yangına müdahale", "alevlere teslim", "küle döndü",
    ],
    "Trafik Kazası": [
        # Ana terimler - "kaza" tek başına YOK (kazandı/kazanan ile karışır)
        "trafik kazası", "trafik kazasında", "kazada yaralandı",
        "kazada hayatını", "kazada öldü", "kazada can",
        "kazaya karıştı", "kazası meydana", "kaza meydana geldi",
        "feci kaza", "zincirleme kaza", "maddi hasarlı kaza",
        "kaza sonucu", "ölümlü kaza", "yaralamalı kaza",
        "kaza yapan", "kaza geçirdi", "iş kazası",
        "kaza yaptı", "tek taraflı kaza",
        "trafik kazası", "trafik denetimi", "trafik durma noktasına",
        # Araç türleri
        "otomobil kazası", "araç kazası", "motosiklet kazası",
        "kamyon kazası", "tır kazası", "otobüs kazası",
        "otomobil çarptı", "otobüs devrildi",
        # Eylemler
        "çarpışma", "çarpıştı", "çarptı", "çarpan araç",
        "takla attı", "takla atan", "devrildi", "devrilme",
        "yayaya çarptı", "yayaya çarpan",
        "kafa kafaya", "karşı şeride geçti",
        # Durumlar
        "maddi hasar", "maddi hasarlı", "can kaybı",
        "alkollü sürücü", "hız ihlali", "kırmızı ışık",
        "kavşak kazası", "sollama", "şerit ihlali",
        "ambulans sevk", "olay yerine sevk",
        "ehliyet", "sürücü belgesi", "trafik cezası",
    ],
    "Hırsızlık": [
        "hırsızlık", "hırsız", "çalındı", "çalınan", "çaldı",
        "soygun", "soyuldu", "gasp", "gaspçı", "kapkaç", "kapkaççı",
        "dolandırıcılık", "dolandırıcı", "dolandırıldı",
        "suçüstü yakalandı", "gözaltına alındı",
        "cep telefonu hırsızlığı", "ev soygunu", "iş yeri soygunu",
        "oto hırsızlığı", "kablo hırsızlığı", "bakır hırsızlığı",
        "hırsızlık şebekesi", "çete çökertildi",
    ],
    "Elektrik Kesintisi": [
        "elektrik kesintisi", "elektrik kesildi", "elektrikler kesildi",
        "elektrik kesik", "enerji kesintisi", "elektriksiz",
        "karanlıkta kaldı", "karanlığa büründü",
        "planlı kesinti", "elektrik arızası",
        "trafo arızası", "trafo patladı",
        "enerji nakil", "yüksek gerilim", "elektrik direği",
        "kesinti yapılacak", "elektrik verildi", "elektrikler geldi",
        "sedaş", "su kesintisi", "doğalgaz kesintisi",
        "altyapı çalışması", "enerji dağıtım",
    ],
    "Kültürel Etkinlikler": [
        # Kültür/Sanat
        "festival", "konser", "sergi", "tiyatro", "etkinlik",
        "gösteri", "sanat", "kültür", "kültürel",
        "panel", "söyleşi", "workshop", "atölye", "seminer",
        "fuar", "şenlik", "kutlama", "anma töreni", "tören",
        "dans", "bale", "opera", "sinema", "film gösterimi",
        "kitap fuarı", "edebiyat", "resim sergisi",
        "müze", "kütüphane", "kültür merkezi",
        # Spor
        "şampiyon", "şampiyona", "şampiyonluk",
        "lig", "süper lig", "play-off", "playoff",
        "maç", "derbi", "final maçı", "yarı final",
        "futbol", "basketbol", "voleybol", "hentbol",
        "yüzme", "atletizm", "güreş", "boks", "tenis",
        "masa tenisi", "badminton", "jimnastik",
        "bisiklet", "yelken", "kayak", "maraton", "koşu",
        "gol", "galip", "mağlup", "kupa",
        "milli takım", "milli sporcu", "olimpiyat",
        "antrenör", "teknik direktör", "stadyum",
        "spor salonu", "spor kulübü", "turnuva",
    ],
}

# Öncelik sırası (düşük index = yüksek öncelik)
CATEGORY_PRIORITY = [
    "Yangın",
    "Trafik Kazası",
    "Hırsızlık",
    "Elektrik Kesintisi",
    "Kültürel Etkinlikler",
]

# Bu kelimeler başlıkta varsa Trafik Kazası sınıflandırmasını engelle
# (spor haberleri yanlışlıkla Trafik Kazası olmaz)
SPORTS_KEYWORDS = [
    "şampiyon", "lig", "maç", "futbol", "basketbol", "voleybol",
    "gol", "turnuva", "kupa", "final", "milli takım", "spor",
    "antrenör", "teknik direktör", "stadyum", "derbi",
    "hentbol", "yüzme", "atletizm", "güreş", "boks", "tenis",
]


def classify_news(title: str, content: str) -> str | None:
    """
    Haber başlığı ve içeriğine göre kategori belirle.
    Birden fazla kategori eşleşirse öncelik sırasına göre seçim yapılır.
    Hiçbir kategoriye uymuyorsa None döner.
    """
    if not title and not content:
        return None

    title_lower = (title or "").lower()
    content_lower = (content or "").lower()
    combined_text = f"{title_lower} {content_lower}"

    matched_categories = {}

    for category, keywords in CATEGORY_KEYWORDS.items():
        score = 0
        for keyword in keywords:
            kw = keyword.lower()
            if kw in combined_text:
                # Başlıkta eşleşme daha ağırlıklı
                if kw in title_lower:
                    score += 3
                else:
                    score += 1
        if score > 0:
            matched_categories[category] = score

    if not matched_categories:
        return None

    # Spor haberleri override
    # Eğer başlıkta spor kelimesi varsa ve Trafik Kazası eşleşmişse
    # → Trafik Kazası'nı kaldır
    if "Trafik Kazası" in matched_categories:
        is_sports = any(kw in title_lower for kw in SPORTS_KEYWORDS)
        if is_sports:
            del matched_categories["Trafik Kazası"]
            if not matched_categories:
                # Spor haberi olarak Kültürel Etkinlikler'e ata
                return "Kültürel Etkinlikler"

    if not matched_categories:
        return None

    # En yüksek skor
    max_score = max(matched_categories.values())

    # Max skorun %50'sinden yüksek kategoriler
    strong_matches = {
        cat: score for cat, score in matched_categories.items()
        if score >= max_score * 0.5
    }

    # Güçlü eşleşmeler arasında öncelik sırasına göre seç
    for category in CATEGORY_PRIORITY:
        if category in strong_matches:
            return category

    # Fallback: en yüksek skoru al
    return max(matched_categories, key=matched_categories.get)


def get_all_keywords() -> dict:
    """Tüm anahtar kelimeleri döndür (rapor için)."""
    return CATEGORY_KEYWORDS
