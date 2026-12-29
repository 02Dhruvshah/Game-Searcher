from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

from .config import DB_PATH, MAX_VALID_PRICE_INR
from .models import ScrapedItem

# Cutoffs matching the commit timestamps when store-specific filters were deployed:
# - Console Garage BUYBACK(SELL) variant rejection: becfa55 (2026-12-28 02:03:07 +05:30 -> 2026-12-27T20:33:07Z)
# - Amazon.in Video Games category & Kindle/eBook rejection: 2a2453b (2026-12-22 18:59:23 +05:30 -> 2026-12-22T13:29:23Z)
CONSOLEGARAGE_BUYBACK_FIX_ISO = "2026-12-27T20:33:07+00:00"
AMAZON_BOOK_FIX_ISO = "2026-12-22T13:29:23+00:00"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class PriceDatabase:
    """Thread-safe SQLite store for current listings, historical price snapshots, and FX cache."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS price_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    wishlist_id TEXT,
                    query_key TEXT NOT NULL,
                    title TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    condition TEXT NOT NULL,
                    region TEXT NOT NULL,
                    store_id TEXT NOT NULL,
                    store TEXT NOT NULL,
                    price_local REAL NOT NULL,
                    currency TEXT NOT NULL,
                    price_inr REAL NOT NULL,
                    in_stock INTEGER NOT NULL,
                    stock_detail TEXT NOT NULL,
                    url TEXT NOT NULL,
                    cover_url TEXT,
                    branches_json TEXT,
                    scraped_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_snapshots_wishlist
                    ON price_snapshots(wishlist_id, condition, in_stock, price_inr);
                CREATE INDEX IF NOT EXISTS idx_snapshots_scraped_at
                    ON price_snapshots(scraped_at DESC);

                CREATE TABLE IF NOT EXISTS latest_listings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    wishlist_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    condition TEXT NOT NULL,
                    region TEXT NOT NULL,
                    store_id TEXT NOT NULL,
                    store TEXT NOT NULL,
                    price_local REAL NOT NULL,
                    currency TEXT NOT NULL,
                    price_inr REAL NOT NULL,
                    in_stock INTEGER NOT NULL,
                    stock_detail TEXT NOT NULL,
                    url TEXT NOT NULL,
                    cover_url TEXT,
                    branches_json TEXT,
                    scraped_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_latest_wishlist
                    ON latest_listings(wishlist_id, condition, in_stock, price_inr);

                CREATE TABLE IF NOT EXISTS fx_rates (
                    currency TEXT PRIMARY KEY,
                    rate_to_inr REAL NOT NULL,
                    source TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS store_health (
                    store_id TEXT PRIMARY KEY,
                    store TEXT NOT NULL,
                    region TEXT NOT NULL,
                    last_status TEXT NOT NULL,
                    last_message TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS purchased (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    purchase_price_inr REAL,
                    store TEXT,
                    purchased_at TEXT,
                    meta_json TEXT,
                    updated_at TEXT NOT NULL
                );
                """
            )
            # Safe schema migration for existing DB files without cover_url or branches_json
            for tbl in ("price_snapshots", "latest_listings"):
                cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
                if "cover_url" not in cols:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN cover_url TEXT")
                if "branches_json" not in cols:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN branches_json TEXT")

    def save_fx_rate(self, currency: str, rate_to_inr: float, source: str) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO fx_rates (currency, rate_to_inr, source, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(currency) DO UPDATE SET
                    rate_to_inr = excluded.rate_to_inr,
                    source = excluded.source,
                    updated_at = excluded.updated_at
                """,
                (currency.upper(), float(rate_to_inr), source, now),
            )

    def get_fx_rate(self, currency: str) -> Optional[Tuple[float, str, str]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT rate_to_inr, source, updated_at FROM fx_rates WHERE currency = ?",
                (currency.upper(),),
            ).fetchone()
            if not row:
                return None
            return float(row["rate_to_inr"]), str(row["source"]), str(row["updated_at"])

    def record_store_health(self, store_id: str, store: str, region: str, status: str, message: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO store_health (store_id, store, region, last_status, last_message, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(store_id) DO UPDATE SET
                    last_status = excluded.last_status,
                    last_message = excluded.last_message,
                    updated_at = excluded.updated_at
                """,
                (store_id, store, region, status, message, utc_now_iso()),
            )

    def get_store_health(self) -> List[Dict[str, str]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT store_id, store, region, last_status, last_message, updated_at FROM store_health ORDER BY region, store"
            ).fetchall()
            return [dict(r) for r in rows]

    def save_search_results(
        self,
        query_key: str,
        items: List[ScrapedItem],
        wishlist_id: Optional[str] = None,
        succeeded_store_ids: Optional[List[str]] = None,
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            if wishlist_id and succeeded_store_ids:
                placeholders = ",".join("?" for _ in succeeded_store_ids)
                conn.execute(
                    f"DELETE FROM latest_listings WHERE wishlist_id = ? AND store_id IN ({placeholders})",
                    [wishlist_id, *succeeded_store_ids],
                )
            elif wishlist_id and items:
                conn.execute("DELETE FROM latest_listings WHERE wishlist_id = ?", (wishlist_id,))

            for item in items:
                ts = item.scraped_at or now
                b_json = json.dumps(item.branches, ensure_ascii=False) if getattr(item, "branches", None) else None
                conn.execute(
                    """
                    INSERT INTO price_snapshots (
                        wishlist_id, query_key, title, platform, condition, region,
                        store_id, store, price_local, currency, price_inr,
                        in_stock, stock_detail, url, cover_url, branches_json, scraped_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        wishlist_id,
                        query_key,
                        item.title,
                        item.platform,
                        item.condition,
                        item.region,
                        item.store_id,
                        item.store,
                        item.price_local,
                        item.currency,
                        item.price_inr,
                        1 if item.in_stock else 0,
                        item.stock_detail,
                        item.url,
                        item.cover_url,
                        b_json,
                        ts,
                    ),
                )
                if wishlist_id:
                    conn.execute(
                        """
                        INSERT INTO latest_listings (
                            wishlist_id, title, platform, condition, region,
                            store_id, store, price_local, currency, price_inr,
                            in_stock, stock_detail, url, cover_url, branches_json, scraped_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            wishlist_id,
                            item.title,
                            item.platform,
                            item.condition,
                            item.region,
                            item.store_id,
                            item.store,
                            item.price_local,
                            item.currency,
                            item.price_inr,
                            1 if item.in_stock else 0,
                            item.stock_detail,
                            item.url,
                            item.cover_url,
                            b_json,
                            ts,
                        ),
                    )

    def get_latest_for_wishlist(self, wishlist_id: str) -> List[ScrapedItem]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM latest_listings
                WHERE wishlist_id = ?
                ORDER BY in_stock DESC, price_inr ASC
                """,
                (wishlist_id,),
            ).fetchall()
            return [self._row_to_item(r) for r in rows]

    def get_all_latest_grouped(self) -> Dict[str, List[ScrapedItem]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM latest_listings
                ORDER BY wishlist_id ASC, in_stock DESC, price_inr ASC
                """
            ).fetchall()
            grouped: Dict[str, List[ScrapedItem]] = {}
            for r in rows:
                item = self._row_to_item(r)
                grouped.setdefault(str(r["wishlist_id"]), []).append(item)
            return grouped

    def get_all_time_lows(self, condition: Optional[str] = None) -> Dict[str, Dict[str, object]]:
        """Return lowest historical IN-STOCK price_inr per wishlist_id."""
        with self.connect() as conn:
            where = f"WHERE wishlist_id IS NOT NULL AND in_stock = 1 AND price_inr > 0 AND price_inr <= {MAX_VALID_PRICE_INR}"
            params: List[object] = []
            if condition:
                where += " AND condition = ?"
                params.append(condition)
            rows = conn.execute(
                f"""
                SELECT s.wishlist_id, s.price_inr, s.price_local, s.currency, s.store, s.region, s.url, s.scraped_at, s.condition
                FROM price_snapshots s
                INNER JOIN (
                    SELECT wishlist_id, MIN(price_inr) AS min_inr
                    FROM price_snapshots
                    {where}
                    GROUP BY wishlist_id
                ) m ON s.wishlist_id = m.wishlist_id AND s.price_inr = m.min_inr
                WHERE s.in_stock = 1 AND s.price_inr <= {MAX_VALID_PRICE_INR}
                ORDER BY s.scraped_at DESC
                """,
                params,
            ).fetchall()
            out: Dict[str, Dict[str, object]] = {}
            for r in rows:
                wid = str(r["wishlist_id"])
                if wid not in out:
                    out[wid] = {
                        "price_inr": float(r["price_inr"]),
                        "price_local": float(r["price_local"]),
                        "currency": str(r["currency"]),
                        "store": str(r["store"]),
                        "region": str(r["region"]),
                        "url": str(r["url"]),
                        "condition": str(r["condition"]),
                        "scraped_at": str(r["scraped_at"]),
                    }
            return out

    def get_price_history(self, wishlist_id: str, limit: int = 80) -> List[Dict[str, object]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT title, platform, condition, region, store, price_local, currency, price_inr,
                       in_stock, stock_detail, url, scraped_at
                FROM price_snapshots
                WHERE wishlist_id = ?
                ORDER BY scraped_at DESC
                LIMIT ?
                """,
                (wishlist_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_clean_in_stock_history_rows(
        self, valid_wishlist_ids: Optional[Sequence[str]] = None
    ) -> List[Dict[str, object]]:
        """Return clean chronological IN-STOCK price_snapshots rows excluding poisoned pre-fix records."""
        from .matcher import is_non_game_product

        valid_set = set(valid_wishlist_ids) if valid_wishlist_ids is not None else None
        out: List[Dict[str, object]] = []
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT wishlist_id, title, condition, region, store_id, store, price_inr, url, scraped_at
                FROM price_snapshots
                WHERE wishlist_id IS NOT NULL
                  AND in_stock = 1
                  AND price_inr > 0
                  AND price_inr <= ?
                ORDER BY scraped_at ASC
                """,
                (MAX_VALID_PRICE_INR,),
            ).fetchall()
        for r in rows:
            wid = str(r["wishlist_id"] or "")
            if valid_set is not None and wid not in valid_set:
                continue
            title = str(r["title"] or "")
            url = str(r["url"] or "")
            sid = str(r["store_id"] or "").lower()
            store = str(r["store"] or "").lower()
            cond = str(r["condition"] or "").lower()
            pinr = float(r["price_inr"] or 0)
            scraped_at = str(r["scraped_at"] or "")
            if any(tok in f"{title} {url}".lower() for tok in ("buyback", "buy back", "buy-back", "(sell)", "sell to us", "trade-in")):
                continue
            if ("console" in sid or "console" in store) and cond == "new" and pinr <= 550.0:
                if not scraped_at or scraped_at < CONSOLEGARAGE_BUYBACK_FIX_ISO:
                    continue
            if ("amazon" in sid or "amazon" in store) and pinr < 400.0:
                if not scraped_at or scraped_at < AMAZON_BOOK_FIX_ISO:
                    continue
            if is_non_game_product(title, url=url, check_dvd=("amazon" in sid or "flipkart" in sid)):
                continue
            out.append(
                {
                    "wishlist_id": wid,
                    "region": str(r["region"] or "IN"),
                    "price_inr": round(pinr, 2),
                    "scraped_at": scraped_at,
                }
            )
        return out

    def purge_invalid_rows(self, valid_wishlist_ids: Optional[Sequence[str]] = None) -> int:
        """Delete bogus book/foreign/console/buyback/outlier/orphaned records from snapshots & latest_listings."""
        from .matcher import is_non_game_product

        deleted = 0
        with self.connect() as conn:
            for tbl in ("price_snapshots", "latest_listings"):
                cur = conn.execute(
                    f"""
                    DELETE FROM {tbl}
                    WHERE price_inr <= 0
                       OR price_inr > ?
                       OR url LIKE '%gaming-desktop-pc%'
                       OR url LIKE '%desktop-pc%'
                       OR url LIKE '%limited-edition-ps4%'
                       OR url LIKE '%buyback%'
                       OR url LIKE '%buy-back%'
                       OR lower(title) LIKE '%buy back%'
                       OR lower(title) LIKE '%buyback%'
                       OR lower(title) LIKE '%(sell)%'
                       OR lower(title) LIKE '%sell to us%'
                       OR lower(title) LIKE '%trade-in%'
                       OR lower(title) LIKE '%trade in%'
                       OR (lower(store_id) = 'consolegarage' AND condition = 'new' AND price_inr <= 550 AND scraped_at < ?)
                       OR (lower(store_id) IN ('amazon_in', 'amazon.in', 'flipkart') AND (
                              price_inr < 250
                           OR lower(title) LIKE '%book%'
                           OR lower(title) LIKE '%kindle%'
                           OR lower(title) LIKE '%guide%'
                           OR lower(title) LIKE '%paperback%'
                           OR lower(title) LIKE '%hardcover%'
                           OR lower(title) LIKE '%comic%'
                           OR lower(title) LIKE '%#1 (%'
                           OR lower(title) LIKE '%#6 (%'
                           OR url LIKE '%/dp/0%'
                           OR url LIKE '%/dp/1%'
                           OR url LIKE '%B08HY23N2C%'
                           OR url LIKE '%B00J5206LW%'
                           OR url LIKE '%B079Z8JBTC%'
                           OR url LIKE '%B0CRDQPMRW%'
                           OR url LIKE '%B0B3DBBW7S%'
                           OR url LIKE '%B08NTV6SQN%'
                       ))
                    """,
                    (MAX_VALID_PRICE_INR, CONSOLEGARAGE_BUYBACK_FIX_ISO),
                )
                deleted += cur.rowcount

                # Second pass using matcher.is_non_game_product & multi-game bundle guard
                rows = conn.execute(
                    f"SELECT id, wishlist_id, title, store_id, url FROM {tbl}"
                ).fetchall()
                bad_ids: List[int] = []
                for r in rows:
                    row_id = int(r["id"])
                    wid = str(r["wishlist_id"] or "").lower()
                    title = str(r["title"] or "")
                    store_low = str(r["store_id"] or "").lower()
                    url = str(r["url"] or "")
                    check_dvd = store_low in ("amazon_in", "amazon.in", "flipkart")
                    if is_non_game_product(title, url=url, check_dvd=check_dvd):
                        bad_ids.append(row_id)
                        continue
                    if "+" in title and "standard+" not in title.lower():
                        if not any(k in wid for k in ("collection", "trilogy", "bundle", "pack", "double", "and")):
                            bad_ids.append(row_id)

                if bad_ids:
                    for i in range(0, len(bad_ids), 200):
                        chunk = bad_ids[i : i + 200]
                        placeholders = ",".join("?" for _ in chunk)
                        cur_py = conn.execute(
                            f"DELETE FROM {tbl} WHERE id IN ({placeholders})",
                            chunk,
                        )
                        deleted += cur_py.rowcount

                if valid_wishlist_ids is not None:
                    id_set = list(valid_wishlist_ids)
                    if id_set:
                        placeholders = ",".join("?" for _ in id_set)
                        cur2 = conn.execute(
                            f"DELETE FROM {tbl} WHERE wishlist_id IS NOT NULL AND wishlist_id NOT IN ({placeholders})",
                            id_set,
                        )
                        deleted += cur2.rowcount
        return deleted

    def delete_wishlist_data(self, wishlist_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM latest_listings WHERE wishlist_id = ?", (wishlist_id,))

    def upsert_purchased(self, entry: Dict[str, object]) -> None:
        """Persist an owned/purchased game entry and optional restoration metadata in SQLite."""
        meta_keys = (
            "year",
            "category",
            "tags",
            "aliases",
            "exclude_keywords",
            "cover_url",
            "in_personal_wishlist",
            "presets",
            "relevance_tier",
            "search_query",
            "ps5_upgrade",
            "ps5_upgrade_price_inr",
            "ps5_upgrade_note",
            "ps5_perf",
            "ps5_features",
            "psn_in_url",
            "psn_concept_id",
            "steam_url",
            "steam_appid",
            "target_price_inr",
            "priority_rank",
            "price_paid_inr",
            "price_paid_raw",
            "disc_status",
            "play_status",
            "notes",
            "estimated_value_inr",
            "hltb_main_hrs",
            "hltb_extra_hrs",
            "developer",
            "title_id",
            "offline_status",
            "offline_note",
        )
        paid_val = entry.get("price_paid_inr")
        if paid_val is None:
            paid_val = entry.get("purchase_price_inr")
        meta = {k: entry[k] for k in meta_keys if entry.get(k) not in (None, [], "")}
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO purchased (id, title, platform, purchase_price_inr, store, purchased_at, meta_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    platform = excluded.platform,
                    purchase_price_inr = excluded.purchase_price_inr,
                    store = excluded.store,
                    purchased_at = excluded.purchased_at,
                    meta_json = excluded.meta_json,
                    updated_at = excluded.updated_at
                """,
                (
                    str(entry["id"]),
                    str(entry["title"]),
                    str(entry.get("platform") or "PS4"),
                    float(paid_val) if paid_val is not None else None,
                    str(entry["store"]).strip() if entry.get("store") else None,
                    str(entry["purchased_at"]).strip() if entry.get("purchased_at") else None,
                    json.dumps(meta, ensure_ascii=False) if meta else None,
                    now,
                ),
            )

    def delete_purchased(self, purchased_id: str) -> Optional[Dict[str, object]]:
        """Delete a purchased record by id and return its decoded record if it existed."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, title, platform, purchase_price_inr, store, purchased_at, meta_json FROM purchased WHERE id = ?",
                (purchased_id,),
            ).fetchone()
            if not row:
                return None
            out = self._decode_purchased_row(row)
            conn.execute("DELETE FROM purchased WHERE id = ?", (purchased_id,))
            return out

    def get_purchased(self) -> List[Dict[str, object]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, title, platform, purchase_price_inr, store, purchased_at, meta_json FROM purchased"
            ).fetchall()
            return [self._decode_purchased_row(r) for r in rows]

    @staticmethod
    def _decode_purchased_row(row: sqlite3.Row) -> Dict[str, object]:
        out: Dict[str, object] = {
            "id": str(row["id"]),
            "title": str(row["title"]),
            "platform": str(row["platform"] or "PS4"),
        }
        if row["purchase_price_inr"] is not None:
            out["purchase_price_inr"] = float(row["purchase_price_inr"])
        if row["store"]:
            out["store"] = str(row["store"])
        if row["purchased_at"]:
            out["purchased_at"] = str(row["purchased_at"])
        if row["meta_json"]:
            try:
                meta = json.loads(str(row["meta_json"]))
                if isinstance(meta, dict):
                    for k, v in meta.items():
                        if k == "critic_score":
                            continue
                        if v not in (None, [], ""):
                            out[k] = v
            except Exception:
                pass
        return out

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> ScrapedItem:
        cover = row["cover_url"] if "cover_url" in row.keys() else None
        raw_branches = row["branches_json"] if "branches_json" in row.keys() else None
        branches: List[str] = []
        if raw_branches:
            try:
                parsed_b = json.loads(str(raw_branches))
                if isinstance(parsed_b, list):
                    branches = [str(b) for b in parsed_b if str(b).strip()]
            except Exception:
                branches = []
        return ScrapedItem(
            title=str(row["title"]),
            platform=str(row["platform"]),  # type: ignore[arg-type]
            condition=str(row["condition"]),  # type: ignore[arg-type]
            region=str(row["region"]),  # type: ignore[arg-type]
            store=str(row["store"]),
            store_id=str(row["store_id"]),
            price_local=float(row["price_local"]),
            currency=str(row["currency"]),  # type: ignore[arg-type]
            price_inr=float(row["price_inr"]),
            in_stock=bool(row["in_stock"]),
            stock_detail=str(row["stock_detail"]),
            url=str(row["url"]),
            cover_url=str(cover) if cover else None,
            branches=branches,
            wishlist_id=str(row["wishlist_id"]) if row["wishlist_id"] else None,
            scraped_at=str(row["scraped_at"]),
        )
