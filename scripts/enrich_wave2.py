from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config import BASE_DIR, DEFAULT_HEADERS, PURCHASED_PATH, WISHLIST_PATH
from backend.matcher import (
    DISTINCT_SUBTITLE_TOKENS,
    ROMAN_TO_ARABIC,
    core_tokens,
    normalize_text,
    normalize_title_for_dedupe,
    strip_accents,
)

CACHE_DIR = BASE_DIR / ".cache" / "wave2"
MANUAL_PRESERVATION_PATH = BASE_DIR / "data" / "manual_preservation.json"
VALID_OFFLINE_STATUSES = ("playable", "patch_required", "online_required")

HLTB_SEARCH_ALIASES: Dict[str, str] = {
    "dragons-crown-pro-ps4": "Dragon's Crown",
    "nier-automata-ps4": "NieR: Automata",
    "lego-ninjago-movie-video-game-ps4": "The LEGO Ninjago Movie Videogame",
}

STEAM_POLITE_DELAY_S = 0.6
STEAM_NON_GAME_RE = re.compile(
    r"\b(?:"
    r"soundtrack|ost|art\s*book|digital\s+artbook|digital\s+comic|"
    r"bonus\s+content|season\s+pass|expansion\s+pass|expansion\s+pack|"
    r"dlc|add[\s-]*on|upgrade\s+pack|costume\s+pack|starter\s+pack|"
    r"weapon\s+pack|skin\s+pack|cosmetic|wallpaper|compendium|"
    r"demo|playtest|beta|dedicated\s+server|sdk|mod\s+tools|benchmark|"
    r"pre[\s-]*purchase"
    r")\b",
    re.I,
)
STEAM_EDITION_STRIP_RE = re.compile(
    r"\b(?:"
    r"standard\s+edition|digital\s+deluxe\s+edition|deluxe\s+edition|"
    r"ultimate\s+edition|gold\s+edition|complete\s+edition|"
    r"definitive\s+edition|game\s+of\s+the\s+year\s+edition|goty|"
    r"game\s+of\s+the\s+yorha\s+edition|director'?s\s+cut|"
    r"remastered|royal\s+edition|pc\s+edition|playstation\s*[45]|ps\s*[45]"
    r")\b",
    re.I,
)
STEAM_BUNDLE_WORDS = ("collection", "trilogy", "anthology", "pack", "bundle", "double")


def _cache_read(bucket: str, key: str) -> Optional[Any]:
    path = CACHE_DIR / bucket / f"{hashlib.sha256(key.encode('utf-8')).hexdigest()[:24]}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _cache_write(bucket: str, key: str, payload: Any) -> None:
    d = CACHE_DIR / bucket
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{hashlib.sha256(key.encode('utf-8')).hexdigest()[:24]}.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _clean_lookup_title(title: str) -> str:
    s = re.sub(
        r"\b(?:Game of the Year Edition|Definitive Edition|Complete Edition|Director'?s Cut|Remastered|Remake|Royal Edition)\b",
        "",
        str(title or ""),
        flags=re.I,
    )
    return re.sub(r"\s+", " ", s).strip()


