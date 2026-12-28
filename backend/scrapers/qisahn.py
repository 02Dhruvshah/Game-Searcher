from __future__ import annotations

import asyncio
import re
import time
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import OUT_OF_STOCK_PHRASES, detect_platform, is_price_valid, matches_game, parse_price_number
from ..models import Condition, Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, PlaywrightPool, detect_bot_block

_CATALOG_PATHS: Tuple[Tuple[str, Platform, Condition, int], ...] = (
    ("/pg/playstation-playstation-5-games-pre-owned", "PS5", "used", 4),
    ("/pg/sony-playstation-playstation-4-games-pre-owned", "PS4", "used", 2),
    ("/pg/playstation-playstation-5-games-brand-new", "PS5", "new", 5),
    ("/pg/sony-playstation-playstation-4-games-brand-new", "PS4", "new", 3),
)


class QisahnSGScraper(BaseScraper):
    """
    Singapore scraper for Qisahn (qisahn.com).
    Indexes Qisahn's fast SSR PS4 & PS5 pre-owned and brand-new catalog pages once per
    run (zero Cloudflare/Playwright needed for catalog hits), falling back to keyword
    search + Playwright PDP verification for unindexed titles or direct queries.
    """

    store_id = "qisahn_sg"
    store_name = STORE_METADATA["qisahn_sg"]["name"]
    region: Region = "SG"
    currency: Currency = "SGD"
    rate_limit_seconds = 0.8
    timeout_seconds = 24.0

    _catalog_cache: Optional[List[Dict[str, object]]] = None
    _catalog_fetched_at: float = 0.0
    _catalog_lock: Optional[asyncio.Lock] = None

    @classmethod
    def _get_lock(cls) -> asyncio.Lock:
        if cls._catalog_lock is None:
            cls._catalog_lock = asyncio.Lock()
        return cls._catalog_lock

    async def _fetch_catalog(self) -> List[Dict[str, object]]:
        now = time.monotonic()
        cls = type(self)
        if cls._catalog_cache is not None and (now - cls._catalog_fetched_at) < 600.0:
            return cls._catalog_cache

        lock = cls._get_lock()
        async with lock:
            now = time.monotonic()
            if cls._catalog_cache is not None and (now - cls._catalog_fetched_at) < 600.0:
                return cls._catalog_cache

            entries: List[Dict[str, object]] = []
            seen_keys = set()
            async with self.build_client() as client:
                for path, plat, cond, max_pages in _CATALOG_PATHS:
                    for page_num in range(1, max_pages + 1):
                        url = f"https://qisahn.com{path}" if page_num == 1 else f"https://qisahn.com{path}?page={page_num}"
                        try:
                            await asyncio.sleep(0.35)
                            resp = await client.get(url)
                            blocked = detect_bot_block(resp.status_code, resp.text)
                            if blocked:
                                raise BotBlockedError(blocked)
                            if resp.status_code != 200:
                                break

                            soup = BeautifulSoup(resp.text, "lxml")
                            cards = soup.select(".product-wrapper")
                            if not cards:
                                break

                            page_added = 0
                            for card in cards:
                                link_el = card.select_one("a[href*='/products/']")
                                href = str(link_el.get("href") or "").split("?")[0].strip() if link_el else ""
                                if not href or "/products/" not in href or "warranty" in href.lower():
                                    continue
                                if "digital" in href.lower() or "code-in-a-box" in href.lower():
                                    continue

                                name_els = [a.get_text(" ", strip=True) for a in card.select("a.product-name")]
                                title_parts = [p for p in name_els if p and p.lower() not in ("standard", "special", "collector's", "deluxe")]
                                raw_title = title_parts[0] if title_parts else (name_els[0] if name_els else "")
                                if not raw_title:
                                    continue

                                rel_el = card.select_one(".product-release-date")
                                rel_txt = rel_el.get_text(" ", strip=True) if rel_el else ""
                                # Future release date indicates un-released preorder
                                if rel_txt:
                                    continue

                                card_txt = card.get_text(" | ", strip=True)
                                low_txt = card_txt.lower()
                                price_el = card.select_one(".product-price")
                                price_txt = price_el.get_text(" ", strip=True) if price_el else ""
                                price_val = parse_price_number(price_txt)
                                if not price_val or price_val <= 0:
                                    continue

                                oos = any(p in low_txt for p in OUT_OF_STOCK_PHRASES)
                                prod_url = href if href.startswith("http") else f"https://www.qisahn.com{href}"
                                key = (prod_url, cond, plat)
                                if key in seen_keys:
                                    continue
                                seen_keys.add(key)

                                img_el = card.select_one("img.product-image, img[src]")
                                cover_url = str(img_el.get("src") or "").strip() if img_el else None
                                if cover_url:
                                    if cover_url.startswith("//"):
                                        cover_url = "https:" + cover_url
                                    elif cover_url.startswith("/"):
                                        cover_url = f"https://www.qisahn.com{cover_url}"
                                    if "qisahn-logo" in cover_url:
                                        cover_url = None

                                cat_el = card.select_one(".product-category")
                                cat_txt = cat_el.get_text(" ", strip=True) if cat_el else f"PlayStation {plat[-1]}"

                                entries.append(
                                    {
                                        "title": raw_title,
                                        "platform": plat,
                                        "condition": cond,
                                        "price_local": float(price_val),
                                        "in_stock": not oos,
                                        "url": prod_url,
                                        "cover_url": cover_url,
                                        "context": f"{cat_txt} {'Pre-Owned' if cond == 'used' else 'Brand New'}",
                                    }
                                )
                                page_added += 1

                            pag_nums = {
                                int(a.get_text(strip=True))
                                for a in soup.select(".pagination a")
                                if a.get_text(strip=True).isdigit()
                            }
                            if page_added == 0 or (pag_nums and page_num >= max(pag_nums)) or not pag_nums:
                                break
                        except BotBlockedError:
                            raise
                        except Exception:
                            break

            cls._catalog_cache = entries
            cls._catalog_fetched_at = time.monotonic()
            return entries

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        catalog = await self._fetch_catalog()
        matched_items: List[ScrapedItem] = []
        seen_urls = set()

        for row in catalog:
            item_plat: Platform = row["platform"]  # type: ignore[assignment]
            if platform != "ALL" and item_plat != platform:
                continue
            row_title = str(row["title"])
            row_ctx = str(row["context"])
            row_url = str(row["url"])
            ok, _score = matches_game(
                candidate_title=row_title,
                target_title=query,
                target_platform=platform,
                aliases=aliases,
                exclude_keywords=exclude_keywords,
                candidate_context=row_ctx,
                candidate_url=row_url,
            )
            if not ok:
                continue
            price_val = float(row["price_local"])  # type: ignore[arg-type]
            price_inr = self.convert_to_inr(price_val, self.currency, fx_rates)
            if not is_price_valid(price_inr, self.store_id):
                continue
            in_stock = bool(row["in_stock"])
            cond: Condition = row["condition"]  # type: ignore[assignment]
            seen_urls.add((row_url, cond))
            matched_items.append(
                ScrapedItem(
                    title=f"{row_title} ({'Pre-Owned' if cond == 'used' else 'Brand New'})",
                    platform=item_plat,
                    condition=cond,
                    region=self.region,
                    store=self.store_name,
                    store_id=self.store_id,
                    price_local=price_val,
                    currency=self.currency,
                    price_inr=price_inr,
                    in_stock=in_stock,
                    stock_detail="In Stock (Catalog)" if in_stock else "Out of Stock",
                    url=row_url,
                    cover_url=row.get("cover_url"),  # type: ignore[arg-type]
                )
            )

        if matched_items:
            matched_items.sort(key=lambda x: (not x.in_stock, x.price_inr))
            return matched_items, f"Matched {len(matched_items)} Qisahn SG catalog listing(s)"

        if catalog:
            return [], "Matched 0 Qisahn SG catalog listing(s)"

        # Fallback: SSR search query + Playwright PDP verification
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
                    item_plat = det  # type: ignore[assignment]
                else:
                    if det is not None and det != platform:
                        continue
                    item_plat = platform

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
                    await page.wait_for_timeout(1200)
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
