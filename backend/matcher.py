from __future__ import annotations

import re
import unicodedata
from typing import List, Optional, Sequence, Tuple

from .config import MAX_VALID_PRICE_INR, MIN_RETAIL_DISC_PRICE_INR

NON_GAME_KEYWORDS = (
    "controller",
    "dualshock",
    "dualsense",
    "console",
    "ps4 slim",
    "ps4 pro",
    "ps5 slim",
    "ps5 pro",
    "playstation 4 500gb",
    "playstation 4 1tb",
    "1tb",
    "500gb",
    "2tb",
    "limited edition ps4",
    "limited edition ps5",
    "desktop pc",
    "mid tower",
    "ryzen",
    "rtx",
    "gtx",
    "handheld",
    "silicone",
    "thumb grip",
    "skin ",
    "sticker",
    "vinyl",
    "faceplate",
    "carrying bag",
    "headset",
    "earphone",
    "charging dock",
    "cooling fan",
    "vertical stand",
    "strategy guide",
    "artbook",
    "art book",
    "book",
    "kindle",
    "paperback",
    "hardcover",
    "novel",
    "guide",
    "comic",
    "manga",
    "ebook",
    "audible",
    "tips and tricks",
    "prima",
    "soundtrack",
    "action figure",
    "funko",
    "keychain",
    "mug",
    "t-shirt",
    "hoodie",
    "poster",
    "empty case",
    "case only",
    "box only",
    "manual only",
    "steelbook only",
    "digital code",
    "digital download",
    "redeem code",
    "psn account",
    "primary account",
    "secondary account",
    "slot ",
    "rent ",
    "rental",
    "gift card",
    "wallet top",
    "top up",
    "shark card",
    "dlc only",
    "season pass",
    "expansion pass",
    "buyback",
)

BOOK_URL_OR_CAT_MARKERS = (
    "book",
    "kindle",
    "paperback",
    "hardcover",
    "novel",
    "artbook",
    "art-book",
    "guide",
    "comic",
    "manga",
    "poster",
    "steelbook-only",
    "case-only",
    "digital-code",
    "account",
    "/dvd",
    "-dvd",
)

CAROUSELL_BLOCK_KEYWORDS = (
    "reserved",
    "sold",
    "sold out",
    "pending",
    "wtb",
    "want to buy",
    "looking for",
    "lf:",
    "renting",
    "rental",
    "digital",
    "psn account",
    "account sharing",
    "empty case",
    "box only",
)

OUT_OF_STOCK_PHRASES = (
    "out of stock",
    "sold out",
    "currently unavailable",
    "notify me",
    "coming soon",
    "backorder",
    "unavailable",
    "no longer available",
)

ROMAN_TO_ARABIC = {
    "ii": "2",
    "iii": "3",
    "iv": "4",
    "v": "5",
    "vi": "6",
    "vii": "7",
    "viii": "8",
    "ix": "9",
    "x": "10",
    "xv": "15",
}

NOISE_TOKENS = {
    "ps4",
    "ps5",
    "playstation",
    "sony",
    "game",
    "games",
    "disc",
    "disk",
    "cd",
    "cds",
    "dvd",
    "blu",
    "ray",
    "pre",
    "owned",
    "preowned",
    "used",
    "new",
    "sealed",
    "brand",
    "standard",
    "edition",
    "hits",
    "pal",
    "region",
    "all",
    "free",
    "upgrade",
    "no",
    "dlc",
    "2",
    "1",
    "action",
    "adventure",
    "rpg",
    "the",
    "a",
    "an",
    "of",
    "and",
    "for",
    "with",
    "in",
    "on",
    "to",
}

DISTINCT_SUBTITLE_TOKENS = {
    "remastered",
    "remake",
    "directors",
    "director",
    "complete",
    "definitive",
    "collection",
    "trilogy",
    "anthology",
    "legendary",
    "origins",
    "ragnarok",
    "rebirth",
    "requiem",
    "innocence",
    "sport",
    "valhalla",
    "odyssey",
    "mirage",
    "syndicate",
    "unity",
    "rogue",
    "revelations",
    "strikers",
    "tactica",
    "royal",
    "legion",
    "part",
    "zeroes",
    "phantom",
    "first",
    "second",
    "lost",
    "legacy",
    "thieves",
    "nathan",
    "drake",
    "forbidden",
    "zero",
    "dawn",
    "miles",
    "morales",
    "outsider",
    "intergrade",
}


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_text(text: str, convert_roman: bool = True) -> str:
    s = strip_accents(text).lower()
    s = s.replace("&", " and ").replace("'", "").replace("’", "").replace("–", " ").replace("-", " ")
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    tokens = s.split()
    if convert_roman:
        tokens = [ROMAN_TO_ARABIC.get(t, t) for t in tokens]
    return " ".join(tokens)