def select_best_hltb_result(
    target_title: str,
    results: Sequence[Any],
    alias_title: Optional[str] = None,
) -> Optional[Any]:
    """Select the HLTB entry only if its title strictly matches target_title or explicit alias_title."""
    if not target_title or not results:
        return None
    t_dedupe, t_tokens = _steam_norm_pair(target_title)
    t_clean_dedupe, t_clean_tokens = _steam_norm_pair(_clean_lookup_title(target_title))
    refs: List[Tuple[str, List[str]]] = [
        (t_dedupe, t_tokens),
        (t_clean_dedupe, t_clean_tokens),
    ]
    if alias_title:
        refs.append(_steam_norm_pair(alias_title))
    if not t_dedupe:
        return None

    best_obj: Optional[Any] = None
    best_rank = (-1.0, -1.0)

    for cand in results:
        if isinstance(cand, dict):
            raw_name = str(cand.get("game_name") or cand.get("name") or "").strip()
            hltb_sim = float(cand.get("similarity") or 0.0)
        else:
            raw_name = str(getattr(cand, "game_name", None) or getattr(cand, "name", "") or "").strip()
            hltb_sim = float(getattr(cand, "similarity", 0.0) or 0.0)
        if not raw_name:
            continue

        c_dedupe, c_tokens = _steam_norm_pair(raw_name)
        if not c_dedupe or not c_tokens:
            continue

        # Test against raw target, edition-cleaned target, and explicit curated HLTB alias
        matched_score = 0.0
        for ref_dedupe, ref_tokens in refs:
            if not ref_dedupe or not ref_tokens:
                continue
            ref_nums = {t for t in ref_tokens if t.isdigit()}
            c_nums = {t for t in c_tokens if t.isdigit()}
            if (c_nums - ref_nums - {"1"}) or (ref_nums - c_nums - {"1"}):
                continue

            ref_set = set(ref_tokens)
            c_set = set(c_tokens)
            # Require identical core words or strict containment where no unrelated words appear
            if ref_dedupe == c_dedupe:
                matched_score = 1.0
                break
            if not (ref_set <= c_set and c_set <= ref_set):
                # Allow at most 1 non-distinct token difference only if ordered similarity >= 0.90
                extra = (c_set - ref_set) | (ref_set - c_set)
                if len(extra) > 1 or (extra & DISTINCT_SUBTITLE_TOKENS):
                    continue
                ratio = difflib.SequenceMatcher(None, ref_dedupe, c_dedupe).ratio()
                if ratio < 0.90:
                    continue
                matched_score = max(matched_score, ratio)
            else:
                # Same token set: check word order too so "Days Gone" never matches "Long Gone Days"
                ratio = difflib.SequenceMatcher(None, ref_dedupe, c_dedupe).ratio()
                if ratio < 0.85:
                    continue
                matched_score = max(matched_score, ratio)

        if matched_score <= 0.0:
            continue
        rank = (round(matched_score, 4), hltb_sim)
        if rank > best_rank:
            best_rank = rank
            best_obj = cand

    return best_obj


def enrich_hltb_entry(entry: Dict[str, Any], force: bool = False) -> bool:
    """Populate hltb_main_hrs and hltb_extra_hrs via optional howlongtobeatpy."""
    if not force and entry.get("hltb_main_hrs") is not None:
        return False
    eid = str(entry.get("id") or "").strip()
    title = str(entry.get("title") or "").strip()
    if not title:
        return False
    alias_title = HLTB_SEARCH_ALIASES.get(eid)
    lookup_title = alias_title or _clean_lookup_title(title) or title
    cache_key = lookup_title.lower()

    cached = None if force else _cache_read("hltb", cache_key)
    if isinstance(cached, dict):
        changed = False
        if cached.get("main") is not None and (force or entry.get("hltb_main_hrs") is None):
            entry["hltb_main_hrs"] = round(float(cached["main"]), 1)
            changed = True
        if cached.get("extra") is not None and (force or entry.get("hltb_extra_hrs") is None):
            entry["hltb_extra_hrs"] = round(float(cached["extra"]), 1)
            changed = True
        return changed

    try:
        from howlongtobeatpy import HowLongToBeat  # type: ignore[import-not-found]
    except ImportError:
        print(
            "[WARN] Optional dependency 'howlongtobeatpy' is not installed. "
            "Install locally with `pip install howlongtobeatpy` to enable --hltb."
        )
        return False

    time.sleep(1.2)
    try:
        results = HowLongToBeat().search(lookup_title) or []
        best = select_best_hltb_result(title, results, alias_title=alias_title)
        main_hrs = getattr(best, "main_story", None) if best else None
        extra_hrs = getattr(best, "main_extra", None) if best else None
        main_val = round(float(main_hrs), 1) if main_hrs and float(main_hrs) > 0 else None
        extra_val = round(float(extra_hrs), 1) if extra_hrs and float(extra_hrs) > 0 else None
        _cache_write("hltb", cache_key, {"main": main_val, "extra": extra_val})
        changed = False
        if main_val is not None and (force or entry.get("hltb_main_hrs") is None):
            entry["hltb_main_hrs"] = main_val
            changed = True
        if extra_val is not None and (force or entry.get("hltb_extra_hrs") is None):
            entry["hltb_extra_hrs"] = extra_val
            changed = True
        return changed
    except Exception as exc:
        print(f"[WARN] HLTB lookup failed for '{title}': {exc}")
        return False


