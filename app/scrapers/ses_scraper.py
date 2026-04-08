"""Ses Kocaeli scraper - seskocaeli.com
⚠ Bu site Cloudflare JS Challenge koruması altında.
"""
from app.scrapers.base_scraper import BaseScraper


class SesKocaeliScraper(BaseScraper):
    MAX_ARTICLES = 50

    @property
    def source_name(self) -> str:
        return "Ses Kocaeli"

    @property
    def base_url(self) -> str:
        return "https://www.seskocaeli.com"

    @property
    def category_pages(self) -> list[str]:
        return [
            f"{self.base_url}/kocaeli-asayis-haberleri",
            f"{self.base_url}/kocaeli-son-dakika-haberler",
            f"{self.base_url}/kocaeli-gundem-haberleri",
        ]

    def scrape(self, days: int = 3) -> list[dict]:
        """Erken skip yerine browser fallback ile tam deneme yap."""
        return super().scrape(days=days)
