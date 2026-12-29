from __future__ import annotations

import asyncio
import json
import logging
import random
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..config import DEFAULT_HEADERS
from ..db import utc_now_iso
from ..models import PsnIndiaOffer, WishlistEntry

PSN_BLOCKED_THRESHOLD = 2


def _parse_rupee_number(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        num = float(val)
        return round(num, 2) if num > 0 else None
    text = str(val).replace(",", "").replace("Rs.", "").replace("Rs", "").replace("₹", "").strip()
    m = re.search(r"(\d+(?:\.\d{1,2})?)", text)
    if not m:
        return None
    num = float(m.group(1))
    return round(num, 2) if num > 0 else None


def _parse_end_time_iso(raw_end: Any) -> Optional[str]:
    if raw_end is None or raw_end == "":
        return None
    try:
        s = str(raw_end).strip()
        if s.isdigit():
            ms = int(s)
            if ms > 10_000_000_000:
                ms_sec = ms / 1000.0
            else:
                ms_sec = float(ms)
            return datetime.fromtimestamp(ms_sec, tz=timezone.utc).isoformat()
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception:
        return None


def _extract_discount_pct(base: Optional[float], curr: Optional[float], saving_tag: str = "") -> int:
    if saving_tag:
        m = re.search(r"(\d{1,2})\s*%", saving_tag)
        if m:
            pct = int(m.group(1))
            if 0 < pct <= 99:
                return pct
    if base and curr and base > 0 and curr < base:
        return max(1, min(99, round(((base - curr) / base) * 100)))
    return 0


def parse_psn_graphql_payloads(
    payloads: Sequence[Dict[str, Any]],
    url: str,
    fetched_at: Optional[str] = None,
) -> Optional[PsnIndiaOffer]:
    """
    Parse intercepted PlayStation Store GraphQL responses (productRetrieve* / conceptRetrieve*)
    without relying on rotating persisted-query sha256 hashes.
    """
    ts = fetched_at or utc_now_iso()
    candidates: List[Dict[str, Any]] = []

    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        data = payload.get("data")
        if not isinstance(data, dict):
            continue
        for key in ("productRetrieve", "conceptRetrieve"):
            node = data.get(key)
            if isinstance(node, dict):
                candidates.append(node)
                default_prod = node.get("defaultProduct")
                if isinstance(default_prod, dict):
                    candidates.append(default_prod)

    best_base: Optional[float] = None
    best_curr: Optional[float] = None
    best_pct = 0
    best_end_iso: Optional[str] = None
    ps_plus = False
    edition_title = ""
    saw_webcta = False

    for node in candidates:
        name = str(node.get("name") or (node.get("concept") or {}).get("name") or "").strip()
        if name and not edition_title:
            edition_title = name

        ctas = node.get("webctas")
        if not isinstance(ctas, list) or not ctas:
            continue
        saw_webcta = True
        for cta in ctas:
            if not isinstance(cta, dict):
                continue
            price = cta.get("price")
            if not isinstance(price, dict):
                continue
            if str(price.get("currencyCode") or "INR").upper() != "INR":
                continue

            tied_sub = bool(price.get("isTiedToSubscription"))
            membership = str(price.get("membershipType") or "").upper()
            branding = [str(s).upper() for s in (price.get("serviceBranding") or [])]
            upsell_branding = [str(s).upper() for s in (price.get("upsellServiceBranding") or [])]
            action_type = str((cta.get("action") or {}).get("type") or "").upper()
            disc_txt = str(price.get("discountedPrice") or price.get("displayDiscountText") or "").lower().strip()
            upsell_txt = str(price.get("displayUpsellText") or "").lower()
            qual_txt = str(price.get("qualification") or "").lower()

            is_trial_or_demo = (
                "TRIAL" in action_type
                or "DEMO" in action_type
                or "trial" in disc_txt
                or "demo" in disc_txt
            )
            if is_trial_or_demo:
                continue

            is_included_tier = (
                tied_sub
                or membership == "PS_PLUS"
                or "PS_PLUS" in branding
                or "PS_PLUS" in upsell_branding
                or "PS_PLUS" in action_type
                or "EA_PLAY" in branding
                or "EA_PLAY" in upsell_branding
                or "included" in disc_txt
                or "playstation plus" in upsell_txt
                or "subscription" in qual_txt
            )
            if is_included_tier:
                if (
                    bool(price.get("isFree"))
                    or "included" in disc_txt
                    or "ps_plus" in membership.lower()
                    or "playstation plus" in upsell_txt
                    or "PS_PLUS" in branding
                    or "PS_PLUS" in upsell_branding
                    or "PS_PLUS" in action_type
                ):
                    ps_plus = True
                base_v = _parse_rupee_number(price.get("basePriceValue") or price.get("basePrice"))
                if base_v and base_v > 0 and best_base is None:
                    best_base = base_v
                continue

            base_v = _parse_rupee_number(price.get("basePriceValue") or price.get("basePrice"))
            curr_v = _parse_rupee_number(price.get("discountedValue") or price.get("discountedPrice"))
            # Never emit ₹0 / Free for subscription/ambiguous CTAs; only explicit DOWNLOAD "Free" without sub markers
            if (
                curr_v is None
                and bool(price.get("isFree"))
                and disc_txt == "free"
                and action_type == "DOWNLOAD"
                and not upsell_txt
                and not branding
                and not upsell_branding
            ):
                curr_v = 0.0
            elif curr_v is None and base_v is not None:
                curr_v = base_v

            saving_tag = str(price.get("savingTag") or price.get("displayDiscountText") or "")
            pct = _extract_discount_pct(base_v, curr_v, saving_tag)
            end_iso = _parse_end_time_iso(price.get("endTime"))

            if curr_v is not None and (best_curr is None or curr_v < best_curr):
                best_curr = curr_v
                best_base = base_v if base_v is not None else (curr_v if curr_v > 0 else None)
                best_pct = pct
                best_end_iso = end_iso
            elif curr_v is not None and best_curr is not None and abs(curr_v - best_curr) < 0.01:
                if not best_end_iso and end_iso:
                    best_end_iso = end_iso
                if not best_pct and pct:
                    best_pct = pct
                if base_v is not None and (best_base is None or base_v > best_base):
                    best_base = base_v
            elif base_v is not None and best_base is None:
                best_base = base_v

    # Never emit ₹0 standalone price alongside PS Plus Included (use None so UI shows "Included with PS Plus")
    if ps_plus and (best_curr is None or best_curr <= 0):
        best_curr = None
        best_pct = 0
        if best_base is not None and best_base <= 0:
            best_base = None

    if not saw_webcta and not edition_title:
        return None
    if best_curr is None and best_base is None and not ps_plus:
        return None

    return PsnIndiaOffer(
        base_price_inr=best_base if (best_base is not None and best_base > 0) else None,
        current_price_inr=best_curr if best_curr is not None else (best_base if (best_base is not None and best_base > 0 and not ps_plus) else None),
        discount_pct=best_pct if (best_curr is not None and best_curr > 0) else 0,
        discount_end_iso=best_end_iso,
        ps_plus_included=ps_plus,
        edition_title=edition_title,
        url=url,
        fetched_at=ts,
        stale=False,
    )


def parse_psn_html_fallback(html_or_jsonld: str, url: str, fetched_at: Optional[str] = None) -> Optional[PsnIndiaOffer]:
    """Fallback parser extracting schema.org Product/Offer JSON-LD from rendered PSN en-in HTML."""
    ts = fetched_at or utc_now_iso()
    blocks = re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html_or_jsonld or "",
        flags=re.IGNORECASE | re.DOTALL,
    )
    for blk in blocks:
        try:
            data = json.loads(blk.strip())
        except Exception:
            continue
        objs = data if isinstance(data, list) else [data]
        for obj in objs:
            if not isinstance(obj, dict):
                continue
            offers = obj.get("offers")
            if isinstance(offers, list):
                offers = offers[0] if offers else None
            if isinstance(offers, dict):
                price = _parse_rupee_number(offers.get("price"))
                cur = str(offers.get("priceCurrency") or "INR").upper()
                if price is not None and cur == "INR":
                    low_html = (html_or_jsonld or "").lower()
                    ps_plus = "included with" in low_html and "playstation plus" in low_html
                    return PsnIndiaOffer(
                        base_price_inr=price,
                        current_price_inr=price,
                        discount_pct=0,
                        discount_end_iso=None,
                        ps_plus_included=ps_plus,
                        edition_title=str(obj.get("name") or "").strip(),
                        url=url,
                        fetched_at=ts,
                        stale=False,
                    )
    return None