def is_steam_non_game_candidate(candidate_name: str, target_title: str) -> bool:
    """Reject DLC, soundtracks, demos, playtests, tools, and bundle noise unless requested by target."""
    cand_clean = strip_accents(candidate_name or "").lower()
    targ_clean = strip_accents(target_title or "").lower()
    if not cand_clean:
        return True
    for m in STEAM_NON_GAME_RE.finditer(cand_clean):
        tok = m.group(0).strip()
        if not re.search(rf"\b{re.escape(tok)}\b", targ_clean):
            return True
    if not any(w in targ_clean for w in STEAM_BUNDLE_WORDS):
        if any(re.search(rf"\b{w}\b", cand_clean) for w in ("bundle", "pack", "trilogy", "collection", "anthology")):
            return True
    return False


def _steam_norm_pair(title: str) -> Tuple[str, List[str]]:
    clean = strip_accents(title or "").replace("™", "").replace("®", "").replace("©", "")
    clean = re.sub(r"\bvideogame\b", "video game", clean, flags=re.I)
    clean = STEAM_EDITION_STRIP_RE.sub(" ", clean)
    dedupe = normalize_title_for_dedupe(clean)
    tokens = [ROMAN_TO_ARABIC.get(t, t) for t in core_tokens(clean)]
    if not tokens:
        tokens = dedupe.split()
    return dedupe, tokens


def steam_titles_match(target_title: str, candidate_name: str) -> Tuple[bool, float]:
    """Strict title similarity check blocking unrelated sequels, bundles, and edition mismatches."""
    if is_steam_non_game_candidate(candidate_name, target_title):
        return False, 0.0

    t_dedupe, t_tokens = _steam_norm_pair(target_title)
    c_dedupe, c_tokens = _steam_norm_pair(candidate_name)
    if not t_dedupe or not c_dedupe:
        return False, 0.0

    # Reject mismatched numeric sequels/entries unless exact edition match
    t_nums = {t for t in t_tokens if t.isdigit()}
    c_nums = {t for t in c_tokens if t.isdigit()}
    if (c_nums - t_nums - {"1"}) or (t_nums - c_nums - {"1"}):
        return False, 0.0
    if ("1" in c_nums) != ("1" in t_nums) and t_dedupe != c_dedupe:
        # Avoid "Part 1" matching base unnumbered sequel or vice-versa when part/number matters
        t_norm_raw = normalize_text(target_title, convert_roman=True).split()
        c_norm_raw = normalize_text(candidate_name, convert_roman=True).split()
        if ("part" in t_norm_raw or "part" in c_norm_raw) and t_nums != c_nums:
            return False, 0.0

    t_set = set(t_tokens)
    c_set = set(c_tokens)
    if not (t_set <= c_set):
        return False, 0.0

    extra = c_set - t_set
    if extra & DISTINCT_SUBTITLE_TOKENS:
        return False, 0.0

    ratio = difflib.SequenceMatcher(None, t_dedupe, c_dedupe).ratio()
    if t_dedupe == c_dedupe:
        return True, 1.0
    if len(extra) <= 1 and ratio >= 0.86:
        return True, round(ratio, 4)
    return False, 0.0


