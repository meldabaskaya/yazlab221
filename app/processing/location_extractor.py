"""
Konum Bilgisi Çıkarım Modülü
Haber metninden Kocaeli ilçe, mahalle ve sokak bilgilerini çıkarır.

Çıkarım stratejisi:
1. İlçe tespiti — metinde İLK geçen ilçe öncelikli
2. Mahalle tespiti (sabit liste + regex: "X Mahallesi" pattern)
3. Cadde/Sokak tespiti (regex: "Y Caddesi/Sokağı" pattern)
4. Mahalle adından ilçe çıkarımı (reverse lookup)
5. Konum metni oluşturma (en spesifikten en genele)
"""
import re

# Kocaeli ilçeleri
KOCAELI_DISTRICTS = [
    "İzmit", "Gebze", "Darıca", "Çayırova", "Dilovası",
    "Gölcük", "Kandıra", "Karamürsel", "Kartepe", "Körfez",
    "Derince", "Başiskele",
]

# İlçelerin mahalle/semt/belde isimleri
DISTRICT_NEIGHBORHOODS = {
    "İzmit": [
        "Yahyakaptan", "Yenişehir", "Cedit", "Kemalpaşa", "Akçakoca",
        "Kozluk", "Kuruçeşme", "Orhan", "28 Haziran", "Serdar",
        "Yenidoğan", "Topçular", "Alemdar", "Hacıhasan", "Çukurbağ",
        "Arslanbey", "Bekirpaşa", "Gündoğdu", "Tavşantepe",
        "Mehmet Ali Paşa", "M. Alipaşa", "Gültepe", "Karabaş",
        "Alikahya", "Bekirdere", "Turgut", "Yeşilova", "Kabaoğlu",
        "Yuvacık", "Sapakpınar", "Akmeşe", "Çubuklu",
        "Düztepe", "Fatih", "Tepeköy", "Süleymaniye",
        "Barbaros", "Bıçkıdere", "Çınar", "Şirintepe",
        "Erenler", "Veliahmet", "Tepecik", "Hatipköy",
        "Çerkeşli", "Bayraktar", "Zabitan", "Keçeler",
        "Yenicuma", "Yeni Cuma",
    ],
    "Gebze": [
        "Güzeller", "Osman Yılmaz", "Sultanorhan", "Arapçeşme",
        "Balçık", "Cevizli", "Eskihisar", "Gaziler",
        "Hacıhalil", "Kirazpınar", "Köşklüçeşme", "Beylikbağ",
        "Mevlana", "Mustafapaşa", "Pelitli", "Ulus", "Yavuz Selim",
        "Hürriyet", "İnönü", "Mimar Sinan",
        "Muallimköy", "Tatlıkuyu",
        "Mollaferani", "Cumaköy", "Tavşanlı", "Aydınlı",
    ],
    "Darıca": [
        "Bağlarbaşı", "Bayramoğlu", "Fevzi Çakmak",
        "Nenehatun", "Osmangazi", "Piri Reis", "Sırasöğütler",
        "Abdi İpekçi", "Kazım Karabekir",
    ],
    "Çayırova": [
        "Akse", "Özgürlük", "Şekerpınar", "Turgut Özal",
    ],
    "Dilovası": [
        "Diliskelesi", "Köseler", "Orhangazi", "Tavşancıl",
    ],
    "Gölcük": [
        "Değirmendere", "Halıdere", "Hisareyn", "İhsaniye",
        "Saraylı", "Ulaşlı", "Yazlık",
        "Yeniköy", "Hamidiye",
        "Çamlıtepe", "Denizevler", "Donanma", "Dumlupınar",
        "Selimiye", "Sivritepe", "Şevketiye", "Yüzbaşılar",
        "Hasaneyn", "Kayacık",
    ],
    "Kandıra": [
        "Akçabeyli", "Karaağaç", "Cebeci",
        "Sarısu", "Babadağ", "Kaynarca",
    ],
    "Karamürsel": [
        "Akçat", "Ereğli", "Hayriye", "İnebeyli",
        "Yalakdere", "Oluklu", "Semetler", "Kayacık",
        "Altınkemer", "Çamdibi",
    ],
    "Kartepe": [
        "Acısu", "Ataevler", "Balaban",
        "Derbent", "Eşme", "Ketenciler", "Maşukiye",
        "Nusretiye", "Rahmiye", "Sarımeşe", "Suadiye", "Uzuntarla",
        "Ertuğrul Gazi", "İbrikdere", "Köseköy", "Uzunçiftlik",
    ],
    "Körfez": [
        "Hereke", "Kirazlıyalı", "Kuzey", "Yarımca",
        "İlimtepe", "Kalburcu", "Kışladüzü", "Süverler",
    ],
    "Derince": [
        "Çenedağ", "Deniz Evler", "İbn-i Sina", "Sırrıpaşa",
        "Tahtalı", "Yavuz Sultan Selim", "Yenikent",
        "Çavuşlu", "İstasyon",
    ],
    "Başiskele": [
        "Kullar", "Servetiye", "Yeşilyurt",
        "Döngel", "Damlar", "Seymen", "Ovacık",
        "Bahçecik", "Dönmez",
    ],
}

