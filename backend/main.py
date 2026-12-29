from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import re
import signal
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlencode

import httpx
from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .config import (
    BASE_DIR,
    CEX_ALGOLIA_API_KEY,
    CEX_ALGOLIA_APP_ID,
    CEX_ALGOLIA_URL,
    DEFAULT_HEADERS,
    FRONTEND_DIR,
    PURCHASED_PATH,
    STORE_METADATA,
    STORE_PREFS_PATH,
    WISHLIST_PATH,
)
from .currency import CurrencyConverter
from .db import PriceDatabase, utc_now_iso
from .insights import generate_smart_insights
from .matcher import is_non_game_product, normalize_title_for_dedupe, strip_accents
from .models import (
    Platform,
    PurchaseCreateRequest,
    PurchaseUpdateRequest,
    QuickSearchResponse,
    ScrapedItem,
    ScrapeProgress,
    SearchPlatform,
    StoreResultStatus,
    WishlistCreateRequest,
    WishlistEntry,
    WishlistPersonalToggleRequest,
    WishlistTargetPriceRequest,
)
from .scrapers import build_scrapers
from .scrapers.base import PlaywrightPool, sort_items_availability_first

db = PriceDatabase()
currency_svc = CurrencyConverter(db)

_scrape_progress = ScrapeProgress()
_scrape_cancel_event = asyncio.Event()
_scrape_task: Optional[asyncio.Task[None]] = None
_wishlist_lock = asyncio.Lock()


def load_wishlist() -> List[WishlistEntry]:
    if not WISHLIST_PATH.exists():
        return []
    raw = json.loads(WISHLIST_PATH.read_text(encoding="utf-8"))
    return [WishlistEntry(**row) for row in raw]


_OPTIONAL_WISHLIST_OMIT_NONE = (
    "priority_rank",
    "hltb_main_hrs",
    "hltb_extra_hrs",
    "developer",
    "title_id",
    "offline_status",
    "offline_note",
    "steam_url",
    "steam_appid",
)


def _dump_wishlist_entry(entry: WishlistEntry) -> Dict[str, Any]:
    d = entry.model_dump()
    for k in _OPTIONAL_WISHLIST_OMIT_NONE:
        if d.get(k) is None:
            d.pop(k, None)
    return d


