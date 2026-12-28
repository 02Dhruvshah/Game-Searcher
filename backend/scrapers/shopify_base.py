from __future__ import annotations

import logging
import re
from typing import Dict, List, Optional, Sequence, Tuple

from ..config import STORE_METADATA
from ..matcher import detect_platform, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block

_EXPLICIT_USED_RE = re.compile(r"\b(?:pre[\s-]*owned|pre[\s-]*played|preowned|used)\b", re.I)


class BaseShopifyGameScraper(BaseScraper):
    """
    Shared Shopify /search/suggest.json + /products/<handle>.js scraper for healthy retail stores.
    Handles optional currency cookie priming (e.g. Shopitree ?currency=SGD), media-type
    exclusion (Rarewaves 4K/Blu-ray/CD/DVD), and platform-strict Pre-Owned vs New extraction.
    """

    base_url: str = ""
    default_condition: str = "new"
    currency_cookie: Optional[str] = None
    search_with_platform: bool = True
    require_playstation_marker: bool = False
    check_dvd: bool = True
    rejected_type_markers: Tuple[str, ...] = (
        "4k",
        "ultra hd",
        "blu-ray",
        "bluray",
        "dvd",
        "vinyl",
        "cd",
        "book",
        "manga",
        "comic",
        "poster",
        "apparel",
        "t-shirt",
        "console",
        "accessor",
        "merchandise",
    )

    def _infer_condition(self, prod_title: str, var_title: str, tags_txt: str) -> str:
        blob = f"{prod_title} {var_title} {tags_txt}"
        if _EXPLICIT_USED_RE.search(blob):
            return "used"
        if self.default_condition == "used" or "new" in var_title.lower() or "sealed" in var_title.lower():
            return "new" if ("new" in var_title.lower() or "sealed" in var_title.lower()) else self.default_condition
        return self.default_condition

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        queries = [f"{query} {platform}"] if (self.search_with_platform and platform != "ALL") else [query]
        if query not in queries:
            queries.append(query)

        extra_headers = {"Accept": "application/json"}
        items: List[ScrapedItem] = []

        async with self.build_client(extra_headers=extra_headers) as client:
            if self.currency_cookie:
                await self.throttle()
                cr = await client.get(f"{self.base_url}/?currency={self.currency_cookie}")
                c_blocked = detect_bot_block(cr.status_code, cr.text)
                if c_blocked:
                    raise BotBlockedError(c_blocked)

            products: List[Dict] = []
            for idx, q_text in enumerate(queries):
                if idx > 0 and products:
                    break
                await self.throttle()
                params: Dict[str, str] = {"q": q_text, "resources[type]": "product"}
                if self.currency_cookie:
                    params["currency"] = self.currency_cookie
                resp = await client.get(f"{self.base_url}/search/suggest.json", params=params)
                blocked = detect_bot_block(resp.status_code, resp.text)
                if blocked:
                    raise BotBlockedError(blocked)
                if resp.status_code != 200:
                    raise RuntimeError(f"{self.store_name} HTTP {resp.status_code}")
                try:
                    products = (resp.json().get("resources") or {}).get("results", {}).get("products") or []
                except Exception:
                    products = []

            candidates = []
            seen_handles = set()
            for prod in products:
                title = str(prod.get("title") or "").strip()
                raw_url = str(prod.get("url") or "").split("?")[0].strip()
                ptype = str(prod.get("type") or "").strip()
                tags = " ".join(str(t) for t in (prod.get("tags") or []))
                if not title or not raw_url or raw_url in seen_handles:
                    continue

                ptype_low = ptype.lower()
                if any(m in ptype_low for m in self.rejected_type_markers):
                    continue

                ctx_blob = f"{title} {ptype} {tags}"
                if self.require_playstation_marker:
                    if not re.search(r"\b(?:ps\s*[45]|playstation\s*[45]|playstation)\b", ctx_blob, re.I):
                        continue

                det = detect_platform(ctx_blob, default_platform=None)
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

                ok, score = matches_game(
                    candidate_title=title,
                    target_title=query,
                    target_platform=platform,
                    aliases=aliases,
                    exclude_keywords=exclude_keywords,
                    candidate_context=f"{ptype} {tags}",
                    candidate_url=raw_url,
                    candidate_category=ptype,
                    check_dvd=self.check_dvd,
                )
                if not ok:
                    continue

                seen_handles.add(raw_url)
                suggest_price = parse_price_number(str(prod.get("price") or ""))
                cover = str(prod.get("image") or "").strip() or None
                if cover and cover.startswith("//"):
                    cover = "https:" + cover
                candidates.append((score, raw_url, title, item_plat, cover, tags, suggest_price))

            candidates.sort(key=lambda x: -x[0])

            async def fetch_js(
                _score: float,
                path_url: str,
                title: str,
                item_plat: Platform,
                cover: Optional[str],
                suggest_tags: str,
                suggest_price: Optional[float],
            ) -> List[ScrapedItem]:
                await self.throttle()
                js_url = f"{self.base_url}{path_url}.js"
                rj = await client.get(js_url)
                j_blocked = detect_bot_block(rj.status_code, rj.text)
                if j_blocked:
                    raise BotBlockedError(j_blocked)
                if rj.status_code != 200:
                    if rj.status_code != 404:
                        logging.warning("%s product JSON HTTP %s on %s", self.store_id, rj.status_code, js_url)
                    return []
                try:
                    data = rj.json()
                except Exception as exc:
                    logging.warning("%s invalid product JSON on %s: %s", self.store_id, js_url, exc)
                    return []

                feat_img = data.get("featured_image")
                if isinstance(feat_img, str) and feat_img.startswith("//"):
                    feat_img = "https:" + feat_img
                final_cover = feat_img or cover
                tags_blob = " ".join(
                    [suggest_tags] + [str(t) for t in (data.get("tags") or [])]
                )
                full_url = f"{self.base_url}{path_url}"

                found: List[ScrapedItem] = []
                for var in data.get("variants") or []:
                    if not isinstance(var, dict):
                        continue
                    v_title = str(var.get("title") or "").strip()
                    if any(tok in v_title.lower() for tok in ("buyback", "buy back", "sell to us", "trade-in", "digital")):
                        continue

                    raw_cents = var.get("price")
                    try:
                        cents_val = float(raw_cents) if raw_cents is not None else 0.0
                    except (TypeError, ValueError):
                        cents_val = 0.0
                    price_local = round(cents_val / 100.0, 2) if cents_val > 0 else (suggest_price or 0.0)
                    if self.currency_cookie and suggest_price and price_local > suggest_price * 4:
                        # Guard against CDN falling back to local Geo-IP currency (e.g. INR) on .js
                        price_local = round(float(suggest_price), 2)
                    if price_local <= 0:
                        continue

                    price_inr = self.convert_to_inr(price_local, self.currency, fx_rates)
                    if not is_price_valid(price_inr, self.store_id):
                        continue

                    cond = self._infer_condition(title, v_title, tags_blob)
                    in_stock = bool(var.get("available"))
                    display_title = (
                        f"{title} ({v_title})"
                        if v_title and v_title.lower() != "default title"
                        else title
                    )
                    found.append(
                        ScrapedItem(
                            title=display_title,
                            platform=item_plat,
                            condition=cond,  # type: ignore[arg-type]
                            region=self.region,
                            store=self.store_name,
                            store_id=self.store_id,
                            price_local=price_local,
                            currency=self.currency,
                            price_inr=price_inr,
                            in_stock=in_stock,
                            stock_detail="In Stock" if in_stock else "Out of Stock",
                            url=full_url,
                            cover_url=final_cover if isinstance(final_cover, str) else None,
                        )
                    )
                return found

            for cand in candidates[:3]:
                items.extend(await fetch_js(*cand))

        return items, f"Matched {len(items)} {self.store_name} offer(s)"


