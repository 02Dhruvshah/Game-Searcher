from __future__ import annotations

from pathlib import Path
from typing import Dict, Any

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FRONTEND_DIR = BASE_DIR / "frontend"
WISHLIST_PATH = DATA_DIR / "wishlist.json"
PURCHASED_PATH = DATA_DIR / "purchased.json"
STORE_PREFS_PATH = DATA_DIR / "store_prefs.json"
DB_PATH = DATA_DIR / "prices.db"

FALLBACK_FX_RATES: Dict[str, float] = {
    "INR": 1.0,
    "GBP": 108.50,
    "EUR": 92.50,
    "SGD": 63.50,
}

FX_TTL_HOURS = 24

# Price sanity boundaries (INR)
MAX_VALID_PRICE_INR = 15000.0
MIN_RETAIL_DISC_PRICE_INR = 250.0

DEFAULT_HEADERS: Dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-IN,en-GB;q=0.9,en-US;q=0.8,en;q=0.7",
}

STORE_METADATA: Dict[str, Dict[str, Any]] = {
    "cex_in": {
        "name": "CeX India",
        "region": "IN",
        "currency": "INR",
        "conditions": ["used"],
        "base_url": "https://in.webuy.com",
    },
    "gameloot": {
        "name": "GameLoot",
        "region": "IN",
        "currency": "INR",
        "conditions": ["used", "new"],
        "base_url": "https://gameloot.in",
    },
    "gamenation": {
        "name": "GameNation",
        "region": "IN",
        "currency": "INR",
        "conditions": ["used", "new"],
        "base_url": "https://gamenation.in",
    },
    "dacby": {
        "name": "Dacby",
        "region": "IN",
        "currency": "INR",
        "conditions": ["used"],
        "base_url": "https://dacby.com",
    },
    "hgworld": {
        "name": "HGWorld",
        "region": "IN",
        "currency": "INR",
        "conditions": ["used", "new"],
        "base_url": "https://hgworld.in",
    },
    "consolegarage": {
        "name": "Console Garage",
        "region": "IN",
        "currency": "INR",
        "conditions": ["used", "new"],
        "base_url": "https://consolegarage.com",
    },
    "gex": {
        "name": "GEX",
        "region": "IN",
        "currency": "INR",
        "conditions": ["used", "new"],
        "base_url": "https://gex.co.in",
    },
    "cex_uk": {
        "name": "CeX UK",
        "region": "UK",
        "currency": "GBP",
        "conditions": ["used"],
        "base_url": "https://uk.webuy.com",
    },
    "rarewaves_uk": {
        "name": "Rarewaves",
        "region": "UK",
        "currency": "GBP",
        "conditions": ["new"],
        "base_url": "https://www.rarewaves.com",
    },
    "thegamecollection_uk": {
        "name": "The Game Collection",
        "region": "UK",
        "currency": "GBP",
        "conditions": ["used", "new"],
        "base_url": "https://www.thegamecollection.net",
    },
    "cashconverters_uk": {
        "name": "Cash Converters UK",
        "region": "UK",
        "currency": "GBP",
        "conditions": ["used"],
        "base_url": "https://www.cashconverters.co.uk",
    },
    "cex_ie": {
        "name": "CeX Ireland",
        "region": "IE",
        "currency": "EUR",
        "conditions": ["used"],
        "base_url": "https://ie.webuy.com",
    },
    "tradezone_sg": {
        "name": "Tradezone SG",
        "region": "SG",
        "currency": "SGD",
        "conditions": ["used", "new"],
        "base_url": "https://tradezone.sg",
    },
    "toyorgame_sg": {
        "name": "Toy Or Game",
        "region": "SG",
        "currency": "SGD",
        "conditions": ["used", "new"],
        "base_url": "https://toyorgame.com.sg",
    },
    "shopitree_sg": {
        "name": "Shopitree",
        "region": "SG",
        "currency": "SGD",
        "conditions": ["used", "new"],
        "base_url": "https://www.shopitree.com",
    },
    "qisahn_sg": {
        "name": "Qisahn SG",
        "region": "SG",
        "currency": "SGD",
        "conditions": ["used", "new"],
        "base_url": "https://www.qisahn.com",
    },
    "amazon_in": {
        "name": "Amazon.in",
        "region": "IN",
        "currency": "INR",
        "conditions": ["new"],
        "base_url": "https://www.amazon.in",
    },
    "flipkart": {
        "name": "Flipkart",
        "region": "IN",
        "currency": "INR",
        "conditions": ["new"],
        "base_url": "https://www.flipkart.com",
    },
    "mx2games": {
        "name": "Mx2Games",
        "region": "IN",
        "currency": "INR",
        "conditions": ["new"],
        "base_url": "https://mx2games.co.in",
    },
}

CEX_ALGOLIA_APP_ID = "LNNFEEWZVA"
CEX_ALGOLIA_API_KEY = "bf79f2b6699e60a18ae330a1248b452c"
CEX_ALGOLIA_URL = "https://search.webuy.io/1/indexes/*/queries"
