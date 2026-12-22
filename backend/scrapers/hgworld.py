from __future__ import annotations

import asyncio
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import OUT_OF_STOCK_PHRASES, detect_platform, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


class HGWorldScraper(BaseScraper):
    store_id = "hgworld"
    store_name = STORE_METADATA["hgworld"]["name"]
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
        url = f"https://hgworld.in/?s={quote_plus(q_term)}"
        async with self.build_client() as client:
            await self.throttle()
            resp = await client.get(url)
            blocked = detect_bot_block(resp.status_code, resp.text)
            if blocked:
                raise BotBlockedError(blocked)
            if resp.status_code != 200:
                raise RuntimeError(f"HGWorld HTTP {resp.status_code}")

            soup = BeautifulSoup(resp.text, "lxml")
            cards = [c for c in soup.select(".product") if not c.find_parent(class_="related")]
            candidates = []
            seen = set()

            for card in cards:
                classes = [c.lower() for c in (card.get("class") or [])]
                class_blob = " ".join(classes)

                if any(bad in class_blob for bad in ("retro_handheld", "accessories", "consoles", "controllers")):
                    if "gaming-titles" not in class_blob and "game-cd" not in class_blob:
                        continue
                if platform == "PS4" and "ps5" in class_blob and "ps4" not in class_blob:
                    continue
                if platform == "PS5" and "ps4" in class_blob and "ps5" not in class_blob:
                    continue

                a = card.select_one("h2 a[href], h3 a[href], .woocommerce-loop-product__title a[href], a[href*='/shop/']")
                if not a:
                    continue
                prod_url = str(a.get("href") or "").strip()
                if not prod_url or prod_url in seen:
                    continue

                title_el = card.select_one(".woocommerce-loop-product__title, h2, h3")
                raw_title_full = (title_el.get_text(" ", strip=True) if title_el else a.get_text(" ", strip=True)).strip()
                if not raw_title_full:
                    continue
                raw_title = raw_title_full.split("|")[0].strip() if "|" in raw_title_full else raw_title_full

                ok, score = matches_game(
                    candidate_title=raw_title_full,
                    target_title=query,
                    target_platform=platform,
                    aliases=aliases,
                    exclude_keywords=exclude_keywords,
                    candidate_context=class_blob,
                    candidate_url=prod_url,
                )
                if not ok:
                    continue

                det = detect_platform(f"{raw_title_full} {class_blob}", default_platform=None)
                if platform == "ALL":
                    if det not in ("PS4", "PS5"):
                        continue
                    item_plat: Platform = det  # type: ignore[assignment]
                else:
                    item_plat = platform

                seen.add(prod_url)
                img_el = card.select_one("img")
                cover_url = str(img_el.get("data-src") or img_el.get("src") or "") if img_el else None
                if cover_url and not cover_url.startswith("http"):
                    cover_url = None
                is_used = "pre-owned" in class_blob or "pre-owned" in raw_title.lower() or "used" in raw_title.lower()
                condition = "used" if is_used else "new"
                card_in_stock = "instock" in class_blob and "outofstock" not in class_blob
                candidates.append((score, raw_title, prod_url, condition, card_in_stock, item_plat, cover_url))

            candidates.sort(key=lambda x: (-x[0], not x[4]))
            top = candidates[:4]

            async def verify_page(cand) -> Optional[ScrapedItem]:
                _score, title, prod_url, condition, card_in_stock, item_plat, cover_url = cand
                await self.throttle()
                pr = await client.get(prod_url)
                if pr.status_code != 200 or detect_bot_block(pr.status_code, pr.text):
                    return None
                psoup = BeautifulSoup(pr.text, "lxml")
                summary = psoup.select_one(".entry-summary, .summary") or psoup

                price_el = summary.select_one("p.price ins .woocommerce-Price-amount, p.price .woocommerce-Price-amount, .price ins .amount, .price .amount")
                price_val = parse_price_number(price_el.get_text(" ", strip=True) if price_el else "")
                if not price_val or not is_price_valid(price_val, self.store_id):
                    return None

                stock_el = summary.select_one(".stock")
                btn_el = summary.select_one("button.single_add_to_cart_button")
                stock_txt = stock_el.get_text(" ", strip=True) if stock_el else ""
                btn_txt = btn_el.get_text(" ", strip=True) if btn_el else ""
                low = f"{stock_txt} {btn_txt}".lower()

                if any(p in low for p in OUT_OF_STOCK_PHRASES) or (not card_in_stock and not btn_el):
                    in_stock = False
                    stock_detail = stock_txt or "Out of Stock"
                elif btn_el and not btn_el.has_attr("disabled") and "add to cart" in btn_txt.lower():
                    in_stock = True
                    stock_detail = stock_txt or "In Stock (Add to Cart)"
                else:
                    in_stock = "in stock" in low
                    stock_detail = stock_txt or ("In Stock" if in_stock else "Out of Stock")

                return ScrapedItem(
                    title=title,
                    platform=item_plat,
                    condition=condition,  # type: ignore[arg-type]
                    region=self.region,
                    store=self.store_name,
                    store_id=self.store_id,
                    price_local=price_val,
                    currency=self.currency,
                    price_inr=self.convert_to_inr(price_val, self.currency, fx_rates),
                    in_stock=in_stock,
                    stock_detail=stock_detail,
                    url=prod_url,
                    cover_url=cover_url,
                )

            results = await asyncio.gather(*(verify_page(c) for c in top))
            items = [it for it in results if it is not None]

        return items, f"Verified {len(items)} HGWorld listing(s)"