def select_best_steam_candidates(
    target_title: str,
    storesearch_payload: Any,
    max_candidates: int = 3,
) -> List[Dict[str, Any]]:
    """Rank valid Steam storesearch items matching target_title."""
    if not isinstance(storesearch_payload, dict):
        return []
    raw_items = storesearch_payload.get("items") or []
    if not isinstance(raw_items, list):
        return []
    scored: List[Tuple[float, Dict[str, Any]]] = []
    seen_ids: set[int] = set()
    for it in raw_items:
        if not isinstance(it, dict):
            continue
        item_type = str(it.get("type") or "").strip().lower()
        if item_type and item_type != "app":
            continue
        raw_id = it.get("id")
        if raw_id is None or not str(raw_id).isdigit():
            continue
        appid = int(raw_id)
        if appid in seen_ids:
            continue
        name = str(it.get("name") or "").strip()
        ok, score = steam_titles_match(target_title, name)
        if not ok:
            continue
        seen_ids.add(appid)
        scored.append((score, it))
    scored.sort(key=lambda pair: -pair[0])
    return [it for _, it in scored[:max_candidates]]


def parse_steam_appdetails(
    appid: int | str,
    payload: Any,
    target_title: str,
) -> Optional[Dict[str, Any]]:
    """Parse Steam appdetails JSON for a single appid; require success=True and type=='game'."""
    if not isinstance(payload, dict):
        return None
    entry = payload.get(str(appid))
    if not isinstance(entry, dict) or entry.get("success") is not True:
        return None
    data = entry.get("data")
    if not isinstance(data, dict):
        return None
    if str(data.get("type") or "").strip().lower() != "game":
        return None

    name = str(data.get("name") or "").strip()
    ok, _score = steam_titles_match(target_title, name)
    if not ok:
        return None

    # Handle price_overview: None safely (explicitly ignored — we never depend on Steam pricing)
    _ = data.get("price_overview")
    resolved_id = int(data.get("steam_appid") or appid)
    devs = [str(d).strip() for d in (data.get("developers") or []) if str(d).strip()]
    dev_str = ", ".join(devs[:2]) if devs else None
    return {
        "steam_appid": resolved_id,
        "steam_url": f"https://store.steampowered.com/app/{resolved_id}/",
        "developer": dev_str,
    }


