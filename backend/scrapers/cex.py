from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlencode

from ..config import CEX_ALGOLIA_API_KEY, CEX_ALGOLIA_APP_ID, CEX_ALGOLIA_URL, STORE_METADATA
from ..matcher import is_price_valid, matches_game
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block

MUMBAI_BRANCH_RE = re.compile(
    r"\b(?:mumbai|thane|navi\s*mumbai|ghatkopar|kurla|malad|oberoi|lower\s*parel|inorbit)\b",
    re.I,
)


def is_mumbai_branch(branch_name: str) -> bool:
    return bool(MUMBAI_BRANCH_RE.search(str(branch_name or "")))


def order_branches_mumbai_first(raw_stores: Sequence[Any], region: str = "IN") -> List[str]:
    """Deduplicate CeX branch strings and surface Mumbai/MMR branches first for India."""
    cleaned: List[str] = []
    seen: set[str] = set()
    for b in raw_stores or []:
        s = str(b or "").strip()
        if s and s not in seen:
            seen.add(s)
            cleaned.append(s)
    if str(region).upper() != "IN":
        return cleaned
    mumbai = [b for b in cleaned if is_mumbai_branch(b)]
    rest = [b for b in cleaned if not is_mumbai_branch(b)]
    return mumbai + rest


class BaseCeXScraper(BaseScraper):
    """Shared CeX scraper powered by CeX's public search.webuy.io Algolia index."""

    algolia_index: str = "prod_cex_in"
    base_web_url: str = "https://in.webuy.com"
    require_online_stock: bool = False

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        queries_to_try = [query]
        for al in aliases[:2]:
            if al.lower() != query.lower():
                queries_to_try.append(al)

        seen_box_ids = set()
        items: List[ScrapedItem] = []

        async with self.build_client(
            extra_headers={
                "Origin": self.base_web_url,
                "Referer": f"{self.base_web_url}/",
                "Accept": "application/json",
            }
        ) as client:
            for q_text in queries_to_try:
                await self.throttle()
                params_str = urlencode({"query": q_text, "hitsPerPage": 24})
                payload = {"requests": [{"indexName": self.algolia_index, "params": params_str}]}
                resp = await client.post(
                    CEX_ALGOLIA_URL,
                    params={
                        "x-algolia-application-id": CEX_ALGOLIA_APP_ID,
                        "x-algolia-api-key": CEX_ALGOLIA_API_KEY,
                    },
                    json=payload,
                )
                blocked = detect_bot_block(resp.status_code, resp.text)
                if blocked:
                    raise BotBlockedError(blocked)
                if resp.status_code != 200:
                    raise RuntimeError(f"CeX Algolia HTTP {resp.status_code}")

                data = resp.json()
                hits = (data.get("results") or [{}])[0].get("hits") or []
                for h in hits:
                    box_id = str(h.get("boxId") or "").strip()
                    if not box_id or box_id in seen_box_ids:
                        continue

                    cat_friendly = str(h.get("categoryFriendlyName") or "")
                    cat_name = str(h.get("categoryName") or "")
                    prod_lines = " ".join(str(x) for x in (h.get("productLineName") or []))
                    box_name = str(h.get("boxName") or "").strip()
                    if not box_name:
                        continue

                    cat_blob = f"{cat_friendly} {cat_name} {prod_lines}".lower()
                    if "console" in cat_blob or "accessor" in cat_blob or "hardware" in cat_blob:
                        continue

                    is_ps4 = "playstation4" in cat_blob or "playstation 4" in cat_blob
                    is_ps5 = "playstation5" in cat_blob or "playstation 5" in cat_blob
                    if not is_ps4 and not is_ps5:
                        continue
                    if platform == "PS4" and not is_ps4:
                        continue
                    if platform == "PS5" and not is_ps5:
                        continue

                    item_plat: Platform = "PS5" if is_ps5 and not is_ps4 else "PS4"
                    matched, _score = matches_game(
                        candidate_title=box_name,
                        target_title=query,
                        target_platform=platform,
                        aliases=aliases,
                        exclude_keywords=exclude_keywords,
                        candidate_context=f"{item_plat} {cat_friendly}",
                    )
                    if not matched:
                        continue

                    seen_box_ids.add(box_id)
                    price_val = h.get("sellPrice")
                    try:
                        price_local = float(price_val) if price_val is not None else 0.0
                    except (TypeError, ValueError):
                        price_local = 0.0
                    if price_local <= 0:
                        continue
                    price_inr = self.convert_to_inr(price_local, self.currency, fx_rates)
                    if not is_price_valid(price_inr, self.store_id):
                        continue

                    img_obj = h.get("imageUrls") or {}
                    cover_url = img_obj.get("medium") or img_obj.get("small") or img_obj.get("large")

                    try:
                        ecom_qty = int(h.get("ecomQuantity") or 0)
                    except (TypeError, ValueError):
                        ecom_qty = 0
                    online_flag = str(h.get("inStockOnline") or "0") == "1" or ecom_qty > 0
                    store_flag = str(h.get("inStockStore") or "0") == "1"
                    stores_list = order_branches_mumbai_first(h.get("stores") or [], region=self.region)
                    store_count = len(stores_list)

                    if online_flag:
                        in_stock = True
                        qty = ecom_qty
                        stock_detail = f"In Stock Online ({qty}+ ecom, {store_count} stores)" if qty else "In Stock Online"
                    elif not self.require_online_stock and store_flag and store_count > 0:
                        in_stock = True
                        sample_stores = ", ".join(stores_list[:2])
                        stock_detail = f"In Store ({store_count} {self.region} stores: {sample_stores})"
                    elif store_flag and store_count > 0:
                        in_stock = False
                        stock_detail = f"Out of Stock Online (Store pickup only: {store_count} stores)"
                    else:
                        in_stock = False
                        stock_detail = "Out of Stock"

                    items.append(
                        ScrapedItem(
                            title=box_name,
                            platform=item_plat,
                            condition="used",
                            region=self.region,
                            store=self.store_name,
                            store_id=self.store_id,
                            price_local=price_local,
                            currency=self.currency,
                            price_inr=price_inr,
                            in_stock=in_stock,
                            stock_detail=stock_detail,
                            url=f"{self.base_web_url}/product-detail?id={box_id}",
                            cover_url=cover_url,
                            branches=stores_list,
                        )
                    )
                if items:
                    break

        return items, f"Matched {len(items)} {self.store_name} listing(s)"


class CeXIndiaScraper(BaseCeXScraper):
    store_id = "cex_in"
    store_name = STORE_METADATA["cex_in"]["name"]
    region: Region = "IN"
    currency: Currency = "INR"
    algolia_index = "prod_cex_in"
    base_web_url = "https://in.webuy.com"
    require_online_stock = False
    rate_limit_seconds = 0.25


class CeXUKScraper(BaseCeXScraper):
    store_id = "cex_uk"
    store_name = STORE_METADATA["cex_uk"]["name"]
    region: Region = "UK"
    currency: Currency = "GBP"
    algolia_index = "prod_cex_uk"
    base_web_url = "https://uk.webuy.com"
    require_online_stock = True
    rate_limit_seconds = 0.25


class CeXIrelandScraper(BaseCeXScraper):
    store_id = "cex_ie"
    store_name = STORE_METADATA["cex_ie"]["name"]
    region: Region = "IE"
    currency: Currency = "EUR"
    algolia_index = "prod_cex_ie"
    base_web_url = "https://ie.webuy.com"
    require_online_stock = True
    rate_limit_seconds = 0.25
