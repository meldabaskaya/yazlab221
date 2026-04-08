"""
Geocoding Modülü
Konum metinlerini enlem/boylam koordinatlarına dönüştürür.
Nominatim (OpenStreetMap) birincil geocoding servisi olarak kullanılır.
Google Geocoding API desteklenir (etkinse otomatik kullanılır).
Sonuçlar MongoDB'de önbelleğe alınarak gereksiz API çağrıları önlenir.

Kocaeli sınırları (doğrulama için):
  Kuzey: ~41.0, Güney: ~40.5, Batı: ~29.2, Doğu: ~30.3
"""
import os
import time
import requests
from dotenv import load_dotenv
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError
from app.database import get_geocache_collection

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")
GOOGLE_GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"

# Google API durumu — REQUEST_DENIED alınırsa tekrar deneme
_google_api_available = True

# Nominatim geocoder instance (reuse for connection pooling)
_nominatim = Nominatim(user_agent="kocaeli_haber_izleme_v3", timeout=10)

# Rate limiting
_last_request_time = 0
_MIN_DELAY = 1.1  # Nominatim: max 1 request/second

# Kocaeli coordinate bounds for validation
KOCAELI_BOUNDS = {
    "lat_min": 40.4,
    "lat_max": 41.3,
    "lng_min": 29.1,
    "lng_max": 30.4,
}


def _rate_limit():
    """Nominatim rate limiting — 1 istek/saniye."""
    global _last_request_time
    now = time.time()
    elapsed = now - _last_request_time
    if elapsed < _MIN_DELAY:
        time.sleep(_MIN_DELAY - elapsed)
    _last_request_time = time.time()


def _is_in_kocaeli(lat: float, lng: float) -> bool:
    """Koordinatların Kocaeli sınırları içinde olup olmadığını kontrol et."""
    return (
        KOCAELI_BOUNDS["lat_min"] <= lat <= KOCAELI_BOUNDS["lat_max"]
        and KOCAELI_BOUNDS["lng_min"] <= lng <= KOCAELI_BOUNDS["lng_max"]
    )


def _try_nominatim(query: str) -> dict | None:
    """Nominatim (OpenStreetMap) ile geocoding."""
    try:
        _rate_limit()
        location = _nominatim.geocode(
            query,
            exactly_one=True,
            language="tr",
            country_codes="tr",
        )
        if location and _is_in_kocaeli(location.latitude, location.longitude):
            return {
                "lat": location.latitude,
                "lng": location.longitude,
                "display_name": location.address,
                "provider_types": [],
            }
    except GeocoderTimedOut:
        print(f"  ⚠ Nominatim zaman aşımı: {query[:50]}...")
    except GeocoderServiceError as e:
        print(f"  ⚠ Nominatim servis hatası: {e}")
    except Exception as e:
        print(f"  ⚠ Nominatim hatası: {e}")
    return None


def _try_google(query: str) -> dict | None:
    """Google Geocoding API ile geocoding (etkinse)."""
    global _google_api_available

    if not GOOGLE_API_KEY or not _google_api_available:
        return None

    try:
        params = {
            "address": query,
            "key": GOOGLE_API_KEY,
            "language": "tr",
            "region": "tr",
            "bounds": "40.4,29.1|41.3,30.4",
            "components": "administrative_area:Kocaeli|country:TR",
        }
        response = requests.get(GOOGLE_GEOCODE_URL, params=params, timeout=10)
        data = response.json()

        if data.get("status") == "OK" and data.get("results"):
            result = data["results"][0]
            location = result["geometry"]["location"]
            lat = location["lat"]
            lng = location["lng"]
            if _is_in_kocaeli(lat, lng):
                return {
                    "lat": lat,
                    "lng": lng,
                    "display_name": result.get("formatted_address", ""),
                    "provider_types": result.get("types", []),
                }

        elif data.get("status") == "REQUEST_DENIED":
            # API key yetkisiz — bir daha deneme
            print(f"  ⚠ Google Geocoding API yetkisiz, Nominatim kullanılacak.")
            _google_api_available = False
            return None

    except Exception as e:
        print(f"  ⚠ Google Geocoding hatası: {e}")
    return None


def _normalize_queries(location_text: str, query_variants: list[str] | None = None) -> list[str]:
    """Geocode için kullanılacak sorguları tekilleştir ve sırala."""
    queries = []
    seen = set()

    def add_query(query: str | None):
        if not query:
            return
        normalized = query.strip(" ,")
        if len(normalized) < 3:
            return
        if normalized not in seen:
            seen.add(normalized)
            queries.append(normalized)

    add_query(location_text)

    parts = [p.strip() for p in location_text.split(",")]
    if len(parts) > 3:
        add_query(", ".join(parts[1:]))
    if len(parts) > 2:
        add_query(", ".join(parts[-3:]))
    if len(parts) >= 2:
        add_query(", ".join(parts[-2:]))

    for query in query_variants or []:
        add_query(query)

    queries.sort(key=lambda q: (-len(q.split(",")), -len(q)))
    return queries