# Mahalle→İlçe reverse lookup tablosu
_NEIGHBORHOOD_TO_DISTRICT = {}
for _dist, _neighs in DISTRICT_NEIGHBORHOODS.items():
    for _n in _neighs:
        _NEIGHBORHOOD_TO_DISTRICT[_n.lower()] = _dist

# ============ REGEX PATTERNS ============

# "X Mahallesi"
MAHALLE_PATTERN = re.compile(
    r'([A-ZÇĞİÖŞÜa-zçğıöşü\d\.\s]{2,30}?)\s+[Mm]ahallesi',
)

# "Y Caddesi / Sokağı / Bulvarı" — gerçek cadde/sokak adları
CADDE_SOKAK_PATTERN = re.compile(
    r"(\d+\.?\s*)?([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ\d\s\.]{1,35}?)\s+"
    r"(?:Caddesi|Caddesinde|Cad\.|Sokağı|Sokağında|Sok\.|Bulvarı|Bulvarında)",
)

# Full address: "X Mahallesi Y Caddesi/Sokak"
FULL_ADDRESS_PATTERN = re.compile(
    r'([A-ZÇĞİÖŞÜa-zçğıöşü\d\s\.]+?)\s+'
    r'[Mm]ahallesi\s*[,\s]*'
    r'([A-ZÇĞİÖŞÜa-zçğıöşü\d\s\.]+?)\s+'
    r'(?:Caddesi|Cad\.|Sokağı|Sokak|Sok\.|Bulvarı)',
)

COORDINATE_PATTERN = re.compile(
    r'(?<!\d)(?P<lat>[-+]?(?:4[0-1](?:\.\d+)?))\s*[,;]\s*(?P<lng>[-+]?(?:2[9-9]|30)(?:\.\d+)?)(?!\d)'
)

POI_PATTERNS = [
    re.compile(r'([A-ZÇĞİÖŞÜa-zçğıöşü0-9\-\.\s]{3,80}?\s+(?:İlkokulu|Ortaokulu|Lisesi|Anadolu Lisesi|Meslek Lisesi|Fen Lisesi|İmam Hatip Ortaokulu|İmam Hatip Lisesi))'),
    re.compile(r'([A-ZÇĞİÖŞÜa-zçğıöşü0-9\-\.\s]{3,80}?\s+(?:Üniversitesi|Fakültesi|Meslek Yüksekokulu|Kampüsü))'),
    re.compile(r'([A-ZÇĞİÖŞÜa-zçğıöşü0-9\-\.\s]{3,80}?\s+(?:Hastanesi|Tıp Merkezi|Sağlık Ocağı|Aile Sağlığı Merkezi))'),
    re.compile(r'([A-ZÇĞİÖŞÜa-zçğıöşü0-9\-\.\s]{3,80}?\s+(?:Camii|Camii|Parkı|Stadyumu|Spor Salonu|Kültür Merkezi|Adliyesi|Terminali|Meydanı))'),
    re.compile(r'([A-ZÇĞİÖŞÜa-zçğıöşü0-9\-\.\s]{3,80}?\s+(?:Kavşağı|Kavşağında|Köprüsü|Alt Geçidi|Üst Geçidi))'),
]

POI_SUFFIXES = [
    "İlkokulu", "Ortaokulu", "Lisesi", "Anadolu Lisesi", "Meslek Lisesi",
    "Fen Lisesi", "İmam Hatip Ortaokulu", "İmam Hatip Lisesi", "Üniversitesi",
    "Fakültesi", "Meslek Yüksekokulu", "Kampüsü", "Hastanesi", "Tıp Merkezi",
    "Sağlık Ocağı", "Aile Sağlığı Merkezi", "Camii", "Parkı", "Stadyumu",
    "Spor Salonu", "Kültür Merkezi", "Adliyesi", "Terminali", "Meydanı",
    "Kavşağı", "Köprüsü", "Alt Geçidi", "Üst Geçidi",
]

