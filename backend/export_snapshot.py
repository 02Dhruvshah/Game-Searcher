from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config import (
    BASE_DIR,
    DATA_DIR,
    DB_PATH,
    FALLBACK_FX_RATES,
    MAX_VALID_PRICE_INR,
    PURCHASED_PATH,
    STORE_METADATA,
    STORE_PREFS_PATH,
    WISHLIST_PATH,
)
from backend.currency import CurrencyConverter
from backend.db import AMAZON_BOOK_FIX_ISO, CONSOLEGARAGE_BUYBACK_FIX_ISO, PriceDatabase, utc_now_iso
from backend.matcher import is_non_game_product, strip_accents
from backend.models import PsnIndiaOffer, ScrapedItem, WishlistEntry
from backend.scrapers import build_scrapers
from backend.scrapers.base import BaseScraper, sort_items_availability_first
from backend.scrapers.psn_india import probe_or_scrape_psn_entries

DEFAULT_OUTPUT_PATH = BASE_DIR / "public" / "prices.json"

# Fallback list when data/store_prefs.json is absent
RELIABLE_SNAPSHOT_STORES: Tuple[str, ...] = (
    "cex_in",
    "gameloot",
    "gamenation",
    "dacby",
    "hgworld",
    "consolegarage",
    "gex",
    "cex_uk",
    "rarewaves_uk",
    "thegamecollection_uk",
    "cashconverters_uk",
    "cex_ie",
    "tradezone_sg",
    "toyorgame_sg",
    "shopitree_sg",
    "qisahn_sg",
)

INDIA_VALUATION_STORES: Tuple[str, ...] = (
    "cex_in",
    "gamenation",
    "gameloot",
    "dacby",
    "consolegarage",
)

BLOCKED_HOTLINK_COVER_HOSTS: Tuple[str, ...] = (
    "uk.static.webuy.com",
    "in.static.webuy.com",
    "dacby-database.web.app",
    "hgworld.in",
    "qisahn-logo",
)

COVER_PREFERENCE_ORDER: Tuple[str, ...] = (
    "gamenation",
    "consolegarage",
    "gameloot",
    "thegamecollection_uk",
    "rarewaves_uk",
    "toyorgame_sg",
    "shopitree_sg",
    "tradezone_sg",
    "qisahn_sg",
    "flipkart",
    "amazon_in",
    "dacby",
    "cex_uk",
    "cex_ie",
    "cex_in",
)


def load_store_prefs(prefs_path: Path = STORE_PREFS_PATH) -> List[Dict[str, Any]]:
    """Load supported store preferences ordered by data/store_prefs.json with safe fallback."""
    by_id: Dict[str, Dict[str, Any]] = {}
    ordered: List[Dict[str, Any]] = []
    if prefs_path.exists():
        try:
            raw = json.loads(prefs_path.read_text(encoding="utf-8"))
            rows = raw.get("stores") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
            for item in rows or []:
                if not isinstance(item, dict):
                    continue
                sid = str(item.get("store_id") or "").strip()
                if not sid or sid not in STORE_METADATA:
                    continue
                meta = STORE_METADATA[sid]
                entry = {
                    "store_id": sid,
                    "name": str(item.get("name") or meta["name"]),
                    "region": str(item.get("region") or meta["region"]),
                    "currency": str(item.get("currency") or meta["currency"]),
                    "conditions": list(item.get("conditions") or meta["conditions"]),
                    "enabled_in_scrape": bool(item.get("enabled_in_scrape", True)),
                    "enabled_in_ui": bool(item.get("enabled_in_ui", True)),
                }
                by_id[sid] = entry
                ordered.append(entry)
        except Exception:
            ordered = []
            by_id = {}

    for sid, meta in STORE_METADATA.items():
        if sid not in by_id:
            entry = {
                "store_id": sid,
                "name": meta["name"],
                "region": meta["region"],
                "currency": meta["currency"],
                "conditions": list(meta["conditions"]),
                "enabled_in_scrape": sid in RELIABLE_SNAPSHOT_STORES,
                "enabled_in_ui": True,
            }
            ordered.append(entry)
    return ordered


def load_enabled_snapshot_stores(prefs_path: Path = STORE_PREFS_PATH) -> Tuple[str, ...]:
    """Return store_ids enabled for scheduled scraping in data/store_prefs.json."""
    prefs = load_store_prefs(prefs_path)
    enabled = tuple(p["store_id"] for p in prefs if p.get("enabled_in_scrape"))
    return enabled or RELIABLE_SNAPSHOT_STORES

BLOCKED_TRIP_THRESHOLD = 3


