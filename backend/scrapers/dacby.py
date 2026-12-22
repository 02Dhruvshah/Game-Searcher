from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Dict, List, Optional, Sequence, Tuple

from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import OUT_OF_STOCK_PHRASES, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


class DacbyScraper(BaseScraper):
    """
    Scrapes Dacby via its official PS4/PS5 product sitemaps + SSR ProductGroup JSON-LD.
    Handles multi-variant offers and marks exact InStock vs OutOfStock per variant.
    """

    store_id = "dacby"
    store_name = STORE_METADATA["dacby"]["name"]
    region: Region = "IN"
    currency: Currency = "INR"
    rate_limit_seconds = 0.4

    _sitemap_cache: Dict[str, Tuple[float, List[Tuple[str, str]]]] = {}
    _sitemap_lock = asyncio.Lock()
    _SITEMAP_TTL = 6 * 3600

    async def _get_catalog(self, client, platform: Platform) -> List[Tuple[str, str]]:
        now = time.monotonic()
        cached = self._sitemap_cache.get(platform)
        if cached and (now - cached[0]) < self._SITEMAP_TTL:
            return cached[1]

        async with self._sitemap_lock:
            cached = self._sitemap_cache.get(platform)
            if cached and (time.monotonic() - cached[0]) < self._SITEMAP_TTL:
                return cached[1]

            sm_url = (
                "https://dacby.com/product-sitemap-ps4-cds.xml"
                if platform == "PS4"
                else "https://dacby.com/product-sitemap-ps5-cds.xml"
            )
            await self.throttle()
            r = await client.get(sm_url)
            blocked = detect_bot_block(r.status_code, r.text)
            if blocked:
                raise BotBlockedError(blocked)
            if r.status_code != 200:
                raise RuntimeError(f"Dacby sitemap HTTP {r.status_code}")

            prefix = "/buy/ps4-cds/" if platform == "PS4" else "/buy/ps5-cds/"
            urls = re.findall(r"<loc>(.*?)</loc>", r.text)
            entries: List[Tuple[str, str]] = []
            for u in urls:
                if prefix not in u:
                    continue
                slug_part = u.split(prefix, 1)[1].strip("/")
                title_slug = re.sub(r"-[A-Za-z0-9]{15,}$", "", slug_part).replace("-", " ")
                entries.append((u, title_slug))

            self._sitemap_cache[platform] = (time.monotonic(), entries)
            return entries

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        plats_to_check: List[Platform] = ["PS4", "PS5"] if platform == "ALL" else [platform]
        items: List[ScrapedItem] = []

        async with self.build_client() as client:
            matched_targets: List[Tuple[float, str, Platform]] = []
            for plat in plats_to_check:
                catalog = await self._get_catalog(client, plat)
                for url, title_guess in catalog:
                    ok, score = matches_game(
                        candidate_title=title_guess,
                        target_title=query,
                        target_platform=plat,
                        aliases=aliases,
                        exclude_keywords=exclude_keywords,
                        candidate_context=plat,
                    )
                    if ok:
                        matched_targets.append((score, url, plat))

            matched_targets.sort(key=lambda x: -x[0])
            top_targets = [(u, pl) for _, u, pl in matched_targets[:5]]

            async def fetch_page(prod_url: str, item_plat: Platform) -> List[ScrapedItem]:
                await self.throttle()
                r = await client.get(prod_url)
                if r.status_code != 200 or detect_bot_block(r.status_code, r.text):
                    return []
                soup = BeautifulSoup(r.text, "lxml")
                found: List[ScrapedItem] = []

                for sc in soup.select("script[type='application/ld+json']"):
                    try:
                        data = json.loads(sc.text)
                    except Exception:
                        continue
                    if not isinstance(data, dict) or data.get("@type") not in ("ProductGroup", "Product"):
                        continue

                    group_imgs = data.get("image") or []
                    group_cover = group_imgs[0] if isinstance(group_imgs, list) and group_imgs else (group_imgs if isinstance(group_imgs, str) else None)
                    variants = data.get("hasVariant") or ([data] if data.get("offers") else [])
                    for idx, var in enumerate(variants):
                        if not isinstance(var, dict):
                            continue
                        offers = var.get("offers") or {}
                        if isinstance(offers, list):
                            offers = offers[0] if offers else {}
                        price_raw = offers.get("price")
                        price_local = parse_price_number(str(price_raw)) if price_raw is not None else None
                        if not price_local:
                            continue
                        price_inr = self.convert_to_inr(price_local, self.currency, fx_rates)
                        if not is_price_valid(price_inr, self.store_id):
                            continue

                        avail = str(offers.get("availability") or "").lower()
                        in_stock = "instock" in avail
                        cond_schema = str(offers.get("itemCondition") or "").lower()
                        condition = "new" if "newcondition" in cond_schema else "used"
                        v_name = str(var.get("name") or data.get("name") or query).strip()
                        if len(variants) > 1:
                            v_name = f"{v_name} (Option {idx + 1})"
                        cover = var.get("image") or group_cover
                        if isinstance(cover, list):
                            cover = cover[0] if cover else None

                        found.append(
                            ScrapedItem(
                                title=v_name,
                                platform=item_plat,
                                condition=condition,  # type: ignore[arg-type]
                                region=self.region,
                                store=self.store_name,
                                store_id=self.store_id,
                                price_local=price_local,
                                currency=self.currency,
                                price_inr=price_inr,
                                in_stock=in_stock,
                                stock_detail="In Stock (Schema)" if in_stock else "Out of Stock (Schema)",
                                url=str(offers.get("url") or prod_url),
                                cover_url=str(cover) if cover else None,
                            )
                        )

                if not found:
                    title_el = soup.select_one("h1")
                    t_txt = title_el.get_text(" ", strip=True) if title_el else query
                    body_low = soup.get_text(" ", strip=True).lower()
                    in_stock = not any(p in body_low for p in OUT_OF_STOCK_PHRASES)
                    price_val = parse_price_number(soup.get_text(" ", strip=True))
                    if price_val and is_price_valid(price_val, self.store_id):
                        found.append(
                            ScrapedItem(
                                title=t_txt,
                                platform=item_plat,
                                condition="used",
                                region=self.region,
                                store=self.store_name,
                                store_id=self.store_id,
                                price_local=price_val,
                                currency=self.currency,
                                price_inr=self.convert_to_inr(price_val, self.currency, fx_rates),
                                in_stock=in_stock,
                                stock_detail="In Stock" if in_stock else "Out of Stock",
                                url=prod_url,
                            )
                        )
                return found

            nested = await asyncio.gather(*(fetch_page(u, pl) for u, pl in top_targets))
            items = [it for sub in nested for it in sub]

        return items, f"Matched {len(items)} Dacby offer(s)"