POI_LEADING_NOISE_PATTERNS = [
    r"^(?:tarafından|için|kapsamda|kapsamında|nedeniyle|sonrası|öncesi|yakınlarında)\s+",
    r"^(?:ilçesinde|ilçedeki|mahalledeki|mahallede bulunan|ilçesinde bulunan|bölgesindeki)\s+",
    r"^(?:birçok isim|çok sayıda kişi|çok sayıda isim|vatandaşlar|öğrenciler|yetkililer)\s+",
    r"^(?:gelecek|geldi|gitti|oldu|olacağı|yapıldı|başladı|tamamlandı)\.?\s+",
    r"^(?:ten|den|dan|tan)\s+",
]

POI_INVALID_SUBSTRINGS = {
    "haberde", "olay", "açıklama", "dedi", "oldu", "yaşandı", "meydana geldi",
    "futbol turnuvasının şampiyonu", "vazgeçilmez bir ihtiyaç", "kriminal raporu",
}

NON_LOCAL_LOCATION_HINTS = {
    "ankara", "istanbul", "çağlayan", "moldova", "kişinev", "izmir", "antalya",
    "adana", "bursa", "eskişehir", "konya", "samsun", "trabzon", "edirne",
}


def extract_district(text: str) -> str | None:
    """
    Metinden ilçe adını çıkar.
    BAŞLIKTA geçen ilçe önceliklidir, yoksa içerikte ilk geçen alınır.
    """
    text_lower = text.lower()

    # Tüm ilçelerin metindeki pozisyonlarını bul
    positions = []
    for district in KOCAELI_DISTRICTS:
        dl = district.lower()
        idx = text_lower.find(dl)
        if idx != -1:
            positions.append((idx, district))

    # Pozisyona göre sırala — ilk geçen ilçe öncelikli
    if positions:
        positions.sort(key=lambda x: x[0])
        return positions[0][1]

    # Turkish suffix forms
    for district in KOCAELI_DISTRICTS:
        for suffix in ["'de", "'da", "'te", "'ta", "'den", "'dan",
                        "'nin", "'nın", "'nün", "'nun",
                        " ilçesi", " ilçesinde"]:
            if (district + suffix).lower() in text_lower:
                return district
    return None


def extract_all_districts(text: str) -> list[str]:
    """Metindeki tüm ilçe eşleşmelerini sıra koruyarak döndür."""
    if not text:
        return []
    text_lower = text.lower()
    found = []
    for district in KOCAELI_DISTRICTS:
        if district.lower() in text_lower and district not in found:
            found.append(district)
    return found


def extract_neighborhood_from_list(text: str, district: str = None) -> str | None:
    """Sabit mahalle listesinden eşleşme ara — SADECE bulunan ilçenin mahalleleri."""
    text_lower = text.lower()

    # Önce bulunan ilçenin mahallelerinde ara
    if district and district in DISTRICT_NEIGHBORHOODS:
        for neighborhood in DISTRICT_NEIGHBORHOODS[district]:
            if neighborhood.lower() in text_lower:
                return neighborhood

    # İlçe yoksa tüm mahallelerden ara
    if not district:
        for dist, neighborhoods in DISTRICT_NEIGHBORHOODS.items():
            for neighborhood in neighborhoods:
                if neighborhood.lower() in text_lower:
                    return neighborhood
    return None


def extract_neighborhood_from_regex(text: str) -> str | None:
    """'X Mahallesi' pattern'i ile mahalle adı çıkar."""
    match = MAHALLE_PATTERN.search(text)
    if match:
        name = match.group(1).strip()
        # Geçersiz eşleşmeleri filtrele
        invalid = ["bir", "bu", "o", "her", "hiç", "bazı", "aynı", "diğer", "olay", "yangın", "kaza", "paniği"]
        lowered = name.lower()
        if lowered in invalid:
            return None
        token_count = len(name.split())
        contains_district_name = any(d.lower() in lowered for d in KOCAELI_DISTRICTS)
        if (
            len(name) >= 2
            and len(name) <= 30
            and token_count <= 2
            and not contains_district_name
            and "'" not in name
            and "’" not in name
            and not any(word in lowered for word in invalid)
        ):
            return name
    return None


