from __future__ import annotations

import asyncio
import json
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import OUT_OF_STOCK_PHRASES, detect_platform, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


class TradezoneSGScraper(BaseScraper):
    store_id = "tradezone_sg"
    store_name = STORE_METADATA["tradezone_sg"]["name"]
    region: Region = "SG"
    currency: Currency = "SGD"
    rate_limit_seconds = 0.55

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        search_url = f"https://tradezone.sg/?s={quote_plus(query)}&post_type=product"

        async with self.build_client() as client:
            await self.throttle()
            resp = await client.get(search_url)
            blocked = detect_bot_block(resp.status_code, resp.text)
            if blocked:
                raise BotBlockedError(blocked)
            if resp.status_code != 200:
                raise RuntimeError(f"Tradezone SG HTTP {resp.status_code}")

            soup = BeautifulSoup(resp.text, "lxml")
            cards = [c for c in soup.select("li.product, .product") if not c.find_parent(class_="related")]
            candidates = []
            seen = set()

            for card in cards:
                classes = [c.lower() for c in (card.get("class") or [])]
                class_blob = " ".join(classes)

                if any(other in class_blob for other in ("nintendo", "xbox", "switch", "console", "accessories")):
                    if "playstation" not in class_blob:
                        continue
                if platform == "PS4" and "playstation-5" in class_blob and "playstation-4" not in class_blob:
                    continue
                if platform == "PS5" and "playstation-4" in class_blob and "playstation-5" not in class_blob:
                    continue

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

                seen.add(prod_url)
                img_el = card.select_one("img")
                cover_url = str(img_el.get("data-src") or img_el.get("src") or "") if img_el else None
                if cover_url and not cover_url.startswith("http"):
                    cover_url = None
                candidates.append((score, raw_title, prod_url, class_blob, cover_url))

            candidates.sort(key=lambda x: -x[0])
            top = candidates[:4]

            async def parse_product(cand) -> List[ScrapedItem]:
                _score, title, prod_url, class_blob, cover_url = cand
                await self.throttle()
                pr = await client.get(prod_url)
                if pr.status_code != 200 or detect_bot_block(pr.status_code, pr.text):
                    return []
                psoup = BeautifulSoup(pr.text, "lxml")

                posted_el = psoup.select_one(".posted_in")
                page_cats = posted_el.get_text(" ", strip=True) if posted_el else ""
                meta_blob = f"{title} {class_blob} {page_cats}".lower()

                det_plat = detect_platform(meta_blob, default_platform=None)
                if det_plat == "OTHER":
                    return []
                if platform != "ALL" and det_plat is not None and det_plat != platform:
                    return []
                base_plat: Platform = det_plat if det_plat in ("PS4", "PS5") else ("PS4" if platform == "ALL" else platform)  # type: ignore[assignment]

                found: List[ScrapedItem] = []
                form = psoup.select_one("form.variations_form")
                if form and form.get("data-product_variations"):
                    try:
                        variations = json.loads(str(form["data-product_variations"]))
                    except Exception:
                        variations = []
                    for var in variations:
                        attrs = var.get("attributes") or {}
                        attr_blob = " ".join(str(v) for v in attrs.values()).lower()
                        if platform == "PS4" and "ps5" in attr_blob and "ps4" not in attr_blob:
                            continue
                        if platform == "PS5" and "ps4" in attr_blob and "ps5" not in attr_blob:
                            continue
                        var_plat: Platform = "PS5" if "ps5" in attr_blob else ("PS4" if "ps4" in attr_blob else base_plat)

                        price_val = var.get("display_price")
                        price_local = parse_price_number(str(price_val)) if price_val is not None else None
                        if not price_local:
                            continue
                        price_inr = self.convert_to_inr(price_local, self.currency, fx_rates)
                        if not is_price_valid(price_inr, self.store_id):
                            continue

                        is_used = any(k in attr_blob for k in ("pre owned", "pre-owned", "used"))
                        condition = "used" if is_used else "new"
                        in_stock = bool(var.get("is_in_stock"))
                        avail_html = str(var.get("availability_html") or "")
                        avail_txt = BeautifulSoup(avail_html, "lxml").get_text(" ", strip=True) if avail_html else ""
                        stock_detail = avail_txt or ("In Stock" if in_stock else "Out of Stock")
                        if any(p in stock_detail.lower() for p in OUT_OF_STOCK_PHRASES):
                            in_stock = False

                        label_suffix = " / ".join(str(v) for v in attrs.values() if v)
                        var_title = f"{title} ({label_suffix})" if label_suffix else title
                        found.append(
                            ScrapedItem(
                                title=var_title,
                                platform=var_plat,
                                condition=condition,  # type: ignore[arg-type]
                                region=self.region,
                                store=self.store_name,
                                store_id=self.store_id,
                                price_local=price_local,
                                currency=self.currency,
                                price_inr=price_inr,
                                in_stock=in_stock,
                                stock_detail=stock_detail,
                                url=prod_url,
                                cover_url=cover_url,
                            )
                        )
                    if found:
                        return found

                summary = psoup.select_one(".entry-summary, .summary") or psoup
                price_el = summary.select_one("p.price ins .woocommerce-Price-amount, p.price .woocommerce-Price-amount, .price .amount")
                price_val = parse_price_number(price_el.get_text(" ", strip=True) if price_el else "")
                if not price_val:
                    return []
                price_inr = self.convert_to_inr(price_val, self.currency, fx_rates)
                if not is_price_valid(price_inr, self.store_id):
                    return []
                stock_el = summary.select_one(".stock")
                btn_el = summary.select_one("button.single_add_to_cart_button")
                stock_txt = stock_el.get_text(" ", strip=True) if stock_el else ""
                btn_txt = btn_el.get_text(" ", strip=True) if btn_el else ""
                low = f"{stock_txt} {btn_txt}".lower()
                in_stock = (
                    not any(p in low for p in OUT_OF_STOCK_PHRASES)
                    and (bool(btn_el and not btn_el.has_attr("disabled")) or "in stock" in low)
                )
                is_used = "pre-owned" in meta_blob or "pre owned" in meta_blob or "used" in meta_blob
                return [
                    ScrapedItem(
                        title=title,
                        platform=base_plat,
                        condition="used" if is_used else "new",
                        region=self.region,
                        store=self.store_name,
                        store_id=self.store_id,
                        price_local=price_val,
                        currency=self.currency,
                        price_inr=price_inr,
                        in_stock=in_stock,
                        stock_detail=stock_txt or ("In Stock" if in_stock else "Out of Stock"),
                        url=prod_url,
                        cover_url=cover_url,
                    )
                ]

            nested = await asyncio.gather(*(parse_product(c) for c in top))
            items = [it for sub in nested for it in sub]

        return items, f"Parsed {len(items)} Tradezone SG offer(s)"