def _score_result(query: str, result: dict) -> tuple[int, int]:
    """
    Daha spesifik sorguyu ve daha uzun adres karşılığını tercih et.
    Büyük skor daha iyi kabul edilir.
    """
    display_name = (result.get("display_name") or "").lower()
    query_parts = [part.strip().lower() for part in query.split(",") if part.strip()]
    match_count = sum(1 for part in query_parts if part in display_name)
    types = set(result.get("provider_types") or [])
    specificity_bonus = 0
    if "point_of_interest" in types or "establishment" in types or "school" in types or "hospital" in types:
        specificity_bonus += 3
    if "route" in types or "street_address" in types or "premise" in types or "subpremise" in types:
        specificity_bonus += 2
    if "neighborhood" in types or "sublocality" in types:
        specificity_bonus += 1
    return match_count, specificity_bonus + len(display_name)


def _normalize_text(value: str) -> str:
    return (
        (value or "")
        .lower()
        .replace("mahallesi", "")
        .replace("mah.", "")
        .replace("cad.", "caddesi")
        .replace("sok.", "sokağı")
        .replace("bulv.", "bulvarı")
        .strip(" ,")
    )


def _result_matches_query(query: str, result: dict) -> bool:
    """
    Çok spesifik sorgularda, dönen sonucun sorgudaki ana yer adını gerçekten içerdiğini doğrula.
    Böylece okul/hastane geçen sorgular ilçe merkezine düşmez.
    """
    normalized_query = _normalize_text(query)
    normalized_display = _normalize_text(result.get("display_name", ""))
    parts = [part.strip() for part in normalized_query.split(",") if part.strip()]
    if not parts:
        return False

    main_part = parts[0]
    tokens = [token for token in main_part.split() if len(token) >= 3]

    # Okul/hastane/park/sokak gibi spesifik sorgular için daha sıkı eşleşme iste
    specific_markers = (
        "okulu", "lisesi", "hastanesi", "parkı", "stadyumu", "adliyesi",
        "kavşağı", "köprüsü", "caddesi", "sokağı", "bulvarı", "merkezi",
    )
    if any(marker in normalized_query for marker in specific_markers):
        if main_part not in normalized_display:
            token_hits = sum(1 for token in tokens if token in normalized_display)
            return token_hits >= min(2, len(tokens))

    district_hits = sum(
        1 for part in parts[1:] if len(part) >= 3 and part in normalized_display
    )
    return district_hits >= max(1, min(2, len(parts) - 1))


def geocode_location(location_text: str, query_variants: list[str] | None = None) -> dict | None:
    """
    Konum metnini koordinatlara dönüştür.

    Çok aşamalı strateji:
      1. Cache kontrol (aynı konum için tekrar API çağrısı yapılmaz)
      2. Nominatim ile tam metin sorgula
      3. Nominatim ile parçalı sorgular (mahalle+ilçe, sadece ilçe)
      4. Google Geocoding API (etkinse) fallback

    Returns:
        {"lat": float, "lng": float} veya None
    """
    if not location_text:
        return None

    geocache = get_geocache_collection()

    # Check cache — Aynı konum için gereksiz tekrar API çağrısı yapılmaz
    cached = geocache.find_one({"location_text": location_text})
    if cached:
        if cached.get("lat") is not None:
            return {"lat": cached["lat"], "lng": cached["lng"]}
        else:
            return None  # Daha önce başarısız olmuş

    queries = _normalize_queries(location_text, query_variants=query_variants)

    # 1. Google ile dene (anahtar varsa daha doğru sonuç öncelikli)
    candidates = []
    if _google_api_available and GOOGLE_API_KEY:
        for query in queries:
            result = _try_google(query)
            if result and _result_matches_query(query, result):
                candidates.append((query, result, "google"))

    # 2. Nominatim fallback
    if not candidates:
        for query in queries:
            result = _try_nominatim(query)
            if result and _result_matches_query(query, result):
                candidates.append((query, result, "nominatim"))

    result = None
    if candidates:
        query, result, provider = max(candidates, key=lambda item: _score_result(item[0], item[1]))
        label = "Google" if provider == "google" else "Geocode"
        print(f"  ✓ {label}: {query[:50]}... → ({result['lat']:.5f}, {result['lng']:.5f})")

    # Cache sonucu (başarılı veya başarısız)
    if result:
        geocache.update_one(
            {"location_text": location_text},
            {"$set": {
                "location_text": location_text,
                "lat": result["lat"],
                "lng": result["lng"],
                "display_name": result.get("display_name", ""),
            }},
            upsert=True,
        )
        return {"lat": result["lat"], "lng": result["lng"]}
    else:
        print(f"  ✗ Geocode başarısız: {location_text[:60]}...")
        geocache.update_one(
            {"location_text": location_text},
            {"$set": {
                "location_text": location_text,
                "lat": None,
                "lng": None,
            }},
            upsert=True,
        )
        return None
