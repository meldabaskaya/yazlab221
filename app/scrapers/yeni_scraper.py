"""Yeni Kocaeli scraper - yenikocaeli.com
Ana çalışan kaynak — 280+ haber URL'si, Cloudflare yok.
RSS feed desteği ile ek haber yakalama.
"""
import re
import xml.etree.ElementTree as ET
from app.scrapers.base_scraper import BaseScraper


class YeniKocaeliScraper(BaseScraper):
    MAX_ARTICLES = 120

    @property
    def source_name(self) -> str:
        return "Yeni Kocaeli"

    @property
    def base_url(self) -> str:
        return "https://www.yenikocaeli.com"

    @property
    def category_pages(self) -> list[str]:
        return [
            f"{self.base_url}/haber/guncel.html",
            f"{self.base_url}/haber/polis-adliye.html",
            f"{self.base_url}/haber/yasam.html",
            f"{self.base_url}/haber/spor.html",
            f"{self.base_url}/haber/siyaset.html",
            f"{self.base_url}/haber/ekonomi.html",
            f"{self.base_url}/haber/egitim.html",
            f"{self.base_url}/haber/saglik.html",
        ]

    def is_article_url(self, href: str) -> bool:
        """YeniKocaeli: /haber/category/slug/ID.html format."""
        if not href:
            return False
        lower = href.lower()
        for skip in self.SKIP_PATTERNS:
            if skip in lower:
                return False
        # Article: /haber/guncel/slug/193589.html (has subdirectories after /haber/X/)
        if "/haber/" in lower and lower.endswith('.html'):
            parts = lower.split('/haber/')
            if len(parts) > 1:
                path_after = parts[1]
                # Count slashes — category page has 0, article has 2+
                if path_after.count('/') >= 2:
                    return True
            return False
        if "/haber/" in lower:
            return True
        if re.search(r'/[a-z-]+/[a-z0-9-]+-\d+', lower):
            return True
        return False

    def get_article_urls(self) -> list[str]:
        """Hem HTML sayfalarından hem RSS'ten URL topla."""
        urls = super().get_article_urls()
        url_set = set(urls)

        # RSS'ten ek URL'ler
        try:
            rss_url = f"{self.base_url}/rss"
            import httpx
            resp = self.client.get(rss_url)
            if resp.status_code == 200:
                root = ET.fromstring(resp.text)
                for item in root.iter('item'):
                    link = item.find('link')
                    if link is not None and link.text:
                        clean_url = link.text.strip().split("?")[0].rstrip("/")
                        if clean_url not in url_set:
                            url_set.add(clean_url)
                print(f"    ✓ RSS'ten ek URL'ler eklendi → toplam {len(url_set)}")
        except Exception as e:
            print(f"    ⚠ RSS okuma hatası: {e}")

        return list(url_set)[:self.MAX_ARTICLES]