def load_wishlist(path: Path = WISHLIST_PATH) -> List[WishlistEntry]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [WishlistEntry(**row) for row in raw]


def effective_search_params(entry: WishlistEntry) -> Tuple[str, List[str]]:
    """Use search_query when present for store queries, while keeping full title in aliases for matching."""
    raw_query = (entry.search_query or entry.title).strip()
    clean_q = strip_accents(raw_query).replace("–", "-").replace("—", "-").strip()
    eff_aliases = list(entry.aliases or [])
    if entry.search_query and entry.title.strip():
        full = entry.title.strip()
        if full.lower() not in {a.lower() for a in eff_aliases}:
            eff_aliases.insert(0, full)
    return clean_q, eff_aliases


VALID_DISC_STATUSES = ("complete", "play_disc_only", "data_disc_only", "faulty_play_disc")
VALID_PLAY_STATUSES = ("unplayed", "playing", "beaten", "100%", "dropped")


def _normalize_purchased_record(row: Dict[str, Any]) -> Dict[str, Any]:
    pid = str(row.get("id") or row["title"]).strip()
    out: Dict[str, Any] = {
        "id": pid,
        "title": str(row["title"]).strip(),
        "platform": str(row.get("platform") or "PS4").strip(),
    }
    paid_val = row.get("price_paid_inr")
    if paid_val is None:
        paid_val = row.get("purchase_price_inr")
    if paid_val is not None:
        out["price_paid_inr"] = float(paid_val)
        out["purchase_price_inr"] = float(paid_val)
    if row.get("price_paid_raw") is not None and str(row["price_paid_raw"]).strip():
        out["price_paid_raw"] = str(row["price_paid_raw"]).strip()
    status_val = str(row.get("disc_status") or "complete").strip()
    out["disc_status"] = status_val if status_val in VALID_DISC_STATUSES else "complete"
    play_val = str(row.get("play_status") or "unplayed").strip().lower()
    out["play_status"] = play_val if play_val in VALID_PLAY_STATUSES else "unplayed"
    out["notes"] = str(row.get("notes") or "").strip()
    if row.get("estimated_value_inr") is not None:
        out["estimated_value_inr"] = round(float(row["estimated_value_inr"]), 2)
    for opt_str in (
        "store",
        "purchased_at",
        "category",
        "cover_url",
        "search_query",
        "ps5_upgrade",
        "ps5_upgrade_note",
        "ps5_perf",
        "psn_in_url",
        "psn_concept_id",
    ):
        val = row.get(opt_str)
        if val is not None and str(val).strip():
            out[opt_str] = str(val).strip()
    if row.get("year") is not None:
        out["year"] = int(row["year"])
    if row.get("ps5_upgrade_price_inr") is not None:
        out["ps5_upgrade_price_inr"] = int(row["ps5_upgrade_price_inr"])
    if row.get("target_price_inr") is not None:
        out["target_price_inr"] = float(row["target_price_inr"])
    if row.get("relevance_tier") is not None:
        out["relevance_tier"] = int(row["relevance_tier"])
    if row.get("in_personal_wishlist") is not None:
        out["in_personal_wishlist"] = bool(row["in_personal_wishlist"])
    for opt_list in ("tags", "aliases", "exclude_keywords", "presets", "ps5_features"):
        val = row.get(opt_list)
        if isinstance(val, list) and val:
            out[opt_list] = val
    return out