def save_wishlist(entries: List[WishlistEntry]) -> None:
    WISHLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    WISHLIST_PATH.write_text(
        json.dumps([_dump_wishlist_entry(e) for e in entries], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def save_purchased(items: List[Dict[str, Any]]) -> None:
    PURCHASED_PATH.parent.mkdir(parents=True, exist_ok=True)
    PURCHASED_PATH.write_text(
        json.dumps(items, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def _slugify(title: str, platform: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return f"{base}-{platform.lower()}"


def _pick_best(
    items: List[ScrapedItem],
    region: Optional[str] = None,
    condition: Optional[str] = None,
    platform: Optional[str] = None,
) -> Optional[ScrapedItem]:
    filtered = [
        it
        for it in items
        if it.in_stock
        and (region is None or it.region == region)
        and (condition is None or it.condition == condition)
        and (platform is None or it.platform == platform)
    ]
    if not filtered:
        return None
    return sort_items_availability_first(filtered)[0]


async def run_scrapers_for_query(
    query: str,
    platform: SearchPlatform,
    aliases: List[str] | tuple[str, ...] = (),
    exclude_keywords: List[str] | tuple[str, ...] = (),
    wishlist_id: Optional[str] = None,
    store_ids: Optional[List[str]] = None,
) -> tuple[List[ScrapedItem], List[StoreResultStatus], Dict[str, float]]:
    fx_rates = await currency_svc.get_rates()
    scrapers = build_scrapers(store_ids)
    clean_query = strip_accents(query).replace("–", "-").replace("—", "-").strip()

    raw_results = await asyncio.gather(
        *(
            sc.search(
                query=clean_query,
                platform=platform,
                aliases=aliases,
                exclude_keywords=exclude_keywords,
                fx_rates=fx_rates,
            )
            for sc in scrapers
        )
    )

    all_items: List[ScrapedItem] = []
    statuses: List[StoreResultStatus] = []
    succeeded_store_ids: List[str] = []
    now = utc_now_iso()

    for items, st in raw_results:
        statuses.append(st)
        db.record_store_health(st.store_id, st.store, st.region, st.status, st.message)
        if st.status in ("ok", "empty"):
            succeeded_store_ids.append(st.store_id)
        for it in items:
            it.wishlist_id = wishlist_id
            it.scraped_at = now
            all_items.append(it)

    sorted_all = sort_items_availability_first(all_items)
    query_key = f"{platform}:{query.lower().strip()}"
    db.save_search_results(
        query_key=query_key,
        items=sorted_all,
        wishlist_id=wishlist_id,
        succeeded_store_ids=succeeded_store_ids,
    )
    return sorted_all, statuses, fx_rates


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        await currency_svc.get_rates()
    except Exception:
        pass
    yield
    if _scrape_task and not _scrape_task.done():
        _scrape_cancel_event.set()
        _scrape_task.cancel()
    await PlaywrightPool.close()


app = FastAPI(title="DiscVault — PS4 & PS5 Price & Stock Tracker", version="1.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def get_health() -> Dict[str, Any]:
    from .export_snapshot import load_store_prefs

    fx_rates = await currency_svc.get_rates()
    return {
        "status": "ok",
        "fx_rates": fx_rates,
        "stores": STORE_METADATA,
        "store_prefs": load_store_prefs(STORE_PREFS_PATH),
        "store_health": db.get_store_health(),
        "wishlist_count": len(load_wishlist()),
    }


@app.get("/api/store-prefs")
async def get_store_prefs() -> Dict[str, Any]:
    from .export_snapshot import load_store_prefs

    return {"stores": load_store_prefs(STORE_PREFS_PATH)}


@app.put("/api/store-prefs")
async def update_store_prefs(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    """Persist per-store enabled_in_scrape / enabled_in_ui preferences to data/store_prefs.json."""
    from .export_snapshot import load_store_prefs

    current = load_store_prefs(STORE_PREFS_PATH)
    incoming_list = payload.get("stores") if isinstance(payload, dict) else None
    incoming_ui_map = payload.get("enabled_in_ui") if isinstance(payload, dict) else None
    incoming_scrape_map = payload.get("enabled_in_scrape") if isinstance(payload, dict) else None

    if isinstance(incoming_list, list):
        by_id = {str(item.get("store_id")): item for item in incoming_list if isinstance(item, dict) and item.get("store_id")}
        for s in current:
            upd = by_id.get(s["store_id"])
            if upd:
                if "enabled_in_ui" in upd:
                    s["enabled_in_ui"] = bool(upd["enabled_in_ui"])
                if "enabled_in_scrape" in upd:
                    s["enabled_in_scrape"] = bool(upd["enabled_in_scrape"])
    elif isinstance(incoming_ui_map, dict) or isinstance(incoming_scrape_map, dict):
        for s in current:
            sid = s["store_id"]
            if isinstance(incoming_ui_map, dict) and sid in incoming_ui_map:
                s["enabled_in_ui"] = bool(incoming_ui_map[sid])
            if isinstance(incoming_scrape_map, dict) and sid in incoming_scrape_map:
                s["enabled_in_scrape"] = bool(incoming_scrape_map[sid])
    else:
        raise HTTPException(status_code=422, detail="Expected stores list or enabled_in_ui/enabled_in_scrape map")

    STORE_PREFS_PATH.parent.mkdir(parents=True, exist_ok=True)
    STORE_PREFS_PATH.write_text(json.dumps({"version": 1, "stores": current}, indent=2) + "\n", encoding="utf-8")
    return {"version": 1, "stores": current}


@app.get("/api/purchased")
async def get_purchased() -> Dict[str, Any]:
    from .export_snapshot import enrich_purchased_with_estimates, load_purchased

    raw_items = load_purchased(db=db)
    latest_grouped = db.get_all_latest_grouped()
    items = enrich_purchased_with_estimates(raw_items, latest_grouped=latest_grouped)
    for it in items:
        if it.get("cover_url"):
            it["cover_url"] = _normalize_cover_for_browser(it["cover_url"])
    return {"count": len(items), "items": items}


@app.post("/api/purchased")
async def add_purchased_item(req: PurchaseCreateRequest) -> Dict[str, Any]:
    """Mark a disc as purchased/collected: save to data/purchased.json & SQLite and move out of active wishlist."""
    from .export_snapshot import _normalize_purchased_record, enrich_purchased_with_estimates, load_purchased

    clean_id = req.id.strip()
    if not clean_id:
        raise HTTPException(status_code=422, detail="Game id is required")
    paid_val = req.price_paid_inr if req.price_paid_inr is not None else req.purchase_price_inr
    if paid_val is not None and paid_val < 0:
        raise HTTPException(status_code=422, detail="price_paid_inr cannot be negative")
    if req.purchased_at and req.purchased_at.strip():
        try:
            date.fromisoformat(req.purchased_at.strip())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="purchased_at must be YYYY-MM-DD") from exc

    async with _wishlist_lock:
        entries = load_wishlist()
        wish_match = next((e for e in entries if e.id == clean_id), None)

        title = (req.title or (wish_match.title if wish_match else "")).strip()
        if not title:
            raise HTTPException(status_code=400, detail="Game title is required")
        platform = req.platform or (wish_match.platform if wish_match else "PS4")

        existing = load_purchased(db=db)
        by_id = {p["id"]: p for p in existing}

        if not req.force and wish_match is None and clean_id not in by_id:
            norm_req = normalize_title_for_dedupe(title)
            if norm_req:
                for p in existing:
                    if p.get("platform") == platform and normalize_title_for_dedupe(str(p.get("title") or "")) == norm_req:
                        raise HTTPException(
                            status_code=409,
                            detail=f"Possible duplicate already in purchased ({platform}): {p.get('title')}",
                        )
                for e in entries:
                    if e.platform == platform and normalize_title_for_dedupe(e.title) == norm_req:
                        raise HTTPException(
                            status_code=409,
                            detail=f"Possible duplicate already in wishlist ({platform}): {e.title}",
                        )

        prev_pur = by_id.get(clean_id) or {}
        raw_record: Dict[str, Any] = {
            "id": clean_id,
            "title": title,
            "platform": platform,
            "price_paid_inr": paid_val,
            "purchase_price_inr": paid_val,
            "price_paid_raw": (req.price_paid_raw or "").strip()
            or (f"₹{round(paid_val):,}" if paid_val is not None else None),
            "disc_status": req.disc_status,
            "play_status": req.play_status,
            "notes": (req.notes or "").strip(),
            "store": (req.store or "").strip() or None,
            "purchased_at": (req.purchased_at or "").strip() or date.today().isoformat(),
            "year": req.year if req.year is not None else (wish_match.year if wish_match else prev_pur.get("year")),
            "category": req.category or (wish_match.category if wish_match else prev_pur.get("category")),
            "tags": req.tags or (wish_match.tags if wish_match else prev_pur.get("tags", [])),
            "aliases": req.aliases or (wish_match.aliases if wish_match else prev_pur.get("aliases", [])),
            "exclude_keywords": req.exclude_keywords
            or (wish_match.exclude_keywords if wish_match else prev_pur.get("exclude_keywords", [])),
            "cover_url": req.cover_url or (wish_match.cover_url if wish_match else prev_pur.get("cover_url")),
            "in_personal_wishlist": (
                wish_match.in_personal_wishlist
                if wish_match
                else prev_pur.get("in_personal_wishlist", True)
            ),
            "presets": wish_match.presets if wish_match else prev_pur.get("presets", []),
            "relevance_tier": wish_match.relevance_tier if wish_match else prev_pur.get("relevance_tier", 10),
            "search_query": wish_match.search_query if wish_match else prev_pur.get("search_query"),
            "ps5_upgrade": wish_match.ps5_upgrade if wish_match else prev_pur.get("ps5_upgrade", ""),
            "ps5_upgrade_price_inr": (
                wish_match.ps5_upgrade_price_inr if wish_match else prev_pur.get("ps5_upgrade_price_inr")
            ),
            "ps5_upgrade_note": wish_match.ps5_upgrade_note if wish_match else prev_pur.get("ps5_upgrade_note", ""),
            "ps5_perf": wish_match.ps5_perf if wish_match else prev_pur.get("ps5_perf", ""),
            "ps5_features": wish_match.ps5_features if wish_match else prev_pur.get("ps5_features", []),
            "psn_in_url": (
                req.psn_in_url
                if req.psn_in_url is not None
                else (wish_match.psn_in_url if wish_match else prev_pur.get("psn_in_url"))
            ),
            "psn_concept_id": (
                req.psn_concept_id
                if req.psn_concept_id is not None
                else (wish_match.psn_concept_id if wish_match else prev_pur.get("psn_concept_id"))
            ),
            "steam_url": (
                req.steam_url
                if req.steam_url is not None
                else (wish_match.steam_url if wish_match else prev_pur.get("steam_url"))
            ),
            "steam_appid": (
                req.steam_appid
                if req.steam_appid is not None
                else (wish_match.steam_appid if wish_match else prev_pur.get("steam_appid"))
            ),
            "target_price_inr": wish_match.target_price_inr if wish_match else prev_pur.get("target_price_inr"),
            "priority_rank": (
                req.priority_rank
                if req.priority_rank is not None
                else (wish_match.priority_rank if wish_match else prev_pur.get("priority_rank"))
            ),
            "hltb_main_hrs": (
                req.hltb_main_hrs
                if req.hltb_main_hrs is not None
                else (wish_match.hltb_main_hrs if wish_match else prev_pur.get("hltb_main_hrs"))
            ),
            "hltb_extra_hrs": (
                req.hltb_extra_hrs
                if req.hltb_extra_hrs is not None
                else (wish_match.hltb_extra_hrs if wish_match else prev_pur.get("hltb_extra_hrs"))
            ),
            "developer": (
                req.developer
                if req.developer is not None
                else (wish_match.developer if wish_match else prev_pur.get("developer"))
            ),
            "title_id": (
                req.title_id
                if req.title_id is not None
                else (wish_match.title_id if wish_match else prev_pur.get("title_id"))
            ),
            "offline_status": (
                req.offline_status
                if req.offline_status is not None
                else (wish_match.offline_status if wish_match else prev_pur.get("offline_status"))
            ),
            "offline_note": (
                req.offline_note
                if req.offline_note is not None
                else (wish_match.offline_note if wish_match else prev_pur.get("offline_note"))
            ),
        }
        record = _normalize_purchased_record(raw_record)

        if wish_match:
            filtered = [e for e in entries if e.id != clean_id]
            save_wishlist(filtered)

        by_id[record["id"]] = record
        updated = sorted(by_id.values(), key=lambda x: (x["platform"], x["title"].lower()))
        db.upsert_purchased(record)
        save_purchased(updated)
        enriched = enrich_purchased_with_estimates(updated, latest_grouped=db.get_all_latest_grouped())

        return {
            "purchased": record,
            "moved_from_wishlist": wish_match is not None,
            "count": len(enriched),
            "items": enriched,
        }


@app.patch("/api/purchased/{purchased_id}")
async def update_purchased_item(purchased_id: str, req: PurchaseUpdateRequest) -> Dict[str, Any]:
    """Update disc_status, notes, paid price, or store details on an owned disc."""
    from .export_snapshot import _normalize_purchased_record, enrich_purchased_with_estimates, load_purchased

    if req.price_paid_inr is not None and req.price_paid_inr < 0:
        raise HTTPException(status_code=422, detail="price_paid_inr cannot be negative")
    if req.purchased_at and req.purchased_at.strip():
        try:
            date.fromisoformat(req.purchased_at.strip())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="purchased_at must be YYYY-MM-DD") from exc

    async with _wishlist_lock:
        existing = load_purchased(db=db)
        by_id = {p["id"]: p for p in existing}
        if purchased_id not in by_id:
            raise HTTPException(status_code=404, detail="Purchased item not found")
        rec = dict(by_id[purchased_id])
        if req.price_paid_inr is not None:
            rec["price_paid_inr"] = float(req.price_paid_inr)
            rec["purchase_price_inr"] = float(req.price_paid_inr)
            if req.price_paid_raw is None:
                rec["price_paid_raw"] = f"₹{round(float(req.price_paid_inr)):,}"
        if req.price_paid_raw is not None:
            rec["price_paid_raw"] = req.price_paid_raw.strip()
        if req.disc_status is not None:
            rec["disc_status"] = req.disc_status
        if req.play_status is not None:
            rec["play_status"] = req.play_status
        if req.notes is not None:
            rec["notes"] = req.notes.strip()
        if req.store is not None:
            rec["store"] = req.store.strip() or None
        if req.purchased_at is not None and req.purchased_at.strip():
            rec["purchased_at"] = req.purchased_at.strip()

        norm = _normalize_purchased_record(rec)
        by_id[purchased_id] = norm
        updated = sorted(by_id.values(), key=lambda x: (x["platform"], x["title"].lower()))
        db.upsert_purchased(norm)
        save_purchased(updated)
        enriched = enrich_purchased_with_estimates(updated, latest_grouped=db.get_all_latest_grouped())
        enriched_rec = next((it for it in enriched if it["id"] == purchased_id), norm)
        return {
            "purchased": enriched_rec,
            "count": len(enriched),
            "items": enriched,
        }


@app.delete("/api/purchased/{purchased_id}")
async def remove_purchased_item(purchased_id: str) -> Dict[str, Any]:
    """Remove a disc from Collection / Purchased (JSON & SQLite) and move it back into data/wishlist.json."""
    from .export_snapshot import load_purchased

    async with _wishlist_lock:
        existing = load_purchased(db=db)
        target = next((p for p in existing if p["id"] == purchased_id), None)
        db_removed = db.delete_purchased(purchased_id)
        if not target:
            target = db_removed
        if not target:
            raise HTTPException(status_code=404, detail="Purchased item not found")

        remaining = [p for p in existing if p["id"] != purchased_id]
        save_purchased(remaining)

        entries = load_wishlist()
        restored: Optional[WishlistEntry] = None
        if not any(e.id == purchased_id for e in entries):
            restored = WishlistEntry(
                id=str(target["id"]),
                title=str(target["title"]),
                year=target.get("year"),
                platform=target.get("platform") or "PS4",
                category=str(target.get("category") or "Third-Party & Rare"),
                tags=list(target.get("tags") or []),
                aliases=list(target.get("aliases") or []),
                exclude_keywords=list(target.get("exclude_keywords") or []),
                cover_url=target.get("cover_url"),
                in_personal_wishlist=bool(target.get("in_personal_wishlist", True)),
                presets=list(target.get("presets") or []),
                relevance_tier=int(target.get("relevance_tier") or 10),
                search_query=target.get("search_query"),
                ps5_upgrade=str(target.get("ps5_upgrade") or ""),
                ps5_upgrade_price_inr=target.get("ps5_upgrade_price_inr"),
                ps5_upgrade_note=str(target.get("ps5_upgrade_note") or ""),
                ps5_perf=str(target.get("ps5_perf") or ""),
                ps5_features=list(target.get("ps5_features") or []),
                psn_in_url=target.get("psn_in_url"),
                psn_concept_id=target.get("psn_concept_id"),
                steam_url=target.get("steam_url"),
                steam_appid=target.get("steam_appid"),
                target_price_inr=target.get("target_price_inr"),
                priority_rank=target.get("priority_rank"),
                hltb_main_hrs=target.get("hltb_main_hrs"),
                hltb_extra_hrs=target.get("hltb_extra_hrs"),
                developer=target.get("developer"),
                title_id=target.get("title_id"),
                offline_status=target.get("offline_status"),
                offline_note=target.get("offline_note"),
            )
            entries.append(restored)
            save_wishlist(entries)

        return {
            "deleted": purchased_id,
            "restored_entry": restored.model_dump() if restored else None,
            "count": len(remaining),
            "items": remaining,
        }


@app.post("/api/fx/refresh")
async def refresh_fx() -> Dict[str, Any]:
    fx_rates = await currency_svc.get_rates(force_refresh=True)
    return {"fx_rates": fx_rates}


_PROXY_COVER_HOSTS = (
    "https://uk.static.webuy.com/",
    "https://in.static.webuy.com/",
    "https://dacby-database.web.app/",
)


def _normalize_cover_for_browser(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    if url.startswith(_PROXY_COVER_HOSTS):
        from urllib.parse import quote
        return f"/api/cover?url={quote(url, safe='')}"
    if "qisahn-logo" in url or "hgworld.in" in url:
        return None
    return url


@app.get("/api/cover")
async def proxy_cex_cover(url: str = Query(...)) -> Response:
    """Allowlisted cover thumbnail endpoint for external hosts that block browser hotlinking or cross-origin CORP."""
    if not url.startswith(_PROXY_COVER_HOSTS) or ".." in url:
        raise HTTPException(status_code=400, detail="Unsupported cover host")
    try:
        async with httpx.AsyncClient(headers={"User-Agent": DEFAULT_HEADERS["User-Agent"]}, timeout=8.0, follow_redirects=True) as client:
            r = await client.get(url)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Cover upstream unreachable: {type(exc).__name__}") from exc
    if r.status_code != 200:
        raise HTTPException(status_code=404, detail="Cover not found")
    ct = r.headers.get("content-type", "image/jpeg")
    if not ct.startswith("image/"):
        raise HTTPException(status_code=502, detail="Upstream did not return an image")
    return Response(content=r.content, media_type=ct, headers={"Cache-Control": "public, max-age=86400"})


def _trigger_shutdown_exit() -> None:
    try:
        os.kill(os.getpid(), signal.SIGINT)
    except Exception:
        os._exit(0)


@app.post("/api/shutdown")
async def shutdown_app() -> Dict[str, Any]:
    """Cleanly terminate the FastAPI/uvicorn process after sending response."""
    if _scrape_task and not _scrape_task.done():
        _scrape_cancel_event.set()
        _scrape_task.cancel()

    loop = asyncio.get_running_loop()
    loop.call_later(0.35, _trigger_shutdown_exit)
    return {"shutting_down": True, "message": "DiscVault stopped — you can close this tab."}


@app.get("/api/search", response_model=QuickSearchResponse)
async def quick_search(
    q: str = Query(..., min_length=1, description="Game title to search"),
    platform: SearchPlatform = Query("ALL"),
    stores: Optional[str] = Query(None, description="Comma-separated store_ids filter"),
) -> QuickSearchResponse:
    store_ids = [s.strip() for s in stores.split(",") if s.strip()] if stores else None
    sorted_all, statuses, fx_rates = await run_scrapers_for_query(
        query=q.strip(),
        platform=platform,
        store_ids=store_ids,
    )
    in_stock_items = [it for it in sorted_all if it.in_stock]
    out_of_stock_items = [it for it in sorted_all if not it.in_stock]

    return QuickSearchResponse(
        query=q.strip(),
        platform=platform,
        fx_rates=fx_rates,
        best_in=_pick_best(in_stock_items, region="IN"),
        best_uk=_pick_best(in_stock_items, region="UK"),
        best_ie=_pick_best(in_stock_items, region="IE"),
        best_sg=_pick_best(in_stock_items, region="SG"),
        best_overall=_pick_best(in_stock_items),
        best_ps4=_pick_best(in_stock_items, platform="PS4"),
        best_ps5=_pick_best(in_stock_items, platform="PS5"),
        best_new=_pick_best(in_stock_items, condition="new"),
        in_stock_items=in_stock_items,
        out_of_stock_items=out_of_stock_items,
        store_statuses=statuses,
    )


@app.get("/api/wishlist")
async def get_wishlist_dashboard(platform: Optional[Platform] = Query(None)) -> Dict[str, Any]:
    from .export_snapshot import DEFAULT_OUTPUT_PATH, load_previous_psn_offers, load_store_prefs

    entries = load_wishlist()
    if platform:
        entries = [e for e in entries if e.platform == platform]

    latest_grouped = db.get_all_latest_grouped()
    atl_used = db.get_all_time_lows(condition=None)
    fx_rates = await currency_svc.get_rates()
    psn_cache = load_previous_psn_offers(DEFAULT_OUTPUT_PATH)
    store_prefs = load_store_prefs(STORE_PREFS_PATH)

    rows: List[Dict[str, Any]] = []
    for w in entries:
        items = sort_items_availability_first(
            [it for it in latest_grouped.get(w.id, []) if not is_non_game_product(it.title, url=it.url)]
        )
        in_stock_items = [it for it in items if it.in_stock]
        out_of_stock_items = [it for it in items if not it.in_stock]
        used_items = [it for it in items if it.condition == "used"]
        new_items = [it for it in items if it.condition == "new"]

        best_in_any = _pick_best(in_stock_items, region="IN")
        best_in_used = _pick_best(used_items, region="IN")
        best_uk_any = _pick_best(in_stock_items, region="UK")
        best_ie_any = _pick_best(in_stock_items, region="IE")
        best_sg_any = _pick_best(in_stock_items, region="SG")
        best_overall_used = _pick_best(used_items)
        best_new = _pick_best(new_items, region="IN") or _pick_best(new_items)
        best_overall_any = _pick_best(items)

        # Pick cleanest cached cover image across scraped listings (prefer direct CDN hosts first)
        cover_url = _normalize_cover_for_browser(w.cover_url)
        if not cover_url:
            for pref_store in ("gamenation", "consolegarage", "gameloot", "dacby", "flipkart", "thegamecollection_uk", "rarewaves_uk", "toyorgame_sg", "shopitree_sg", "tradezone_sg", "amazon_in", "cex_uk", "cex_ie", "cex_in"):
                match = next((_normalize_cover_for_browser(it.cover_url) for it in items if it.store_id == pref_store and _normalize_cover_for_browser(it.cover_url)), None)
                if match:
                    cover_url = match
                    break
            if not cover_url:
                cover_url = next((_normalize_cover_for_browser(it.cover_url) for it in items if _normalize_cover_for_browser(it.cover_url)), None)

        game_dict = w.model_dump()
        game_dict["cover_url"] = cover_url

        atl = atl_used.get(w.id)
        last_scraped = max((it.scraped_at or "" for it in items), default=None)

        rows.append(
            {
                "game": game_dict,
                "best_in_used": best_in_used.model_dump() if best_in_used else None,
                "best_india": best_in_any.model_dump() if best_in_any else None,
                "best_uk_used": best_uk_any.model_dump() if best_uk_any else None,
                "best_ie_used": best_ie_any.model_dump() if best_ie_any else None,
                "best_sg_used": best_sg_any.model_dump() if best_sg_any else None,
                "best_overall_used": best_overall_used.model_dump() if best_overall_used else None,
                "best_new": best_new.model_dump() if best_new else None,
                "best_overall_any": best_overall_any.model_dump() if best_overall_any else None,
                "in_stock_offers": [it.model_dump() for it in in_stock_items],
                "out_of_stock_offers": [it.model_dump() for it in out_of_stock_items],
                "all_time_low": atl,
                "in_stock_count": len(in_stock_items),
                "oos_count": len(out_of_stock_items),
                "total_listings": len(items),
                "last_scraped": last_scraped,
                "has_new_deal": bool(best_new and (not best_in_any or best_new.price_inr <= best_in_any.price_inr + 100)),
                "digital_psn_in": psn_cache.get(w.id),
            }
        )

    _CATEGORY_ORDER = {
        "Sony First-Party": 0,
        "Popular Third-Party (AAA)": 1,
        "Collections & Bundles": 2,
        "Third-Party & Rare": 3,
    }
    rows.sort(
        key=lambda r: (
            (r["game"]["priority_rank"] if r["game"].get("priority_rank") and r["game"]["priority_rank"] > 0 else 10**6),
            _CATEGORY_ORDER.get(r["game"].get("category"), 4),
            -(int(r["game"]["year"]) if r["game"].get("year") else 0),
            int(r["game"].get("relevance_tier") if r["game"].get("relevance_tier") is not None else 10),
            str(r["game"].get("title") or "").lower(),
        )
    )

    rawg_attrib = False
    ms_path = WISHLIST_PATH.parent / "metadata_sources.json"
    if ms_path.exists():
        try:
            rawg_attrib = bool(json.loads(ms_path.read_text(encoding="utf-8")).get("rawg_attribution"))
        except Exception:
            _CATEGORY_ORDER = {
        "Sony First-Party": 0,
        "Popular Third-Party (AAA)": 1,
        "Collections & Bundles": 2,
        "Third-Party & Rare": 3,
    }
    rows.sort(
        key=lambda r: (
            (r["game"]["priority_rank"] if r["game"].get("priority_rank") and r["game"]["priority_rank"] > 0 else 10**6),
            _CATEGORY_ORDER.get(r["game"].get("category"), 4),
            -(int(r["game"]["year"]) if r["game"].get("year") else 0),
            int(r["game"].get("relevance_tier") if r["game"].get("relevance_tier") is not None else 10),
            str(r["game"].get("title") or "").lower(),
        )
    )

    rawg_attrib = False

    return {
        "fx_rates": fx_rates,
        "store_prefs": store_prefs,
        "count": len(rows),
        "items": rows,
        "scrape_progress": _scrape_progress.model_dump(),
        "rawg_attribution": rawg_attrib,
    }


@app.get("/api/wishlist/autodetect")
async def autodetect_game_metadata(q: str = Query(..., min_length=2)) -> Dict[str, Any]:
    """Query CeX Algolia, GameNation, and Wikipedia REST summary to suggest platforms, year, category, and cover."""
    term = q.strip()
    if len(term) < 2:
        raise HTTPException(status_code=422, detail="Query must contain at least 2 characters")
    suggestions: Dict[str, Dict[str, Any]] = {}

    def _guess_category(title_txt: str, publisher: str = "") -> str:
        blob = f"{title_txt} {publisher}".lower()
        if any(k in blob for k in ("collection", "trilogy", "anthology", "pack", "arkane", "handsome")):
            return "Collections & Bundles"
        if any(k in blob for k in ("sony", "playstation studios", "naughty dog", "santa monica", "insomniac", "guerrilla", "sucker punch", "polyphony", "housemarque", "japan studio", "team asobi")):
            return "Sony First-Party"
        return "Third-Party & Rare"

    async with httpx.AsyncClient(headers=DEFAULT_HEADERS, timeout=8.0, follow_redirects=True) as client:
        # 1. CeX UK + IN Algolia
        async def query_cex():
            try:
                resp = await client.post(
                    CEX_ALGOLIA_URL,
                    params={
                        "x-algolia-application-id": CEX_ALGOLIA_APP_ID,
                        "x-algolia-api-key": CEX_ALGOLIA_API_KEY,
                    },
                    json={
                        "requests": [
                            {"indexName": "prod_cex_uk", "params": urlencode({"query": strip_accents(term), "hitsPerPage": 12})},
                            {"indexName": "prod_cex_in", "params": urlencode({"query": strip_accents(term), "hitsPerPage": 8})},
                        ]
                    },
                )
                if resp.status_code != 200:
                    return
                for res in resp.json().get("results") or []:
                    for h in res.get("hits") or []:
                        cat = str(h.get("categoryFriendlyName") or "")
                        if "Playstation4 Games" not in cat and "Playstation5 Games" not in cat:
                            continue
                        plat = "PS5" if "Playstation5" in cat else "PS4"
                        bname = str(h.get("boxName") or "").strip()
                        if not bname:
                            continue
                        clean_name = re.sub(r"\s*\((?:No DLC|2 Disc|PS4|PS5)\)", "", bname, flags=re.I).strip()
                        key = re.sub(r"[^a-z0-9]+", "", clean_name.lower())
                        year = None
                        fsd = str(h.get("firstStockDate") or "")
                        if len(fsd) >= 4 and fsd[:4].isdigit():
                            year = int(fsd[:4])
                        img_obj = h.get("imageUrls") or {}
                        cover = _normalize_cover_for_browser(img_obj.get("medium") or img_obj.get("small"))
                        entry = suggestions.setdefault(
                            key,
                            {
                                "title": clean_name,
                                "platforms": [],
                                "year": year,
                                "category": _guess_category(clean_name),
                                "cover_url": cover,
                                "source": "CeX",
                            },
                        )
                        if plat not in entry["platforms"]:
                            entry["platforms"].append(plat)
                        if year and (not entry["year"] or year < entry["year"]):
                            entry["year"] = year
                        if cover and not entry["cover_url"]:
                            entry["cover_url"] = cover
            except Exception:
                pass

        # 2. GameNation Suggestions
        async def query_gn():
            try:
                r = await client.get("https://gamenation.in/Api/Products/Suggestions", params={"term": term})
                if r.status_code != 200:
                    return
                for s in r.json() or []:
                    pname = str(s.get("ProductName") or "").strip()
                    if not pname:
                        continue
                    plat = "PS5" if "ps5" in pname.lower() else ("PS4" if "ps4" in pname.lower() else None)
                    if not plat:
                        continue
                    clean_name = re.sub(r"\s*-\s*PS[45].*$", "", pname, flags=re.I).strip()
                    key = re.sub(r"[^a-z0-9]+", "", clean_name.lower())
                    cover = str(s.get("ListingImage") or "").strip() or None
                    entry = suggestions.setdefault(
                        key,
                        {
                            "title": clean_name,
                            "platforms": [],
                            "year": None,
                            "category": _guess_category(clean_name),
                            "cover_url": cover,
                            "source": "GameNation",
                        },
                    )
                    if plat not in entry["platforms"]:
                        entry["platforms"].append(plat)
                    if cover and not entry["cover_url"]:
                        entry["cover_url"] = cover
            except Exception:
                pass

        # 3. Wikipedia REST summary fallback for brand-new/unreleased titles
        async def query_wiki():
            try:
                slug = "_".join(w.capitalize() if w.lower() not in ("of", "the", "and") else w.lower() for w in term.split())
                r = await client.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(slug)}")
                if r.status_code != 200:
                    return
                d = r.json()
                extract = str(d.get("extract") or "")
                low = extract.lower()
                if "video game" not in low and "role-playing game" not in low and "action" not in low:
                    return
                title = str(d.get("title") or term)
                m_yr = re.search(r"\b(201[3-9]|202[0-9])\b", extract)
                year = int(m_yr.group(1)) if m_yr else None
                plats = []
                if "playstation 4" in low:
                    plats.append("PS4")
                if "playstation 5" in low:
                    plats.append("PS5")
                if not plats:
                    plats = ["PS5" if (year and year >= 2023) else "PS4"]
                key = re.sub(r"[^a-z0-9]+", "", title.lower())
                thumb = (d.get("thumbnail") or {}).get("source")
                entry = suggestions.setdefault(
                    key,
                    {
                        "title": title,
                        "platforms": plats,
                        "year": year,
                        "category": _guess_category(title, extract),
                        "cover_url": thumb,
                        "source": "Wikipedia",
                    },
                )
                for pl in plats:
                    if pl not in entry["platforms"]:
                        entry["platforms"].append(pl)
                if year and not entry["year"]:
                    entry["year"] = year
                if thumb and not entry["cover_url"]:
                    entry["cover_url"] = thumb
            except Exception:
                pass

        await asyncio.gather(query_cex(), query_gn(), query_wiki())

    ordered = sorted(suggestions.values(), key=lambda x: (0 if term.lower() in x["title"].lower() else 1, len(x["title"])))
    for item in ordered:
        item["platforms"] = sorted(item["platforms"])
    return {"query": term, "suggestions": ordered[:8]}


@app.get("/api/wishlist/export")
async def export_wishlist(format: str = Query("json", pattern="^(json|csv)$")) -> Response:
    entries = load_wishlist()
    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "title", "platform", "year", "category", "tags"])
        for e in entries:
            writer.writerow([e.id, e.title, e.platform, e.year or "", e.category, ",".join(e.tags)])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="discvault-wishlist.csv"'},
        )
    payload = json.dumps([e.model_dump() for e in entries], indent=2, ensure_ascii=False)
    return Response(
        content=payload,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="discvault-wishlist.json"'},
    )


@app.post("/api/wishlist")
async def add_wishlist_item(req: WishlistCreateRequest) -> Dict[str, Any]:
    clean_title = req.title.strip()
    if not clean_title:
        raise HTTPException(status_code=422, detail="Game title is required")
    async with _wishlist_lock:
        from .export_snapshot import load_purchased

        entries = load_wishlist()
        slug = _slugify(clean_title, req.platform)
        if any(e.id == slug for e in entries):
            raise HTTPException(status_code=409, detail="Game already in wishlist")
        if not req.force:
            norm_req = normalize_title_for_dedupe(clean_title)
            if norm_req:
                for e in entries:
                    if e.platform == req.platform and normalize_title_for_dedupe(e.title) == norm_req:
                        raise HTTPException(
                            status_code=409,
                            detail=f"Possible duplicate already in wishlist ({e.platform}): {e.title}",
                        )
                for p in load_purchased(db=db):
                    if p.get("platform") == req.platform and normalize_title_for_dedupe(str(p.get("title") or "")) == norm_req:
                        raise HTTPException(
                            status_code=409,
                            detail=f"Possible duplicate already in purchased ({p.get('platform')}): {p.get('title')}",
                        )
        new_entry = WishlistEntry(
            id=slug,
            title=clean_title,
            year=req.year,
            platform=req.platform,
            category=req.category.strip() or "Custom",
            tags=req.tags,
            aliases=req.aliases,
            exclude_keywords=req.exclude_keywords,
            cover_url=req.cover_url,
            in_personal_wishlist=req.in_personal_wishlist,
            presets=req.presets or ([req.category.strip()] if req.category.strip() else ["Custom"]),
            relevance_tier=req.relevance_tier,
            search_query=req.search_query,
            ps5_upgrade=req.ps5_upgrade,
            ps5_upgrade_price_inr=req.ps5_upgrade_price_inr,
            ps5_upgrade_note=req.ps5_upgrade_note,
            ps5_perf=req.ps5_perf,
            ps5_features=req.ps5_features,
            psn_in_url=req.psn_in_url,
            psn_concept_id=req.psn_concept_id,
            steam_url=req.steam_url,
            steam_appid=req.steam_appid,
            target_price_inr=req.target_price_inr,
            priority_rank=req.priority_rank,
            hltb_main_hrs=req.hltb_main_hrs,
            hltb_extra_hrs=req.hltb_extra_hrs,
            developer=req.developer,
            title_id=req.title_id,
            offline_status=req.offline_status,
            offline_note=req.offline_note,
        )
        entries.append(new_entry)
        save_wishlist(entries)
        return {"entry": new_entry.model_dump()}


@app.patch("/api/wishlist/{wishlist_id}/target")
async def update_target_price(wishlist_id: str, req: WishlistTargetPriceRequest) -> Dict[str, Any]:
    """Set or clear per-game target buy ceiling (INR) in data/wishlist.json."""
    if req.target_price_inr is not None and req.target_price_inr < 0:
        raise HTTPException(status_code=422, detail="target_price_inr cannot be negative")
    async with _wishlist_lock:
        entries = load_wishlist()
        updated_entry: Optional[WishlistEntry] = None
        clean_target = round(float(req.target_price_inr), 2) if req.target_price_inr is not None and req.target_price_inr > 0 else None
        for i, e in enumerate(entries):
            if e.id == wishlist_id:
                updated_entry = e.model_copy(update={"target_price_inr": clean_target})
                entries[i] = updated_entry
                break
        if not updated_entry:
            raise HTTPException(status_code=404, detail="Wishlist item not found")
        save_wishlist(entries)
        return {"entry": updated_entry.model_dump()}


@app.patch("/api/wishlist/{wishlist_id}/personal")
async def toggle_personal_wishlist(wishlist_id: str, req: WishlistPersonalToggleRequest) -> Dict[str, Any]:
    """Toggle whether a tracked catalog item is in Dhruv's My Wishlist."""
    async with _wishlist_lock:
        entries = load_wishlist()
        updated_entry: Optional[WishlistEntry] = None
        for i, e in enumerate(entries):
            if e.id == wishlist_id:
                updated_entry = e.model_copy(update={"in_personal_wishlist": bool(req.in_personal_wishlist)})
                entries[i] = updated_entry
                break
        if not updated_entry:
            raise HTTPException(status_code=404, detail="Wishlist item not found")
        save_wishlist(entries)
        return {"entry": updated_entry.model_dump()}


@app.delete("/api/wishlist/{wishlist_id}")
async def remove_wishlist_item(wishlist_id: str) -> Dict[str, Any]:
    async with _wishlist_lock:
        entries = load_wishlist()
        filtered = [e for e in entries if e.id != wishlist_id]
        if len(filtered) == len(entries):
            raise HTTPException(status_code=404, detail="Wishlist item not found")
        save_wishlist(filtered)
        db.delete_wishlist_data(wishlist_id)
        return {"deleted": wishlist_id}


@app.get("/api/wishlist/{wishlist_id}/details")
async def get_wishlist_item_details(wishlist_id: str) -> Dict[str, Any]:
    from .export_snapshot import enrich_purchased_with_estimates, load_purchased

    entries = load_wishlist()
    entry = next((e for e in entries if e.id == wishlist_id), None)
    purchased_items = load_purchased(db=db)
    raw_purchase_info = next((p for p in purchased_items if p["id"] == wishlist_id), None)
    purchase_info = None
    if raw_purchase_info:
        enriched_list = enrich_purchased_with_estimates([raw_purchase_info], latest_grouped=db.get_all_latest_grouped())
        purchase_info = enriched_list[0] if enriched_list else raw_purchase_info

    if not entry and purchase_info:
        entry = WishlistEntry(
            id=str(purchase_info["id"]),
            title=str(purchase_info["title"]),
            year=purchase_info.get("year"),
            platform=purchase_info.get("platform") or "PS4",
            category=str(purchase_info.get("category") or "Owned Collection"),
            tags=list(purchase_info.get("tags") or []),
            aliases=list(purchase_info.get("aliases") or []),
            exclude_keywords=list(purchase_info.get("exclude_keywords") or []),
            cover_url=_normalize_cover_for_browser(purchase_info.get("cover_url")),
            presets=list(purchase_info.get("presets") or []),
            ps5_upgrade=str(purchase_info.get("ps5_upgrade") or ""),
            ps5_upgrade_price_inr=purchase_info.get("ps5_upgrade_price_inr"),
            ps5_upgrade_note=str(purchase_info.get("ps5_upgrade_note") or ""),
            ps5_perf=str(purchase_info.get("ps5_perf") or ""),
            ps5_features=list(purchase_info.get("ps5_features") or []),
            psn_in_url=purchase_info.get("psn_in_url"),
            psn_concept_id=purchase_info.get("psn_concept_id"),
            steam_url=purchase_info.get("steam_url"),
            steam_appid=purchase_info.get("steam_appid"),
            target_price_inr=purchase_info.get("target_price_inr"),
            priority_rank=purchase_info.get("priority_rank"),
            hltb_main_hrs=purchase_info.get("hltb_main_hrs"),
            hltb_extra_hrs=purchase_info.get("hltb_extra_hrs"),
            developer=purchase_info.get("developer"),
            title_id=purchase_info.get("title_id"),
            offline_status=purchase_info.get("offline_status"),
            offline_note=purchase_info.get("offline_note"),
        )

    if not entry:
        raise HTTPException(status_code=404, detail="Wishlist item not found")
    latest = sort_items_availability_first(
        [it for it in db.get_latest_for_wishlist(wishlist_id) if not is_non_game_product(it.title, url=it.url)]
    )
    in_stock = [it.model_dump() for it in latest if it.in_stock]
    out_of_stock = [it.model_dump() for it in latest if not it.in_stock]
    history = db.get_price_history(wishlist_id, limit=60)
    atl = db.get_all_time_lows().get(wishlist_id)
    from .export_snapshot import DEFAULT_OUTPUT_PATH, load_previous_psn_offers

    digital_psn_in = load_previous_psn_offers(DEFAULT_OUTPUT_PATH).get(wishlist_id)
    return {
        "game": entry.model_dump(),
        "in_stock": in_stock,
        "out_of_stock": out_of_stock,
        "all_time_low": atl,
        "history": history,
        "is_purchased": purchase_info is not None,
        "purchase_info": purchase_info,
        "digital_psn_in": digital_psn_in,
    }


@app.post("/api/scrape/game/{wishlist_id}")
async def scrape_single_game(wishlist_id: str) -> Dict[str, Any]:
    from .export_snapshot import effective_search_params

    entries = load_wishlist()
    entry = next((e for e in entries if e.id == wishlist_id), None)
    if not entry:
        raise HTTPException(status_code=404, detail="Wishlist item not found")

    eff_query, eff_aliases = effective_search_params(entry)
    items, statuses, fx_rates = await run_scrapers_for_query(
        query=eff_query,
        platform=entry.platform,
        aliases=eff_aliases,
        exclude_keywords=entry.exclude_keywords,
        wishlist_id=entry.id,
    )
    return {
        "game": entry.model_dump(),
        "fx_rates": fx_rates,
        "in_stock": [it.model_dump() for it in items if it.in_stock],
        "out_of_stock": [it.model_dump() for it in items if not it.in_stock],
        "store_statuses": [st.model_dump() for st in statuses],
    }


async def _run_scrape_all_job(
    entries: List[WishlistEntry],
    include_slow_stores: bool = True,
) -> None:
    from .export_snapshot import load_enabled_snapshot_stores

    global _scrape_progress
    store_ids = list(load_enabled_snapshot_stores(STORE_PREFS_PATH))
    if not include_slow_stores:
        store_ids = [s for s in store_ids if s not in ("amazon_in", "qisahn_sg")]

    sem = asyncio.Semaphore(3)
    blocked_set = set()
    errors_list: List[str] = []

    async def process_one(entry: WishlistEntry) -> None:
        from .export_snapshot import effective_search_params

        if _scrape_cancel_event.is_set():
            return
        async with sem:
            if _scrape_cancel_event.is_set():
                return
            _scrape_progress.current_game = entry.title
            _scrape_progress.current_platform = entry.platform
            _scrape_progress.status_text = f"Scraping {entry.title} ({entry.platform})..."
            try:
                eff_query, eff_aliases = effective_search_params(entry)
                items, statuses, _fx = await run_scrapers_for_query(
                    query=eff_query,
                    platform=entry.platform,
                    aliases=eff_aliases,
                    exclude_keywords=entry.exclude_keywords,
                    wishlist_id=entry.id,
                    store_ids=store_ids,
                )
                _scrape_progress.items_saved += len(items)
                _scrape_progress.in_stock_saved += sum(1 for it in items if it.in_stock)
                for st in statuses:
                    if st.status == "blocked":
                        blocked_set.add(st.store)
                    elif st.status == "error":
                        errors_list.append(f"{entry.title} @ {st.store}: {st.message}")
            except Exception as exc:
                errors_list.append(f"{entry.title}: {exc}")
            finally:
                _scrape_progress.completed_games += 1
                _scrape_progress.blocked_stores = sorted(blocked_set)
                _scrape_progress.errors = errors_list[-12:]

    try:
        await asyncio.gather(*(process_one(e) for e in entries))
        _scrape_progress.status_text = (
            "Cancelled" if _scrape_cancel_event.is_set() else f"Completed {len(entries)} games"
        )
    finally:
        _scrape_progress.running = False
        _scrape_progress.current_game = None
        _scrape_progress.current_platform = None
        _scrape_progress.finished_at = utc_now_iso()


@app.post("/api/scrape/all")
async def start_scrape_all(
    platform: Optional[Platform] = Query(None),
    include_slow_stores: bool = Query(True),
) -> Dict[str, Any]:
    global _scrape_progress, _scrape_task
    if _scrape_progress.running:
        return {"started": False, "reason": "Already running", "progress": _scrape_progress.model_dump()}

    entries = load_wishlist()
    if platform:
        entries = [e for e in entries if e.platform == platform]

    _scrape_cancel_event.clear()
    _scrape_progress = ScrapeProgress(
        running=True,
        job_id=uuid.uuid4().hex[:10],
        total_games=len(entries),
        completed_games=0,
        started_at=utc_now_iso(),
        status_text=f"Starting scrape for {len(entries)} games...",
    )
    _scrape_task = asyncio.create_task(_run_scrape_all_job(entries, include_slow_stores=include_slow_stores))
    return {"started": True, "progress": _scrape_progress.model_dump()}


@app.post("/api/scrape/stop")
async def stop_scrape_all() -> Dict[str, Any]:
    if not _scrape_progress.running:
        return {"stopped": False, "progress": _scrape_progress.model_dump()}
    _scrape_cancel_event.set()
    _scrape_progress.status_text = "Stopping after active requests..."
    return {"stopped": True, "progress": _scrape_progress.model_dump()}


@app.get("/api/scrape/status")
async def get_scrape_status() -> Dict[str, Any]:
    return _scrape_progress.model_dump()


@app.get("/api/insights")
async def get_insights() -> Dict[str, Any]:
    wishlist = load_wishlist()
    latest_by_id = db.get_all_latest_grouped()
    atl_by_id = db.get_all_time_lows()
    cards = generate_smart_insights(wishlist, latest_by_id, atl_by_id)
    return {"count": len(cards), "cards": cards}


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/styles.css")
async def serve_styles() -> FileResponse:
    return FileResponse(str(FRONTEND_DIR / "styles.css"), media_type="text/css")


@app.get("/app.js")
async def serve_app_js() -> FileResponse:
    return FileResponse(str(FRONTEND_DIR / "app.js"), media_type="application/javascript")


@app.get("/prices.json")
async def serve_prices_json() -> Response:
    snap_path = BASE_DIR / "public" / "prices.json"
    if snap_path.exists():
        return FileResponse(str(snap_path), media_type="application/json")
    return JSONResponse({"games": [], "purchased": []})


@app.get("/history.json")
async def serve_history_json() -> Response:
    hist_path = BASE_DIR / "public" / "history.json"
    if hist_path.exists():
        return FileResponse(str(hist_path), media_type="application/json")
    return JSONResponse({})


@app.get("/")
async def serve_dashboard() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend index.html not found")
    return FileResponse(str(index_path))
