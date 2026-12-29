from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone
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
DEFAULT_HISTORY_PATH = BASE_DIR / "public" / "history.json"
MAX_HISTORY_POINTS = 180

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

BLOCKED_TRIP_THRESHOLD = 2

_SNAP_BUYBACK_RE = re.compile(
    r"(?:buy\s*back|buyback|sell\s*to\s*us|\(\s*sell\s*\)|trade[\s-]*in)",
    re.I,
)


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
        "steam_url",
        "developer",
        "title_id",
        "offline_status",
        "offline_note",
    ):
        val = row.get(opt_str)
        if val is not None and str(val).strip():
            out[opt_str] = str(val).strip()
    if row.get("year") is not None:
        out["year"] = int(row["year"])
    if row.get("steam_appid") is not None and str(row.get("steam_appid")).strip() != "":
        out["steam_appid"] = int(row["steam_appid"])
    if row.get("hltb_main_hrs") is not None:
        out["hltb_main_hrs"] = round(float(row["hltb_main_hrs"]), 1)
    if row.get("hltb_extra_hrs") is not None:
        out["hltb_extra_hrs"] = round(float(row["hltb_extra_hrs"]), 1)
    if row.get("ps5_upgrade_price_inr") is not None:
        out["ps5_upgrade_price_inr"] = int(row["ps5_upgrade_price_inr"])
    if row.get("target_price_inr") is not None:
        out["target_price_inr"] = float(row["target_price_inr"])
    if row.get("priority_rank") is not None:
        out["priority_rank"] = int(row["priority_rank"])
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
    purchased_path: Optional[Path] = None,
    db: Optional[PriceDatabase] = None,
) -> List[Dict[str, Any]]:
    """Load owned/purchased game IDs & metadata from data/purchased.json and SQLite table."""
    resolved_path = purchased_path if purchased_path is not None else PURCHASED_PATH
    items_by_id: Dict[str, Dict[str, Any]] = {}
    if resolved_path.exists():
        try:
            raw = json.loads(resolved_path.read_text(encoding="utf-8"))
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


def _sanitize_psn_prices(
    base_price_inr: Any,
    current_price_inr: Any,
    discount_pct: Any,
    ps_plus_included: bool,
) -> Tuple[Optional[float], Optional[float], int]:
    """Scrub bogus ₹0 / Free PSN subscription leaks while preserving real standalone INR pricing."""
    base_val = round(float(base_price_inr), 2) if base_price_inr is not None else None
    curr_val = round(float(current_price_inr), 2) if current_price_inr is not None else None
    if base_val is not None and base_val <= 0:
        base_val = None
    if curr_val is not None and curr_val <= 0:
        # Both PS Plus ₹0 leaks and unpriced 0.0/0.0 trial artifacts collapse to None
        curr_val = None
    if ps_plus_included and curr_val is None:
        return base_val, None, 0
    if curr_val is None:
        return None, None, 0
    pct_val = int(discount_pct or 0)
    if not (base_val and base_val > curr_val):
        pct_val = 0
    return base_val, curr_val, pct_val


def load_previous_psn_offers(output_path: Path) -> Dict[str, Dict[str, Any]]:
    """Preserve prior valid digital_psn_in offers from an existing public/prices.json for anti-wipe."""
    if not output_path.exists():
        return {}
    try:
        data = json.loads(output_path.read_text(encoding="utf-8"))
        out: Dict[str, Dict[str, Any]] = {}
        for g in data.get("games") or []:
            wid = g.get("id")
            psn = g.get("digital_psn_in")
            if wid and isinstance(psn, dict) and psn.get("url"):
                cleaned = dict(psn)
                base_v, curr_v, pct_v = _sanitize_psn_prices(
                    cleaned.get("base_price_inr"),
                    cleaned.get("current_price_inr"),
                    cleaned.get("discount_pct"),
                    bool(cleaned.get("ps_plus_included")),
                )
                if curr_v is None and not cleaned.get("ps_plus_included"):
                    # Drop legacy bogus 0.0/0.0 non-subscription leaks cleanly
                    continue
                cleaned["base_price_inr"] = base_v
                cleaned["current_price_inr"] = curr_v
                cleaned["discount_pct"] = pct_v
                out[str(wid)] = cleaned
        return out
    except Exception:
        return {}


