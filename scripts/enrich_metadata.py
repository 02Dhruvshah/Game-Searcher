"""One-time offline/polite metadata enrichment CLI for DiscVault.

Populates missing fields in data/wishlist.json and data/purchased.json:
  1. Static confirmed PS5 upgrade info (free/paid/none + fee INR + note)
  2. PS4-on-PS5 BC performance via backwards-compatible.com (.cache/bc/ cached)
  3. Optional RAWG genre tags via --rawg-key / RAWG_API_KEY (.cache/rawg/ cached)
  4. Optional PSN Store India URL & concept ID discovery via --discover-psn

Usage examples:
  python scripts/enrich_metadata.py
  python scripts/enrich_metadata.py --discover-psn --limit 15
  python scripts/enrich_metadata.py --rawg-key YOUR_KEY --force
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.config import DEFAULT_HEADERS, PURCHASED_PATH, WISHLIST_PATH
from backend.matcher import normalize_title_for_dedupe, strip_accents

CACHE_DIR = ROOT_DIR / ".cache"
BC_CACHE_DIR = CACHE_DIR / "bc"
RAWG_CACHE_DIR = CACHE_DIR / "rawg"
PSN_DISCOVER_CACHE_DIR = CACHE_DIR / "psn_discover"
UNMATCHED_PERF_PATH = Path(__file__).resolve().parent / "unmatched_perf.txt"
METADATA_SOURCES_PATH = ROOT_DIR / "data" / "metadata_sources.json"

CANONICAL_GENRES = {
    "Action",
    "Adventure",
    "Co-op",
    "Fighting",
    "FPS",
    "Horror",
    "LEGO",
    "Open World",
    "Platformer",
    "Racing",
    "RPG",
    "Shooter",
    "Stealth",
    "Story",
}

RAWG_TAG_MAP = {
    "action": "Action",
    "adventure": "Adventure",
    "role-playing-games-rpg": "RPG",
    "rpg": "RPG",
    "shooter": "Shooter",
    "first-person": "FPS",
    "fps": "FPS",
    "horror": "Horror",
    "survival-horror": "Horror",
    "stealth": "Stealth",
    "open-world": "Open World",
    "platformer": "Platformer",
    "racing": "Racing",
    "fighting": "Fighting",
    "co-op": "Co-op",
    "story-rich": "Story",
    "narrative": "Story",
    "lego": "LEGO",
}

# Confirmed PS5 physical disc upgrade metadata only; unconfirmed fees stay None/blank.
CONFIRMED_PS5_UPGRADES: Dict[str, Tuple[str, Optional[int], str]] = {
    # Confirmed Paid Upgrades (exact INR amounts)
    "the-last-of-us-part-ii-ps4": ("paid", 500, "Paid PS5 Remastered upgrade (₹500)"),
    "gran-turismo-7-ps4": ("paid", 1000, "Paid PS5 Standard Edition upgrade (₹1,000)"),
    "death-stranding-ps4": ("paid", 500, "Paid PS5 Director's Cut upgrade (₹500)"),
    "days-gone-ps4": ("paid", 500, "Paid PS5 Remastered upgrade (₹500)"),
    "uncharted-4-a-thiefs-end-ps4": ("paid", 500, "Paid Legacy of Thieves PS5 upgrade (₹500)"),
    "uncharted-the-lost-legacy-ps4": ("paid", 500, "Paid Legacy of Thieves PS5 upgrade (₹500)"),
    "ghost-of-tsushima-ps4": ("paid", 2497, "Paid PS5 Director's Cut upgrade from base PS4 (₹2,497)"),
    "ghost-of-tsushima-directors-cut-ps4": ("paid", None, "Paid PS5 upgrade available on PlayStation Store"),
    "horizon-zero-dawn-ps4": ("paid", None, "Paid PS5 Remastered upgrade available on PlayStation Store"),
    "horizon-zero-dawn-complete-edition-ps4": ("paid", None, "Paid PS5 Remastered upgrade available on PlayStation Store"),
    "god-of-war-ragnarok-ps4": ("paid", None, "Paid PS5 Standard upgrade available on PlayStation Store"),
    # Confirmed Free Upgrades
    "marvels-spider-man-miles-morales-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "horizon-forbidden-west-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "sackboy-a-big-adventure-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "final-fantasy-vii-remake-ps4": ("free", 0, "Free PS5 Intergrade digital upgrade (excludes Intermission DLC)"),
    "resident-evil-2-ps4": ("free", 0, "Free PS5 next-gen upgrade via disc"),
    "resident-evil-3-ps4": ("free", 0, "Free PS5 next-gen upgrade via disc"),
    "resident-evil-4-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "resident-evil-7-biohazard-ps4": ("free", 0, "Free PS5 next-gen upgrade via disc"),
    "resident-evil-village-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "sifu-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "assassins-creed-valhalla-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "assassins-creed-mirage-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "hitman-3-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "lego-star-wars-the-skywalker-saga-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "the-witcher-3-wild-hunt-ps4": ("free", 0, "Free PS5 Complete Edition next-gen update via disc"),
    "cyberpunk-2077-ps4": ("free", 0, "Free PS5 next-gen digital upgrade via disc"),
    "fallout-4-ps4": ("free", 0, "Free PS5 next-gen update via disc"),
    "watch-dogs-legion-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    "far-cry-6-ps4": ("free", 0, "Free PS5 digital upgrade via disc"),
    # Confirmed PS4-Only / No Separate PS5 Disc Upgrade (may still receive BC 60fps patch)
    "bloodborne-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 version)"),
    "god-of-war-2018-ps4": ("none", None, "60 FPS PS5 BC patch on PS4 disc (no native PS5 SKU)"),
    "red-dead-redemption-ii-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "driveclub-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "the-order-1886-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "the-last-guardian-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "shadow-of-the-colossus-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "gravity-rush-remastered-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "gravity-rush-2-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "medievil-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "concrete-genie-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "tearaway-unfolded-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "dreams-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "wipeout-omega-collection-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "gran-turismo-sport-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "infamous-first-light-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "infamous-second-son-ps4": ("none", None, "60 FPS PS5 BC on PS4 disc (no native PS5 SKU)"),
    "killzone-shadow-fall-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "knack-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "knack-ii-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "batman-return-to-arkham-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "batman-arkham-knight-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "batman-arkham-collection-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "dark-souls-trilogy-ps4": ("none", None, "PS4 backwards compatible 60 FPS (no native PS5 SKU)"),
    "dishonored-definitive-edition-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "dishonored-2-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "dishonored-death-of-the-outsider-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "prey-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "bioshock-the-collection-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "mafia-trilogy-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "heavy-rain-beyond-two-souls-collection-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
    "detroit-become-human-ps4": ("none", None, "PS4 backwards compatible only (no native PS5 SKU)"),
}


def _safe_cache_key(name: str) -> str:
    return re.sub(r"[^a-z0-9._-]+", "_", name.lower()).strip("_")[:100] or "item"


def _strip_year_suffix(title: str) -> str:
    return re.sub(r"\s*\((?:19|20)\d{2}\)\s*$", "", title or "").strip()


def pick_best_bc_search_href(search_html: str, target_title: str) -> Optional[str]:
    """Select matching `/games/.../` detail href from backwards-compatible.com search HTML."""
    soup = BeautifulSoup(search_html or "", "lxml")
    target_norm = normalize_title_for_dedupe(target_title)
    if not target_norm:
        return None

    best_href: Optional[str] = None
    best_score = 0
    for a in soup.select("a[href*='/games/']"):
        href = str(a.get("href") or "").strip()
        if not href.startswith("/games/"):
            continue
        # First text chunk or heading inside card avoids trailing tag chips ("Updated for PS5")
        heading = a.select_one("h2, h3, h4, .title, strong")
        raw_txt = heading.get_text(" ", strip=True) if heading else a.get_text(" ", strip=True)
        for badge_word in (
            "Updated for PS5",
            "PS5 Compatible",
            "Performs best on PS5",
            "Locked 60 FPS",
            "Native 4K",
            "Sony Exclusive",
            "DualSense",
            "Ray tracing",
            "PS5 Issues",
            "HDR",
        ):
            raw_txt = raw_txt.split(badge_word)[0].strip()
        cand_norm = normalize_title_for_dedupe(_strip_year_suffix(raw_txt))
        if not cand_norm:
            continue
        if cand_norm == target_norm:
            return href
        slug_norm = normalize_title_for_dedupe(_strip_year_suffix(href.strip("/").split("/")[-1].replace("-", " ")))
        if slug_norm == target_norm:
            return href
        if target_norm in cand_norm and abs(len(cand_norm) - len(target_norm)) <= 12:
            score = 2
            if score > best_score:
                best_score = score
                best_href = href
    return best_href


def extract_bc_data_from_html(detail_html: str) -> Tuple[str, List[str]]:
    """
    Parse verified feature rows (`.det-p` + `.det-a`) and PS5 BC `.info-table` resolution/FPS
    from backwards-compatible.com game HTML into `(ps5_perf, ps5_features)`.
    """
    soup = BeautifulSoup(detail_html or "", "lxml")
    feat_flags: Dict[str, bool] = {}

    for tab in soup.select(".det-tab"):
        labels = tab.select(".det-p")
        vals = tab.select(".det-a")
        for lbl_el, val_el in zip(labels, vals):
            lbl = lbl_el.get_text(" ", strip=True).lower()
            val_low = val_el.get_text(" ", strip=True).lower()
            is_yes = "yes" in val_low or bool(val_el.select_one(".fa-check-circle"))
            feat_flags[lbl] = is_yes

    # Parse BC performance table specifically under 'Playstation 5' (not 'Playstation 5 Native')
    ps5_bc_rows: List[Tuple[str, str]] = []
    ps5_native_rows: List[Tuple[str, str]] = []
    for h3 in soup.select("h3.tab"):
        tab_txt = h3.get_text(" ", strip=True).lower()
        table = h3.find_next_sibling("div", class_="info-table")
        if table is None:
            continue
        res_els = table.select(".o-res")
        fps_els = table.select(".o-fps")
        pairs = [(r.get_text(" ", strip=True), f.get_text(" ", strip=True)) for r, f in zip(res_els, fps_els)]
        if "playstation 5 native" in tab_txt:
            ps5_native_rows.extend(pairs)
        elif "playstation 5" in tab_txt:
            ps5_bc_rows.extend(pairs)

    features: List[str] = []
    has_bc_60 = False
    has_bc_30 = False
    has_4k = False

    for res_txt, fps_txt in ps5_bc_rows:
        res_low = res_txt.lower()
        fps_low = fps_txt.lower()
        if "2160p" in res_low:
            has_4k = True
        if "120" in fps_low and "fps" in fps_low:
            has_bc_60 = True
            if "120 FPS" not in features:
                features.append("120 FPS")
        elif "60" in fps_low and "fps" in fps_low:
            has_bc_60 = True
            tag = "Locked 60 FPS" if "locked" in fps_low else "60 FPS"
            if tag not in features:
                features.append(tag)
        elif "30" in fps_low and "fps" in fps_low:
            has_bc_30 = True
            tag = "Locked 30 FPS" if "locked" in fps_low else "30 FPS"
            if tag not in features:
                features.append(tag)

    # Secondary check for header tags if info-table omitted explicit PS5 table
    if not ps5_bc_rows:
        for sp in soup.select(".compatible, span.badge, .tags span"):
            txt = sp.get_text(" ", strip=True)
            low = txt.lower()
            if "60 fps" in low:
                has_bc_60 = True
                if "Locked 60 FPS" not in features:
                    features.append("Locked 60 FPS")
            elif "30 fps" in low:
                has_bc_30 = True

    if has_4k and "Native 4K" not in features:
        features.append("Native 4K")
    if feat_flags.get("hdr"):
        features.append("HDR")
    if feat_flags.get("dualsense features"):
        features.append("DualSense")
    if feat_flags.get("ray tracing"):
        features.append("Ray tracing")
    if feat_flags.get("unpatch"):
        features.append("Unpatch Available")
    if feat_flags.get("ps5 issues"):
        features.append("PS5 Issues")

    # Classify overall PS4-on-PS5 BC state cleanly
    if feat_flags.get("ps5 issues"):
        ps5_perf = "ps5_issues"
    elif has_bc_60:
        ps5_perf = "bc_60"
    elif has_bc_30:
        ps5_perf = "bc_30"
    elif feat_flags.get("separate ps5 version") and ps5_native_rows:
        ps5_perf = "native_ps5"
    else:
        ps5_perf = "unverified"

    # Deduplicate features preserving order
    dedup_features = list(dict.fromkeys(features))
    return ps5_perf, dedup_features


def map_rawg_tags(rawg_payload: Dict[str, Any]) -> List[str]:
    """Map RAWG genres and tags into DiscVault canonical tags."""
    out: List[str] = []
    for group_key in ("genres", "tags"):
        for item in rawg_payload.get(group_key) or []:
            if not isinstance(item, dict):
                continue
            slug = str(item.get("slug") or item.get("name") or "").lower().strip().replace(" ", "-")
            mapped = RAWG_TAG_MAP.get(slug)
            if mapped and mapped in CANONICAL_GENRES and mapped not in out:
                out.append(mapped)
    return out[:5]


def _load_bc_sitemap_index(client: httpx.Client, state: Dict[str, float]) -> Dict[str, str]:
    """Build normalized-title -> /games/.../ path map from cached backwards-compatible.com sitemap.xml."""
    BC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = BC_CACHE_DIR / "sitemap.xml"
    xml_txt = ""
    if cache_file.exists():
        xml_txt = cache_file.read_text(encoding="utf-8", errors="ignore")
    else:
        try:
            r = client.get("https://www.backwards-compatible.com/sitemap.xml")
            state["last_bc_ts"] = time.monotonic()
            if r.status_code == 200:
                xml_txt = r.text
                cache_file.write_text(xml_txt, encoding="utf-8")
        except Exception:
            pass
    mapping: Dict[str, str] = {}
    for loc in re.findall(r"<loc>(https://www\.backwards-compatible\.com(/games/[^<]+))</loc>", xml_txt):
        path = loc[1]
        slug = path.strip("/").split("/")[-1].replace("-", " ")
        norm = normalize_title_for_dedupe(_strip_year_suffix(slug))
        if norm and norm not in mapping:
            mapping[norm] = path
        # Also map without trailing year digits (e.g., "god of war 2018" -> "god of war")
        no_yr = re.sub(r"\s+(?:19|20)\d{2}$", "", norm).strip()
        if no_yr and no_yr not in mapping:
            mapping[no_yr] = path
    return mapping


def _fetch_bc_cached(client: httpx.Client, url: str, cache_name: str, state: Dict[str, float]) -> Optional[str]:
    BC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = BC_CACHE_DIR / f"{_safe_cache_key(cache_name)}.html"
    if cache_file.exists():
        return cache_file.read_text(encoding="utf-8", errors="ignore")

    elapsed = time.monotonic() - state["last_bc_ts"]
    if elapsed < 2.0:
        time.sleep(2.0 - elapsed)
    try:
        resp = client.get(url)
        state["last_bc_ts"] = time.monotonic()
        if resp.status_code == 200:
            cache_file.write_text(resp.text, encoding="utf-8")
            return resp.text
    except Exception:
        state["last_bc_ts"] = time.monotonic()
    return None


def _enrich_rawg_tags(client: httpx.Client, title: str, api_key: str, state: Dict[str, float]) -> List[str]:
    RAWG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = RAWG_CACHE_DIR / f"{_safe_cache_key(title)}.json"
    data: Optional[Dict[str, Any]] = None
    if cache_file.exists():
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            data = None
    if data is None:
        elapsed = time.monotonic() - state["last_rawg_ts"]
        if elapsed < 0.8:
            time.sleep(0.8 - elapsed)
        try:
            resp = client.get(
                "https://api.rawg.io/api/games",
                params={"key": api_key, "search": strip_accents(title), "page_size": 3, "platforms": "18,187"},
            )
            state["last_rawg_ts"] = time.monotonic()
            if resp.status_code == 200:
                data = resp.json()
                cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except Exception:
            state["last_rawg_ts"] = time.monotonic()
    if not data:
        return []
    results = data.get("results") or []
    target_norm = normalize_title_for_dedupe(title)
    for res in results:
        if normalize_title_for_dedupe(str(res.get("name") or "")) == target_norm:
            return map_rawg_tags(res)
    return map_rawg_tags(results[0]) if results else []


async def _discover_psn_india(records: List[Dict[str, Any]], force: bool = False, limit: Optional[int] = None) -> int:
    from playwright.async_api import async_playwright

    PSN_DISCOVER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    targets = [r for r in records if force or not r.get("psn_in_url")]
    if limit is not None and limit > 0:
        targets = targets[:limit]
    if not targets:
        return 0

    updated = 0
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--disable-dev-shm-usage"])
        context = await browser.new_context(
            user_agent=DEFAULT_HEADERS["User-Agent"],
            locale="en-IN",
            viewport={"width": 1280, "height": 800},
        )
        page = await context.new_page()
        try:
            for idx, rec in enumerate(targets, 1):
                q = str(rec.get("search_query") or rec.get("title") or "").strip()
                plat = str(rec.get("platform") or "PS4").upper()
                target_norm = normalize_title_for_dedupe(str(rec.get("title") or q))
                cache_file = PSN_DISCOVER_CACHE_DIR / f"{_safe_cache_key(rec['id'])}.json"

                cached_hit: Optional[Dict[str, Any]] = None
                if not force and cache_file.exists():
                    try:
                        cached_hit = json.loads(cache_file.read_text(encoding="utf-8"))
                    except Exception:
                        cached_hit = None

                if cached_hit and cached_hit.get("psn_in_url"):
                    rec["psn_in_url"] = cached_hit["psn_in_url"]
                    if cached_hit.get("psn_concept_id"):
                        rec["psn_concept_id"] = str(cached_hit["psn_concept_id"])
                    updated += 1
                    continue

                gql_search: List[Dict[str, Any]] = []

                async def on_resp(resp) -> None:
                    if "playstation.com/api/graphql" in resp.url and "getSearchResults" in resp.url:
                        try:
                            gql_search.append(await resp.json())
                        except Exception:
                            pass

                page.on("response", on_resp)
                try:
                    await asyncio.sleep(2.2)
                    search_url = f"https://store.playstation.com/en-in/search/{quote_plus(strip_accents(q))}"
                    await page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
                    await page.wait_for_timeout(3000)
                    anchors = await page.eval_on_selector_all(
                        "a[href*='/en-in/product/'], a[href*='/en-in/concept/']",
                        "els => els.slice(0, 14).map(e => ({href: e.getAttribute('href') || '', text: (e.innerText || '').trim()}))",
                    )

                    # Collect structured items from BOTH intercepted GraphQL XHRs and SSR __NEXT_DATA__ Apollo cache
                    gql_results: List[Dict[str, Any]] = []
                    for payload in gql_search:
                        items = (((payload.get("data") or {}).get("universalSearch") or {}).get("results") or [])
                        if isinstance(items, list):
                            gql_results.extend(items)
                    try:
                        next_apollo = await page.evaluate("""() => {
                          const el = document.getElementById('__NEXT_DATA__');
                          if (!el) return [];
                          try {
                            const data = JSON.parse(el.textContent || '{}');
                            const cache = data?.props?.apolloState || {};
                            return Object.values(cache).filter(v => v && typeof v === 'object' && v.__typename === 'Product');
                          } catch { return []; }
                        }""")
                        if isinstance(next_apollo, list):
                            gql_results.extend(next_apollo)
                    except Exception:
                        pass

                    best_href: Optional[str] = None
                    best_concept_id: Optional[str] = None
                    best_score = -1

                    # 1. Prefer structured GraphQL/Apollo Product items (exact classification & platform)
                    allowed_cls = {"FULL_GAME", "GAME_BUNDLE", "EDITION", "PREMIUM_EDITION"}
                    bad_sku_re = re.compile(r"(?:unlock|costume|demo|trial|soundtrack|avatar|theme|seasonpass|addon|dlc|ost)", re.I)
                    for item in gql_results:
                        if not isinstance(item, dict):
                            continue
                        pid_or_cid = str(item.get("id") or "").strip()
                        name = str(item.get("name") or "").strip()
                        cls = str(item.get("storeDisplayClassification") or "").upper()
                        item_plats = [str(x).upper() for x in (item.get("platforms") or [])]
                        if not pid_or_cid or not name:
                            continue
                        if bad_sku_re.search(pid_or_cid):
                            continue
                        if cls and cls not in allowed_cls:
                            continue
                        low_name = name.lower()
                        if any(bad in low_name for bad in ("soundtrack", "avatar", "season pass", "add-on", "dlc", "costume", "upgrade", "demo", "trial")) and "upgrade" not in target_norm:
                            continue
                        cand_norm = normalize_title_for_dedupe(name)
                        if not cand_norm:
                            continue
                        if cand_norm != target_norm and target_norm not in cand_norm:
                            continue
                        score = 20 if cand_norm == target_norm else 10
                        if cls == "FULL_GAME":
                            score += 5
                        if plat in item_plats:
                            score += 8
                        elif item_plats and plat not in item_plats:
                            continue
                        if plat == "PS5" and "PPSA" in pid_or_cid:
                            score += 4
                        elif plat == "PS4" and "CUSA" in pid_or_cid:
                            score += 4
                        if pid_or_cid.isdigit():
                            best_concept_id = best_concept_id or pid_or_cid
                        if score > best_score:
                            best_score = score
                            best_href = f"/en-in/concept/{pid_or_cid}" if pid_or_cid.isdigit() else f"/en-in/product/{pid_or_cid}"
                            cid_obj = (item.get("concept") or {}).get("id")
                            if cid_obj:
                                best_concept_id = str(cid_obj)

                    # 2. DOM anchor fallback if universalSearch/Apollo returned empty
                    if not best_href:
                        for a in anchors:
                            href = str(a.get("href") or "")
                            if bad_sku_re.search(href):
                                continue
                            lines = [ln.strip() for ln in str(a.get("text") or "").splitlines() if ln.strip()]
                            txt = lines[0] if lines else ""
                            full_txt_low = " ".join(lines).lower()
                            cand_norm = normalize_title_for_dedupe(txt)
                            if not cand_norm:
                                continue
                            if any(bad in full_txt_low for bad in ("soundtrack", "avatar", "season pass", "add-on", "dlc", "costume", "demo", "trial", "free")) and "add-on" in full_txt_low:
                                continue
                            if any(bad in full_txt_low for bad in ("soundtrack", "avatar", "season pass", "costume", "demo", "trial")):
                                continue
                            if cand_norm != target_norm and target_norm not in cand_norm:
                                continue
                            score = 10 if cand_norm == target_norm else 5
                            if plat == "PS5" and "PPSA" in href:
                                score += 4
                            elif plat == "PS4" and "CUSA" in href:
                                score += 4
                            elif "/concept/" in href:
                                score += 1
                            if score > best_score:
                                best_score = score
                                best_href = href

                    if best_href:
                        full_url = best_href if best_href.startswith("http") else f"https://store.playstation.com{best_href}"
                        concept_id: Optional[str] = best_concept_id
                        m_cid = re.search(r"/concept/(\d+)", full_url)
                        if m_cid:
                            concept_id = m_cid.group(1)

                        rec["psn_in_url"] = full_url
                        if concept_id:
                            rec["psn_concept_id"] = concept_id
                        cache_file.write_text(
                            json.dumps({"psn_in_url": full_url, "psn_concept_id": concept_id}),
                            encoding="utf-8",
                        )
                        updated += 1
                        print(f"[PSN {idx}/{len(targets)}] {rec['id']} -> {full_url} (concept={concept_id})")
                except Exception as exc:
                    print(f"[WARN] PSN discover failed for {rec['id']}: {exc}")
                finally:
                    try:
                        page.remove_listener("response", on_resp)
                    except Exception:
                        pass
        finally:
            await context.close()
            await browser.close()
    return updated


def run_enrichment(
    force: bool = False,
    rawg_key: str = "",
    discover_psn: bool = False,
    skip_bc: bool = False,
    limit: Optional[int] = None,
) -> Dict[str, Any]:
    wishlist = json.loads(WISHLIST_PATH.read_text(encoding="utf-8"))
    purchased = json.loads(PURCHASED_PATH.read_text(encoding="utf-8"))

    all_records = wishlist + purchased
    upgrade_updates = 0
    bc_updates = 0
    rawg_updates = 0
    unmatched_bc: List[str] = []
    rate_state = {"last_bc_ts": 0.0, "last_rawg_ts": 0.0}
    bc_sitemap_map: Optional[Dict[str, str]] = None

    with httpx.Client(headers=DEFAULT_HEADERS, timeout=15.0, follow_redirects=True) as client:
        if not skip_bc:
            bc_sitemap_map = _load_bc_sitemap_index(client, rate_state)
        net_count = 0
        for idx, rec in enumerate(all_records):
            rid = str(rec["id"])
            title = str(rec["title"])
            plat = str(rec.get("platform") or "PS4").upper()

            # 1. Static Confirmed PS5 Upgrade Info (always apply fast in-memory across entire catalog)
            if rid in CONFIRMED_PS5_UPGRADES:
                u_type, u_price, u_note = CONFIRMED_PS5_UPGRADES[rid]
                if force or not rec.get("ps5_upgrade"):
                    rec["ps5_upgrade"] = u_type
                    upgrade_updates += 1
                if force or rec.get("ps5_upgrade_price_inr") is None:
                    if u_price is not None:
                        rec["ps5_upgrade_price_inr"] = int(u_price)
                if force or not rec.get("ps5_upgrade_note"):
                    if u_note:
                        rec["ps5_upgrade_note"] = u_note

            if plat == "PS5":
                if force or not rec.get("ps5_perf"):
                    rec["ps5_perf"] = "native_ps5"
                continue

            if limit is not None and limit > 0 and net_count >= limit:
                continue

            # 2. PS4-on-PS5 Performance (backwards-compatible.com)
            if not skip_bc and (force or not rec.get("ps5_perf")):
                net_count += 1
                q = str(rec.get("search_query") or title).strip()
                norm_title = normalize_title_for_dedupe(_strip_year_suffix(title))
                href = (bc_sitemap_map or {}).get(norm_title)
                if not href and q != title:
                    href = (bc_sitemap_map or {}).get(normalize_title_for_dedupe(_strip_year_suffix(q)))
                if not href:
                    search_url = f"https://www.backwards-compatible.com/search/?q={quote_plus(strip_accents(q))}"
                    s_html = _fetch_bc_cached(client, search_url, f"search_{rid}", rate_state)
                    href = pick_best_bc_search_href(s_html or "", title) if s_html else None
                if href:
                    detail_html = _fetch_bc_cached(
                        client,
                        f"https://www.backwards-compatible.com{href}",
                        f"detail_{rid}",
                        rate_state,
                    )
                    if detail_html:
                        perf, feats = extract_bc_data_from_html(detail_html)
                        rec["ps5_perf"] = perf
                        if feats and (force or not rec.get("ps5_features")):
                            rec["ps5_features"] = feats
                        bc_updates += 1
                    else:
                        unmatched_bc.append(f"{rid} | {title}")
                else:
                    unmatched_bc.append(f"{rid} | {title}")

            # 3. Optional RAWG Genre Tags
            if rawg_key and (force or not rec.get("tags")):
                rawg_tags = _enrich_rawg_tags(client, title, rawg_key, rate_state)
                if rawg_tags:
                    existing = list(rec.get("tags") or [])
                    merged = existing + [t for t in rawg_tags if t not in existing]
                    rec["tags"] = merged
                    rawg_updates += 1

    psn_updates = 0
    if discover_psn:
        psn_updates = asyncio.run(_discover_psn_india(all_records, force=force, limit=limit))

    WISHLIST_PATH.write_text(json.dumps(wishlist, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    PURCHASED_PATH.write_text(json.dumps(purchased, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not skip_bc:
        UNMATCHED_PERF_PATH.write_text(
            "\n".join(sorted(set(unmatched_bc))) + ("\n" if unmatched_bc else ""),
            encoding="utf-8",
        )

    if rawg_key:
        src_meta = {}
        if METADATA_SOURCES_PATH.exists():
            try:
                src_meta = json.loads(METADATA_SOURCES_PATH.read_text(encoding="utf-8"))
            except Exception:
                src_meta = {}
        src_meta["rawg_attribution"] = True
        METADATA_SOURCES_PATH.write_text(json.dumps(src_meta, indent=2) + "\n", encoding="utf-8")

    return {
        "wishlist_count": len(wishlist),
        "purchased_count": len(purchased),
        "upgrade_updates": upgrade_updates,
        "bc_updates": bc_updates,
        "bc_unmatched": len(unmatched_bc),
        "rawg_updates": rawg_updates,
        "psn_updates": psn_updates,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich DiscVault wishlist and purchased metadata cleanly")
    parser.add_argument("--force", action="store_true", help="Overwrite existing non-empty fields")
    parser.add_argument("--rawg-key", default=os.environ.get("RAWG_API_KEY", ""), help="Optional RAWG API key for empty tags")
    parser.add_argument("--discover-psn", action="store_true", help="Discover en-in PlayStation Store URLs via Playwright")
    parser.add_argument("--skip-bc", action="store_true", help="Skip backwards-compatible.com scraping")
    parser.add_argument("--limit", type=int, default=None, help="Only process first N combined entries")
    args = parser.parse_args()

    summary = run_enrichment(
        force=args.force,
        rawg_key=args.rawg_key.strip(),
        discover_psn=args.discover_psn,
        skip_bc=args.skip_bc,
        limit=args.limit,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
