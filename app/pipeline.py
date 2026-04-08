"""
Scraping Pipeline Orchestrator
Tüm scraperları çalıştırır, haberleri işler, deduplicate eder ve MongoDB'ye kaydeder.
"""
from datetime import datetime, timedelta
from pymongo.errors import DuplicateKeyError
from app.database import get_news_collection
from app.scrapers.cagdas_scraper import CagdasKocaeliScraper
from app.scrapers.ozgur_scraper import OzgurKocaeliScraper
from app.scrapers.ses_scraper import SesKocaeliScraper
from app.scrapers.yeni_scraper import YeniKocaeliScraper
from app.scrapers.bizimyaka_scraper import BizimYakaScraper
from app.processing.classifier import classify_news
from app.processing.location_extractor import extract_location
from app.processing.geocoder import geocode_location
from app.processing.locality import is_kocaeli_local_news
from app.processing.similarity import merge_duplicate_news, check_similarity_against_existing


ALL_SCRAPERS = [
    CagdasKocaeliScraper,
    OzgurKocaeliScraper,
    SesKocaeliScraper,
    YeniKocaeliScraper,
    BizimYakaScraper,
]


def _build_source_payload(article: dict) -> tuple[list[dict], list[str]]:
    """Haberdeki tüm kaynak ve URL listesini normalize et."""
    sources = article.get("sources") or [{
        "source_name": article.get("source_name", ""),
        "url": article.get("url", ""),
    }]
    all_urls = article.get("all_urls") or [article.get("url", "")]

    unique_sources = []
    for source in sources:
        normalized = {
            "source_name": source.get("source_name", ""),
            "url": source.get("url", ""),
        }
        if normalized not in unique_sources:
            unique_sources.append(normalized)

    unique_urls = []
    for url in all_urls:
        if url and url not in unique_urls:
            unique_urls.append(url)

    return unique_sources, unique_urls


def _merge_into_existing(collection, existing: dict, article: dict) -> bool:
    """Mevcut Mongo kaydına yeni kaynakları ve daha iyi alanları ekle."""
    new_sources, new_urls = _build_source_payload(article)
    existing_sources = existing.get("sources", [])
    existing_urls = existing.get("all_urls", [])

    source_delta = [source for source in new_sources if source not in existing_sources]
    url_delta = [url for url in new_urls if url not in existing_urls]

    update_doc = {}
    if source_delta:
        update_doc.setdefault("$addToSet", {})["sources"] = {"$each": source_delta}
    if url_delta:
        update_doc.setdefault("$addToSet", {})["all_urls"] = {"$each": url_delta}

    set_fields = {}
    if existing.get("lat") is None and article.get("lat") is not None:
        set_fields["lat"] = article["lat"]
        set_fields["lng"] = article["lng"]
    if not existing.get("location_text") and article.get("location_text"):
        set_fields["location_text"] = article["location_text"]
    if not existing.get("district") and article.get("district"):
        set_fields["district"] = article["district"]
    if not existing.get("neighborhood") and article.get("neighborhood"):
        set_fields["neighborhood"] = article["neighborhood"]
    if not existing.get("street") and article.get("street"):
        set_fields["street"] = article["street"]
    if not existing.get("poi") and article.get("poi"):
        set_fields["poi"] = article["poi"]
    if not existing.get("detected_pois") and article.get("detected_pois"):
        set_fields["detected_pois"] = article["detected_pois"]
    if not existing.get("detected_locations") and article.get("detected_locations"):
        set_fields["detected_locations"] = article["detected_locations"]
    if not existing.get("detected_districts") and article.get("detected_districts"):
        set_fields["detected_districts"] = article["detected_districts"]
    if not existing.get("detected_neighborhoods") and article.get("detected_neighborhoods"):
        set_fields["detected_neighborhoods"] = article["detected_neighborhoods"]
    if not existing.get("detected_streets") and article.get("detected_streets"):
        set_fields["detected_streets"] = article["detected_streets"]
    if len(article.get("content", "")) > len(existing.get("content", "")):
        set_fields["content"] = article["content"][:5000]

    if set_fields:
        update_doc["$set"] = set_fields

    if not update_doc:
        return False

    collection.update_one({"_id": existing["_id"]}, update_doc)
    return True