def core_tokens(text: str) -> List[str]:
    norm = normalize_text(text, convert_roman=True)
    norm = re.sub(r"\b(?:playstation|ps)\s*[1-5]\b", " ", norm)
    norm = re.sub(r"\b20\s*year\s*celebration\b", " ", norm)
    norm = re.sub(r"\b\d+\s*disc\b", " ", norm)
    drop = NOISE_TOKENS - {"1", "2"}
    return [t for t in norm.split() if t not in drop]


def detect_platform(text: str, default_platform: Optional[str] = None) -> Optional[str]:
    """Detect whether listing belongs to PS4, PS5, or another incompatible console."""
    norm = " " + normalize_text(text, convert_roman=False) + " "
    if any(
        k in norm
        for k in (
            " xbox ",
            " xbone ",
            " series x ",
            " series s ",
            " nintendo ",
            " switch ",
            " ps3 ",
            " ps2 ",
            " ps vita ",
            " psp ",
            " pc dvd ",
            " pc code ",
            " steam ",
        )
    ):
        if " ps4 " not in norm and " ps5 " not in norm:
            return "OTHER"

    has_ps4 = " ps4 " in norm or " playstation 4 " in norm or " playstation4 " in norm or " ps4 cds " in norm
    has_ps5 = " ps5 " in norm or " playstation 5 " in norm or " playstation5 " in norm or " ps5 cds " in norm

    if has_ps4 and has_ps5:
        if "upgrade" in norm or "ps4 to ps5" in norm:
            return "PS4"
        return default_platform or "PS4"
    if has_ps4:
        return "PS4"
    if has_ps5:
        return "PS5"
    return default_platform


def is_non_game_product(title: str, url: str = "", category: str = "", check_dvd: bool = False) -> bool:
    low = strip_accents(title).lower()
    for kw in NON_GAME_KEYWORDS:
        kw_clean = kw.strip()
        if re.search(rf"\b{re.escape(kw_clean)}\b", low):
            return True
    if re.search(r"\b(?:buy\s*back|buyback|sell\s+to\s+us|trade[\s-]*in)\b|\(\s*sell\s*\)", low):
        return True
    if re.search(
        r"\b(?:"
        r"french\s+edition|fr\s+edition|en\s+francais|la\s+saga|"
        r"german\s+edition|deutsche\s+verpackung|deutsch|fur\s+ps\s*[45]|"
        r"spanish\s+edition|edicion\s+espanola|italian\s+edition|edizione\s+italiana|"
        r"portuguese\s+edition|edicao\s+portuguesa|guia\s+nao[\s-]*oficial|"
        r"japanese\s+edition|pal\s+(?:fr|de|es|it|jp)|official\s+works|"
        r"tips,?\s+tricks(?:\s+and\s+cheats)?|cheats\s+exposed"
        r")\b"
        r"|\(\s*(?:french|german|spanish|italian|portuguese|japanese)(?:\s+(?:edition|version|cover|import))?\s*\)",
        low,
    ):
        return True
    if check_dvd and re.search(r"\bdvd\b", low):
        return True
    if "(no game)" in low or re.search(r"(?:^|\W)no\s+game(?:\W|$)", low):
        return True
    # Comic / serialized book issues like "Resident Evil #1 (of 6)"
    if re.search(r"#\d+\s*\(of\s*\d+\)", low):
        return True

    url_low = (url or "").lower()
    if any(bad_asin in url_low for bad_asin in ("b08hy23n2c", "b00j5206lw", "b079z8jbtc", "b0crdqpmrw", "b0b3dbbw7s")):
        return True
    cat_low = (category or "").lower()
    blob = f"{url_low} {cat_low}"
    if any(m in blob for m in BOOK_URL_OR_CAT_MARKERS):
        # Allow GameLoot's WooCommerce tag slug 'pre-owned-game-dvd' if only in CSS class, not URL/title
        if not ("pre-owned-game-dvd" in blob and "/dvd" not in url_low and "-dvd" not in url_low):
            return True
    if check_dvd and re.search(r"\bdvd\b", cat_low):
        return True
    return False


def is_price_valid(price_inr: float, store_id: str = "", verified_disc: bool = False) -> bool:
    if price_inr <= 0 or price_inr > MAX_VALID_PRICE_INR:
        return False
    if store_id in ("amazon_in", "flipkart") and price_inr < MIN_RETAIL_DISC_PRICE_INR and not verified_disc:
        return False
    return True


def is_carousell_excluded(text: str) -> bool:
    low = strip_accents(text).lower()
    for kw in CAROUSELL_BLOCK_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", low):
            return True
    return False


