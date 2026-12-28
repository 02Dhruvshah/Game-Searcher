from __future__ import annotations

import logging
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import OUT_OF_STOCK_PHRASES, detect_platform, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


class GameLootScraper(BaseScraper):
    store_id = "gameloot"
    store_name = STORE_METADATA["gameloot"]["name"]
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
        search_term = f"{query} {platform}" if platform != "ALL" else query
        url = f"https://gameloot.in/?s={quote_plus(search_term)}&post_type=product"

        async with self.build_client() as client:
            await self.throttle()
            resp = await client.get(url)
            blocked = detect_bot_block(resp.status_code, resp.text)
            if blocked:
                raise BotBlockedError(blocked)
            if resp.status_code != 200:
                raise RuntimeError(f"GameLoot HTTP {resp.status_code}")

            soup = BeautifulSoup(resp.text, "lxml")

            # Handle WooCommerce single-product direct redirect safely (never read Related Products carousel!)
            if "/shop/" in str(resp.url) or soup.select_one("h1.product_title"):
                item = self._parse_single_product_page(
                    psoup=soup,
                    prod_url=str(resp.url),
                    query=query,
                    platform=platform,
                    aliases=aliases,
                    exclude_keywords=exclude_keywords,
                    fx_rates=fx_rates,
                )
                return ([item] if item else []), f"Verified {1 if item else 0} GameLoot direct listing"

            # Search grid: select ONLY .product_item.type-product, excluding .related/.upsells sections
            cards = [
                c
                for c in soup.select(".product_item.type-product, li.product.type-product")
                if not c.find_parent(class_="related") and not c.find_parent(class_="upsells")
            ]
            if not cards and query != search_term:
                await self.throttle()
                resp = await client.get(f"https://gameloot.in/?s={quote_plus(query)}&post_type=product")
                blocked_fb = detect_bot_block(resp.status_code, resp.text)
                if blocked_fb:
                    raise BotBlockedError(blocked_fb)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "lxml")
                if "/shop/" in str(resp.url) or soup.select_one("h1.product_title"):
                    item = self._parse_single_product_page(
                        psoup=soup,
                        prod_url=str(resp.url),
                        query=query,
                        platform=platform,
                        aliases=aliases,
                        exclude_keywords=exclude_keywords,
                        fx_rates=fx_rates,
                    )
                    return ([item] if item else []), f"Verified {1 if item else 0} GameLoot direct listing"
                cards = [
                    c
                    for c in soup.select(".product_item.type-product, li.product.type-product")
                    if not c.find_parent(class_="related") and not c.find_parent(class_="upsells")
                ]

            candidates = []
            seen_urls = set()
            for card in cards:
                classes = [c.lower() for c in (card.get("class") or [])]
                class_blob = " ".join(classes)

                if platform == "PS4" and "product_cat-ps5" in class_blob and "product_cat-ps4" not in class_blob:
                    continue
                if platform == "PS5" and "product_cat-ps4" in class_blob and "product_cat-ps5" not in class_blob:
                    continue

                title_el = card.select_one("h5, h4, .woocommerce-loop-product__title, h2, h3")
                link_el = card.select_one(".product_details a[href*='/shop/'], a.product_item_link[href*='/shop/'], a[href*='/shop/']")
                if not link_el:
                    continue
                prod_url = str(link_el.get("href") or "").strip()
                if not prod_url or prod_url in seen_urls:
                    continue

                raw_title = (title_el.get_text(" ", strip=True) if title_el else link_el.get_text(" ", strip=True)).strip()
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

                item_plat = self._resolve_platform(raw_title, class_blob, platform)
                if not item_plat:
                    continue

                price_el = card.select_one(
                    ".product_price ins .woocommerce-Price-amount, "
                    ".product_price .woocommerce-Price-amount, "
                    "span.price ins .woocommerce-Price-amount, "
                    "span.price .woocommerce-Price-amount"
                )
                price_val = parse_price_number(price_el.get_text(" ", strip=True) if price_el else "")
                if not price_val or not is_price_valid(price_val, self.store_id):
                    continue

                seen_urls.add(prod_url)
                img_el = card.select_one("img")
                cover_url = self._extract_img(img_el)
                is_used = (
                    "pre-owned" in class_blob
                    or "pre-owned" in raw_title.lower()
                    or "used" in raw_title.lower()
                    or "pre-owned" in prod_url.lower()
                )
                condition = "used" if is_used else "new"
                card_in_stock = "instock" in class_blob and "outofstock" not in class_blob

                candidates.append((score, raw_title, prod_url, price_val, condition, card_in_stock, item_plat, cover_url))

            candidates.sort(key=lambda x: (-x[0], not x[5], x[3]))
            top_candidates = candidates[:6]

            async def verify_candidate(cand) -> Optional[ScrapedItem]:
                _score, title, prod_url, price_val, condition, card_in_stock, item_plat, cover_url = cand
                in_stock = card_in_stock
                stock_detail = "In Stock" if in_stock else "Out of Stock"
                verified_price = price_val
                try:
                    await self.throttle()
                    pr = await client.get(prod_url)
                    p_blocked = detect_bot_block(pr.status_code, pr.text)
                    if p_blocked:
                        raise BotBlockedError(p_blocked)
                    if pr.status_code != 200:
                        logging.warning("gameloot PDP HTTP %s on %s", pr.status_code, prod_url)
                    else:
                        psoup = BeautifulSoup(pr.text, "lxml")
                        # Scope strictly to main summary container so related/upsell prices NEVER bleed in!
                        summary = psoup.select_one(".entry-summary, .summary, #product-summary") or psoup
                        p_price_el = summary.select_one("p.price ins .woocommerce-Price-amount, p.price .woocommerce-Price-amount, .price ins .amount, .price .amount")
                        if p_price_el:
                            pv = parse_price_number(p_price_el.get_text(" ", strip=True))
                            if pv:
                                verified_price = pv
                        stock_el = summary.select_one(".stock")
                        btn_el = summary.select_one("button.single_add_to_cart_button")
                        stock_txt = stock_el.get_text(" ", strip=True) if stock_el else ""
                        btn_txt = btn_el.get_text(" ", strip=True) if btn_el else ""
                        combined_low = f"{stock_txt} {btn_txt}".lower()
                        if any(p in combined_low for p in OUT_OF_STOCK_PHRASES):
                            in_stock = False
                            stock_detail = stock_txt or "Out of Stock"
                        elif btn_el and not btn_el.has_attr("disabled") and "add to cart" in btn_txt.lower():
                            in_stock = True
                            stock_detail = stock_txt or "In Stock (Add to Cart)"
                        elif "in stock" in combined_low:
                            in_stock = True
                            stock_detail = stock_txt
                except BotBlockedError:
                    raise
                except Exception as exc:
                    logging.warning("gameloot PDP verify error on %s: %s: %s", prod_url, type(exc).__name__, exc)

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

            items = []
            for cand in top_candidates:
                it = await verify_candidate(cand)
                if it is not None:
                    items.append(it)

        return items, f"Verified {len(items)} GameLoot listing(s)"

    @staticmethod
    def _extract_img(img_el) -> Optional[str]:
        if not img_el:
            return None
        for attr in ("data-src", "src"):
            val = img_el.get(attr)
            if val and str(val).startswith("http"):
                return str(val)
        return None

    @staticmethod
    def _resolve_platform(title: str, class_blob: str, target_plat: SearchPlatform) -> Optional[Platform]:
        if target_plat in ("PS4", "PS5"):
            return target_plat
        det = detect_platform(f"{title} {class_blob}", default_platform=None)
        if det in ("PS4", "PS5"):
            return det  # type: ignore[return-value]
        return None

    def _parse_single_product_page(
        self,
        psoup: BeautifulSoup,
        prod_url: str,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str],
        exclude_keywords: Sequence[str],
        fx_rates: Optional[Dict[str, float]],
    ) -> Optional[ScrapedItem]:
        prod_wrap = psoup.select_one("div.product.type-product")
        class_blob = " ".join(c.lower() for c in (prod_wrap.get("class") or [])) if prod_wrap else ""
        h1 = psoup.select_one("h1.product_title, .entry-summary h1")
        if not h1:
            return None
        title = h1.get_text(" ", strip=True)
        ok, _ = matches_game(
            candidate_title=title,
            target_title=query,
            target_platform=platform,
            aliases=aliases,
            exclude_keywords=exclude_keywords,
            candidate_context=class_blob,
            candidate_url=prod_url,
        )
        if not ok:
            return None
        item_plat = self._resolve_platform(title, class_blob, platform)
        if not item_plat:
            return None

        summary = psoup.select_one(".entry-summary, .summary") or psoup
        price_el = summary.select_one("p.price ins .woocommerce-Price-amount, p.price .woocommerce-Price-amount, .price .amount")
        price_val = parse_price_number(price_el.get_text(" ", strip=True) if price_el else "")
        if not price_val or not is_price_valid(price_val, self.store_id):
            return None

        stock_el = summary.select_one(".stock")
        btn_el = summary.select_one("button.single_add_to_cart_button")
        stock_txt = stock_el.get_text(" ", strip=True) if stock_el else ""
        btn_txt = btn_el.get_text(" ", strip=True) if btn_el else ""
        low = f"{stock_txt} {btn_txt}".lower()
        in_stock = (
            not any(p in low for p in OUT_OF_STOCK_PHRASES)
            and (
                (btn_el is not None and not btn_el.has_attr("disabled") and "add to cart" in btn_txt.lower())
                or "in stock" in low
                or ("instock" in class_blob and "outofstock" not in class_blob)
            )
        )
        is_used = "pre-owned" in class_blob or "pre-owned" in title.lower() or "used" in title.lower()
        img_el = psoup.select_one(".woocommerce-product-gallery__image img, .product_image img")
        cover_url = self._extract_img(img_el)
        return ScrapedItem(
            title=title,
            platform=item_plat,
            condition="used" if is_used else "new",
            region=self.region,
            store=self.store_name,
            store_id=self.store_id,
            price_local=price_val,
            currency=self.currency,
            price_inr=self.convert_to_inr(price_val, self.currency, fx_rates),
            in_stock=in_stock,
            stock_detail=stock_txt or ("In Stock" if in_stock else "Out of Stock"),
            url=prod_url,
            cover_url=cover_url,
        )
