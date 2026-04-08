"""
Metin Benzerliği Analizi Modülü (Embedding Tabanlı)

TF-IDF embedding vektörleri + Cosine Similarity ile haberler arası
embedding tabanlı benzerlik ölçümü yapılır.

Yöntem:
  1. Her haber metni TF-IDF vektörüne (embedding) dönüştürülür.
  2. Cosine Similarity ile embedding vektörleri karşılaştırılır.
  3. %90 ve üzerinde benzerlik oranına sahip haberler aynı haber olarak kabul edilir.
  4. Aynı haber birden fazla kaynakta varsa, kaynak bilgileri birleştirilir.

TF-IDF (Term Frequency - Inverse Document Frequency) tabanlı embedding yöntemi,
her metni n-gram özellik vektörü (embedding) olarak temsil eder ve bu vektörler
arasındaki cosine benzerliği hesaplanır.
"""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

SIMILARITY_THRESHOLD = 0.90


def compute_text_embeddings(texts: list[str]):
    """
    Metin listesini TF-IDF embedding vektörlerine dönüştür.
    
    Returns:
        TF-IDF sparse matrix (embedding vektörleri) ve vectorizer
    """
    if not texts or len(texts) < 1:
        return None, None

    vectorizer = TfidfVectorizer(
        max_features=5000,
        ngram_range=(1, 2),
        min_df=1,
        max_df=0.95,
    )

    tfidf_matrix = vectorizer.fit_transform(texts)
    return tfidf_matrix, vectorizer


def compute_similarity_matrix(texts: list[str]) -> np.ndarray:
    """
    Metin listesi için TF-IDF embedding tabanlı benzerlik matrisi hesapla.
    """
    if not texts or len(texts) < 2:
        return np.array([])

    embeddings, _ = compute_text_embeddings(texts)
    if embeddings is None:
        return np.array([])

    similarity_matrix = cosine_similarity(embeddings)
    return similarity_matrix


def find_duplicate_groups(news_list: list[dict]) -> list[list[int]]:
    """
    Haber listesinde embedding tabanlı benzerlik analizi ile
    aynı haberleri grupla.
    Her haber dict'inde 'title' ve 'content' alanları olmalıdır.
    
    Returns:
        Benzer haberler grupları (her grup, index listesi)
    """
    if len(news_list) < 2:
        return []

    # Combine title and content for embedding computation
    texts = [f"{n.get('title', '')} {n.get('content', '')}" for n in news_list]
    
    sim_matrix = compute_similarity_matrix(texts)
    if sim_matrix.size == 0:
        return []

    n = len(texts)
    visited = set()
    groups = []

    for i in range(n):
        if i in visited:
            continue
        group = [i]
        visited.add(i)
        for j in range(i + 1, n):
            if j in visited:
                continue
            if sim_matrix[i][j] >= SIMILARITY_THRESHOLD:
                group.append(j)
                visited.add(j)
        if len(group) > 1:
            groups.append(group)

    return groups


def check_similarity_against_existing(new_article: dict, existing_articles: list[dict]) -> dict | None:
    """
    Yeni bir haberi mevcut (veritabanındaki) haberlerle karşılaştır.
    Embedding tabanlı benzerlik ölçümü yaparak, %90+ benzerlik varsa
    en benzer mevcut haberi döndürür.
    
    Args:
        new_article: Yeni çekilen haber dict'i
        existing_articles: Veritabanındaki mevcut haber dict'leri
    
    Returns:
        En benzer mevcut haber dict'i veya None
    """
    if not existing_articles:
        return None
    
    new_text = f"{new_article.get('title', '')} {new_article.get('content', '')}"
    
    # Mevcut haberlerin metinlerini oluştur
    existing_texts = [
        f"{a.get('title', '')} {a.get('content', '')}" 
        for a in existing_articles
    ]
    
    all_texts = [new_text] + existing_texts
    
    try:
        embeddings, _ = compute_text_embeddings(all_texts)
        if embeddings is None:
            return None
        
        # Yeni haberin embedding'i vs mevcut haberlerin embedding'leri
        new_embedding = embeddings[0:1]
        existing_embeddings = embeddings[1:]
        
        similarities = cosine_similarity(new_embedding, existing_embeddings)[0]
        
        max_idx = np.argmax(similarities)
        max_sim = similarities[max_idx]
        
        if max_sim >= SIMILARITY_THRESHOLD:
            return existing_articles[max_idx]
    except Exception as e:
        print(f"  Benzerlik kontrolü hatası: {e}")
    
    return None


def merge_duplicate_news(news_list: list[dict]) -> list[dict]:
    """
    Benzer haberleri embedding tabanlı benzerlik analizi ile birleştir.
    Aynı haber birden fazla kaynakta varsa, kaynakları tek bir kayıt altında topla.
    
    Returns:
        Birleştirilmiş haber listesi
    """
    if len(news_list) < 2:
        return news_list

    groups = find_duplicate_groups(news_list)
    
    # Track which indices are merged
    merged_indices = set()
    merged_news = []

    for group in groups:
        # Use the first news as the primary
        primary = news_list[group[0]].copy()
        
        # Collect all sources
        sources = []
        all_urls = []
        
        for idx in group:
            item = news_list[idx]
            source_info = {
                "source_name": item.get("source_name", ""),
                "url": item.get("url", ""),
            }
            if source_info not in sources:
                sources.append(source_info)
            if item.get("url") and item["url"] not in all_urls:
                all_urls.append(item["url"])
            merged_indices.add(idx)
        
        primary["sources"] = sources
        primary["all_urls"] = all_urls
        # Keep the most detailed content (longest)
        longest_content = max(
            (news_list[idx].get("content", "") for idx in group),
            key=len,
            default=""
        )
        primary["content"] = longest_content
        
        # Use the best location data (prefer one with coordinates)
        for idx in group:
            item = news_list[idx]
            if item.get("lat") and item.get("lng"):
                primary["lat"] = item["lat"]
                primary["lng"] = item["lng"]
                primary["location_text"] = item.get("location_text")
                primary["district"] = item.get("district")
                primary["neighborhood"] = item.get("neighborhood")
                primary["street"] = item.get("street")
                break
        
        merged_news.append(primary)

    # Add unmerged news
    for i, news in enumerate(news_list):
        if i not in merged_indices:
            if "sources" not in news:
                news["sources"] = [{
                    "source_name": news.get("source_name", ""),
                    "url": news.get("url", ""),
                }]
                news["all_urls"] = [news.get("url", "")]
            merged_news.append(news)

    return merged_news