def load_purchased(
    purchased_path: Path = PURCHASED_PATH,
    db: Optional[PriceDatabase] = None,
) -> List[Dict[str, Any]]:
    """Load owned/purchased game IDs & metadata from data/purchased.json and SQLite table."""
    items_by_id: Dict[str, Dict[str, Any]] = {}
    if purchased_path.exists():
        try:
            raw = json.loads(purchased_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                for row in raw:
                    if isinstance(row, dict) and row.get("title"):
                        norm = _normalize_purchased_record(row)
                        items_by_id[norm["id"]] = norm
                    elif isinstance(row, str) and row.strip():
                        s = row.strip()
                        items_by_id[s] = {"id": s, "title": s, "platform": "PS4"}
        except Exception:
            pass

    if db is not None:
        try:
            for row in db.get_purchased():
                norm = _normalize_purchased_record(row)
                existing_meta = items_by_id.get(norm["id"]) or {}
                merged = {**existing_meta, **norm}
                items_by_id[norm["id"]] = merged
        except Exception:
            pass

    return sorted(items_by_id.values(), key=lambda x: (x["platform"], x["title"].lower()))


def _is_poisoned_atl(atl: Dict[str, Any]) -> bool:
    url = str(atl.get("url") or "").strip()
    title = str(atl.get("title") or "").strip()
    store = str(atl.get("store") or "").strip().lower()
    cond = str(atl.get("condition") or "").strip().lower()
    scraped_at = str(atl.get("scraped_at") or "").strip()
    try:
        pinr = float(atl.get("price_inr") or 0)
    except Exception:
        return True
    if not (0 < pinr <= MAX_VALID_PRICE_INR):
        return True
    if is_non_game_product(title, url=url, check_dvd=("amazon" in store or "flipkart" in store)):
        return True
    # Only reject unverified historical price-tier leaks prior to their respective scraper fixes;
    # post-fix entries rely strictly on keyword/variant/category validation.
    if "console" in store and cond == "new" and pinr <= 550.0:
        if not scraped_at or scraped_at < CONSOLEGARAGE_BUYBACK_FIX_ISO:
            return True
    if "amazon" in store and pinr < 400.0:
        if not scraped_at or scraped_at < AMAZON_BOOK_FIX_ISO:
            return True
    return False


def load_previous_snapshot_atls(output_path: Path) -> Dict[str, Dict[str, Any]]:
    """Preserve prior valid All-Time Lows from an existing public/prices.json across stateless CI runs."""
    if not output_path.exists():
        return {}
    try:
        data = json.loads(output_path.read_text(encoding="utf-8"))
        out: Dict[str, Dict[str, Any]] = {}
        for g in data.get("games") or []:
            wid = g.get("id")
            atl = g.get("all_time_low")
            if wid and isinstance(atl, dict) and not _is_poisoned_atl(atl):
                out[str(wid)] = atl
        return out
    except Exception:
        return {}


def load_previous_psn_offers(output_path: Path) -> Dict[str, Dict[str, Any]]:
    """Preserve prior digital_psn_in offers from an existing public/prices.json for anti-wipe."""
    if not output_path.exists():
        return {}
    try:
        data = json.loads(output_path.read_text(encoding="utf-8"))
        out: Dict[str, Dict[str, Any]] = {}
        for g in data.get("games") or []:
            wid = g.get("id")
            psn = g.get("digital_psn_in")
            if wid and isinstance(psn, dict) and psn.get("url"):
                out[str(wid)] = psn
        return out
    except Exception:
        return {}


def _compact_psn_offer(offer: PsnIndiaOffer) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "base_price_inr": round(float(offer.base_price_inr), 2) if offer.base_price_inr is not None else None,
        "current_price_inr": round(float(offer.current_price_inr), 2) if offer.current_price_inr is not None else None,
        "discount_pct": int(offer.discount_pct or 0),
        "discount_end_iso": offer.discount_end_iso,
        "ps_plus_included": bool(offer.ps_plus_included),
        "edition_title": offer.edition_title,
        "url": offer.url,
        "fetched_at": offer.fetched_at,
    }
    if offer.stale:
        out["stale"] = True
    return out


def load_previous_purchased_estimates(output_path: Path) -> Dict[str, float]:
    """Preserve matched online estimated_value_inr for purchased discs from an existing public/prices.json."""
    if not output_path.exists():
        return {}
    try:
        data = json.loads(output_path.read_text(encoding="utf-8"))
        out: Dict[str, float] = {}
        for p in data.get("purchased") or []:
            pid = p.get("id")
            est = p.get("estimated_value_inr")
            if pid and est is not None and 0 < float(est) <= MAX_VALID_PRICE_INR:
                out[str(pid)] = round(float(est), 2)
        return out
    except Exception:
        return {}


def enrich_purchased_with_estimates(
    purchased_items: List[Dict[str, Any]],
    latest_grouped: Dict[str, List[ScrapedItem]],
    prev_estimates: Optional[Dict[str, float]] = None,
) -> List[Dict[str, Any]]:
    """Attach estimated_value_inr (and cover_url fallback) from latest scraped listings or previous snapshot."""
    prev_map = prev_estimates or {}
    out: List[Dict[str, Any]] = []
    for rec in purchased_items:
        copy = dict(rec)
        pid = copy["id"]
        items = sort_items_availability_first(latest_grouped.get(pid, []))
        best_in = _pick_best_offer(items, region="IN", prefer_used=True)
        best_any = _pick_best_offer(items, region=None, prefer_used=False)
        chosen = best_in or best_any
        if not chosen and items:
            # Fallback to lowest valid scraped listing if all offers for this owned disc are OOS
            valid_items = [it for it in items if 0 < float(it.price_inr or 0) <= MAX_VALID_PRICE_INR]
            in_region = [it for it in valid_items if it.region == "IN"]
            pool = in_region or valid_items
            if pool:
                chosen = min(pool, key=lambda it: float(it.price_inr))

        if chosen is not None and float(chosen.price_inr) > 0:
            copy["estimated_value_inr"] = round(float(chosen.price_inr), 2)
        elif pid in prev_map:
            copy["estimated_value_inr"] = prev_map[pid]

        if items:
            copy["offers"] = [_compact_offer(it) for it in items]

        if not copy.get("cover_url") and items:
            dummy_entry = WishlistEntry(id=pid, title=copy["title"], platform=copy.get("platform") or "PS4")
            cover = _pick_public_cover(dummy_entry, items)
            if cover:
                copy["cover_url"] = cover
        out.append(copy)
    return out


