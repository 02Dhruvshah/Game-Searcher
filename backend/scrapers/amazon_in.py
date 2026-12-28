from __future__ import annotations

import logging
import re
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

from ..config import STORE_METADATA
from ..matcher import (
    OUT_OF_STOCK_PHRASES,
    detect_platform,
    is_non_game_product,
    is_price_valid,
    matches_game,
    parse_price_number,
)
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, PlaywrightPool, detect_bot_block


class AmazonInScraper(BaseScraper):
    """
    Best-effort Amazon.in scraper for New/Sealed PS4 & PS5 discs.
    Restricted strictly to the Video Games category (i=videogames&rh=n%3A976460031)
    and rejects Books, Kindle editions, Guides, Comics, and price outliers.
    """

    store_id = "amazon_in"
    store_name = STORE_METADATA["amazon_in"]["name"]
    region: Region = "IN"
    currency: Currency = "INR"
    rate_limit_seconds = 1.4
    timeout_seconds = 22.0

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        q_term = f"{query} {platform} disc" if platform != "ALL" else f"{query} playstation disc"
        search_url = f"https://www.amazon.in/s?k={quote_plus(q_term)}&i=videogames&rh=n%3A976460031"
        await self.throttle()

        ctx = await PlaywrightPool.get_context()
        page = await ctx.new_page()
        items: List[ScrapedItem] = []

        try:
            resp = await page.goto(search_url, wait_until="domcontentloaded", timeout=20000)
            await page.wait_for_timeout(1600)
            status = resp.status if resp else 200
            title_txt = await page.title()
            body_html = await page.content()

            blocked = detect_bot_block(status, body_html, title_txt)
            if blocked:
                raise BotBlockedError(blocked)

            cards = await page.locator("div[data-component-type='s-search-result']").all()
            seen_asins = set()
            candidates = []

            for card in cards[:18]:
                asin = (await card.get_attribute("data-asin") or "").strip()
                if not asin or asin in seen_asins:
                    continue
                # Amazon ISBN-10s for physical books/guides start with 0/1/8/9 rather than B0
                if not asin.upper().startswith("B0") and re.fullmatch(r"\d{9}[\dXx]", asin):
                    continue

                h2 = card.locator("h2").first
                if not await h2.count():
                    continue
                raw_title = (await h2.inner_text()).strip()
                if not raw_title:
                    continue

                link_loc = card.locator("a[href*='/dp/']").first
                href = (await link_loc.get_attribute("href") or "") if await link_loc.count() else ""
                prod_url = f"https://www.amazon.in/dp/{asin}"
                card_text = (await card.inner_text()).strip()

                if is_non_game_product(raw_title, url=href, category=card_text[:250], check_dvd=True):
                    continue

                ok, score = matches_game(
                    candidate_title=raw_title,
                    target_title=query,
                    target_platform=platform,
                    aliases=aliases,
                    exclude_keywords=exclude_keywords,
                    candidate_context=card_text[:250],
                    candidate_url=href,
                    check_dvd=True,
                )
                if not ok:
                    continue

                detected = detect_platform(f"{raw_title} {card_text[:200]}", default_platform=None)
                if detected == "OTHER":
                    continue
                if platform == "ALL":
                    if detected not in ("PS4", "PS5"):
                        continue
                    item_plat: Platform = detected  # type: ignore[assignment]
                else:
                    item_plat = platform

                seen_asins.add(asin)
                price_el = card.locator(".a-price .a-offscreen").first
                price_txt = (await price_el.inner_text()).strip() if await price_el.count() else ""
                price_val = parse_price_number(price_txt)
                if not price_val or not is_price_valid(price_val, self.store_id, verified_disc=False):
                    continue

                img_loc = card.locator("img.s-image").first
                cover_url = (await img_loc.get_attribute("src")) if await img_loc.count() else None

                low_card = card_text.lower()
                card_oos = any(p in low_card for p in OUT_OF_STOCK_PHRASES) or "see options" in low_card
                is_used = "renewed" in raw_title.lower() or "pre-owned" in raw_title.lower() or "used" in raw_title.lower()
                condition = "used" if is_used else "new"
                candidates.append((score, raw_title, prod_url, price_val, condition, not card_oos, item_plat, cover_url))

            candidates.sort(key=lambda x: (-x[0], not x[5], x[3]))
            for idx, (_score, raw_title, prod_url, price_val, condition, card_in_stock, item_plat, cover_url) in enumerate(candidates[:4]):
                in_stock = card_in_stock
                stock_detail = "In Stock" if in_stock else "Currently Unavailable"
                verified_price = price_val
                verified_disc = False
                skip_non_disc = False

                if idx < 2:
                    try:
                        await self.throttle()
                        p_resp = await page.goto(prod_url, wait_until="domcontentloaded", timeout=18000)
                        await page.wait_for_timeout(1200)
                        p_html = await page.content()
                        p_title = await page.title()
                        p_status = p_resp.status if p_resp else 200
                        p_blocked = detect_bot_block(p_status, p_html, p_title)
                        if p_blocked:
                            logging.warning("amazon_in PDP blocked (%s) on %s", p_blocked, prod_url)
                            raise BotBlockedError(p_blocked)
                        if p_status not in (200, 304):
                            logging.warning("amazon_in PDP HTTP %s on %s", p_status, prod_url)
                        crumb_loc = page.locator("#wayfinding-breadcrumbs_feature_div")
                        crumb_txt = (await crumb_loc.inner_text()).lower() if await crumb_loc.count() else ""
                        if any(bad in crumb_txt for bad in ("books", "kindle store", "movies & tv", "music")):
                            skip_non_disc = True
                        if "video games" in crumb_txt and ("ps4" in raw_title.lower() or "ps5" in raw_title.lower() or "playstation" in raw_title.lower()):
                            verified_disc = True

                        avail_loc = page.locator("#availability")
                        avail_txt = (await avail_loc.inner_text()).strip() if await avail_loc.count() else ""
                        add_btn = page.locator("#add-to-cart-button, #buy-now-button")
                        p_price_loc = page.locator("#corePriceDisplay_desktop_feature_div .a-price .a-offscreen, #corePrice_feature_div .a-price .a-offscreen").first
                        if await p_price_loc.count():
                            pv = parse_price_number(await p_price_loc.inner_text())
                            if pv:
                                verified_price = pv

                        avail_low = avail_txt.lower()
                        if any(p in avail_low for p in OUT_OF_STOCK_PHRASES):
                            in_stock = False
                            stock_detail = re.sub(r"\s+", " ", avail_txt)[:70] or "Currently Unavailable"
                        elif await add_btn.count() > 0:
                            in_stock = True
                            stock_detail = re.sub(r"\s+", " ", avail_txt)[:70] or "In Stock (Add to Cart)"
                    except BotBlockedError:
                        raise
                    except Exception as exc:
                        logging.warning("amazon_in PDP verify error on %s: %s: %s", prod_url, type(exc).__name__, exc)

                if skip_non_disc:
                    continue
                price_inr = self.convert_to_inr(verified_price, self.currency, fx_rates)
                if not is_price_valid(price_inr, self.store_id, verified_disc=verified_disc):
                    continue

                items.append(
                    ScrapedItem(
                        title=raw_title,
                        platform=item_plat,
                        condition=condition,  # type: ignore[arg-type]
                        region=self.region,
                        store=self.store_name,
                        store_id=self.store_id,
                        price_local=verified_price,
                        currency=self.currency,
                        price_inr=price_inr,
                        in_stock=in_stock,
                        stock_detail=stock_detail,
                        url=prod_url,
                        cover_url=cover_url,
                    )
                )
        finally:
            try:
                await page.close()
            except Exception:
                pass
            try:
                await ctx.close()
            except Exception:
                pass

        return items, f"Checked {len(items)} Amazon.in Video Games listing(s)"
