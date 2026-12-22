from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Sequence, Tuple

import httpx

from ..config import DEFAULT_HEADERS, FALLBACK_FX_RATES, MAX_VALID_PRICE_INR
from ..models import Currency, Region, ScrapedItem, SearchPlatform, StoreResultStatus


BOT_BLOCK_MARKERS = (
    "just a moment...",
    "performing security verification",
    "attention required! | cloudflare",
    "cf-browser-verification",
    "cf-challenge",
    "verify you are human",
    "enter the characters you see below",
    "api-services-support@amazon.com",
    "recaptcha",
    "hcaptcha",
    "are you a human?",
)


def sort_items_availability_first(items: Sequence[ScrapedItem]) -> List[ScrapedItem]:
    """
    Critical Rule: Availability-First Sorting.
    Strictly sort in_stock=True BEFORE in_stock=False, then price_inr ascending.
    """
    return sorted(
        items,
        key=lambda x: (
            0 if x.in_stock else 1,
            float(x.price_inr) if x.price_inr > 0 else float("inf"),
            x.store.lower(),
            x.title.lower(),
        ),
    )


def detect_bot_block(status_code: int, body: str, title: str = "") -> Optional[str]:
    if status_code in (403, 429, 503):
        low_title = (title or "").lower()
        low_body = (body or "")[:4000].lower()
        if "just a moment" in low_title or "cloudflare" in low_body or "captcha" in low_body:
            return f"Bot/Cloudflare verification gate (HTTP {status_code})"
        if status_code == 429:
            return "Rate limited by site (HTTP 429)"
        return f"Blocked by store anti-bot protection (HTTP {status_code})"
    low = ((title or "") + "\n" + (body or "")[:5000]).lower()
    for marker in BOT_BLOCK_MARKERS:
        if marker in low:
            return f"Bot verification challenge detected ({marker})"
    return None


class PlaywrightPool:
    """Lazy shared async Playwright Chromium instance for JS-rendered / best-effort stores."""

    _lock = asyncio.Lock()
    _pw = None
    _browser = None

    @classmethod
    async def get_context(cls):
        async with cls._lock:
            if cls._browser is None:
                from playwright.async_api import async_playwright

                cls._pw = await async_playwright().start()
                cls._browser = await cls._pw.chromium.launch(
                    headless=True,
                    args=["--disable-dev-shm-usage"],
                )
            return await cls._browser.new_context(
                user_agent=DEFAULT_HEADERS["User-Agent"],
                locale="en-IN",
                viewport={"width": 1280, "height": 800},
            )

    @classmethod
    async def close(cls) -> None:
        async with cls._lock:
            if cls._browser is not None:
                try:
                    await cls._browser.close()
                except Exception:
                    pass
                cls._browser = None
            if cls._pw is not None:
                try:
                    await cls._pw.stop()
                except Exception:
                    pass
                cls._pw = None


class BaseScraper(ABC):
    """Modular base class for every regional store scraper plugin."""

    store_id: str = "base"
    store_name: str = "Base Store"
    region: Region = "IN"
    currency: Currency = "INR"
    rate_limit_seconds: float = 0.4
    timeout_seconds: float = 15.0

    def __init__(self) -> None:
        self._rate_lock = asyncio.Lock()
        self._last_request_ts: float = 0.0

    async def throttle(self) -> None:
        async with self._rate_lock:
            now = time.monotonic()
            wait = self.rate_limit_seconds - (now - self._last_request_ts)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request_ts = time.monotonic()

    def build_client(self, extra_headers: Optional[Dict[str, str]] = None) -> httpx.AsyncClient:
        headers = dict(DEFAULT_HEADERS)
        if extra_headers:
            headers.update(extra_headers)
        return httpx.AsyncClient(
            headers=headers,
            follow_redirects=True,
            timeout=self.timeout_seconds,
        )

    @staticmethod
    def convert_to_inr(price_local: float, currency: str, fx_rates: Optional[Dict[str, float]]) -> float:
        cur = currency.upper()
        if cur == "INR":
            return round(float(price_local), 2)
        rates = fx_rates or FALLBACK_FX_RATES
        rate = float(rates.get(cur, FALLBACK_FX_RATES.get(cur, 1.0)))
        return round(float(price_local) * rate, 2)

    @abstractmethod
    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        """
        Execute store scraping logic.
        Must return (items, status_note).
        Raise BotBlockedError when blocked so BaseScraper reports status='blocked' gracefully.
        """

    async def search(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], StoreResultStatus]:
        t0 = time.monotonic()
        try:
            items, note = await self._scrape(
                query=query,
                platform=platform,
                aliases=aliases,
                exclude_keywords=exclude_keywords,
                fx_rates=fx_rates,
            )
            # Global sanity price guard (reject placeholders/collector statues > ₹15,000)
            sane_items = [it for it in items if 0 < float(it.price_inr) <= MAX_VALID_PRICE_INR]
            sorted_items = sort_items_availability_first(sane_items)
            in_stock_cnt = sum(1 for it in sorted_items if it.in_stock)
            elapsed = int((time.monotonic() - t0) * 1000)
            status = "ok" if sorted_items else "empty"
            return sorted_items, StoreResultStatus(
                store_id=self.store_id,
                store=self.store_name,
                region=self.region,
                status=status,
                count=len(sorted_items),
                in_stock_count=in_stock_cnt,
                message=note or (f"Found {len(sorted_items)} ({in_stock_cnt} in stock)" if sorted_items else "No matching listings"),
                duration_ms=elapsed,
            )
        except BotBlockedError as exc:
            elapsed = int((time.monotonic() - t0) * 1000)
            return [], StoreResultStatus(
                store_id=self.store_id,
                store=self.store_name,
                region=self.region,
                status="blocked",
                count=0,
                in_stock_count=0,
                message=str(exc),
                duration_ms=elapsed,
            )
        except Exception as exc:
            elapsed = int((time.monotonic() - t0) * 1000)
            return [], StoreResultStatus(
                store_id=self.store_id,
                store=self.store_name,
                region=self.region,
                status="error",
                count=0,
                in_stock_count=0,
                message=f"{type(exc).__name__}: {exc}",
                duration_ms=elapsed,
            )


class BotBlockedError(RuntimeError):
    """Raised when a target store presents an anti-bot/Cloudflare/CAPTCHA block."""