def load_previous_snapshot_store_offers(
    output_path: Path,
) -> Tuple[Dict[str, Dict[str, List[ScrapedItem]]], Dict[str, int]]:
    """Load valid offers grouped by [wishlist_id][store_id] and per-store offer counts from prior snapshot."""
    if not output_path.exists():
        return {}, {}
    try:
        data = json.loads(output_path.read_text(encoding="utf-8"))
    except Exception:
        return {}, {}

    by_game_store: Dict[str, Dict[str, List[ScrapedItem]]] = {}
    store_counts: Dict[str, int] = {}
    for g in data.get("games") or []:
        wid = str(g.get("id") or "").strip()
        if not wid:
            continue
        raw_offers = g.get("offers") or g.get("in_stock_offers") or []
        if not isinstance(raw_offers, list):
            continue
        for o in raw_offers:
            if not isinstance(o, dict):
                continue
            sid = str(o.get("store_id") or "").strip()
            if not sid:
                continue
            try:
                pinr = float(o.get("price_inr") or 0)
            except Exception:
                continue
            if not (0 < pinr <= MAX_VALID_PRICE_INR):
                continue
            try:
                otitle = str(o.get("title") or g.get("title") or "")
                ourl = str(o.get("url") or "")
                if is_non_game_product(otitle, url=ourl):
                    continue
                item = ScrapedItem(
                    title=otitle,
                    platform="PS5" if o.get("platform") == "PS5" else "PS4",
                    condition="new" if o.get("condition") == "new" else "used",
                    region=str(o.get("region") or "IN"),  # type: ignore[arg-type]
                    store=str(o.get("store") or sid),
                    store_id=sid,
                    price_local=float(o.get("price_local") or pinr),
                    currency=str(o.get("currency") or "INR"),  # type: ignore[arg-type]
                    price_inr=pinr,
                    in_stock=bool(o.get("in_stock")),
                    stock_detail=str(o.get("stock_detail") or ""),
                    url=ourl,
                    wishlist_id=wid,
                )
            except Exception:
                continue
            by_game_store.setdefault(wid, {}).setdefault(sid, []).append(item)
            store_counts[sid] = store_counts.get(sid, 0) + 1
    return by_game_store, store_counts


def _compact_offer(item: ScrapedItem, stale: bool = False) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "title": item.title,
        "platform": item.platform,
        "condition": item.condition,
        "region": item.region,
        "store": item.store,
        "store_id": item.store_id,
        "price_local": round(float(item.price_local), 2),
        "currency": item.currency,
        "price_inr": round(float(item.price_inr), 2),
        "in_stock": bool(item.in_stock),
        "stock_detail": item.stock_detail,
        "url": item.url,
    }
    if stale:
        out["stale"] = True
    return out


def _pick_best_offer(
    items: Sequence[ScrapedItem],
    region: Optional[str] = None,
    prefer_used: bool = True,
) -> Optional[ScrapedItem]:
    in_stock = [it for it in items if it.in_stock and (region is None or it.region == region)]
    if not in_stock:
        return None
    if prefer_used:
        used = [it for it in in_stock if it.condition == "used"]
        if used:
            return sort_items_availability_first(used)[0]
    return sort_items_availability_first(in_stock)[0]


def _is_hotlink_safe_cover(url: Optional[str]) -> bool:
    return bool(url and str(url).startswith("https://") and not any(b in str(url) for b in BLOCKED_HOTLINK_COVER_HOSTS))


def _pick_public_cover(entry: WishlistEntry, items: Sequence[ScrapedItem]) -> Optional[str]:
    """Select an absolute https:// cover image URL usable directly by browsers and mobile apps."""
    if _is_hotlink_safe_cover(entry.cover_url):
        return entry.cover_url
    for sid in COVER_PREFERENCE_ORDER:
        for it in items:
            if it.store_id == sid and _is_hotlink_safe_cover(it.cover_url):
                return it.cover_url
    for it in items:
        if _is_hotlink_safe_cover(it.cover_url):
            return it.cover_url
    if entry.cover_url and entry.cover_url.startswith("https://") and "qisahn-logo" not in entry.cover_url:
        return entry.cover_url
    for it in items:
        if it.cover_url and it.cover_url.startswith("https://") and "qisahn-logo" not in it.cover_url:
            return it.cover_url
    return None