def extract_all_neighborhoods(text: str, district: str = None) -> list[str]:
    """Metindeki tüm mahalle/semt adaylarını sıra koruyarak döndür."""
    if not text:
        return []

    found = []
    text_lower = text.lower()

    if district and district in DISTRICT_NEIGHBORHOODS:
        for neighborhood in DISTRICT_NEIGHBORHOODS[district]:
            if neighborhood.lower() in text_lower and neighborhood not in found:
                found.append(neighborhood)
    else:
        for neighborhoods in DISTRICT_NEIGHBORHOODS.values():
            for neighborhood in neighborhoods:
                if neighborhood.lower() in text_lower and neighborhood not in found:
                    found.append(neighborhood)

    regex_matches = re.finditer(MAHALLE_PATTERN, text)
    for match in regex_matches:
        candidate = match.group(1).strip()
        token_count = len(candidate.split())
        contains_district_name = any(d.lower() in candidate.lower() for d in KOCAELI_DISTRICTS)
        invalid_parts = ["yangın", "kaza", "paniği", "olayı", "haber", "son dakika"]
        if (
            len(candidate) >= 2
            and token_count <= 2
            and not contains_district_name
            and not any(part in candidate.lower() for part in invalid_parts)
            and candidate not in found
        ):
            found.append(candidate)

    return found


def extract_street_address(text: str) -> str | None:
    """Metinden cadde/sokak bilgisi çıkar."""
    # Full address (Mahalle + Cadde)
    full = FULL_ADDRESS_PATTERN.search(text)
    if full:
        cadde = full.group(2).strip()
        if len(cadde) > 2:
            return cadde + " " + full.group(0).split(cadde)[-1].split()[0]

    # Just cadde/sokak
    match = CADDE_SOKAK_PATTERN.search(text)
    if match:
        result = match.group(0).strip()
        if len(result) >= 5:
            return result
    return None


def extract_all_street_addresses(text: str) -> list[str]:
    """Metindeki tüm cadde/sokak adres adaylarını döndür."""
    if not text:
        return []

    found = []

    for match in re.finditer(FULL_ADDRESS_PATTERN, text):
        cadde = match.group(2).strip()
        if len(cadde) > 2:
            street = cadde + " " + match.group(0).split(cadde)[-1].split()[0]
            if street not in found:
                found.append(street)

    for match in re.finditer(CADDE_SOKAK_PATTERN, text):
        street = match.group(0).strip()
        if len(street) >= 5 and street not in found:
            found.append(street)

    return found


def extract_explicit_coordinates(text: str) -> dict | None:
    """Metin içindeki açık koordinatları bul ve Kocaeli sınırında ise döndür."""
    if not text:
        return None

    for match in re.finditer(COORDINATE_PATTERN, text):
        try:
            lat = float(match.group("lat"))
            lng = float(match.group("lng"))
        except ValueError:
            continue

        if 40.4 <= lat <= 41.3 and 29.1 <= lng <= 30.4:
            return {"lat": lat, "lng": lng}

    return None


def extract_poi_candidates(text: str) -> list[str]:
    """Okul, hastane, cami, park gibi noktasal yer adaylarını çıkar."""
    if not text:
        return []

    found = []

    for pattern in POI_PATTERNS:
        for match in re.finditer(pattern, text):
            candidate = re.sub(r'\s+', ' ', match.group(1)).strip(" ,.-")
            tokens = candidate.split()
            normalized = None
            for suffix in sorted(POI_SUFFIXES, key=len, reverse=True):
                suffix_tokens = suffix.split()
                if len(tokens) >= len(suffix_tokens):
                    for i in range(len(tokens) - len(suffix_tokens), -1, -1):
                        if tokens[i:i + len(suffix_tokens)] == suffix_tokens:
                            start = max(0, i - 4)
                            normalized = " ".join(tokens[start:i + len(suffix_tokens)])
                            break
                if normalized:
                    break
            if normalized:
                candidate = normalized

            # Cümle başı gürültüsünü temizle
            for noise_pattern in POI_LEADING_NOISE_PATTERNS:
                candidate = re.sub(noise_pattern, "", candidate, flags=re.IGNORECASE)

            candidate = re.sub(r"^[^A-ZÇĞİÖŞÜ]+", "", candidate).strip(" ,.-")
            candidate = re.sub(r"\s+", " ", candidate).strip(" ,.-")
            lowered = candidate.lower()
            if len(candidate) < 5:
                continue
            if any(part in lowered for part in POI_INVALID_SUBSTRINGS):
                continue
            if any(hint in lowered for hint in NON_LOCAL_LOCATION_HINTS):
                continue
            if not re.match(r"^[A-ZÇĞİÖŞÜ0-9]", candidate):
                continue
            if "." in candidate[:-1]:
                continue
            if len(candidate.split()) > 6:
                continue
            if candidate not in found:
                found.append(candidate)

    return found


