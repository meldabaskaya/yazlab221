"""
API Routes - FastAPI endpoints
GET /api/news - Haberleri filtreli listele
POST /api/scrape - Scraping işlemini tetikle
GET /api/news/stats - İstatistikler
"""
from datetime import datetime, timedelta
from fastapi import APIRouter, Query, BackgroundTasks
from app.database import get_news_collection
from app.pipeline import run_scraping_pipeline

router = APIRouter(prefix="/api")

# Track scraping status
scraping_status = {"running": False, "last_run": None, "message": ""}


@router.get("/news")
async def get_news(
    category: str = Query(None, description="Haber türü filtresi"),
    district: str = Query(None, description="İlçe filtresi"),
    start_date: str = Query(None, description="Başlangıç tarihi (YYYY-MM-DD)"),
    end_date: str = Query(None, description="Bitiş tarihi (YYYY-MM-DD)"),
    page: int = Query(1, ge=1),
    limit: int = Query(1000, ge=1, le=2000),
):
    """Haberleri filtrelerle getir."""
    collection = get_news_collection()
    query = {}

    if category:
        query["category"] = category

    if district:
        query["district"] = district

    if start_date or end_date:
        date_query = {}
        if start_date:
            try:
                date_query["$gte"] = datetime.strptime(start_date, "%Y-%m-%d")
            except ValueError:
                pass
        if end_date:
            try:
                date_query["$lte"] = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
            except ValueError:
                pass
        if date_query:
            query["published_date"] = date_query

    # Return all news (frontend handles map markers vs sidebar display)

    skip = (page - 1) * limit
    total = collection.count_documents(query)

    news_cursor = collection.find(
        query,
        {"_id": 0}  # Exclude MongoDB _id
    ).sort("published_date", -1).skip(skip).limit(limit)

    news_list = []
    for doc in news_cursor:
        # Convert datetime to string for JSON
        if isinstance(doc.get("published_date"), datetime):
            doc["published_date"] = doc["published_date"].strftime("%Y-%m-%d %H:%M")
        news_list.append(doc)

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "news": news_list,
    }


@router.get("/news/all")
async def get_all_news(
    category: str = Query(None),
    district: str = Query(None),
    start_date: str = Query(None),
    end_date: str = Query(None),
):
    """Tüm haberleri getir (harita üzerinde gösterim için, koordinatsız da dahil)."""
    collection = get_news_collection()
    query = {}

    if category:
        query["category"] = category
    if district:
        query["district"] = district
    if start_date or end_date:
        date_query = {}
        if start_date:
            try:
                date_query["$gte"] = datetime.strptime(start_date, "%Y-%m-%d")
            except ValueError:
                pass
        if end_date:
            try:
                date_query["$lte"] = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
            except ValueError:
                pass
        if date_query:
            query["published_date"] = date_query

    news_cursor = collection.find(query, {"_id": 0}).sort("published_date", -1)

    news_list = []
    for doc in news_cursor:
        if isinstance(doc.get("published_date"), datetime):
            doc["published_date"] = doc["published_date"].strftime("%Y-%m-%d %H:%M")
        news_list.append(doc)

    return {"total": len(news_list), "news": news_list}


@router.get("/news/stats")
async def get_stats():
    """Haber istatistiklerini getir."""
    collection = get_news_collection()

    # Category counts
    pipeline_categories = [
        {"$group": {"_id": "$category", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    category_stats = list(collection.aggregate(pipeline_categories))

    # District counts
    pipeline_districts = [
        {"$match": {"district": {"$ne": None}}},
        {"$group": {"_id": "$district", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    district_stats = list(collection.aggregate(pipeline_districts))

    # Source counts
    pipeline_sources = [
        {"$group": {"_id": "$source_name", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    source_stats = list(collection.aggregate(pipeline_sources))

    total = collection.count_documents({})
    with_coords = collection.count_documents({"lat": {"$ne": None}, "lng": {"$ne": None}})

    return {
        "total_news": total,
        "with_coordinates": with_coords,
        "without_coordinates": total - with_coords,
        "categories": [{"name": s["_id"] or "Sınıflandırılmamış", "count": s["count"]} for s in category_stats],
        "districts": [{"name": s["_id"], "count": s["count"]} for s in district_stats],
        "sources": [{"name": s["_id"], "count": s["count"]} for s in source_stats],
    }


@router.get("/districts")
async def get_districts():
    """Mevcut ilçelerin listesini döndür."""
    collection = get_news_collection()
    districts = collection.distinct("district", {"district": {"$ne": None}})
    return {"districts": sorted(districts)}


@router.post("/scrape")
async def trigger_scrape(background_tasks: BackgroundTasks, days: int = Query(3, ge=1, le=30)):
    """Scraping işlemini arka planda başlat."""
    global scraping_status

    if scraping_status["running"]:
        return {"status": "already_running", "message": "Scraping zaten devam ediyor."}

    scraping_status["running"] = True
    scraping_status["message"] = "Scraping başlatılıyor..."

    background_tasks.add_task(_run_scrape, days)

    return {"status": "started", "message": f"Son {days} gün için scraping başlatıldı."}


@router.get("/scrape/status")
async def get_scrape_status():
    """Scraping durumunu kontrol et."""
    return scraping_status


def _run_scrape(days: int):
    """Background task for scraping (sync, runs in threadpool)."""
    global scraping_status
    try:
        scraping_status["message"] = "Haberler çekiliyor..."
        result = run_scraping_pipeline(days=days)
        scraping_status["message"] = f"Tamamlandı! {result.get('total_saved', 0)} yeni haber kaydedildi."
        scraping_status["last_run"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        scraping_status["result"] = result
    except Exception as e:
        import traceback
        traceback.print_exc()
        scraping_status["message"] = f"Hata: {str(e)}"
    finally:
        scraping_status["running"] = False


@router.delete("/clear")
async def clear_database():
    """Veritabanındaki tüm haberleri ve geocache'i temizle."""
    from app.database import get_geocache_collection
    news = get_news_collection()
    geocache = get_geocache_collection()
    news_count = news.count_documents({})
    news.delete_many({})
    geocache.delete_many({})
    return {"status": "cleared", "deleted": news_count}


@router.post("/clear-and-scrape")
async def clear_and_scrape(background_tasks: BackgroundTasks, days: int = Query(3, ge=1, le=30)):
    """Veritabanını temizle ve yeniden scrape et."""
    global scraping_status

    if scraping_status["running"]:
        return {"status": "already_running", "message": "Scraping zaten devam ediyor."}

    # Clear DB first
    from app.database import get_geocache_collection
    news = get_news_collection()
    geocache = get_geocache_collection()
    deleted = news.count_documents({})
    news.delete_many({})
    geocache.delete_many({})

    scraping_status["running"] = True
    scraping_status["message"] = f"Veritabanı temizlendi ({deleted} haber silindi). Yeniden çekiliyor..."

    background_tasks.add_task(_run_scrape, days)

    return {"status": "started", "message": f"Veritabanı temizlendi, son {days} gün için scraping başlatıldı."}
