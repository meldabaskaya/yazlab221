"""Bizim Yaka scraper - bizimyaka.com
Ana çalışan kaynak — 143+ haber URL'si, Cloudflare yok.
"""
from app.scrapers.base_scraper import BaseScraper


class BizimYakaScraper(BaseScraper):
    MAX_ARTICLES = 80

    @property
    def source_name(self) -> str:
        return "Bizim Yaka"

    @property
    def base_url(self) -> str:
        return "https://www.bizimyaka.com"

    @property
    def category_pages(self) -> list[str]:
        return [
            f"{self.base_url}/kocaeli-son-dakika-haberleri",
            f"{self.base_url}/kocaeli-asayis-haberleri",
            f"{self.base_url}/kocaeli-siyaset-haberleri",
            f"{self.base_url}/kocaeli-ekonomi-haberleri",
            f"{self.base_url}/kocaeli-spor-haberleri",
            f"{self.base_url}/kocaeli-yasam-haberleri",
            f"{self.base_url}/kocaeli-gundem-haberleri",
        ]
