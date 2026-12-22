from __future__ import annotations

import asyncio
import re
from typing import Dict, List, Optional, Sequence, Tuple

from ..config import STORE_METADATA
from ..matcher import detect_platform, is_price_valid, matches_game
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


def _gn_slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")


class GameNationScraper(BaseScraper):
    store_id = "gamenation"
    store_name = STORE_METADATA["gamenation"]["name"]
    region: Region = "IN"
    currency: Currency = "INR"
    rate_limit_seconds = 0.35

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        terms_to_try = [query]
        cleaned = re.sub(r"[:'’–-]", " ", query)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned.lower() != query.lower():
            terms_to_try.append(cleaned)
        for al in aliases[:2]:
            if al.lower() not in {t.lower() for t in terms_to_try}:
                terms_to_try.append(al)

        matched_pids: Dict[str, Tuple[str, Optional[str]]] = {}

        async with self.build_client(
            extra_headers={"Accept": "application/json, text/plain, */*", "Referer": "https://gamenation.in/"}
        ) as client:
            for term in terms_to_try:
                await self.throttle()
                resp = await client.get(
                    "https://gamenation.in/Api/Products/Suggestions",
                    params={"term": term},
                )
                blocked = detect_bot_block(resp.status_code, resp.text)
                if blocked:
                    raise BotBlockedError(blocked)
                if resp.status_code != 200:
                    continue

                try:
                    suggestions = resp.json()
                except Exception:
                    continue
                if not isinstance(suggestions, list):
                    continue

                for s in suggestions:
                    pid = str(s.get("ProductId") or "").strip()
                    name = str(s.get("ProductName") or "").strip()
                    img = str(s.get("ListingImage") or "").strip() or None
                    if not pid or not name or pid in matched_pids:
                        continue
                    ok, _ = matches_game(
                        candidate_title=name,
                        target_title=query,
                        target_platform=platform,
                        aliases=aliases,
                        exclude_keywords=exclude_keywords,
                    )
                    if ok:
                        matched_pids[pid] = (name, img)
                if matched_pids:
                    break

            async def fetch_detail(pid: str, fallback_name: str, cover_url: Optional[str]) -> Optional[ScrapedItem]:
                await self.throttle()
                r = await client.get("https://gamenation.in/Api/Products/Details", params={"pid": pid})
                if r.status_code != 200 or detect_bot_block(r.status_code, r.text):
                    return None
                try:
                    d = r.json()
                except Exception:
                    return None
                if not isinstance(d, dict) or not d.get("ProductName"):
                    return None

                pname = str(d.get("ProductName") or fallback_name).strip()
                cat = str(d.get("Category") or "").upper()
                if cat in ("PS4", "PS5"):
                    if platform != "ALL" and cat != platform:
                        return None
                    item_plat: Platform = cat  # type: ignore[assignment]
                else:
                    det = detect_platform(pname, default_platform=None)
                    if det not in ("PS4", "PS5"):
                        return None
                    if platform != "ALL" and det != platform:
                        return None
                    item_plat = det  # type: ignore[assignment]

                price_val = d.get("Price")
                try:
                    price_local = float(price_val) if price_val is not None else 0.0
                except (TypeError, ValueError):
                    price_local = 0.0
                if price_local <= 0:
                    return None
                price_inr = self.convert_to_inr(price_local, self.currency, fx_rates)
                if not is_price_valid(price_inr, self.store_id):
                    return None

                try:
                    qty = int(d.get("AvailableQty") or 0)
                except (TypeError, ValueError):
                    qty = 0
                cond_raw = str(d.get("ProductCondition") or "").lower()
                condition = "new" if cond_raw == "new" or "(new)" in pname.lower() else "used"
                in_stock = qty > 0
                stock_detail = f"In Stock ({qty} qty)" if in_stock else "Out of Stock (0 qty)"
                url = f"https://gamenation.in/Products/Games/{_gn_slug(pname)}-{pid}"

                return ScrapedItem(
                    title=pname,
                    platform=item_plat,
                    condition=condition,  # type: ignore[arg-type]
                    region=self.region,
                    store=self.store_name,
                    store_id=self.store_id,
                    price_local=price_local,
                    currency=self.currency,
                    price_inr=price_inr,
                    in_stock=in_stock,
                    stock_detail=stock_detail,
                    url=url,
                    cover_url=cover_url,
                )

            results = await asyncio.gather(
                *(fetch_detail(pid, info[0], info[1]) for pid, info in list(matched_pids.items())[:8])
            )
            items = [it for it in results if it is not None]

        return items, f"Fetched {len(items)} GameNation SKU(s)"