def infer_district_from_neighborhood(neighborhood: str) -> str | None:
    """Mahalle adından ilçeyi çıkar (reverse lookup)."""
    if not neighborhood:
        return None
    return _NEIGHBORHOOD_TO_DISTRICT.get(neighborhood.lower())


def extract_location(title: str, content: str) -> dict | None:
    """
    Haber başlık ve içeriğinden konum bilgisi çıkar.

    Döndürülen dict:
    {
        "location_text": "Geocoding için konum metni",
        "district": "İlçe",
        "neighborhood": "Mahalle/Semt",
        "street": "Sokak/Cadde bilgisi",
    }
    Konum bulunamazsa None döner.
    """
    # Başlıktan ilçe aramaya öncelik ver
    title_district = extract_district(title)
    content_district = extract_district(content) if not title_district else None
    district = title_district or content_district

    combined = f"{title} {content}"
    detected_districts = extract_all_districts(combined)
    explicit_coordinates = extract_explicit_coordinates(combined)
    detected_pois = extract_poi_candidates(combined)

    # Mahalle tespiti — bulunan ilçenin mahallelerinden ara
    neighborhood = extract_neighborhood_from_list(combined, district)
    if not neighborhood:
        neighborhood = extract_neighborhood_from_regex(combined)
    detected_neighborhoods = extract_all_neighborhoods(combined, district)

    # İlçe bulunamadıysa, mahalle→ilçe reverse lookup
    inferred_district = infer_district_from_neighborhood(neighborhood) if neighborhood else None
    if inferred_district and inferred_district != district:
        district = inferred_district
    if not district and neighborhood:
        district = inferred_district
    if district and district not in detected_districts:
        detected_districts.append(district)

    # Hâlâ ilçe yoksa ama "Kocaeli" geçiyorsa
    if not district:
        if "kocaeli" in combined.lower():
            detected_locations = []
            detected_locations.extend(detected_pois)
            if neighborhood:
                detected_locations.append(f"{neighborhood} Mahallesi")
            detected_locations.append("Kocaeli")
            if neighborhood:
                return {
                    "location_text": f"{neighborhood} Mahallesi, Kocaeli, Türkiye",
                    "district": "Kocaeli",
                    "neighborhood": neighborhood,
                    "street": None,
                    "explicit_coordinates": explicit_coordinates,
                    "poi": detected_pois[0] if detected_pois else None,
                    "detected_pois": detected_pois,
                    "detected_districts": ["Kocaeli"],
                    "detected_neighborhoods": [neighborhood],
                    "detected_streets": [],
                    "detected_locations": detected_locations,
                }
            return {
                "location_text": "Kocaeli, Türkiye",
                "district": "Kocaeli",
                "neighborhood": None,
                "street": None,
                "explicit_coordinates": explicit_coordinates,
                "poi": detected_pois[0] if detected_pois else None,
                "detected_pois": detected_pois,
                "detected_districts": ["Kocaeli"],
                "detected_neighborhoods": [],
                "detected_streets": [],
                "detected_locations": detected_locations,
            }
        return None

    # Cadde/Sokak tespiti
    street = extract_street_address(combined)
    detected_streets = extract_all_street_addresses(combined)

    # Location text oluştur
    parts = []
    poi = detected_pois[0] if detected_pois else None
    if poi:
        parts.append(poi)
    if street:
        parts.append(street)
    if neighborhood:
        if "mahallesi" not in neighborhood.lower():
            parts.append(f"{neighborhood} Mahallesi")
        else:
            parts.append(neighborhood)
    if district:
        parts.append(district)
        if district != "Kocaeli":
            parts.append("Kocaeli")
    else:
        parts.append("Kocaeli")
    parts.append("Türkiye")

    location_text = ", ".join(parts)

    detected_locations = []
    detected_locations.extend(detected_pois)
    detected_locations.extend(detected_streets)
    for item in detected_neighborhoods:
        label = item if "mahallesi" in item.lower() else f"{item} Mahallesi"
        if label not in detected_locations:
            detected_locations.append(label)
    for item in detected_districts:
        if item not in detected_locations:
            detected_locations.append(item)

    return {
        "location_text": location_text,
        "district": district,
        "neighborhood": neighborhood,
        "street": street,
        "explicit_coordinates": explicit_coordinates,
        "poi": poi,
        "detected_pois": detected_pois,
        "detected_districts": detected_districts,
        "detected_neighborhoods": detected_neighborhoods,
        "detected_streets": detected_streets,
        "detected_locations": detected_locations,
    }