def matches_game(
    candidate_title: str,
    target_title: str,
    target_platform: str,
    aliases: Sequence[str] = (),
    exclude_keywords: Sequence[str] = (),
    candidate_context: str = "",
    candidate_url: str = "",
    candidate_category: str = "",
    check_dvd: bool = False,
) -> Tuple[bool, float]:
    """
    Validate that candidate listing genuinely matches the requested game & platform.
    Returns (is_match, score).
    When target_platform == "ALL", accepts either PS4 or PS5.
    """
    if not candidate_title:
        return False, 0.0

    combined = f"{candidate_title} {candidate_context}".strip()
    if is_non_game_product(candidate_title, url=candidate_url, category=candidate_category, check_dvd=check_dvd):
        return False, 0.0

    detected = detect_platform(combined, default_platform=None)
    if detected == "OTHER":
        return False, 0.0
    if target_platform != "ALL" and detected is not None and detected != target_platform:
        return False, 0.0

    # Reject unrelated 2-game scalper packs ("RDR2 + Watch Dogs 2") unless target is a bundle/combo
    t_low = target_title.lower()
    if "+" in candidate_title and "+" not in target_title and not any(
        w in t_low for w in ("collection", "trilogy", "bundle", "pack", "double", "and")
    ):
        return False, 0.0

    cand_norm = normalize_text(candidate_title, convert_roman=True)
    for ex in exclude_keywords:
        ex_norm = normalize_text(ex, convert_roman=True)
        if ex_norm and re.search(rf"\b{re.escape(ex_norm)}\b", cand_norm):
            return False, 0.0

    primary_title = candidate_title.split("|")[0].strip() if "|" in candidate_title else candidate_title

    candidates_to_try = [target_title, *aliases]
    best_score = 0.0

    for ref in candidates_to_try:
        ref_norm = normalize_text(ref, convert_roman=True)
        ref_tokens = [t for t in core_tokens(ref) if len(t) > 0]
        if not ref_tokens:
            ref_tokens = ref_norm.split()
        cand_tokens = core_tokens(primary_title)
        if not cand_tokens:
            cand_tokens = cand_norm.split()

        missing = [t for t in ref_tokens if t not in cand_tokens]
        if missing:
            continue

        extra_tokens = set(cand_tokens) - set(ref_tokens)
        numeric_extras = {
            t
            for t in extra_tokens
            if t.isdigit()
            and t not in {"2014", "2015", "2016", "2017", "2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026"}
        }
        cand_low = strip_accents(candidate_title).lower()
        if "2 disc" in cand_low or "two disc" in cand_low:
            numeric_extras.discard("2")
        if "20 year" in cand_low:
            numeric_extras.discard("20")
        if numeric_extras - {"1"}:
            continue

        extra_distinct = extra_tokens & DISTINCT_SUBTITLE_TOKENS
        if extra_distinct:
            continue

        overlap_ratio = len(ref_tokens) / max(len(cand_tokens), 1)
        score = 0.6 + 0.4 * overlap_ratio
        if detected == target_platform:
            score += 0.1
        best_score = max(best_score, score)

    return best_score > 0.0, round(best_score, 3)


_DEDUPE_EDITION_RE = re.compile(
    r"\b(?:"
    r"game of the year edition|game of the year|goty edition|goty|"
    r"game of the yorha edition|game of the yorha|royal edition|"
    r"definitive edition|complete edition|director s cut|directors cut|"
    r"10th anniversary bundle|anniversary edition|anniversary|"
    r"collector s edition|collectors edition|special edition|"
    r"deluxe edition|ultimate edition|standard edition|"
    r"remastered|remake|playstation\s*[45]|ps\s*[45]"
    r")\b"
)


def normalize_title_for_dedupe(title: str) -> str:
    """Normalize a title for duplicate warnings/guards (Roman numerals & editions)."""
    s = normalize_text(title, convert_roman=True)
    toks = s.split()
    if len(toks) >= 2 and toks[-1] == "i":
        toks[-1] = "1"
    for idx in range(len(toks) - 1):
        if toks[idx] in {"part", "vol", "volume", "chapter"} and toks[idx + 1] == "i":
            toks[idx + 1] = "1"
    s = " ".join(toks)
    s = re.sub(r"\bpart\s+(\d+)\b", r"\1", s)
    s = _DEDUPE_EDITION_RE.sub(" ", s)
    s = re.sub(r"\bedition\b", " ", s)
    toks = s.split()
    if len(toks) > 1 and toks[0] == "the":
        toks = toks[1:]
    return " ".join(toks)


def parse_price_number(text: str) -> Optional[float]:
    if not text:
        return None
    cleaned = (
        text.replace(",", "")
        .replace("₹", "")
        .replace("Rs.", "")
        .replace("Rs", "")
        .replace("£", "")
        .replace("S$", "")
        .replace("$", "")
        .strip()
    )
    m = re.search(r"(\d+(?:\.\d{1,2})?)", cleaned)
    if not m:
        return None
    val = float(m.group(1))
    return val if val > 0 else None