def _find_similar_existing_article(collection, article: dict) -> dict | None:
    """
    Veritabanındaki son kayıtlar arasında aynı kategori ve yakın tarihte
    embedding tabanlı benzerlik arar.
    """
    query = {}
    if article.get("category"):
        query["category"] = article["category"]

    published_date = article.get("published_date")
    if isinstance(published_date, datetime):
        query["published_date"] = {
            "$gte": published_date - timedelta(days=7),
            "$lte": published_date + timedelta(days=7),
        }

    candidates = list(collection.find(
        query,
        {
            "_id": 1,
            "title": 1,
            "content": 1,
            "sources": 1,
            "all_urls": 1,
            "lat": 1,
            "lng": 1,
            "location_text": 1,
            "district": 1,
            "neighborhood": 1,
            "street": 1,
        },
    ).sort("published_date", -1).limit(250))

    return check_similarity_against_existing(article, candidates)


def run_scraping_pipeline(days: int = 3) -> dict:
    """
    Tam scraping pipeline'ı:
    1. Tüm kaynaklardan haberleri çek
    2. Sınıflandır
    3. Konum çıkar
    4. Geocode et
    5. Benzerlik analizi yap (batch içi — embedding tabanlı)
    6. MongoDB'ye kaydet (URL duplicate kontrolü ile)
    """
    print("=" * 60)
    print(f"SCRAPING PIPELINE BAŞLATILIYOR - Son {days} gün")
    print("=" * 60)

    # Step 1: Scrape all sources
    all_articles = []
    for ScraperClass in ALL_SCRAPERS:
        try:
            scraper = ScraperClass()
            articles = scraper.scrape(days=days)
            all_articles.extend(articles)
            print(f"  [{ScraperClass.__name__}] {len(articles)} haber çekildi")
        except Exception as e:
            print(f"[HATA] {ScraperClass.__name__}: {e}")
            import traceback
            traceback.print_exc()

    print(f"\nToplam çekilen haber: {len(all_articles)}")

    if not all_articles:
        return {"total_scraped": 0, "total_saved": 0, "duplicates_removed": 0}

    # Step 2: Classify each article (sadece 5 zorunlu kategori)
    print("\n--- Sınıflandırma ---")
    classified = []
    skipped = 0
    for article in all_articles:
        category = classify_news(article["title"], article["content"])
        if category:
            article["category"] = category
            classified.append(article)
        else:
            skipped += 1

    print(f"Sınıflandırılan: {len(classified)}, Atlanan (kategori dışı): {skipped}")

    if not classified:
        return {"total_scraped": len(all_articles), "total_saved": 0, "duplicates_removed": 0}

    # Step 3: Extract location from ALL classified articles
    print("\n--- Konum Çıkarımı ---")
    for article in classified:
        location = extract_location(article["title"], article["content"])
        if location:
            article["location_text"] = location["location_text"]
            article["district"] = location["district"]
            article["neighborhood"] = location.get("neighborhood")
            article["street"] = location.get("street")
            article["poi"] = location.get("poi")
            article["explicit_coordinates"] = location.get("explicit_coordinates")
            article["detected_pois"] = location.get("detected_pois", [])
            article["detected_locations"] = location.get("detected_locations", [])
            article["detected_districts"] = location.get("detected_districts", [])
            article["detected_neighborhoods"] = location.get("detected_neighborhoods", [])
            article["detected_streets"] = location.get("detected_streets", [])

            # Sadece genel "Kocaeli" seviyesi bulunduysa haritada yanlış merkez işaretlememek için
            # koordinat üretmeyiz; yine de tespit edilen konumları veritabanında saklarız.
            if (
                article["district"] == "Kocaeli"
                and not article.get("neighborhood")
                and not article.get("street")
                and not article.get("explicit_coordinates")
            ):
                article["location_text"] = None
        else:
            article["location_text"] = None
            article["district"] = None
            article["neighborhood"] = None
            article["street"] = None
            article["poi"] = None
            article["explicit_coordinates"] = None
            article["detected_pois"] = []
            article["detected_locations"] = []
            article["detected_districts"] = []
            article["detected_neighborhoods"] = []
            article["detected_streets"] = []
            article["lat"] = None
            article["lng"] = None

    located_count = sum(1 for a in classified if a.get("location_text"))
    print(f"Konumu bulunan: {located_count}/{len(classified)}")

    print("\n--- Yerellik Doğrulama ---")
    local_only = []
    skipped_non_local = 0
    for article in classified:
        if is_kocaeli_local_news(article):
            local_only.append(article)
        else:
            skipped_non_local += 1
    classified = local_only
    print(f"Kocaeli yerel olarak tutulan: {len(classified)}, Elenen ulusal/genel: {skipped_non_local}")

    if not classified:
        return {
            "total_scraped": len(all_articles),
            "total_classified": 0,
            "total_located": 0,
            "duplicates_removed": 0,
            "skipped_non_local": skipped_non_local,
            "total_saved": 0,
        }

    # Step 4: Geocode — only for articles with location text
    print("\n--- Geocoding (Google Geocoding API) ---")
    geocoded_count = 0
    for article in classified:
        if article.get("location_text"):
            try:
                if article.get("explicit_coordinates"):
                    coords = article["explicit_coordinates"]
                else:
                    query_variants = []
                    for poi in article.get("detected_pois", []):
                        parts = [poi]
                        if article.get("street"):
                            parts.append(article["street"])
                        if article.get("neighborhood"):
                            parts.append(f"{article['neighborhood']} Mahallesi")
                        if article.get("district"):
                            parts.append(article["district"])
                        parts.extend(["Kocaeli", "Türkiye"])
                        query_variants.append(", ".join(parts))
                    for street in article.get("detected_streets", []):
                        parts = [street]
                        if article.get("neighborhood"):
                            parts.append(f"{article['neighborhood']} Mahallesi")
                        if article.get("district"):
                            parts.append(article["district"])
                        parts.extend(["Kocaeli", "Türkiye"])
                        query_variants.append(", ".join(parts))
                    for neighborhood in article.get("detected_neighborhoods", []):
                        query_variants.append(f"{neighborhood} Mahallesi, {article.get('district', 'Kocaeli')}, Kocaeli, Türkiye")

                    coords = geocode_location(article["location_text"], query_variants=query_variants)
                if coords:
                    article["lat"] = coords["lat"]
                    article["lng"] = coords["lng"]
                    geocoded_count += 1
                else:
                    article["lat"] = None
                    article["lng"] = None
            except Exception as e:
                print(f"  ✗ Geocode hatası: {e}")
                article["lat"] = None
                article["lng"] = None

    print(f"Geocode başarılı: {geocoded_count}/{located_count}")

    # Step 5: Batch içi benzerlik analizi (embedding tabanlı)
    print("\n--- Embedding Tabanlı Benzerlik Analizi ---")
    before_count = len(classified)
    try:
        merged = merge_duplicate_news(classified)
    except Exception as e:
        print(f"  Benzerlik analizi hatası: {e}")
        merged = classified
    duplicates_removed = before_count - len(merged)
    print(f"Birleştirilen tekrar: {duplicates_removed}")

    # Step 6: Save to MongoDB (URL duplicate kontrolü)
    print("\n--- MongoDB'ye Kayıt ---")
    collection = get_news_collection()
    saved = 0
    updated = 0
    skipped_geocode = 0

    for article in merged:
        if article.get("location_text") and (
            article.get("lat") is None or article.get("lng") is None
        ):
            skipped_geocode += 1
            print(f"  ↷ Geocode başarısız olduğu için kaydedilmedi: {article.get('title', '')[:70]}")
            continue

        sources, all_urls = _build_source_payload(article)
        doc = {
            "title": article["title"],
            "content": article["content"][:5000] if article.get("content") else "",
            "category": article.get("category"),
            "published_date": article.get("published_date"),
            "source_name": article.get("source_name", ""),
            "url": article.get("url", ""),
            "sources": sources,
            "all_urls": all_urls,
            "location_text": article.get("location_text"),
            "district": article.get("district"),
            "neighborhood": article.get("neighborhood"),
            "street": article.get("street"),
            "poi": article.get("poi"),
            "detected_pois": article.get("detected_pois", []),
            "detected_locations": article.get("detected_locations", []),
            "detected_districts": article.get("detected_districts", []),
            "detected_neighborhoods": article.get("detected_neighborhoods", []),
            "detected_streets": article.get("detected_streets", []),
            "lat": article.get("lat"),
            "lng": article.get("lng"),
            "scraped_at": datetime.now(),
        }

        try:
            existing = collection.find_one({"url": doc["url"]})
            if existing:
                if _merge_into_existing(collection, existing, article):
                    updated += 1
                continue

            similar_existing = _find_similar_existing_article(collection, article)
            if similar_existing:
                if _merge_into_existing(collection, similar_existing, article):
                    updated += 1
            else:
                collection.insert_one(doc)
                saved += 1
        except DuplicateKeyError:
            pass
        except Exception as e:
            print(f"  Kayıt hatası: {e}")

    print(f"\n{'=' * 60}")
    print(
        f"SONUÇ: {saved} yeni haber kaydedildi, {updated} güncellendi, "
        f"{duplicates_removed} tekrar birleştirildi, {skipped_geocode} geocode başarısız kayıt elendi"
    )
    print(f"{'=' * 60}")

    return {
        "total_scraped": len(all_articles),
        "total_classified": len(classified),
        "total_located": located_count,
        "total_geocoded": geocoded_count,
        "skipped_non_local": skipped_non_local,
        "duplicates_removed": duplicates_removed,
        "skipped_geocode": skipped_geocode,
        "total_saved": saved,
        "total_updated": updated,
    }