def _resolve_best_atl(
    wishlist_id: str,
    in_stock_items: Sequence[ScrapedItem],
    db_atl: Optional[Dict[str, Any]],
    prev_atl: Optional[Dict[str, Any]],
    now_iso: str,
) -> Optional[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    for src in (db_atl, prev_atl):
        if isinstance(src, dict):
            pinr = float(src.get("price_inr") or 0)
            if 0 < pinr <= MAX_VALID_PRICE_INR:
                candidates.append(
                    {
                        "price_inr": round(pinr, 2),
                        "price_local": round(float(src.get("price_local") or pinr), 2),
                        "currency": str(src.get("currency") or "INR"),
                        "store": str(src.get("store") or ""),
                        "region": str(src.get("region") or "IN"),
                        "condition": str(src.get("condition") or "used"),
                        "url": str(src.get("url") or ""),
                        "scraped_at": str(src.get("scraped_at") or now_iso),
                    }
                )
    if in_stock_items:
        cheapest = sort_items_availability_first(in_stock_items)[0]
        if 0 < cheapest.price_inr <= MAX_VALID_PRICE_INR:
            candidates.append(
                {
                    "price_inr": round(float(cheapest.price_inr), 2),
                    "price_local": round(float(cheapest.price_local), 2),
                    "currency": cheapest.currency,
                    "store": cheapest.store,
                    "region": cheapest.region,
                    "condition": cheapest.condition,
                    "url": cheapest.url,
                    "scraped_at": cheapest.scraped_at or now_iso,
                }
            )
    if not candidates:
        return None
    # Pick lowest price_inr; on ties prefer newest scraped_at
    candidates.sort(key=lambda c: float(c["price_inr"]))
    min_price = float(candidates[0]["price_inr"])
    tied = [c for c in candidates if float(c["price_inr"]) <= min_price + 1e-6]
    tied.sort(key=lambda c: c["scraped_at"], reverse=True)
    return tied[0]


async def scrape_wishlist_for_snapshot(
    entries: Sequence[WishlistEntry],
    db: PriceDatabase,
    fx_rates: Dict[str, float],
    store_ids: Sequence[str] = RELIABLE_SNAPSHOT_STORES,
    concurrency: int = 4,
    scrapers_override: Optional[List[BaseScraper]] = None,
) -> Tuple[List[str], Dict[str, int]]:
    """
    Scrape wishlist entries across reliable scrapers with automatic circuit-breaking
    for any store returning repeated Cloudflare/bot blocks.
    """
    scrapers = scrapers_override if scrapers_override is not None else build_scrapers(store_ids)
    blocked_strikes: Dict[str, int] = {sc.store_id: 0 for sc in scrapers}
    skipped_stores: set[str] = set()
    strike_lock = asyncio.Lock()
    sem = asyncio.Semaphore(max(1, concurrency))
    stats = {"games_scraped": 0, "items_saved": 0, "in_stock_saved": 0}

    async def scrape_one(entry: WishlistEntry) -> None:
        async with sem:
            active_scrapers = [sc for sc in scrapers if sc.store_id not in skipped_stores]
            if not active_scrapers:
                return
            clean_q, eff_aliases = effective_search_params(entry)
            results = await asyncio.gather(
                *(
                    sc.search(
                        query=clean_q,
                        platform=entry.platform,
                        aliases=eff_aliases,
                        exclude_keywords=entry.exclude_keywords,
                        fx_rates=fx_rates,
                    )
                    for sc in active_scrapers
                )
            )

            now = utc_now_iso()
            all_items: List[ScrapedItem] = []
            succeeded_ids: List[str] = []

            for items, st in results:
                db.record_store_health(st.store_id, st.store, st.region, st.status, st.message)
                async with strike_lock:
                    if st.status == "blocked":
                        blocked_strikes[st.store_id] = blocked_strikes.get(st.store_id, 0) + 1
                        if blocked_strikes[st.store_id] >= BLOCKED_TRIP_THRESHOLD:
                            skipped_stores.add(st.store_id)
                    elif st.status in ("ok", "empty"):
                        blocked_strikes[st.store_id] = 0
                        succeeded_ids.append(st.store_id)

                for it in items:
                    it.wishlist_id = entry.id
                    it.scraped_at = now
                    all_items.append(it)

            sorted_items = sort_items_availability_first(all_items)
            db.save_search_results(
                query_key=f"{entry.platform}:{entry.title.lower().strip()}",
                items=sorted_items,
                wishlist_id=entry.id,
                succeeded_store_ids=succeeded_ids,
            )
            stats["games_scraped"] += 1
            stats["items_saved"] += len(sorted_items)
            stats["in_stock_saved"] += sum(1 for it in sorted_items if it.in_stock)

    await asyncio.gather(*(scrape_one(e) for e in entries))
    return sorted(skipped_stores), stats


def _purchased_to_valuation_entries(purchased_items: Sequence[Dict[str, Any]]) -> List[WishlistEntry]:
    """Build temporary WishlistEntry objects for India-only owned disc valuation scraping."""
    out: List[WishlistEntry] = []
    for p in purchased_items:
        pid = str(p.get("id") or "").strip()
        title = str(p.get("title") or "").strip()
        if not pid or not title:
            continue
        out.append(
            WishlistEntry(
                id=pid,
                title=title,
                year=p.get("year"),
                platform="PS5" if p.get("platform") == "PS5" else "PS4",
                category=str(p.get("category") or "Owned Collection"),
                tags=list(p.get("tags") or []),
                aliases=list(p.get("aliases") or []),
                exclude_keywords=list(p.get("exclude_keywords") or []),
                cover_url=p.get("cover_url"),
                search_query=p.get("search_query"),
            )
        )
    return out


async def build_and_write_snapshot(
    wishlist_path: Path = WISHLIST_PATH,
    db_path: Path = DB_PATH,
    purchased_path: Path = PURCHASED_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    skip_scrape: bool = False,
    limit: Optional[int] = None,
    only_ids: Optional[Sequence[str]] = None,
    store_ids: Optional[Sequence[str]] = None,
    scrapers_override: Optional[List[BaseScraper]] = None,
    enable_psn_india: Optional[bool] = None,
    psn_offers_override: Optional[Dict[str, PsnIndiaOffer]] = None,
    store_prefs_path: Path = STORE_PREFS_PATH,
    recompute_atl: bool = False,
    include_purchased_valuation: bool = True,
) -> Dict[str, Any]:
    db = PriceDatabase(db_path=db_path)
    entries = load_wishlist(wishlist_path)
    store_prefs = load_store_prefs(store_prefs_path)
    active_store_ids = tuple(store_ids) if store_ids is not None else load_enabled_snapshot_stores(store_prefs_path)
    if only_ids:
        id_set = set(only_ids)
        scrape_targets = [e for e in entries if e.id in id_set]
    elif limit is not None and limit > 0:
        scrape_targets = entries[:limit]
    else:
        scrape_targets = entries

    fx_svc = CurrencyConverter(db)
    fx_rates = await fx_svc.get_rates()
    prev_atls = {} if recompute_atl else load_previous_snapshot_atls(output_path)
    prev_pur_est = load_previous_purchased_estimates(output_path)
    prev_store_offers, prev_store_counts = load_previous_snapshot_store_offers(output_path)
    prev_psn_offers = load_previous_psn_offers(output_path)
    purchased_base = load_purchased(purchased_path=purchased_path, db=db)

    skipped_stores: List[str] = []
    if not skip_scrape and scrape_targets:
        skipped_stores, _stats = await scrape_wishlist_for_snapshot(
            entries=scrape_targets,
            db=db,
            fx_rates=fx_rates,
            store_ids=active_store_ids,
            scrapers_override=scrapers_override,
        )

    # Valuation scrape for owned discs (India stores only) — kept out of unowned games[]
    if not skip_scrape and include_purchased_valuation and purchased_base and not only_ids and limit is None:
        if scrapers_override is not None:
            india_scrapers = [
                sc for sc in scrapers_override
                if sc.region == "IN" and sc.store_id in INDIA_VALUATION_STORES and sc.store_id not in skipped_stores
            ]
            india_store_ids = tuple(sc.store_id for sc in india_scrapers)
        else:
            india_store_ids = tuple(
                sid for sid in INDIA_VALUATION_STORES
                if sid in active_store_ids and sid not in skipped_stores
            )
            india_scrapers = None

        if india_store_ids:
            pur_entries = _purchased_to_valuation_entries(purchased_base)
            pur_skipped, _ = await scrape_wishlist_for_snapshot(
                entries=pur_entries,
                db=db,
                fx_rates=fx_rates,
                store_ids=india_store_ids,
                concurrency=3,
                scrapers_override=india_scrapers,
            )
            for s in pur_skipped:
                if s not in skipped_stores:
                    skipped_stores.append(s)
            skipped_stores.sort()

    psn_enabled = (
        enable_psn_india
        if enable_psn_india is not None
        else os.environ.get("ENABLE_PSN_INDIA", "1").strip().lower() not in ("0", "false", "no")
    )
    psn_by_id: Dict[str, PsnIndiaOffer] = {}
    if psn_offers_override is not None:
        psn_by_id = dict(psn_offers_override)
    elif not skip_scrape and psn_enabled and scrape_targets:
        try:
            psn_by_id, psn_meta = await probe_or_scrape_psn_entries(
                scrape_targets,
                prev_psn_by_id=prev_psn_offers,
            )
            if psn_meta.get("blocked"):
                logging.warning("[WARN] PSN India scrape encountered blocks: %s", psn_meta)
        except Exception as exc:
            logging.warning("[WARN] PSN India scrape skipped after error: %s", exc)
    # Preserve previously captured digital_psn_in on --skip-scrape or partial runs without wiping
    for entry in entries:
        if entry.id not in psn_by_id and entry.id in prev_psn_offers:
            try:
                psn_by_id[entry.id] = PsnIndiaOffer(**prev_psn_offers[entry.id])
            except Exception:
                pass

    valid_ids = [e.id for e in entries] + [p["id"] for p in purchased_base]
    db.purge_invalid_rows(valid_wishlist_ids=valid_ids)
    latest_grouped = db.get_all_latest_grouped()
    db_atls = db.get_all_time_lows()
    now_iso = utc_now_iso()

    # Anti-wipe safeguard: if a store had >= 5 offers previously and returned 0 in this run,
    # preserve its prior offers marked stale=true instead of wiping to OOS / N/A.
    new_store_counts: Dict[str, int] = {}
    for entry in entries:
        for it in latest_grouped.get(entry.id, []):
            if it.store_id:
                new_store_counts[it.store_id] = new_store_counts.get(it.store_id, 0) + 1

    anti_wiped_stores: Set[str] = set()
    for sid, prev_cnt in prev_store_counts.items():
        if prev_cnt >= 5 and new_store_counts.get(sid, 0) == 0:
            anti_wiped_stores.add(sid)
            msg = (
                f"[WARN] Anti-wipe safeguard triggered for '{sid}': "
                f"had {prev_cnt} offers in previous snapshot but 0 now; keeping prior offers as stale."
            )
            logging.warning(msg)
            print(msg, file=sys.stderr)

    games_payload: List[Dict[str, Any]] = []
    for entry in entries:
        db_items = list(latest_grouped.get(entry.id, []))
        stale_ids: Set[int] = set()
        if anti_wiped_stores:
            prior_for_entry = prev_store_offers.get(entry.id, {})
            for sid in sorted(anti_wiped_stores):
                for prev_it in prior_for_entry.get(sid, []):
                    stale_ids.add(id(prev_it))
                    db_items.append(prev_it)

        all_items = sort_items_availability_first(
            [
                it
                for it in db_items
                if not is_non_game_product(it.title, url=it.url)
            ]
        )
        in_stock_items = [it for it in all_items if it.in_stock]
        out_of_stock_items = [it for it in all_items if not it.in_stock]
        is_rare = "rare" in (entry.tags or [])
        presets = list(dict.fromkeys(entry.presets or [entry.category]))
        if is_rare and "Rare Only" not in presets:
            presets.append("Rare Only")

        best_india = _pick_best_offer(in_stock_items, region="IN", prefer_used=False)
        best_uk = _pick_best_offer(in_stock_items, region="UK", prefer_used=False)
        best_ie = _pick_best_offer(in_stock_items, region="IE", prefer_used=False)
        best_sg = _pick_best_offer(in_stock_items, region="SG", prefer_used=False)
        cheapest_overall = _pick_best_offer(in_stock_items, region=None, prefer_used=False)
        atl = _resolve_best_atl(
            wishlist_id=entry.id,
            in_stock_items=in_stock_items,
            db_atl=db_atls.get(entry.id),
            prev_atl=prev_atls.get(entry.id),
            now_iso=now_iso,
        )

        g_obj: Dict[str, Any] = {
            "id": entry.id,
            "title": entry.title,
            "year": entry.year,
            "platform": entry.platform,
            "category": entry.category,
            "presets": presets,
            "in_personal_wishlist": bool(entry.in_personal_wishlist),
            "relevance_tier": int(entry.relevance_tier),
            "is_rare": is_rare,
            "tags": list(entry.tags or []),
            "cover_url": _pick_public_cover(entry, all_items),
            "best_india": _compact_offer(best_india, stale=(id(best_india) in stale_ids)) if best_india else None,
            "best_uk": _compact_offer(best_uk, stale=(id(best_uk) in stale_ids)) if best_uk else None,
            "best_ie": _compact_offer(best_ie, stale=(id(best_ie) in stale_ids)) if best_ie else None,
            "best_sg": _compact_offer(best_sg, stale=(id(best_sg) in stale_ids)) if best_sg else None,
            "cheapest_overall": _compact_offer(cheapest_overall, stale=(id(cheapest_overall) in stale_ids)) if cheapest_overall else None,
            "all_time_low": atl,
            "in_stock_offers": [_compact_offer(it, stale=(id(it) in stale_ids)) for it in in_stock_items],
            "out_of_stock_offers": [_compact_offer(it, stale=(id(it) in stale_ids)) for it in out_of_stock_items],
            "offers": [_compact_offer(it, stale=(id(it) in stale_ids)) for it in all_items],
        }
        if entry.search_query:
            g_obj["search_query"] = entry.search_query
        if entry.ps5_upgrade:
            g_obj["ps5_upgrade"] = entry.ps5_upgrade
        if entry.ps5_upgrade_price_inr is not None:
            g_obj["ps5_upgrade_price_inr"] = int(entry.ps5_upgrade_price_inr)
        if entry.ps5_upgrade_note:
            g_obj["ps5_upgrade_note"] = entry.ps5_upgrade_note
        if entry.ps5_perf:
            g_obj["ps5_perf"] = entry.ps5_perf
        if entry.ps5_features:
            g_obj["ps5_features"] = list(entry.ps5_features)
        if entry.psn_in_url:
            g_obj["psn_in_url"] = entry.psn_in_url
        if entry.psn_concept_id:
            g_obj["psn_concept_id"] = entry.psn_concept_id
        if entry.target_price_inr is not None:
            g_obj["target_price_inr"] = round(float(entry.target_price_inr), 2)
        if entry.id in psn_by_id:
            g_obj["digital_psn_in"] = _compact_psn_offer(psn_by_id[entry.id])
        games_payload.append(g_obj)

    purchased_payload = enrich_purchased_with_estimates(
        purchased_base,
        latest_grouped=latest_grouped,
        prev_estimates=prev_pur_est,
    )

    rounded_fx = {k: round(float(v), 4) for k, v in fx_rates.items()}
    snapshot: Dict[str, Any] = {
        "updated_at": now_iso,
        "fx_rates": rounded_fx,
        "fx": {
            "GBP_INR": rounded_fx.get("GBP", FALLBACK_FX_RATES["GBP"]),
            "EUR_INR": rounded_fx.get("EUR", FALLBACK_FX_RATES["EUR"]),
            "SGD_INR": rounded_fx.get("SGD", FALLBACK_FX_RATES["SGD"]),
        },
        "store_prefs": store_prefs,
        "skipped_blocked_stores": skipped_stores,
        "games": games_payload,
        "purchased": purchased_payload,
    }
    meta_sources_path = DATA_DIR / "metadata_sources.json"
    if meta_sources_path.exists():
        try:
            ms = json.loads(meta_sources_path.read_text(encoding="utf-8"))
            if ms.get("rawg_attribution"):
                snapshot["rawg_attribution"] = True
        except Exception:
            pass
    if anti_wiped_stores:
        snapshot["stale_stores"] = sorted(anti_wiped_stores)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    return snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description="Export DiscVault static price snapshot to public/prices.json")
    parser.add_argument("--skip-scrape", action="store_true", help="Export from existing SQLite DB without scraping")
    parser.add_argument("--recompute-atl", action="store_true", help="Recompute All-Time Lows strictly from clean SQLite DB rows")
    parser.add_argument("--no-purchased-valuation", action="store_true", help="Skip India valuation scrape for owned purchased discs")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of wishlist games to scrape")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH, help="Output JSON file path")
    args = parser.parse_args()

    snap = asyncio.run(
        build_and_write_snapshot(
            output_path=args.output,
            skip_scrape=args.skip_scrape,
            limit=args.limit,
            recompute_atl=args.recompute_atl,
            include_purchased_valuation=not args.no_purchased_valuation,
        )
    )
    in_stock_games = sum(1 for g in snap["games"] if g["cheapest_overall"] is not None)
    print(
        f"Snapshot exported to {args.output}: {len(snap['games'])} games "
        f"({in_stock_games} with in-stock offers), {len(snap['purchased'])} purchased, "
        f"skipped_blocked={snap['skipped_blocked_stores']}"
    )


if __name__ == "__main__":
    main()
