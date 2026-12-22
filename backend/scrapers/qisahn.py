from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

from ..config import STORE_METADATA
from ..matcher import OUT_OF_STOCK_PHRASES, detect_platform, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, PlaywrightPool, detect_bot_block


class QisahnSGScraper(BaseScraper):
    """Best-effort Singapore scraper for Qisahn (qisahn.com) via Playwright."""

    store_id = "qisahn_sg"
    store_name = STORE_METADATA["qisahn_sg"]["name"]
    region: Region = "SG"
    currency: Currency = "SGD"
    rate_limit_seconds = 1.5
    timeout_seconds = 22.0

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        search_url = f"https://www.qisahn.com/products?keywords={quote_plus(query)}"
        await self.throttle()

        ctx = await PlaywrightPool.get_context()
        page = await ctx.new_page()
        items: List[ScrapedItem] = []

        try:
            resp = await page.goto(search_url, wait_until="domcontentloaded", timeout=20000)
            await page.wait_for_timeout(2000)
            status = resp.status if resp else 200
            title_txt = await page.title()
            body_html = await page.content()

            blocked = detect_bot_block(status, body_html, title_txt)
            if blocked:
                raise BotBlockedError(blocked)

            links = await page.locator("a[href*='/products/']").all()
            seen_urls = set()
            candidates = []

            for a in links[:40]:
                href = (await a.get_attribute("href") or "").strip()
                if not href or "/products/" not in href or "keywords=" in href:
                    continue
                prod_url = href if href.startswith("http") else f"https://www.qisahn.com{href}"
                if prod_url in seen_urls:
                    continue

                card_loc = a.locator("xpath=ancestor::*[self::div or self::li][1]")
                card_txt = (await card_loc.inner_text()).strip() if await card_loc.count() else (await a.inner_text()).strip()
                # Skip header nav / bundle console promo banners
                if "playstation 4 pro" in card_txt.lower() and "bundle" in card_txt.lower():
                    continue
                if "digital" in prod_url.lower() or "code-in-a-box" in prod_url.lower():
                    continue

                ok, score = matches_game(
                    candidate_title=card_txt.split("\n")[0] if "\n" in card_txt else card_txt,
                    target_title=query,
                    target_platform=platform,
                    aliases=aliases,
                    exclude_keywords=exclude_keywords,
                    candidate_context=card_txt,
                    candidate_url=prod_url,
                )
                if not ok:
                    # Also test slug text from URL
                    slug_title = prod_url.rsplit("/products/", 1)[-1].replace("-", " ")
                    ok, score = matches_game(
                        candidate_title=slug_title,
                        target_title=query,
                        target_platform=platform,
                        aliases=aliases,
                        exclude_keywords=exclude_keywords,
                        candidate_context=card_txt,
                        candidate_url=prod_url,
                    )
                if not ok:
                    continue

                seen_urls.add(prod_url)
                candidates.append((score, prod_url))

            candidates.sort(key=lambda x: -x[0])
            for _score, prod_url in candidates[:3]:
                try:
                    await self.throttle()
                    pr = await page.goto(prod_url, wait_until="domcontentloaded", timeout=18000)
                    await page.wait_for_timeout(1500)
                    if detect_bot_block(pr.status if pr else 200, await page.content(), await page.title()):
                        continue

                    body_txt = await page.inner_text("body")
                    h1_loc = page.locator("h1").first
                    title = (await h1_loc.inner_text()).strip() if await h1_loc.count() else prod_url.rsplit("/", 1)[-1]
                    low_body = body_txt.lower()

                    det = detect_platform(f"{title} {body_txt[:1500]}", default_platform=None)
                    if det == "OTHER":
                        continue
                    if platform != "ALL" and det is not None and det != platform:
                        continue
                    item_plat: Platform = det if det in ("PS4", "PS5") else ("PS4" if platform == "ALL" else platform)  # type: ignore[assignment]

                    m_price = re.search(r"S?\$\s*([\d,]+\.\d{2})", body_txt)
                    price_val = parse_price_number(m_price.group(1)) if m_price else None
                    if not price_val:
                        continue
                    price_inr = self.convert_to_inr(price_val, self.currency, fx_rates)
                    if not is_price_valid(price_inr, self.store_id):
                        continue

                    is_used = "pre-owned" in low_body or "pre owned" in low_body or "used" in title.lower()
                    add_btn = page.locator("button:has-text('ADD TO CART'), input[value*='ADD TO CART' i], .add-to-cart")
                    has_add = await add_btn.count() > 0
                    is_oos = any(p in low_body for p in OUT_OF_STOCK_PHRASES) and not has_add
                    in_stock = has_add and not is_oos

                    img_loc = page.locator("img[src*='product'], .product-image img, main img").first
                    cover_url = (await img_loc.get_attribute("src")) if await img_loc.count() else None
                    if cover_url:
                        if cover_url.startswith("//"):
                            cover_url = "https:" + cover_url
                        elif cover_url.startswith("/"):
                            cover_url = f"https://www.qisahn.com{cover_url}"
                        if "qisahn-logo" in cover_url:
                            cover_url = None

                    items.append(
                        ScrapedItem(
                            title=title,
                            platform=item_plat,
                            condition="used" if is_used else "new",
                            region=self.region,
                            store=self.store_name,
                            store_id=self.store_id,
                            price_local=price_val,
                            currency=self.currency,
                            price_inr=price_inr,
                            in_stock=in_stock,
                            stock_detail="In Stock (Add to Cart)" if in_stock else "Out of Stock",
                            url=prod_url,
                            cover_url=cover_url,
                        )
                    )
                except Exception:
                    continue
        finally:
            try:
                await page.close()
            except Exception:
                pass
            try:
                await ctx.close()
            except Exception:
                pass

        return items, f"Checked {len(items)} Qisahn SG listing(s)"
