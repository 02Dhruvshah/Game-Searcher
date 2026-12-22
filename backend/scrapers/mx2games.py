from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import OUT_OF_STOCK_PHRASES, detect_platform, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


class Mx2GamesScraper(BaseScraper):
    """
    Best-effort Mx2Games scraper (mx2games.co.in; legacy mx2games.com is offline).
    Handles DNS failures and Cloudflare bot challenges gracefully without crashing.
    """

    store_id = "mx2games"
    store_name = STORE_METADATA["mx2games"]["name"]
    region: Region = "IN"
    currency: Currency = "INR"
    rate_limit_seconds = 0.8

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        q_term = f"{query} {platform}" if platform != "ALL" else query
        url = f"https://mx2games.co.in/?s={quote_plus(q_term)}&post_type=product"
        items: List[ScrapedItem] = []

        async with self.build_client() as client:
            await self.throttle()
            try:
                resp = await client.get(url)
            except (httpx.ConnectError, httpx.TimeoutException, httpx.TransportError) as exc:
                raise BotBlockedError(f"Mx2Games unreachable ({exc}); skipped gracefully")

            soup = BeautifulSoup(resp.text, "lxml")
            page_title = soup.title.get_text(strip=True) if soup.title else ""
            blocked = detect_bot_block(resp.status_code, resp.text, page_title)
            if blocked:
                raise BotBlockedError(f"Mx2Games protected by Cloudflare ({blocked}); skipped gracefully")
            if resp.status_code != 200:
                raise RuntimeError(f"Mx2Games HTTP {resp.status_code}")

            for card in soup.select("li.product, .product-small, .product"):
                classes = [c.lower() for c in (card.get("class") or [])]
                class_blob = " ".join(classes)
                a = card.select_one("h2 a[href], h3 a[href], .woocommerce-loop-product__title a[href], a[href*='/product/']")
                if not a:
                    continue
                prod_url = str(a.get("href") or "").strip()
                title_el = card.select_one(".woocommerce-loop-product__title, h2, h3")
                raw_title = (title_el.get_text(" ", strip=True) if title_el else a.get_text(" ", strip=True)).strip()
                if not raw_title or not prod_url:
                    continue

                ok, _ = matches_game(
                    candidate_title=raw_title,
                    target_title=query,
                    target_platform=platform,
                    aliases=aliases,
                    exclude_keywords=exclude_keywords,
                    candidate_context=class_blob,
                    candidate_url=prod_url,
                )
                if not ok:
                    continue

                det = detect_platform(f"{raw_title} {class_blob}", default_platform=None)
                if platform == "ALL":
                    if det not in ("PS4", "PS5"):
                        continue
                    item_plat: Platform = det  # type: ignore[assignment]
                else:
                    item_plat = platform

                price_el = card.select_one("span.price ins .woocommerce-Price-amount, span.price .woocommerce-Price-amount")
                price_val = parse_price_number(price_el.get_text(" ", strip=True) if price_el else "")
                if not price_val:
                    continue
                price_inr = self.convert_to_inr(price_val, self.currency, fx_rates)
                if not is_price_valid(price_inr, self.store_id):
                    continue

                low_card = card.get_text(" ", strip=True).lower()
                in_stock = "instock" in class_blob and "outofstock" not in class_blob and not any(p in low_card for p in OUT_OF_STOCK_PHRASES)

                items.append(
                    ScrapedItem(
                        title=raw_title,
                        platform=item_plat,
                        condition="new",
                        region=self.region,
                        store=self.store_name,
                        store_id=self.store_id,
                        price_local=price_val,
                        currency=self.currency,
                        price_inr=price_inr,
                        in_stock=in_stock,
                        stock_detail="In Stock" if in_stock else "Out of Stock",
                        url=prod_url,
                    )
                )

        return items, f"Found {len(items)} Mx2Games listing(s)"