async def probe_or_scrape_psn_entries(
    entries: Sequence[WishlistEntry],
    prev_psn_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
    concurrency: int = 2,
    delay_range: Tuple[float, float] = (2.0, 4.0),
    block_threshold: int = PSN_BLOCKED_THRESHOLD,
) -> Tuple[Dict[str, PsnIndiaOffer], Dict[str, Any]]:
    """
    Scrape PSN Store India digital prices for entries with a cached `psn_in_url`.
    Intercepts `web.np.playstation.com/api/graphql/v1/op` without hardcoded sha256 hashes
    and falls back to JSON-LD if GraphQL CTA data is absent.
    """
    targets = [e for e in entries if e.psn_in_url and "store.playstation.com/" in e.psn_in_url]
    prev_map = prev_psn_by_id or {}
    out: Dict[str, PsnIndiaOffer] = {}
    meta: Dict[str, Any] = {
        "targeted": len(targets),
        "scraped_ok": 0,
        "stale_carried": 0,
        "blocked": 0,
        "errors": [],
        "aborted": False,
    }

    if not targets:
        return out, meta

    from playwright.async_api import async_playwright

    sem = asyncio.Semaphore(max(1, min(concurrency, 2)))
    state_lock = asyncio.Lock()
    consecutive_blocks = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--disable-dev-shm-usage"])
        context = await browser.new_context(
            user_agent=DEFAULT_HEADERS["User-Agent"],
            locale="en-IN",
            viewport={"width": 1280, "height": 800},
        )
        try:
            async def fetch_one(entry: WishlistEntry) -> None:
                nonlocal consecutive_blocks
                async with sem:
                    async with state_lock:
                        if meta["aborted"]:
                            return
                    url = str(entry.psn_in_url)
                    page = await context.new_page()
                    captured_json: List[Dict[str, Any]] = []
                    saw_block_status = False

                    async def on_response(resp) -> None:
                        nonlocal saw_block_status
                        rurl = resp.url
                        if "playstation.com/api/graphql" in rurl:
                            if resp.status in (403, 429):
                                saw_block_status = True
                                return
                            if "Ctas" in rurl or "Price" in rurl or "Retrieve" in rurl:
                                try:
                                    captured_json.append(await resp.json())
                                except Exception:
                                    pass

                    page.on("response", on_response)
                    try:
                        await asyncio.sleep(random.uniform(delay_range[0], delay_range[1]))
                        resp = await page.goto(url, wait_until="domcontentloaded", timeout=25000)
                        if resp and resp.status in (403, 429):
                            saw_block_status = True
                        # Wait briefly for full CtasWithPrice GraphQL hydration (avoid stopping on Telemetry)
                        for _ in range(14):
                            if any("basePriceValue" in str(c) or "discountedValue" in str(c) for c in captured_json):
                                await page.wait_for_timeout(350)
                                break
                            await page.wait_for_timeout(450)

                        if saw_block_status and not captured_json:
                            raise RuntimeError(f"PSN blocked HTTP response on {url}")

                        offer = parse_psn_graphql_payloads(captured_json, url=url)
                        if offer is None:
                            html = await page.content()
                            low = html[:4000].lower()
                            if "access denied" in low or "akamai" in low or "pardon our interruption" in low:
                                raise RuntimeError(f"PSN anti-bot page returned on {url}")
                            offer = parse_psn_html_fallback(html, url=url)

                        if offer is not None:
                            out[entry.id] = offer
                            async with state_lock:
                                consecutive_blocks = 0
                                meta["scraped_ok"] += 1
                        else:
                            meta["errors"].append(f"{entry.id}: no PSN pricing parsed")
                    except Exception as exc:
                        err_msg = f"{entry.id}: {type(exc).__name__}: {exc}"
                        async with state_lock:
                            meta["errors"].append(err_msg)
                            if saw_block_status or "blocked" in str(exc).lower():
                                meta["blocked"] += 1
                                consecutive_blocks += 1
                                if consecutive_blocks >= block_threshold:
                                    meta["aborted"] = True
                                    logging.warning("[WARN] PSN India scraper aborted after %d consecutive blocks.", consecutive_blocks)
                    finally:
                        await page.close()

            await asyncio.gather(*(fetch_one(e) for e in targets))
        finally:
            await context.close()
            await browser.close()

    # Anti-wipe safeguard: carry forward previous digital_psn_in marked stale=True if live fetch missed
    for e in targets:
        if e.id not in out and e.id in prev_map:
            raw_prev = prev_map[e.id]
            if isinstance(raw_prev, dict) and (raw_prev.get("current_price_inr") is not None or raw_prev.get("ps_plus_included")):
                try:
                    carried = PsnIndiaOffer(**{**raw_prev, "stale": True})
                    out[e.id] = carried
                    meta["stale_carried"] += 1
                except Exception:
                    pass

    return out, meta
