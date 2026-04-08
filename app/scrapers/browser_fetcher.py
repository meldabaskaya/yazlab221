"""
Tarayıcı tabanlı sayfa alma yardımcıları.

Amaç:
  - Cloudflare / anti-bot koruması nedeniyle 403 dönen sayfalarda
    gerçek tarayıcı motoru ile içerik yüklemeyi denemek.
  - Öncelik Playwright'tadır. Kurulu değilse Selenium Safari fallback'i denenir.
"""
from __future__ import annotations

import atexit
import os
import time

_playwright_manager = None
_playwright_browser = None
_playwright_context = None


def _close_playwright_resources() -> None:
    """Açık Playwright kaynaklarını kapat."""
    global _playwright_manager, _playwright_browser, _playwright_context
    try:
        if _playwright_context:
            _playwright_context.close()
    except Exception:
        pass
    try:
        if _playwright_browser:
            _playwright_browser.close()
    except Exception:
        pass
    try:
        if _playwright_manager:
            _playwright_manager.stop()
    except Exception:
        pass
    _playwright_context = None
    _playwright_browser = None
    _playwright_manager = None


atexit.register(_close_playwright_resources)


def _get_playwright_context():
    """Tek bir Chromium context'ini tekrar kullan."""
    global _playwright_manager, _playwright_browser, _playwright_context

    if _playwright_context is not None:
        return _playwright_context

    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        print(f"    ⚠ Playwright import hatası: {e}")
        return None

    try:
        _playwright_manager = sync_playwright().start()
        _playwright_browser = _playwright_manager.chromium.launch(
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
        )
        _playwright_context = _playwright_browser.new_context(
            locale="tr-TR",
            timezone_id="Europe/Istanbul",
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1440, "height": 1200},
        )
        return _playwright_context
    except Exception as e:
        print(f"    ⚠ Playwright context oluşturulamadı: {e}")
        _close_playwright_resources()
        return None


def _load_with_playwright(url: str, timeout_ms: int = 30000) -> str | None:
    """Playwright ile sayfayı yükle."""
    context = _get_playwright_context()
    if context is None:
        return None

    page = None
    try:
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        page.wait_for_timeout(2500)
        html = page.content()
        return html
    except Exception as e:
        print(f"    ⚠ Playwright browser fallback hatası: {e}")
        return None
    finally:
        if page:
            try:
                page.close()
            except Exception:
                pass


def _load_with_safari(url: str, timeout_ms: int = 30000) -> str | None:
    """
    Selenium + Safari ile sayfayı yükle.

    Not:
      Safari için sistemde "Allow Remote Automation" açık olmalıdır.
    """
    try:
        from selenium import webdriver
        from selenium.common.exceptions import WebDriverException, TimeoutException
    except Exception:
        return None

    driver = None
    try:
        options = webdriver.SafariOptions()
        driver = webdriver.Safari(options=options)
        driver.set_page_load_timeout(max(10, timeout_ms // 1000))
        driver.get(url)
        time.sleep(5)
        return driver.page_source
    except TimeoutException:
        print(f"    ⚠ Safari browser fallback zaman aşımı: {url[:60]}...")
        return None
    except WebDriverException as e:
        print(f"    ⚠ Safari browser fallback hatası: {e}")
        return None
    finally:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass


def fetch_html_with_browser(url: str, timeout_ms: int = 30000) -> str | None:
    """
    403/challenge durumlarında gerçek tarayıcı ile HTML almayı dener.

    Sıra:
      1. Playwright
      2. Selenium + Safari
    """
    force_disable = os.getenv("DISABLE_BROWSER_FALLBACK", "").lower() in {"1", "true", "yes"}
    if force_disable:
        return None

    html = _load_with_playwright(url, timeout_ms=timeout_ms)
    if html:
        return html
    html = _load_with_safari(url, timeout_ms=timeout_ms)
    if html:
        return html

    print(f"    ⚠ Browser fallback başarısız: {url[:70]}...")
    return None