def enrich_steam_entry(entry: Dict[str, Any], force: bool = False) -> bool:
    """Populate steam_url, steam_appid, and developer via Steam's keyless store API."""
    if not force and entry.get("steam_url") and entry.get("steam_appid") is not None and entry.get("developer"):
        return False
    title = str(entry.get("title") or "").strip()
    if not title:
        return False

    query = _clean_lookup_title(title) or title
    candidates: List[Dict[str, Any]] = []
    for cc in ("IN", "US"):
        cache_key = f"{cc}:{query.lower()}"
        search_payload = None if force else _cache_read("steam_search", cache_key)
        if not isinstance(search_payload, dict):
            time.sleep(STEAM_POLITE_DELAY_S)
            try:
                resp = httpx.get(
                    "https://store.steampowered.com/api/storesearch/",
                    headers={"User-Agent": DEFAULT_HEADERS["User-Agent"], "Accept": "application/json"},
                    params={"term": query, "l": "english", "cc": cc},
                    timeout=15.0,
                )
                if resp.status_code != 200:
                    continue
                search_payload = resp.json()
                if isinstance(search_payload, dict):
                    _cache_write("steam_search", cache_key, search_payload)
            except Exception as exc:
                print(f"[WARN] Steam storesearch ({cc}) failed for '{title}': {exc}")
                continue
        candidates = select_best_steam_candidates(title, search_payload, max_candidates=2)
        if candidates:
            break

    if not candidates:
        return False

    parsed: Optional[Dict[str, Any]] = None
    for cand in candidates:
        appid = int(cand["id"])
        details_payload = None if force else _cache_read("steam_details", str(appid))
        if not isinstance(details_payload, dict):
            time.sleep(STEAM_POLITE_DELAY_S)
            try:
                resp = httpx.get(
                    "https://store.steampowered.com/api/appdetails",
                    headers={"User-Agent": DEFAULT_HEADERS["User-Agent"], "Accept": "application/json"},
                    params={"appids": str(appid), "l": "english"},
                    timeout=15.0,
                )
                if resp.status_code == 429:
                    time.sleep(2.0)
                    continue
                if resp.status_code != 200:
                    continue
                details_payload = resp.json()
                if isinstance(details_payload, dict):
                    _cache_write("steam_details", str(appid), details_payload)
            except Exception as exc:
                print(f"[WARN] Steam appdetails failed for appid={appid} ('{title}'): {exc}")
                continue
        parsed = parse_steam_appdetails(appid, details_payload, title)
        if parsed:
            break

    if not parsed:
        return False

    changed = False
    if parsed.get("steam_url") and (force or not entry.get("steam_url")):
        entry["steam_url"] = str(parsed["steam_url"])
        changed = True
    if parsed.get("steam_appid") is not None and (force or entry.get("steam_appid") is None):
        entry["steam_appid"] = int(parsed["steam_appid"])
        changed = True
    if parsed.get("developer") and (force or not entry.get("developer")):
        entry["developer"] = str(parsed["developer"])
        changed = True
    return changed


