"""Çağdaş Kocaeli scraper - cagdaskocaeli.com.tr
⚠ Bu site Cloudflare JS Challenge koruması altında.
Programatik erişim engellendiğinde graceful skip yapar.
"""
from app.scrapers.base_scraper import BaseScraper


class CagdasKocaeliScraper(BaseScraper):
    MAX_ARTICLES = 50

    @property
    def source_name(self) -> str:
        return "Çağdaş Kocaeli"

    @property
    def base_url(self) -> str:
        return "https://www.cagdaskocaeli.com.tr"

    @property
    def category_pages(self) -> list[str]:
        return [
            f"{self.base_url}/yerel-haberler/bolge/kocaeli",
            f"{self.base_url}/kocaeli-asayis-haberleri",
            f"{self.base_url}/kocaeli-gundem-haberleri",
            f"{self.base_url}/kocaeli-son-dakika-haberler",
        ]

    def scrape(self, days: int = 3) -> list[dict]:
        """
        Korumalı kaynaklarda erken pes etme.
        Ana sayfa testi başarısız olsa bile category page ve article bazında
        browser fallback ile veri çekmeyi dene.
        """
        return super().scrape(days=days)
