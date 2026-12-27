from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import OUT_OF_STOCK_PHRASES, detect_platform, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, PlaywrightPool, detect_bot_block


class QisahnSGScraper(BaseScraper):
    """
    Singapore scraper for Qisahn (qisahn.com).
    Pre-filters search results via fast SSR HTTP HTML, then inspects matching product
    pages via Playwright to verify Brand New vs Pre-Owned condition and ADD TO CART stock.
    """

    store_id = "qisahn_sg"
    store_name = STORE_METADATA["qisahn_sg"]["name"]
    region: Region = "SG"
    currency: Currency = "SGD"
    rate_limit_seconds = 1.0
    timeout_seconds = 24.0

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

        candidates: List[Tuple[float, str, Platform]] = []
        async with self.build_client() as client:
            resp = await client.get(search_url)
            blocked = detect_bot_block(resp.status_code, resp.text)
            if blocked:
                raise BotBlockedError(blocked)
            if resp.status_code != 200:
                raise RuntimeError(f"Qisahn HTTP {resp.status_code}")

            soup = BeautifulSoup(resp.text, "lxml")
            card_texts: Dict[str, str] = {}
            for a in soup.select("a[href*='/products/']"):
                href = str(a.get("href") or "").split("?")[0].strip()
                if not href or "/products/" not in href or "keywords=" in href or "warranty" in href.lower():
                    continue
                if "digital" in href.lower() or "code-in-a-box" in href.lower():
                    continue
                prod_url = href if href.startswith("http") else f"https://www.qisahn.com{href}"
                txt = a.get_text(" | ", strip=True)
                par = a.find_parent(["div", "li", "article"])
                par_txt = par.get_text(" | ", strip=True) if par else txt
                combined = par_txt if len(par_txt) > len(card_texts.get(prod_url, "")) else card_texts.get(prod_url, txt)
                card_texts[prod_url] = combined

            for prod_url, card_txt in card_texts.items():
                det = detect_platform(card_txt, default_platform=None)
                if det == "OTHER":
                    continue
                if platform == "ALL":
                    if det not in ("PS4", "PS5"):
                        continue
                    item_plat: Platform = det  # type: ignore[assignment]
                else:
                    if det is not None and det != platform:
                        continue
                    item_plat = platform

                # Card text typically reads: "Sony Playstation 5 | Title | Standard | $39.00"
                parts = [p.strip() for p in card_txt.split("|") if p.strip()]
                title_guess = next(
                    (p for p in parts if not re.search(r"sony playstation|nintendo|xbox|^[$S]|^next month", p, re.I)),
                    parts[0] if parts else prod_url.rsplit("/products/", 1)[-1].replace("-", " "),
                )
                ok, score = matches_game(
                    candidate_title=title_guess,
                    target_title=query,
                    target_platform=platform,
                    aliases=aliases,
                    exclude_keywords=exclude_keywords,
                    candidate_context=card_txt,
                    candidate_url=prod_url,
                )
                if not ok:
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
                if ok:
                    candidates.append((score, prod_url, item_plat))

        if not candidates:
            return [], "Matched 0 Qisahn SG listing(s)"

        candidates.sort(key=lambda x: -x[0])
        ctx = await PlaywrightPool.get_context()
        page = await ctx.new_page()
        items: List[ScrapedItem] = []

        try:
            for _score, prod_url, item_plat in candidates[:2]:
                try:
                    await self.throttle()
                    pr = await page.goto(prod_url, wait_until="domcontentloaded", timeout=18000)
                    await page.wait_for_timeout(1600)
                    if detect_bot_block(pr.status if pr else 200, await page.content(), await page.title()):
                        continue

                    body_txt = await page.inner_text("body")
                    h1_loc = page.locator("h1").first
                    title = (await h1_loc.inner_text()).strip() if await h1_loc.count() else prod_url.rsplit("/", 1)[-1]
                    low_body = body_txt.lower()

                    det = detect_platform(f"{title} {body_txt[:1500]}", default_platform=item_plat)
                    if det == "OTHER" or (platform != "ALL" and det is not None and det != platform):
                        continue
                    final_plat: Platform = det if det in ("PS4", "PS5") else item_plat  # type: ignore[assignment]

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
                            platform=final_plat,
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