def _load_manual_preservation() -> Dict[str, Dict[str, str]]:
    if not MANUAL_PRESERVATION_PATH.exists():
        return {}
    try:
        raw = json.loads(MANUAL_PRESERVATION_PATH.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def enrich_doesitplay_entry(entry: Dict[str, Any], manual_map: Dict[str, Dict[str, str]], force: bool = False) -> bool:
    """Populate offline_status and offline_note from manual overrides or DoesItPlay cached lookup."""
    if not force and entry.get("offline_status"):
        return False
    eid = str(entry.get("id") or "")
    title = str(entry.get("title") or "").strip()

    if eid in manual_map:
        m = manual_map[eid]
        st = str(m.get("offline_status") or "").strip().lower()
        note = str(m.get("offline_note") or "").strip()
        changed = False
        if st in VALID_OFFLINE_STATUSES and (force or not entry.get("offline_status")):
            entry["offline_status"] = st
            changed = True
        if note and (force or not entry.get("offline_note")):
            entry["offline_note"] = note
            changed = True
        return changed

    plat = str(entry.get("platform") or "PS4").upper()
    cache_key = f"{plat}:{title.lower()}"
    cached = None if force else _cache_read("doesitplay", cache_key)
    if isinstance(cached, dict):
        st = str(cached.get("offline_status") or "")
        note = str(cached.get("offline_note") or "")
        changed = False
        if st in VALID_OFFLINE_STATUSES and (force or not entry.get("offline_status")):
            entry["offline_status"] = st
            changed = True
        if note and (force or not entry.get("offline_note")):
            entry["offline_note"] = note
            changed = True
        return changed

    time.sleep(1.5)
    try:
        resp = httpx.get(
            "https://doesitplay.org/api/games",
            headers={"User-Agent": DEFAULT_HEADERS["User-Agent"], "Accept": "application/json"},
            params={"search": _clean_lookup_title(title)},
            timeout=15.0,
        )
        if resp.status_code != 200:
            _cache_write("doesitplay", cache_key, {"offline_status": "", "offline_note": ""})
            return False
        payload = resp.json()
        rows = payload if isinstance(payload, list) else (payload.get("data") or payload.get("games") or [])
        mapped_status = ""
        mapped_note = ""
        for r in rows:
            if not isinstance(r, dict):
                continue
            r_plat = str(r.get("platform") or "").upper()
            if plat not in r_plat and r_plat not in ("PS4", "PS5"):
                continue
            play_flag = str(r.get("offlinePlay") or r.get("status") or "").lower()
            dl_req = str(r.get("downloadRequired") or "").lower()
            if "no" in play_flag or "online required" in play_flag:
                mapped_status = "online_required"
            elif "yes" in dl_req or "patch" in dl_req:
                mapped_status = "patch_required"
            elif "yes" in play_flag or "playable" in play_flag:
                mapped_status = "playable"
            mapped_note = str(r.get("notes") or r.get("verdict") or "").strip()[:160]
            if mapped_status:
                break
        _cache_write("doesitplay", cache_key, {"offline_status": mapped_status, "offline_note": mapped_note})
        changed = False
        if mapped_status in VALID_OFFLINE_STATUSES and (force or not entry.get("offline_status")):
            entry["offline_status"] = mapped_status
            changed = True
        if mapped_note and (force or not entry.get("offline_note")):
            entry["offline_note"] = mapped_note
            changed = True
        return changed
    except Exception as exc:
        print(f"[WARN] DoesItPlay lookup failed for '{title}': {exc}")
        return False


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Zero-account, zero-API-key Wave 2 metadata enrichment for data/wishlist.json "
            "and data/purchased.json (default --dry-run)."
        )
    )
    parser.add_argument("--hltb", action="store_true", help="Enrich HLTB durations via optional howlongtobeatpy")
    parser.add_argument(
        "--steam",
        action="store_true",
        help="Enrich steam_url, steam_appid, and developer via Steam public keyless storesearch + appdetails",
    )
    parser.add_argument("--doesitplay", action="store_true", help="Enrich disc preservation offline_status/offline_note")
    parser.add_argument("--only-ids", type=str, default=None, help="Comma-separated wishlist/purchased IDs to target exclusively")
    parser.add_argument("--limit", type=int, default=None, help="Max entries per file to process")
    parser.add_argument("--force", action="store_true", help="Overwrite existing Wave 2 fields")
    parser.add_argument("--apply", action="store_true", help="Write enriched metadata to disk (default is --dry-run)")
    parser.add_argument("--dry-run", action="store_true", help="Explicitly preview without writing JSON files (default)")
    args = parser.parse_args()

    dry_run = not args.apply or args.dry_run
    if not any((args.hltb, args.steam, args.doesitplay)):
        print("No Wave 2 flags specified (--hltb, --steam, --doesitplay). Exiting without changes.")
        return

    only_ids_set = {s.strip() for s in str(args.only_ids or "").split(",") if s.strip()} if args.only_ids else None
    manual_map = _load_manual_preservation() if args.doesitplay else {}
    target_paths: List[Path] = [WISHLIST_PATH, PURCHASED_PATH]

    for path in target_paths:
        if not path.exists():
            continue
        rows = json.loads(path.read_text(encoding="utf-8"))
        updated = 0
        checked = 0
        limit_cnt = args.limit if args.limit and args.limit > 0 else len(rows)
        for row in rows:
            if not isinstance(row, dict):
                continue
            if only_ids_set is not None and str(row.get("id") or "") not in only_ids_set:
                continue
            if checked >= limit_cnt:
                break
            checked += 1
            row_changed = False
            if args.hltb:
                row_changed = enrich_hltb_entry(row, force=args.force) or row_changed
            if args.steam:
                row_changed = enrich_steam_entry(row, force=args.force) or row_changed
            if args.doesitplay:
                row_changed = enrich_doesitplay_entry(row, manual_map, force=args.force) or row_changed
            if row_changed:
                updated += 1
        mode_lbl = "DRY-RUN (no disk write)" if dry_run else "APPLIED"
        print(f"[{mode_lbl}] {path.name}: updated {updated} of {checked} checked entries.")
        if not dry_run and updated > 0:
            path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