class RarewavesUKScraper(BaseShopifyGameScraper):
    store_id = "rarewaves_uk"
    store_name = STORE_METADATA["rarewaves_uk"]["name"]
    region: Region = "UK"
    currency: Currency = "GBP"
    base_url = "https://www.rarewaves.com"
    default_condition = "new"
    require_playstation_marker = True
    rate_limit_seconds = 0.75


class TheGameCollectionUKScraper(BaseShopifyGameScraper):
    store_id = "thegamecollection_uk"
    store_name = STORE_METADATA["thegamecollection_uk"]["name"]
    region: Region = "UK"
    currency: Currency = "GBP"
    base_url = "https://www.thegamecollection.net"
    default_condition = "new"
    require_playstation_marker = False
    rate_limit_seconds = 0.75


class ToyOrGameSGScraper(BaseShopifyGameScraper):
    store_id = "toyorgame_sg"
    store_name = STORE_METADATA["toyorgame_sg"]["name"]
    region: Region = "SG"
    currency: Currency = "SGD"
    base_url = "https://toyorgame.com.sg"
    default_condition = "new"
    require_playstation_marker = True
    rate_limit_seconds = 0.75


class ShopitreeSGScraper(BaseShopifyGameScraper):
    store_id = "shopitree_sg"
    store_name = STORE_METADATA["shopitree_sg"]["name"]
    region: Region = "SG"
    currency: Currency = "SGD"
    base_url = "https://www.shopitree.com"
    default_condition = "new"
    currency_cookie = "SGD"
    require_playstation_marker = True
    rate_limit_seconds = 0.75
