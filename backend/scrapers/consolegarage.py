from __future__ import annotations

import asyncio
from typing import Dict, List, Optional, Sequence, Tuple

from ..config import STORE_METADATA
from ..matcher import detect_platform, is_price_valid, matches_game
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


class ConsoleGarageScraper(BaseScraper):
    """
    Console Garage (consolegarage.com) Shopify scraper.
    Fetches /search/suggest.json then inspects /products/<handle>.js variants to separate
    Pre-Owned(USED) vs New and strictly discard BUYBACK(SELL) variants.
    """

    store_id = "consolegarage"
    store_name = STORE_METADATA["consolegarage"]["name"]
    region: Region = "IN"
    currency: Currency = "INR"
    rate_limit_seconds = 0.4

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        q_term = f"{query} {platform}" if platform != "ALL" else query
        items: List[ScrapedItem] = []

        async with self.build_client(extra_headers={"Accept": "application/json"}) as client:
            await self.throttle()
            resp = await client.get(
                "https://consolegarage.com/search/suggest.json",
                params={"q": q_term, "resources[type]": "product"},
            )
            blocked = detect_bot_block(resp.status_code, resp.text)
            if blocked:
                raise BotBlockedError(blocked)
            if resp.status_code != 200:
                raise RuntimeError(f"Console Garage HTTP {resp.status_code}")

            try:
                products = (resp.json().get("resources") or {}).get("results", {}).get("products") or []
            except Exception:
                products = []
            if not products and q_term != query:
                await self.throttle()
                resp = await client.get(
                    "https://consolegarage.com/search/suggest.json",
                    params={"q": query, "resources[type]": "product"},
                )
                if detect_bot_block(resp.status_code, resp.text):
                    raise BotBlockedError(detect_bot_block(resp.status_code, resp.text) or "Blocked")
                if resp.status_code == 200:
                    try:
                        products = (resp.json().get("resources") or {}).get("results", {}).get("products") or []
                    except Exception:
                        products = []

            matched_handles = []
            seen_handles = set()
            for prod in products:
                title = str(prod.get("title") or "").strip()
                raw_url = str(prod.get("url") or "").split("?")[0].strip()
                ptype = str(prod.get("type") or "")
                if not title or not raw_url or raw_url in seen_handles:
                    continue
                if "console" in ptype.lower() or "accessor" in ptype.lower():
                    continue

                ok, _ = matches_game(
                    candidate_title=title,
                    target_title=query,
                    target_platform=platform,
                    aliases=aliases,
                    exclude_keywords=exclude_keywords,
                    candidate_context=ptype,
                    candidate_url=raw_url,
                )
                if not ok:
                    continue

                det = detect_platform(f"{title} {ptype}", default_platform=None)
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

                seen_handles.add(raw_url)
                cover = str(prod.get("image") or "").strip() or None
                matched_handles.append((raw_url, title, item_plat, cover))

            async def fetch_js(path_url: str, title: str, item_plat: Platform, cover: Optional[str]) -> List[ScrapedItem]:
                await self.throttle()
                rj = await client.get(f"https://consolegarage.com{path_url}.js")
                if rj.status_code != 200:
                    return []
                try:
                    data = rj.json()
                except Exception:
                    return []

                feat_img = data.get("featured_image")
                if isinstance(feat_img, str) and feat_img.startswith("//"):
                    feat_img = "https:" + feat_img
                final_cover = feat_img or cover

                found: List[ScrapedItem] = []
                for var in data.get("variants") or []:
                    v_title = str(var.get("title") or "").strip()
                    v_low = v_title.lower()
                    # CRITICAL: Ignore BUYBACK(SELL) variants!
                    if "buyback" in v_low or "sell" in v_low:
                        continue

                    price_paise = var.get("price")
                    try:
                        paise_val = float(price_paise) if price_paise is not None else 0.0
                    except (TypeError, ValueError):
                        paise_val = 0.0
                    if paise_val <= 0:
                        continue
                    price_local = round(paise_val / 100.0, 2)
                    price_inr = self.convert_to_inr(price_local, self.currency, fx_rates)
                    if not is_price_valid(price_inr, self.store_id):
                        continue

                    is_used = "used" in v_low or "pre-owned" in v_low or "pre owned" in v_low
                    condition = "used" if is_used else "new"
                    in_stock = bool(var.get("available"))
                    found.append(
                        ScrapedItem(
                            title=f"{title} ({v_title})" if v_title and v_title != "Default Title" else title,
                            platform=item_plat,
                            condition=condition,  # type: ignore[arg-type]
                            region=self.region,
                            store=self.store_name,
                            store_id=self.store_id,
                            price_local=price_local,
                            currency=self.currency,
                            price_inr=price_inr,
                            in_stock=in_stock,
                            stock_detail="In Stock" if in_stock else "Out of Stock",
                            url=f"https://consolegarage.com{path_url}",
                            cover_url=final_cover if isinstance(final_cover, str) else None,
                        )
                    )
                return found

            nested = await asyncio.gather(*(fetch_js(u, t, p, c) for u, t, p, c in matched_handles[:4]))
            items = [it for sub in nested for it in sub]

        return items, f"Fetched {len(items)} Console Garage offer(s)"
