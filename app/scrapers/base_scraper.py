"""
Base Scraper - Tüm haber sitesi scraper'ları için temel sınıf.
httpx (HTTP/2 destekli) kullanarak Cloudflare korumasını aşar.
"""
import httpx
import time
import re
import json
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from app.processing.cleaner import clean_text, clean_title
from app.scrapers.browser_fetcher import fetch_html_with_browser


class BaseScraper(ABC):
    """Abstract base class for all news scrapers."""

    MAX_ARTICLES = 200

    def __init__(self):
        self.client = httpx.Client(
            http2=True,
            follow_redirects=True,
            timeout=15,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
                "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
                # Brotli (br) bazı ortamlarda ek çözücü gerektiriyor; ham binary dönmesini önlemek için kapatıldı.
                "Accept-Encoding": "gzip, deflate",
                "Connection": "keep-alive",
                "Cache-Control": "max-age=0",
                "Sec-Ch-Ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
                "Sec-Ch-Ua-Mobile": "?0",
                "Sec-Ch-Ua-Platform": '"macOS"',
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Site": "none",
                "Sec-Fetch-User": "?1",
                "Upgrade-Insecure-Requests": "1",
            },
        )
        self.delay = 0.8

    @property
    @abstractmethod
    def source_name(self) -> str:
        pass

    @property
    @abstractmethod
    def base_url(self) -> str:
        pass

    @property
    def category_pages(self) -> list[str]:
        """Override in subclass to add category pages to scrape."""
        return []

    def fetch_page(self, url: str, retries: int = 3) -> BeautifulSoup | None:
        for attempt in range(retries):
            try:
                time.sleep(self.delay)
                response = self.client.get(url)

                if response.status_code == 200:
                    if self._is_bot_challenge(response.text, response.headers):
                        print(f"    ⚠ Bot challenge algılandı: {url[:60]}... (deneme {attempt+1}/{retries})")
                        browser_html = fetch_html_with_browser(url)
                        if browser_html:
                            print(f"    ✓ Browser fallback başarılı: {url[:60]}...")
                            return BeautifulSoup(browser_html, 'lxml')
                        time.sleep(3 + attempt * 3)
                        continue
                    return BeautifulSoup(response.text, 'lxml')
                elif response.status_code == 404:
                    return None
                elif response.status_code == 403:
                    print(f"    ⚠ 403 engeli: {url[:60]}... (deneme {attempt+1}/{retries})")
                    browser_html = fetch_html_with_browser(url)
                    if browser_html:
                        print(f"    ✓ Browser fallback başarılı: {url[:60]}...")
                        return BeautifulSoup(browser_html, 'lxml')
                    time.sleep(3 + attempt * 3)
                else:
                    print(f"    ⚠ HTTP {response.status_code}: {url[:60]}...")
                    time.sleep(1)
            except httpx.TimeoutException:
                print(f"    ⚠ Zaman aşımı: {url[:60]}... (deneme {attempt+1}/{retries})")
                time.sleep(2)
            except Exception as e:
                if attempt == retries - 1:
                    print(f"    ✗ Bağlantı hatası: {url[:60]}... - {e}")
                time.sleep(1)
        return None

    @staticmethod
    def _is_bot_challenge(html: str, headers) -> bool:
        """Cloudflare ve benzeri challenge sayfalarını heuristik olarak tespit et."""
        header_value = ""
        if headers:
            header_value = " ".join(
                f"{str(k).lower()}:{str(v).lower()}" for k, v in headers.items()
            )

        html_lower = (html or "").lower()
        indicators = [
            "cf-mitigated:challenge",
            "just a moment",
            "verify you are human",
            "attention required",
            "cloudflare",
            "cf-browser-verification",
            "challenge-platform",
            "/cdn-cgi/challenge-platform/",
            "turnstile",
        ]

        matches = sum(1 for indicator in indicators if indicator in html_lower or indicator in header_value)
        return matches >= 2

    # ---- URL filtering ----
    SKIP_PATTERNS = [
        '/etiket/', '/tag/', '/yazarlar/', '/yazar/',
        '/bilgi/', '/iletisim/', '/reklam/', '/ilan/', '/anket/',
        '/foto/', '/video/', '/galeri/', '/vefat', '/kunye',
        '/abone/', '/giris/', '/uyelik/', '/resmi-ilan',
    ]

    def is_article_url(self, href: str) -> bool:
        """Check if a URL is likely a news article URL."""
        if not href:
            return False
        lower = href.lower()
        for skip in self.SKIP_PATTERNS:
            if skip in lower:
                return False
        if "/haber/" in lower:
            return True
        if "/makale/" in lower:
            return False
        if lower.endswith('.html') and '/haber/' in lower:
            return True
        if re.search(r'/[a-z-]+/[a-z0-9-]+-\d+', lower):
            return True
        return False

    def normalize_url(self, href: str) -> str | None:
        """Convert relative URL to absolute."""
        if not href:
            return None
        href = href.strip()
        if href.startswith("//"):
            href = "https:" + href
        elif href.startswith("/"):
            href = f"{self.base_url}{href}"
        elif not href.startswith("http"):
            href = f"{self.base_url}/{href}"
        if self.base_url.replace("https://www.", "").replace("https://", "") not in href:
            return None
        return href

    def get_article_urls(self) -> list[str]:
        """Collect article URLs from main page and category pages."""
        urls = set()
        pages = [self.base_url + "/"] + self.category_pages

        for page_url in pages:
            try:
                soup = self.fetch_page(page_url)
                if not soup:
                    print(f"    ⚠ Sayfa yüklenemedi: {page_url[:60]}...")
                    continue

                page_urls = self._extract_article_urls_from_soup(soup)

                # Bazı siteler linkleri JS sonrası render eder; ham HTML boşsa browser ile tekrar dene.
                if not page_urls:
                    browser_html = fetch_html_with_browser(page_url)
                    if browser_html:
                        browser_soup = BeautifulSoup(browser_html, "lxml")
                        page_urls = self._extract_article_urls_from_soup(browser_soup)

                urls.update(page_urls)

                print(f"    ✓ {page_url[:55]}... → {len(urls)} toplam URL")
            except Exception as e:
                print(f"    URL toplama hatası: {page_url[:50]}... - {e}")

        result = list(urls)[:self.MAX_ARTICLES]
        print(f"    Toplam: {len(urls)} URL bulundu, {len(result)} işlenecek")
        return result

    def _extract_article_urls_from_soup(self, soup: BeautifulSoup) -> set[str]:
        """Bir soup nesnesinden haber URL'lerini ayıkla."""
        page_urls = set()
        for link in soup.find_all("a", href=True):
            href = self.normalize_url(link["href"])
            if href and self.is_article_url(href):
                clean_url = href.split("?")[0].split("#")[0].rstrip("/")
                page_urls.add(clean_url)
        return page_urls

    def parse_article(self, url: str) -> dict | None:
        """Parse a single article page."""
        soup = self.fetch_page(url)
        if not soup:
            return None

        # ---- TITLE ----
        title = None
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            title = og_title["content"].strip()
        if not title:
            h1 = soup.find("h1")
            if h1:
                title = h1.get_text(strip=True)
        if not title:
            title_tag = soup.find("title")
            if title_tag:
                title = title_tag.get_text(strip=True).split(" - ")[0].strip()
        if not title:
            return None

        # ---- CONTENT ----
        content = self._extract_content(soup)
        if not content or len(content) < 20:
            return None

        # ---- DATE ----
        published_date = self._extract_date(soup)

        return {
            "title": title,
            "content": content,
            "published_date": published_date,
            "url": url,
        }

    def _extract_content(self, soup: BeautifulSoup) -> str:
        """Extract article body content with multiple fallback strategies."""
        og_desc = soup.find("meta", property="og:description")
        og_content = og_desc["content"].strip() if og_desc and og_desc.get("content") else ""

        # Strategy 1: Find article body by known CSS classes
        body_classes = [
            "article-body", "news-content", "entry-content", "post-content",
            "haber-detay", "news-detail", "content-text", "detail-content",
            "article-content", "story-body", "text-content",
        ]

        article_body = None
        for cls in body_classes:
            article_body = soup.find("div", class_=lambda c: c and cls in c.lower() if c else False)
            if article_body:
                break

        # Strategy 2: div.news (yenikocaeli.com format)
        if not article_body:
            article_body = soup.find("div", class_="news")

        # Strategy 3: <article> tag
        if not article_body:
            article_body = soup.find("article")

        content_parts = []

        # Extract h2.ozet summary (yenikocaeli format)
        if article_body:
            ozet = article_body.find("h2", class_="ozet")
            if ozet:
                ozet_text = ozet.get_text(strip=True)
                if ozet_text and len(ozet_text) > 10:
                    content_parts.append(ozet_text)

        # Extract paragraphs from container
        if article_body:
            paragraphs = article_body.find_all("p")
            for p in paragraphs:
                text = p.get_text(strip=True)
                if text and len(text) > 10:
                    lower = text.lower()
                    if not any(skip in lower for skip in [
                        "yorum yaz", "topluluk kuralları", "tüm hakları",
                        "copyright", "cookie", "çerez", "reklam ver"
                    ]):
                        content_parts.append(text)

        content = " ".join(content_parts)

        # Strategy 4: All p tags on page (fallback)
        if not content or len(content) < 40:
            all_p = soup.find_all("p")
            text_parts = []
            for p in all_p:
                text = p.get_text(strip=True)
                if text and len(text) > 20:
                    lower = text.lower()
                    if not any(skip in lower for skip in [
                        "yorum", "topluluk", "hakları", "copyright",
                        "cookie", "çerez", "reklam", "paylaş", "takip et"
                    ]):
                        text_parts.append(text)
            if text_parts:
                content = " ".join(text_parts)

        # Strategy 5: og:description as last resort
        if not content or len(content) < 30:
            content = og_content

        return content

    def _extract_date(self, soup: BeautifulSoup) -> datetime | None:
        """Extract publication date with multiple strategies."""
        date_meta = soup.find("meta", property="article:published_time")
        if date_meta and date_meta.get("content"):
            dt = self.parse_date(date_meta["content"])
            if dt:
                return dt

        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string)
                items = data if isinstance(data, list) else [data]
                for item in items:
                    if isinstance(item, dict) and "datePublished" in item:
                        dt = self.parse_date(item["datePublished"])
                        if dt:
                            return dt
            except:
                pass

        time_el = soup.find("time")
        if time_el:
            dt_str = time_el.get("datetime", "") or time_el.get_text(strip=True)
            dt = self.parse_date(dt_str)
            if dt:
                return dt

        for cls_pattern in ["date", "tarih", "time", "zaman"]:
            el = soup.find(class_=lambda c: c and cls_pattern in c.lower() if c else False)
            if el:
                dt = self.parse_date(el.get_text(strip=True))
                if dt:
                    return dt

        return None

    def scrape(self, days: int = 3) -> list[dict]:
        """Haberleri çek ve işle."""
        print(f"\n  [{self.source_name}] Scraping başlıyor...")
        articles = []

        try:
            urls = self.get_article_urls()
        except Exception as e:
            print(f"  [{self.source_name}] URL toplama hatası: {e}")
            return []

        cutoff = datetime.now() - timedelta(days=days)

        for i, url in enumerate(urls):
            try:
                article = self.parse_article(url)
                if article:
                    article["title"] = clean_title(article.get("title", ""))
                    article["content"] = clean_text(article.get("content", ""))
                    article["source_name"] = self.source_name
                    article["url"] = url

                    pub_date = article.get("published_date")
                    if not pub_date or not isinstance(pub_date, datetime):
                        continue
                    if pub_date < cutoff:
                        continue

                    if article["title"] and article["content"] and len(article["content"]) > 20:
                        articles.append(article)

                if (i + 1) % 10 == 0:
                    print(f"    [{i+1}/{len(urls)}] {len(articles)} haber bulundu...")
            except Exception as e:
                pass

        print(f"  [{self.source_name}] ✓ Toplam {len(articles)} haber çekildi.")
        return articles

    def __del__(self):
        """Client'ı kapat."""
        try:
            self.client.close()
        except:
            pass

    @staticmethod
    def parse_date(date_str: str) -> datetime | None:
        if not date_str:
            return None
        date_str = date_str.strip()
        now = datetime.now()

        tr_months = {
            "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4,
            "mayıs": 5, "haziran": 6, "temmuz": 7, "ağustos": 8,
            "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12,
        }

        lowered = date_str.lower()

        if "bugün" in lowered:
            time_match = re.search(r'(\d{1,2})[:.](\d{2})', lowered)
            if time_match:
                return now.replace(
                    hour=int(time_match.group(1)),
                    minute=int(time_match.group(2)),
                    second=0,
                    microsecond=0,
                )
            return now.replace(second=0, microsecond=0)

        if "dün" in lowered:
            base = now - timedelta(days=1)
            time_match = re.search(r'(\d{1,2})[:.](\d{2})', lowered)
            if time_match:
                return base.replace(
                    hour=int(time_match.group(1)),
                    minute=int(time_match.group(2)),
                    second=0,
                    microsecond=0,
                )
            return base.replace(second=0, microsecond=0)

        hours_ago = re.search(r'(\d+)\s*saat\s*önce', lowered)
        if hours_ago:
            return now - timedelta(hours=int(hours_ago.group(1)))

        minutes_ago = re.search(r'(\d+)\s*dakika\s*önce', lowered)
        if minutes_ago:
            return now - timedelta(minutes=int(minutes_ago.group(1)))

        for fmt in [
            "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S", "%Y-%m-%d",
            "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%d.%m.%Y",
            "%d/%m/%Y %H:%M", "%d/%m/%Y",
            "%d %B %Y %H:%M", "%d %B %Y",
        ]:
            try:
                dt = datetime.strptime(date_str, fmt)
                return dt.replace(tzinfo=None) if dt.tzinfo else dt
            except ValueError:
                continue

        match = re.search(r'(\d{1,2})\s+(\w+)\s+(\d{4})(?:\s+(\d{1,2})[:.](\d{2}))?', lowered)
        if match:
            day, month_name, year = int(match.group(1)), match.group(2), int(match.group(3))
            hour = int(match.group(4)) if match.group(4) else 0
            minute = int(match.group(5)) if match.group(5) else 0
            month = tr_months.get(month_name)
            if month:
                try:
                    return datetime(year, month, day, hour, minute)
                except ValueError:
                    pass

        return None
