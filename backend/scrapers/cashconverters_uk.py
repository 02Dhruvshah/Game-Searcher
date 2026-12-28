from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from ..config import STORE_METADATA
from ..matcher import detect_platform, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


class CashConvertersUKScraper(BaseScraper):
    """
    Scrapes Cash Converters UK via its public `/c3api/search/results` endpoint.
    Strictly filters for `PlayStation Game Disc` items in GBP.
    """

    store_id = "cashconverters_uk"
    store_name = STORE_METADATA["cashconverters_uk"]["name"]
    region: Region = "UK"
    currency: Currency = "GBP"
    rate_limit_seconds = 0.5

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        items: List[ScrapedItem] = []
        queries = [query]
        for al in aliases[:1]:
            if al.lower() != query.lower():
                queries.append(al)

        seen_codes = set()
        async with self.build_client(
            extra_headers={
                "Accept": "application/json",
                "Referer": "https://www.cashconverters.co.uk/",
            }
        ) as client:
            for q_text in queries:
                await self.throttle()
                resp = await client.get(
                    "https://www.cashconverters.co.uk/c3api/search/results",
                    params={"Sort": "default", "page": 1, "query": q_text},
                )
                blocked = detect_bot_block(resp.status_code, resp.text)
                if blocked:
                    raise BotBlockedError(blocked)
                if resp.status_code != 200:
                    raise RuntimeError(f"Cash Converters UK HTTP {resp.status_code}")
                try:
                    val = resp.json().get("Value") or {}
                    prods = (val.get("ProductList") or {}).get("ProductListItems") or []
                except Exception:
                    prods = []

                for p in prods:
                    code = str(p.get("Code") or p.get("Url") or "").strip()
                    title = str(p.get("Title") or "").strip()
                    cat = str(p.get("Category") or "")
                    itype = str(p.get("ItemType") or "")
                    if not code or not title or code in seen_codes:
                        continue

                    cat_low = f"{cat} {itype}".lower()
                    if "playstation" not in cat_low or "disc" not in cat_low:
                        continue

                    det = detect_platform(f"{title} {cat} {itype}", default_platform=None)
                    if det == "OTHER":
                        continue
                    if platform == "ALL":
                        item_plat: Platform = det if det in ("PS4", "PS5") else "PS4"  # type: ignore[assignment]
                    else:
                        if det is not None and det != platform:
                            continue
                        item_plat = platform

                    ok, _score = matches_game(
                        candidate_title=title,
                        target_title=query,
                        target_platform=platform,
                        aliases=aliases,
                        exclude_keywords=exclude_keywords,
                        candidate_context=f"{cat} {itype}",
                        candidate_url=str(p.get("Url") or ""),
                        candidate_category=cat,
                    )
                    if not ok:
                        continue

                    price_local = parse_price_number(str(p.get("Sp") or ""))
                    if not price_local or price_local < 1.0:
                        continue
                    price_inr = self.convert_to_inr(price_local, self.currency, fx_rates)
                    if not is_price_valid(price_inr, self.store_id):
                        continue

                    seen_codes.add(code)
                    rel_url = str(p.get("Url") or "").strip()
                    full_url = (
                        rel_url
                        if rel_url.startswith("http")
                        else f"https://www.cashconverters.co.uk{rel_url}"
                    )
                    store_loc = str(p.get("StoreNameWithState") or "").strip()
                    while store_loc.startswith("(") and store_loc.endswith(")"):
                        inner = store_loc[1:-1].strip()
                        depth = 0
                        balanced = True
                        for ch in inner:
                            if ch == "(":
                                depth += 1
                            elif ch == ")":
                                depth -= 1
                                if depth < 0:
                                    balanced = False
                                    break
                        if not balanced or depth != 0:
                            break
                        store_loc = inner
                    stock_detail = f"In Stock ({store_loc})" if store_loc else "In Stock"
                    img_url = str(p.get("AbsoluteImageUrl") or "").strip() or None

                    items.append(
                        ScrapedItem(
                            title=title,
                            platform=item_plat,
                            condition="used",
                            region=self.region,
                            store=self.store_name,
                            store_id=self.store_id,
                            price_local=round(float(price_local), 2),
                            currency=self.currency,
                            price_inr=price_inr,
                            in_stock=True,
                            stock_detail=stock_detail,
                            url=full_url,
                            cover_url=img_url,
                        )
                    )
                if items:
                    break

        items.sort(key=lambda x: x.price_inr)
        return items[:4], f"Matched {min(len(items), 4)} Cash Converters UK listing(s)"
