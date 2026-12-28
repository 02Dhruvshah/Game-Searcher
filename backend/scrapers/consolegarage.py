from __future__ import annotations

import logging
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import detect_platform, is_price_valid, matches_game
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block

BUYBACK_REJECT_RE = re.compile(
    r"(?:buy\s*back|buyback|sell\s*to\s*us|\(\s*sell\s*\)|trade[\s-]*in|\bsell\b)",
    re.I,
)
EXPLICIT_USED_RE = re.compile(r"\b(?:pre[\s-]*owned|preowned|used)\b", re.I)
EXPLICIT_NEW_RE = re.compile(r"\b(?:brand\s+new|sealed|new)\b", re.I)


def classify_consolegarage_variant(
    var: Dict[str, Any],
    product_title: str = "",
    product_options: Optional[Sequence[Any]] = None,
    has_condition_option: bool = False,
) -> Optional[str]:
    """
    Inspect a Console Garage Shopify variant and return 'used' or 'new' ONLY if it is
    an explicit buy-now New/Pre-Owned option, hard-rejecting BUYBACK/SELL/Trade-in entries.
    """
    fields = [
        str(var.get("title") or ""),
        str(var.get("option1") or ""),
        str(var.get("option2") or ""),
        str(var.get("option3") or ""),
        str(var.get("name") or ""),
        str(var.get("sku") or ""),
    ]
    var_blob = " ".join(f for f in fields if f).strip()
    if not var_blob or BUYBACK_REJECT_RE.search(var_blob):
        return None
    if BUYBACK_REJECT_RE.search(product_title):
        return None

    if EXPLICIT_USED_RE.search(var_blob):
        return "used"
    if EXPLICIT_NEW_RE.search(var_blob):
        return "new"

    # Reject unlabeled / ambiguous variants if product mixes conditions or fails explicit check
    if var_blob.lower() == "default title" and not has_condition_option:
        if product_options:
            for opt in product_options:
                opt_text = str(opt.get("name") if isinstance(opt, dict) else opt)
                if BUYBACK_REJECT_RE.search(opt_text):
                    return None
        if EXPLICIT_USED_RE.search(product_title):
            return "used"
        if EXPLICIT_NEW_RE.search(product_title):
            return "new"
    return None


def parse_consolegarage_product_payload(
    data: Dict[str, Any],
    path_url: str,
    item_plat: Platform,
    store_name: str,
    store_id: str,
    region: Region,
    currency: Currency,
    to_inr_fn: Callable[[float, str], float],
    fallback_title: str = "",
    fallback_cover: Optional[str] = None,
    html_text: Optional[str] = None,
) -> List[ScrapedItem]:
    """Parse Console Garage `.js` product payload (and optional price/variant HTML block)."""
    title = str(data.get("title") or fallback_title or "").strip()
    if not title or BUYBACK_REJECT_RE.search(title) or BUYBACK_REJECT_RE.search(path_url):
        return []

    raw_opts = data.get("options") or []
    opt_names = " ".join(str(o.get("name") if isinstance(o, dict) else o) for o in raw_opts)
    has_condition_option = "condition" in opt_names.lower() or any(
        BUYBACK_REJECT_RE.search(str(val))
        for o in raw_opts
        if isinstance(o, dict)
        for val in (o.get("values") or [])
    )

    # Optional HTML guard: collect any option/select labels mentioning buyback for individual variant IDs
    blocked_var_ids: set[str] = set()
    if html_text:
        soup = BeautifulSoup(html_text, "lxml")
        for opt_el in soup.select("option, [data-variant-id]"):
            txt = opt_el.get_text(" ", strip=True)
            vid = str(opt_el.get("value") or opt_el.get("data-variant-id") or "").strip()
            if vid and BUYBACK_REJECT_RE.search(txt):
                blocked_var_ids.add(vid)

    feat_img = data.get("featured_image")
    if isinstance(feat_img, str) and feat_img.startswith("//"):
        feat_img = "https:" + feat_img
    final_cover = feat_img or fallback_cover

    found: List[ScrapedItem] = []
    for var in data.get("variants") or []:
        if not isinstance(var, dict):
            continue
        vid_str = str(var.get("id") or "").strip()
        if vid_str and vid_str in blocked_var_ids:
            continue

        condition = classify_consolegarage_variant(
            var,
            product_title=title,
            product_options=raw_opts,
            has_condition_option=has_condition_option,
        )
        if condition not in ("used", "new"):
            continue

        price_paise = var.get("price")
        try:
            paise_val = float(price_paise) if price_paise is not None else 0.0
        except (TypeError, ValueError):
            paise_val = 0.0
        if paise_val <= 0:
            continue
        price_local = round(paise_val / 100.0, 2)
        price_inr = to_inr_fn(price_local, currency)
        if not is_price_valid(price_inr, store_id):
            continue

        v_title = str(var.get("title") or "").strip()
        if BUYBACK_REJECT_RE.search(v_title):
            continue
        display_title = f"{title} ({v_title})" if v_title and v_title.lower() != "default title" else title
        in_stock = bool(var.get("available"))
        found.append(
            ScrapedItem(
                title=display_title,
                platform=item_plat,
                condition=condition,  # type: ignore[arg-type]
                region=region,
                store=store_name,
                store_id=store_id,
                price_local=price_local,
                currency=currency,
                price_inr=price_inr,
                in_stock=in_stock,
                stock_detail="In Stock" if in_stock else "Out of Stock",
                url=f"https://consolegarage.com{path_url}",
                cover_url=final_cover if isinstance(final_cover, str) else None,
            )
        )
    return found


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
    rate_limit_seconds = 0.75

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
                if BUYBACK_REJECT_RE.search(f"{title} {raw_url} {ptype}"):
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
                js_url = f"https://consolegarage.com{path_url}.js"
                rj = await client.get(js_url)
                j_blocked = detect_bot_block(rj.status_code, rj.text)
                if j_blocked:
                    raise BotBlockedError(j_blocked)
                if rj.status_code != 200:
                    if rj.status_code != 404:
                        logging.warning("consolegarage product JSON HTTP %s on %s", rj.status_code, js_url)
                    return []
                try:
                    data = rj.json()
                except Exception as exc:
                    logging.warning("consolegarage invalid product JSON on %s: %s", js_url, exc)
                    return []
                return parse_consolegarage_product_payload(
                    data=data,
                    path_url=path_url,
                    item_plat=item_plat,
                    store_name=self.store_name,
                    store_id=self.store_id,
                    region=self.region,
                    currency=self.currency,
                    to_inr_fn=lambda amt, cur: self.convert_to_inr(amt, cur, fx_rates),
                    fallback_title=title,
                    fallback_cover=cover,
                )

            for u, t, p, c in matched_handles[:4]:
                items.extend(await fetch_js(u, t, p, c))

        return items, f"Fetched {len(items)} Console Garage offer(s)"
