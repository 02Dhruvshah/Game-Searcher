from __future__ import annotations

import asyncio
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import OUT_OF_STOCK_PHRASES, detect_platform, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


class GEXScraper(BaseScraper):
    """GEX India (gex.co.in) WooCommerce scraper for PS4 & PS5 games."""

    store_id = "gex"
    store_name = STORE_METADATA["gex"]["name"]
    region: Region = "IN"
    currency: Currency = "INR"
    rate_limit_seconds = 0.5

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        q_term = f"{query} {platform}" if platform != "ALL" else query
        url = f"https://gex.co.in/?s={quote_plus(q_term)}&post_type=product"

        async with self.build_client() as client:
            await self.throttle()
            resp = await client.get(url)
            blocked = detect_bot_block(resp.status_code, resp.text)
            if blocked:
                raise BotBlockedError(blocked)
            if resp.status_code != 200:
                raise RuntimeError(f"GEX HTTP {resp.status_code}")

            soup = BeautifulSoup(resp.text, "lxml")
            cards = [c for c in soup.select("li.product, .product") if not c.find_parent(class_="related")]
            candidates = []
            seen = set()

            for card in cards:
                classes = [c.lower() for c in (card.get("class") or [])]
                class_blob = " ".join(classes)
                a = card.select_one("h2 a[href], h3 a[href], .woocommerce-loop-product__title a[href], a[href*='/product/']")
                if not a:
                    continue
                prod_url = str(a.get("href") or "").strip()
                if not prod_url or prod_url in seen:
                    continue
                title_el = card.select_one(".woocommerce-loop-product__title, h2, h3")
                raw_title = (title_el.get_text(" ", strip=True) if title_el else a.get_text(" ", strip=True)).strip()
                if not raw_title:
                    continue

                ok, score = matches_game(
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
                if not price_val or not is_price_valid(price_val, self.store_id):
                    continue

                seen.add(prod_url)
                img_el = card.select_one("img")
                cover_url = str(img_el.get("data-src") or img_el.get("src") or "") if img_el else None
                if cover_url and not cover_url.startswith("http"):
                    cover_url = None
                card_text = card.get_text(" ", strip=True).lower()
                is_used = "pre-owned" in card_text or "pre owned" in card_text or "used" in raw_title.lower() or "pre-owned" in class_blob
                card_in_stock = "instock" in class_blob and "outofstock" not in class_blob
                candidates.append((score, raw_title, prod_url, price_val, "used" if is_used else "new", card_in_stock, item_plat, cover_url))

            candidates.sort(key=lambda x: (-x[0], not x[5], x[3]))
            top = candidates[:4]

            async def verify_page(cand) -> Optional[ScrapedItem]:
                _score, title, prod_url, price_val, condition, card_in_stock, item_plat, cover_url = cand
                in_stock = card_in_stock
                stock_detail = "In Stock" if in_stock else "Out of Stock"
                verified_price = price_val
                try:
                    await self.throttle()
                    pr = await client.get(prod_url)
                    if pr.status_code == 200 and not detect_bot_block(pr.status_code, pr.text):
                        psoup = BeautifulSoup(pr.text, "lxml")
                        summary = psoup.select_one(".entry-summary, .summary") or psoup
                        p_el = summary.select_one("p.price ins .woocommerce-Price-amount, p.price .woocommerce-Price-amount")
                        if p_el:
                            pv = parse_price_number(p_el.get_text(" ", strip=True))
                            if pv:
                                verified_price = pv
                        stock_el = summary.select_one(".stock")
                        btn_el = summary.select_one("button.single_add_to_cart_button")
                        st_txt = stock_el.get_text(" ", strip=True) if stock_el else ""
                        bt_txt = btn_el.get_text(" ", strip=True) if btn_el else ""
                        low = f"{st_txt} {bt_txt}".lower()
                        if any(p in low for p in OUT_OF_STOCK_PHRASES):
                            in_stock = False
                            stock_detail = st_txt or "Out of Stock"
                        elif btn_el and not btn_el.has_attr("disabled") and "add to cart" in bt_txt.lower():
                            in_stock = True
                            stock_detail = st_txt or "In Stock (Add to Cart)"
                except Exception:
                    pass

                price_inr = self.convert_to_inr(verified_price, self.currency, fx_rates)
                if not is_price_valid(price_inr, self.store_id):
                    return None

                return ScrapedItem(
                    title=title,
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

            results = await asyncio.gather(*(verify_page(c) for c in top))
            items = [it for it in results if it is not None]

        return items, f"Verified {len(items)} GEX listing(s)"