def _compact_psn_offer(offer: PsnIndiaOffer) -> Optional[Dict[str, Any]]:
    base_v, curr_v, pct_v = _sanitize_psn_prices(
        offer.base_price_inr,
        offer.current_price_inr,
        offer.discount_pct,
        bool(offer.ps_plus_included),
    )
    if curr_v is None and not offer.ps_plus_included:
        return None
    out: Dict[str, Any] = {
        "base_price_inr": base_v,
        "current_price_inr": curr_v,
        "discount_pct": pct_v,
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
                ostock = str(o.get("stock_detail") or "")
                if is_non_game_product(otitle, url=ourl):
                    continue
                if _SNAP_BUYBACK_RE.search(f"{otitle} {ostock} {ourl}"):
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
                    branches=[str(b) for b in (o.get("branches") or []) if str(b).strip()],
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
    if getattr(item, "branches", None):
        out["branches"] = [str(b) for b in item.branches if str(b).strip()]
    if stale:
        out["stale"] = True
    return out


def to_12h_bucket(iso_ts: str) -> str:
    """Normalize an ISO-8601 timestamp into a UTC 12-hour bucket (YYYY-MM-DDTHH:00Z)."""
    raw = str(iso_ts or "").strip()
    if not raw:
        dt = datetime.now(timezone.utc)
    else:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(timezone.utc)
    slot_hour = 0 if dt.hour < 12 else 12
    return f"{dt:%Y-%m-%d}T{slot_hour:02d}:00Z"


def _sanitized_hist_price(val: Any, allow_zero: bool = False) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except Exception:
        return None
    if allow_zero:
        if not (0 <= num <= MAX_VALID_PRICE_INR):
            return None
    else:
        if not (0 < num <= MAX_VALID_PRICE_INR):
            return None
    return round(num, 2)


def load_previous_history(history_path: Path) -> Dict[str, List[List[Any]]]:
    """Load prior lightweight price history series from public/history.json safely."""
    if not history_path.exists():
        return {}
    try:
        raw = json.loads(history_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {}
    except Exception:
        return {}

    out: Dict[str, List[List[Any]]] = {}
    for gid, pts in raw.items():
        if not isinstance(pts, list):
            continue
        by_bucket: Dict[str, List[Any]] = {}
        for pt in pts:
            if not isinstance(pt, (list, tuple)) or len(pt) < 4:
                continue
            try:
                bkt = to_12h_bucket(str(pt[0]))
            except Exception:
                continue
            p_in = _sanitized_hist_price(pt[1], allow_zero=False)
            p_all = _sanitized_hist_price(pt[2], allow_zero=False)
            p_psn = _sanitized_hist_price(pt[3], allow_zero=False)
            if p_in is None and p_all is None and p_psn is None:
                continue
            by_bucket[bkt] = [bkt, p_in, p_all, p_psn]
        if by_bucket:
            ordered = sorted(by_bucket.values(), key=lambda x: x[0])[-MAX_HISTORY_POINTS:]
            out[str(gid)] = ordered
    return out


def update_and_write_history(
    entries: Sequence[WishlistEntry],
    db: PriceDatabase,
    games_payload: Sequence[Dict[str, Any]],
    now_iso: str,
    history_path: Path,
    max_points: int = MAX_HISTORY_POINTS,
) -> Dict[str, List[List[Any]]]:
    """
    Maintain lightweight public/history.json mapping:
      game_id -> [[iso_date_hour, best_in_inr, best_all_inr, psn_in_inr], ...]
    Deduplicates by 12-hour bucket, seeds clean price_snapshots rows, and caps each game cleanly.
    """
    prev_history = load_previous_history(history_path)
    valid_ids = [e.id for e in entries]
    valid_id_set = set(valid_ids)

    # Start with prior clean buckets scoped to active catalog entries
    buckets_by_game: Dict[str, Dict[str, List[Any]]] = {}
    for wid in valid_ids:
        pts = prev_history.get(wid) or []
        if pts:
            buckets_by_game[wid] = {pt[0]: list(pt) for pt in pts}

    # Merge clean historical DB snapshots (excluding pre-fix poisoned Console Garage / Amazon rows)
    db_agg: Dict[str, Dict[str, List[Optional[float]]]] = {}
    for row in db.get_clean_in_stock_history_rows(valid_wishlist_ids=valid_ids):
        wid = str(row["wishlist_id"])
        if wid not in valid_id_set:
            continue
        try:
            bkt = to_12h_bucket(str(row["scraped_at"]))
        except Exception:
            continue
        pinr = float(row["price_inr"])
        reg = str(row["region"]).upper()
        slot = db_agg.setdefault(wid, {}).setdefault(bkt, [None, None])
        if reg == "IN" and (slot[0] is None or pinr < slot[0]):
            slot[0] = pinr
        if slot[1] is None or pinr < slot[1]:
            slot[1] = pinr

    for wid, bmap in db_agg.items():
        g_bkts = buckets_by_game.setdefault(wid, {})
        for bkt, (db_in, db_all) in bmap.items():
            existing = g_bkts.get(bkt)
            if existing is None:
                g_bkts[bkt] = [bkt, round(db_in, 2) if db_in is not None else None, round(db_all, 2) if db_all is not None else None, None]
            else:
                if existing[1] is None and db_in is not None:
                    existing[1] = round(db_in, 2)
                if existing[2] is None and db_all is not None:
                    existing[2] = round(db_all, 2)

    # Upsert current snapshot's 12h bucket per game
    cur_bucket = to_12h_bucket(now_iso)
    for g_obj in games_payload:
        wid = str(g_obj.get("id") or "")
        if not wid:
            continue
        best_in = g_obj.get("best_india")
        best_all = g_obj.get("cheapest_overall")
        psn_obj = g_obj.get("digital_psn_in")
        cur_in = _sanitized_hist_price(best_in.get("price_inr") if isinstance(best_in, dict) else None)
        cur_all = _sanitized_hist_price(best_all.get("price_inr") if isinstance(best_all, dict) else None)
        cur_psn = _sanitized_hist_price(
            psn_obj.get("current_price_inr") if isinstance(psn_obj, dict) else None,
            allow_zero=False,
        )
        if cur_in is None and cur_all is None and cur_psn is None:
            continue
        g_bkts = buckets_by_game.setdefault(wid, {})
        prev_cur = g_bkts.get(cur_bucket)
        kept_psn = cur_psn if cur_psn is not None else (prev_cur[3] if prev_cur else None)
        g_bkts[cur_bucket] = [cur_bucket, cur_in, cur_all, kept_psn]

    final_history: Dict[str, List[List[Any]]] = {}
    cap = max(1, int(max_points))
    for wid in valid_ids:
        bmap = buckets_by_game.get(wid)
        if not bmap:
            continue
        clean_pts = [
            pt for pt in sorted(bmap.values(), key=lambda x: x[0])
            if pt[1] is not None or pt[2] is not None or pt[3] is not None
        ][-cap:]
        if clean_pts:
            final_history[wid] = clean_pts

    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_path.write_text(json.dumps(final_history, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    return final_history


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
) -> Tuple[List[str], Dict[str, Any]]:
    """
    Scrape wishlist entries across reliable scrapers with automatic circuit-breaking
    for any store returning repeated Cloudflare/bot blocks.
    """
    scrapers = scrapers_override if scrapers_override is not None else build_scrapers(store_ids)
    blocked_strikes: Dict[str, int] = {sc.store_id: 0 for sc in scrapers}
    skipped_stores: set[str] = set()
    strike_lock = asyncio.Lock()
    sem = asyncio.Semaphore(max(1, concurrency))
    stats: Dict[str, Any] = {"games_scraped": 0, "items_saved": 0, "in_stock_saved": 0}
    store_telemetry: Dict[str, Dict[str, Any]] = {
        sc.store_id: {
            "store_id": sc.store_id,
            "blocked_count": 0,
            "error_count": 0,
            "ok_count": 0,
            "empty_count": 0,
            "last_http_or_error": "ok",
            "elapsed_s": 0.0,
            "_started": None,
            "_ended": None,
        }
        for sc in scrapers
    }

    async def scrape_one(entry: WishlistEntry) -> None:
        async with sem:
            active_scrapers = [sc for sc in scrapers if sc.store_id not in skipped_stores]
            if not active_scrapers:
                return
            clean_q, eff_aliases = effective_search_params(entry)
            t_start = time.monotonic()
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
            t_end = time.monotonic()

            now = utc_now_iso()
            all_items: List[ScrapedItem] = []
            succeeded_ids: List[str] = []

            for items, st in results:
                db.record_store_health(st.store_id, st.store, st.region, st.status, st.message)
                async with strike_lock:
                    tel = store_telemetry.setdefault(
                        st.store_id,
                        {
                            "store_id": st.store_id,
                            "blocked_count": 0,
                            "error_count": 0,
                            "ok_count": 0,
                            "empty_count": 0,
                            "last_http_or_error": "ok",
                            "elapsed_s": 0.0,
                            "_started": None,
                            "_ended": None,
                        },
                    )
                    if tel["_started"] is None or t_start < tel["_started"]:
                        tel["_started"] = t_start
                    if tel["_ended"] is None or t_end > tel["_ended"]:
                        tel["_ended"] = t_end

                    if st.status == "blocked":
                        tel["blocked_count"] += 1
                        tel["last_http_or_error"] = st.message or "blocked"
                        blocked_strikes[st.store_id] = blocked_strikes.get(st.store_id, 0) + 1
                        if blocked_strikes[st.store_id] >= BLOCKED_TRIP_THRESHOLD:
                            skipped_stores.add(st.store_id)
                            logging.warning(
                                "[WARN] Circuit-breaker skipped '%s' after %d block(s): %s",
                                st.store_id,
                                blocked_strikes[st.store_id],
                                tel["last_http_or_error"],
                            )
                    elif st.status == "error":
                        tel["error_count"] += 1
                        tel["last_http_or_error"] = st.message or "error"
                    elif st.status in ("ok", "empty"):
                        blocked_strikes[st.store_id] = 0
                        succeeded_ids.append(st.store_id)
                        if st.status == "ok":
                            tel["ok_count"] += 1
                        else:
                            tel["empty_count"] += 1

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
    for tel in store_telemetry.values():
        s_t = tel.pop("_started", None)
        e_t = tel.pop("_ended", None)
        if s_t is not None and e_t is not None and e_t >= s_t:
            tel["elapsed_s"] = round(e_t - s_t, 2)
        else:
            tel["elapsed_s"] = 0.0
    stats["store_telemetry"] = store_telemetry
    return sorted(skipped_stores), stats


def format_store_summary_table(rows: Sequence[Dict[str, Any]]) -> str:
    """Format a compact per-store run summary table matching CI verification columns."""
    header = "store_id | in_stock | oos | carried_stale | http_or_error | elapsed_s"
    lines = [header, "-" * len(header)]
    for r in rows:
        sid = str(r.get("store_id") or "")
        in_stock = int(r.get("in_stock") or 0)
        oos = int(r.get("oos") or 0)
        carried_stale = int(r.get("carried_stale") or 0)
        err_raw = str(r.get("http_or_error") or "ok").replace("\n", " ").strip()
        if len(err_raw) > 56:
            err_raw = err_raw[:53] + "..."
        elapsed_s = f"{float(r.get('elapsed_s') or 0.0):.1f}s"
        lines.append(f"{sid} | {in_stock} | {oos} | {carried_stale} | {err_raw} | {elapsed_s}")
    return "\n".join(lines)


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
    history_path: Optional[Path] = None,
    skip_scrape: bool = False,
    limit: Optional[int] = None,
    only_ids: Optional[Sequence[str]] = None,
    store_ids: Optional[Sequence[str]] = None,
    only_stores: Optional[Sequence[str]] = None,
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
    only_stores_tuple: Optional[Tuple[str, ...]] = (
        tuple(dict.fromkeys(str(s).strip() for s in only_stores if str(s).strip()))
        if only_stores
        else None
    )
    only_stores_set: Set[str] = set(only_stores_tuple or ())
    if only_stores_tuple is not None:
        active_store_ids = only_stores_tuple
    elif store_ids is not None:
        active_store_ids = tuple(store_ids)
    else:
        active_store_ids = load_enabled_snapshot_stores(store_prefs_path)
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
    prev_stale_keys: Set[Tuple[str, str, str]] = set()
    if output_path.exists():
        try:
            prev_doc = json.loads(output_path.read_text(encoding="utf-8"))
            for pg in prev_doc.get("games") or []:
                pgid = str(pg.get("id") or "")
                for po in pg.get("offers") or []:
                    if isinstance(po, dict) and po.get("stale"):
                        prev_stale_keys.add((pgid, str(po.get("store_id") or ""), str(po.get("url") or "")))
        except Exception:
            pass
    prev_psn_offers = load_previous_psn_offers(output_path)
    purchased_base = load_purchased(purchased_path=purchased_path, db=db)

    skipped_stores: List[str] = []
    run_store_telemetry: Dict[str, Dict[str, Any]] = {}

    def _merge_telemetry(chunk: Dict[str, Dict[str, Any]]) -> None:
        for sid, t in (chunk or {}).items():
            cur = run_store_telemetry.setdefault(
                sid,
                {
                    "store_id": sid,
                    "blocked_count": 0,
                    "error_count": 0,
                    "ok_count": 0,
                    "empty_count": 0,
                    "last_http_or_error": "ok",
                    "elapsed_s": 0.0,
                },
            )
            cur["blocked_count"] += int(t.get("blocked_count") or 0)
            cur["error_count"] += int(t.get("error_count") or 0)
            cur["ok_count"] += int(t.get("ok_count") or 0)
            cur["empty_count"] += int(t.get("empty_count") or 0)
            cur["elapsed_s"] = round(float(cur["elapsed_s"]) + float(t.get("elapsed_s") or 0.0), 2)
            msg = str(t.get("last_http_or_error") or "ok").strip()
            if msg and msg != "ok":
                cur["last_http_or_error"] = msg

    if not skip_scrape and scrape_targets:
        skipped_stores, wl_stats = await scrape_wishlist_for_snapshot(
            entries=scrape_targets,
            db=db,
            fx_rates=fx_rates,
            store_ids=active_store_ids,
            scrapers_override=scrapers_override,
        )
        _merge_telemetry(wl_stats.get("store_telemetry") or {})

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
            pur_skipped, pur_stats = await scrape_wishlist_for_snapshot(
                entries=pur_entries,
                db=db,
                fx_rates=fx_rates,
                store_ids=india_store_ids,
                concurrency=3,
                scrapers_override=india_scrapers,
            )
            _merge_telemetry(pur_stats.get("store_telemetry") or {})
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
    psn_meta: Dict[str, Any] = {}
    psn_run_failed = False
    if psn_offers_override is not None:
        psn_by_id = dict(psn_offers_override)
    elif not skip_scrape and psn_enabled and scrape_targets and not only_stores_set:
        t_psn0 = time.monotonic()
        try:
            psn_by_id, psn_meta = await probe_or_scrape_psn_entries(
                scrape_targets,
                prev_psn_by_id=prev_psn_offers,
            )
            psn_meta["elapsed_s"] = round(time.monotonic() - t_psn0, 2)
            if psn_meta.get("blocked") or psn_meta.get("aborted"):
                psn_run_failed = True
                logging.warning("[WARN] PSN India scrape encountered blocks: %s", psn_meta)
        except Exception as exc:
            psn_run_failed = True
            psn_meta = {
                "targeted": sum(1 for e in scrape_targets if e.psn_in_url),
                "scraped_ok": 0,
                "blocked": 0,
                "aborted": True,
                "errors": [f"{type(exc).__name__}: {exc}"],
                "elapsed_s": round(time.monotonic() - t_psn0, 2),
            }
            logging.warning("[WARN] PSN India scrape skipped after error: %s", exc)
    # Preserve previously captured digital_psn_in on --skip-scrape, block, or Chromium error without wiping
    for entry in entries:
        if entry.id not in psn_by_id and entry.id in prev_psn_offers:
            try:
                prev_raw = dict(prev_psn_offers[entry.id])
                if psn_run_failed:
                    prev_raw["stale"] = True
                psn_by_id[entry.id] = PsnIndiaOffer(**prev_raw)
            except Exception:
                pass

    valid_ids = [e.id for e in entries] + [p["id"] for p in purchased_base]
    db.purge_invalid_rows(valid_wishlist_ids=valid_ids)
    latest_grouped = db.get_all_latest_grouped()
    db_atls = db.get_all_time_lows()
    now_iso = utc_now_iso()

    # Anti-wipe safeguard: preserve clean prior offers marked stale=true for ANY store (>= 1 prior offer)
    # that hit skipped_blocked, returned 0 fresh offers, or dropped coverage after blocks/errors.
    # When --only-stores is active, only inspect targeted stores; untargeted stores are preserved verbatim.
    new_store_counts: Dict[str, int] = {}
    for entry in entries:
        for it in latest_grouped.get(entry.id, []):
            if it.store_id and (not only_stores_set or it.store_id in only_stores_set):
                new_store_counts[it.store_id] = new_store_counts.get(it.store_id, 0) + 1

    skipped_set = set(skipped_stores)
    anti_wiped_stores: Set[str] = set()
    for sid, prev_cnt in prev_store_counts.items():
        if prev_cnt < 1:
            continue
        if only_stores_set and sid not in only_stores_set:
            continue
        new_cnt = new_store_counts.get(sid, 0)
        tel = run_store_telemetry.get(sid, {})
        had_failure = (int(tel.get("blocked_count") or 0) > 0) or (int(tel.get("error_count") or 0) > 0)
        if sid in skipped_set or new_cnt == 0 or (had_failure and new_cnt < prev_cnt):
            anti_wiped_stores.add(sid)
            reason = (
                "tripped blocked/skipped"
                if sid in skipped_set
                else ("had 0 fresh offers" if new_cnt == 0 else f"partial wipe ({prev_cnt} -> {new_cnt}) after block/error")
            )
            msg = (
                f"[WARN] Anti-wipe safeguard triggered for '{sid}': "
                f"{reason}; keeping missing clean prior offers as stale."
            )
            logging.warning(msg)
            print(msg, file=sys.stderr)

    games_payload: List[Dict[str, Any]] = []
    for entry in entries:
        raw_db_items = list(latest_grouped.get(entry.id, []))
        stale_ids: Set[int] = set()
        if only_stores_set:
            db_items = [it for it in raw_db_items if it.store_id in only_stores_set]
            prior_for_entry = prev_store_offers.get(entry.id, {})
            for sid, prev_list in prior_for_entry.items():
                if sid not in only_stores_set:
                    for prev_it in prev_list:
                        if (entry.id, sid, prev_it.url) in prev_stale_keys:
                            stale_ids.add(id(prev_it))
                        db_items.append(prev_it)
        else:
            db_items = raw_db_items

        if anti_wiped_stores:
            present_store_ids = {it.store_id for it in db_items if it.store_id}
            prior_for_entry = prev_store_offers.get(entry.id, {})
            for sid in sorted(anti_wiped_stores):
                if sid in present_store_ids:
                    continue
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
        if entry.steam_url:
            g_obj["steam_url"] = entry.steam_url
        if entry.steam_appid is not None:
            g_obj["steam_appid"] = int(entry.steam_appid)
        if entry.target_price_inr is not None:
            g_obj["target_price_inr"] = round(float(entry.target_price_inr), 2)
        if entry.priority_rank is not None:
            g_obj["priority_rank"] = int(entry.priority_rank)
        if entry.hltb_main_hrs is not None:
            g_obj["hltb_main_hrs"] = round(float(entry.hltb_main_hrs), 1)
        if entry.hltb_extra_hrs is not None:
            g_obj["hltb_extra_hrs"] = round(float(entry.hltb_extra_hrs), 1)
        if entry.developer:
            g_obj["developer"] = entry.developer
        if entry.title_id:
            g_obj["title_id"] = entry.title_id
        if entry.offline_status:
            g_obj["offline_status"] = entry.offline_status
        if entry.offline_note:
            g_obj["offline_note"] = entry.offline_note
        if entry.id in psn_by_id:
            compact_psn = _compact_psn_offer(psn_by_id[entry.id])
            if compact_psn is not None:
                g_obj["digital_psn_in"] = compact_psn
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
    actual_stale_stores = sorted(
        {
            str(o.get("store_id") or "")
            for g in games_payload
            for o in (g.get("offers") or [])
            if o.get("stale") and o.get("store_id")
        }
    )
    if actual_stale_stores:
        snapshot["stale_stores"] = actual_stale_stores

    # Build and print per-store summary table
    final_in_stock: Dict[str, int] = {}
    final_oos: Dict[str, int] = {}
    final_carried_stale: Dict[str, int] = {}
    for g_obj in games_payload:
        for o in g_obj.get("offers") or []:
            sid = str(o.get("store_id") or "")
            if not sid:
                continue
            if o.get("stale"):
                final_carried_stale[sid] = final_carried_stale.get(sid, 0) + 1
            elif o.get("in_stock"):
                final_in_stock[sid] = final_in_stock.get(sid, 0) + 1
            else:
                final_oos[sid] = final_oos.get(sid, 0) + 1

    ordered_summary_sids: List[str] = []
    seen_summary_sids: Set[str] = set()
    pref_enabled_map = {str(p.get("store_id")): bool(p.get("enabled_in_scrape")) for p in store_prefs if p.get("store_id")}
    candidate_pools = (
        [sc.store_id for sc in (scrapers_override or [])],
        list(active_store_ids),
        list(pref_enabled_map.keys()) if scrapers_override is None else [],
        sorted(set(final_in_stock) | set(final_oos) | set(final_carried_stale) | set(run_store_telemetry) | set(skipped_stores)),
    )
    for pool in candidate_pools:
        for sid in pool:
            if sid and sid not in seen_summary_sids:
                seen_summary_sids.add(sid)
                ordered_summary_sids.append(sid)

    summary_rows: List[Dict[str, Any]] = []
    for sid in ordered_summary_sids:
        tel = run_store_telemetry.get(sid, {})
        if skip_scrape:
            err_label = "skip-scrape (cached)" if (final_in_stock.get(sid, 0) + final_oos.get(sid, 0) + final_carried_stale.get(sid, 0)) > 0 else "skip-scrape"
        elif only_stores_set and sid not in only_stores_set:
            err_label = "preserved (not in --only-stores)"
        elif tel:
            err_label = str(tel.get("last_http_or_error") or "ok")
        elif sid in skipped_stores:
            err_label = "skipped (blocked)"
        elif scrapers_override is None and sid in pref_enabled_map and not pref_enabled_map[sid]:
            err_label = "disabled (carried stale)" if final_carried_stale.get(sid, 0) > 0 else "disabled"
        else:
            err_label = "ok"
        summary_rows.append(
            {
                "store_id": sid,
                "in_stock": final_in_stock.get(sid, 0),
                "oos": final_oos.get(sid, 0),
                "carried_stale": final_carried_stale.get(sid, 0),
                "http_or_error": err_label,
                "elapsed_s": float(tel.get("elapsed_s") or 0.0),
            }
        )

    if psn_meta or psn_by_id:
        psn_fresh = sum(1 for p in psn_by_id.values() if not p.stale)
        psn_stale = sum(1 for p in psn_by_id.values() if p.stale)
        psn_errs = psn_meta.get("errors") or []
        if skip_scrape:
            psn_status = "skip-scrape (cached)"
        elif psn_errs:
            psn_status = str(psn_errs[-1])
        elif psn_meta.get("aborted"):
            psn_status = "aborted (blocked)"
        else:
            psn_status = "ok"
        summary_rows.append(
            {
                "store_id": "psn_india",
                "in_stock": psn_fresh,
                "oos": 0,
                "carried_stale": psn_stale,
                "http_or_error": psn_status,
                "elapsed_s": float(psn_meta.get("elapsed_s") or 0.0),
            }
        )

    print(format_store_summary_table(summary_rows))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    resolved_history_path = history_path if history_path is not None else (output_path.parent / "history.json")
    update_and_write_history(
        entries=entries,
        db=db,
        games_payload=games_payload,
        now_iso=now_iso,
        history_path=resolved_history_path,
    )
    return snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description="Export DiscVault static price snapshot to public/prices.json")
    parser.add_argument("--skip-scrape", action="store_true", help="Export from existing SQLite DB without scraping")
    parser.add_argument("--recompute-atl", action="store_true", help="Recompute All-Time Lows strictly from clean SQLite DB rows")
    parser.add_argument("--no-purchased-valuation", action="store_true", help="Skip India valuation scrape for owned purchased discs")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of wishlist games to scrape")
    parser.add_argument(
        "--only-stores",
        type=str,
        default=None,
        help="Comma-separated store_ids to refresh exclusively while preserving all other stores from existing prices.json",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH, help="Output JSON file path")
    args = parser.parse_args()

    only_stores_list: Optional[List[str]] = None
    if args.only_stores:
        only_stores_list = [s.strip() for s in args.only_stores.split(",") if s.strip()]
        invalid = [s for s in only_stores_list if s not in STORE_METADATA]
        if invalid:
            parser.error(f"Unknown store_id(s) in --only-stores: {', '.join(invalid)}")

    snap = asyncio.run(
        build_and_write_snapshot(
            output_path=args.output,
            skip_scrape=args.skip_scrape,
            limit=args.limit,
            only_stores=only_stores_list,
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
