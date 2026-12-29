import asyncio
import json
from pathlib import Path

from backend.export_snapshot import BLOCKED_TRIP_THRESHOLD, build_and_write_snapshot
from backend.models import ScrapedItem
from backend.scrapers.base import BaseScraper, BotBlockedError


class _DummyGoodScraper(BaseScraper):
    store_id = "gamenation"
    store_name = "GameNation"
    region = "IN"
    currency = "INR"

    async def _scrape(self, query, platform, aliases=(), exclude_keywords=(), fx_rates=None):
        return [
            ScrapedItem(
                title=f"{query} ({platform}) OOS",
                platform=platform if platform != "ALL" else "PS4",
                condition="used",
                region="IN",
                store=self.store_name,
                store_id=self.store_id,
                price_local=499.0,
                currency="INR",
                price_inr=499.0,
                in_stock=False,
                stock_detail="Out of Stock",
                url="https://gamenation.in/oos",
            ),
            ScrapedItem(
                title=f"{query} ({platform}) Used",
                platform=platform if platform != "ALL" else "PS4",
                condition="used",
                region="IN",
                store=self.store_name,
                store_id=self.store_id,
                price_local=799.0,
                currency="INR",
                price_inr=799.0,
                in_stock=True,
                stock_detail="In Stock (2 qty)",
                url="https://gamenation.in/in",
                cover_url="https://relay-bl-in-records.sgp1.cdn.digitaloceanspaces.com/GameNation/EA_77",
            ),
        ], "ok"


class _DummyBlockedScraper(BaseScraper):
    store_id = "blocked_store"
    store_name = "Blocked Store"
    region = "SG"
    currency = "SGD"

    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    async def _scrape(self, query, platform, aliases=(), exclude_keywords=(), fx_rates=None):
        self.calls += 1
        raise BotBlockedError("Cloudflare gate")


def test_export_snapshot_schema_circuit_breaker_and_atl_preservation(tmp_path: Path):
    wl_path = tmp_path / "wishlist.json"
    wl_path.write_text(
        json.dumps(
            [
                {
                    "id": f"game-{i}-ps4",
                    "title": f"Game {i}",
                    "platform": "PS4",
                    "category": "Third-Party & Rare",
                    "tags": ["rare"] if i == 0 else [],
                }
                for i in range(6)
            ]
        ),
        encoding="utf-8",
    )

    purchased_path = tmp_path / "purchased.json"
    purchased_path.write_text(
        json.dumps([{"id": "bloodborne-ps4", "title": "Bloodborne", "platform": "PS4"}]),
        encoding="utf-8",
    )

    out_path = tmp_path / "public" / "prices.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Seed a lower historical ATL from a previous CI run to ensure preservation
    out_path.write_text(
        json.dumps(
            {
                "games": [
                    {
                        "id": "game-0-ps4",
                        "all_time_low": {
                            "price_inr": 599.0,
                            "price_local": 599.0,
                            "currency": "INR",
                            "store": "CeX India",
                            "region": "IN",
                            "condition": "used",
                            "url": "https://in.webuy.com/old",
                            "scraped_at": "2026-12-01T00:00:00+00:00",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    good = _DummyGoodScraper()
    blocked = _DummyBlockedScraper()

    snap = asyncio.run(
        build_and_write_snapshot(
            wishlist_path=wl_path,
            db_path=tmp_path / "prices.db",
            purchased_path=purchased_path,
            output_path=out_path,
            scrapers_override=[good, blocked],
        )
    )

    assert out_path.exists()
    written = json.loads(out_path.read_text(encoding="utf-8"))
    assert "updated_at" in written
    assert "GBP" in written["fx_rates"] and "SGD" in written["fx_rates"]
    assert len(written["games"]) == 6
    assert len(written["purchased"]) == 1
    p0 = written["purchased"][0]
    assert p0["id"] == "bloodborne-ps4"
    assert p0["title"] == "Bloodborne"
    assert p0["platform"] == "PS4"
    assert p0["disc_status"] == "complete"
    assert p0["play_status"] == "unplayed"
    assert p0["notes"] == ""
    assert p0["estimated_value_inr"] == 799.0
    assert p0["cover_url"].startswith("https://")
    assert len(p0["offers"]) == 2
    assert p0["offers"][0]["in_stock"] is True and p0["offers"][0]["region"] == "IN"

    g0 = written["games"][0]
    assert g0["is_rare"] is True
    assert g0["tags"] == ["rare"]
    assert g0["in_personal_wishlist"] is True
    assert g0["presets"] == ["Third-Party & Rare", "Rare Only"]
    assert g0["relevance_tier"] == 10
    assert g0["cover_url"].startswith("https://")
    assert g0["best_india"]["price_inr"] == 799.0
    assert g0["cheapest_overall"]["price_inr"] == 799.0
    assert g0["all_time_low"]["price_inr"] == 599.0
    assert len(g0["in_stock_offers"]) == 1
    assert all(o["in_stock"] is True for o in g0["in_stock_offers"])
    assert len(g0["out_of_stock_offers"]) == 1
    assert all(o["in_stock"] is False for o in g0["out_of_stock_offers"])
    assert len(g0["offers"]) == 2
    assert g0["offers"][0]["in_stock"] is True
    assert g0["offers"][1]["in_stock"] is False

    # Circuit breaker must trip after BLOCKED_TRIP_THRESHOLD strikes instead of calling all 6 games
    assert "blocked_store" in snap["skipped_blocked_stores"]
    assert BLOCKED_TRIP_THRESHOLD <= blocked.calls < 6


def test_export_snapshot_skip_scrape_against_real_wishlist(tmp_path: Path):
    out_path = tmp_path / "prices.json"
    snap = asyncio.run(
        build_and_write_snapshot(
            db_path=tmp_path / "prices.db",
            output_path=out_path,
            skip_scrape=True,
        )
    )
    assert out_path.exists()
    assert len(snap["games"]) >= 100
    assert len(snap["purchased"]) >= 25


def test_export_snapshot_handles_corrupt_prev_json_and_atl_tiebreak(tmp_path: Path):
    from backend.export_snapshot import _resolve_best_atl, load_previous_snapshot_atls

    corrupt = tmp_path / "bad.json"
    corrupt.write_text("{not valid json", encoding="utf-8")
    assert load_previous_snapshot_atls(corrupt) == {}
    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    assert load_previous_snapshot_atls(empty) == {}

    chosen = _resolve_best_atl(
        wishlist_id="g-ps4",
        in_stock_items=[],
        db_atl={
            "price_inr": 599.0,
            "price_local": 599.0,
            "currency": "INR",
            "store": "GameLoot",
            "region": "IN",
            "condition": "used",
            "url": "https://gameloot.in/old",
            "scraped_at": "2026-11-01T00:00:00+00:00",
        },
        prev_atl={
            "price_inr": 599.0,
            "price_local": 599.0,
            "currency": "INR",
            "store": "GameNation",
            "region": "IN",
            "condition": "used",
            "url": "https://gamenation.in/new",
            "scraped_at": "2026-12-20T00:00:00+00:00",
        },
        now_iso="2026-12-22T00:00:00+00:00",
    )
    assert chosen is not None
    assert chosen["scraped_at"] == "2026-12-20T00:00:00+00:00"
    assert chosen["store"] == "GameNation"


class _DummyEmptyGameNationScraper(BaseScraper):
    store_id = "gamenation"
    store_name = "GameNation"
    region = "IN"
    currency = "INR"

    async def _scrape(self, query, platform, aliases=(), exclude_keywords=(), fx_rates=None):
        return [], "empty"


def test_export_snapshot_anti_wipe_safeguard_and_additive_fields(tmp_path: Path):
    wl_path = tmp_path / "wishlist.json"
    wl_path.write_text(
        json.dumps(
            [
                {
                    "id": f"item-{i}-ps4",
                    "title": f"Item {i}: Long Edition",
                    "platform": "PS4",
                    "category": "Popular Third-Party (AAA)",
                    "search_query": f"Item {i}" if i == 0 else None,
                    "ps5_upgrade": "free" if i == 0 else "",
                    "target_price_inr": 899.0 if i == 0 else None,
                }
                for i in range(5)
            ]
        ),
        encoding="utf-8",
    )
    purchased_path = tmp_path / "purchased.json"
    purchased_path.write_text("[]", encoding="utf-8")

    out_path = tmp_path / "public" / "prices.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Seed prior snapshot where gamenation had 5 valid offers
    out_path.write_text(
        json.dumps(
            {
                "games": [
                    {
                        "id": f"item-{i}-ps4",
                        "title": f"Item {i}: Long Edition",
                        "offers": [
                            {
                                "title": f"Item {i} PS4",
                                "platform": "PS4",
                                "condition": "used",
                                "region": "IN",
                                "store": "GameNation",
                                "store_id": "gamenation",
                                "price_local": 799.0,
                                "currency": "INR",
                                "price_inr": 799.0,
                                "in_stock": True,
                                "stock_detail": "In Stock",
                                "url": f"https://gamenation.in/{i}",
                            }
                        ],
                    }
                    for i in range(5)
                ]
            }
        ),
        encoding="utf-8",
    )

    empty_gn = _DummyEmptyGameNationScraper()
    snap = asyncio.run(
        build_and_write_snapshot(
            wishlist_path=wl_path,
            db_path=tmp_path / "prices.db",
            purchased_path=purchased_path,
            output_path=out_path,
            scrapers_override=[empty_gn],
        )
    )

    assert "gamenation" in (snap.get("stale_stores") or [])
    g0 = snap["games"][0]
    assert g0["best_india"] is not None
    assert g0["best_india"]["price_inr"] == 799.0
    assert g0["best_india"].get("stale") is True
    assert g0["search_query"] == "Item 0"
    assert g0["ps5_upgrade"] == "free"
    assert g0["target_price_inr"] == 899.0

    # Omit optional metadata cleanly when unset
    g1 = snap["games"][1]
    assert "search_query" not in g1
    assert "ps5_upgrade" not in g1
    assert "target_price_inr" not in g1


def test_export_snapshot_purges_foreign_editions_books_and_poisoned_buyback_atls(tmp_path: Path):
    from backend.db import PriceDatabase
    from backend.export_snapshot import _is_poisoned_atl, load_previous_snapshot_atls

    wl_path = tmp_path / "wishlist.json"
    wl_path.write_text(
        json.dumps(
            [
                {"id": "final-fantasy-vii-remake-ps4", "title": "Final Fantasy VII Remake", "platform": "PS4"},
                {"id": "concrete-genie-ps4", "title": "Concrete Genie", "platform": "PS4"},
                {"id": "tearaway-unfolded-ps4", "title": "Tearaway Unfolded", "platform": "PS4"},
            ]
        ),
        encoding="utf-8",
    )
    pur_path = tmp_path / "purchased.json"
    pur_path.write_text("[]", encoding="utf-8")
    db_path = tmp_path / "prices.db"
    out_path = tmp_path / "prices.json"

    db = PriceDatabase(db_path=db_path)
    db.save_search_results(
        query_key="PS4:final fantasy vii remake",
        items=[
            ScrapedItem(
                title="La saga Final Fantasy VII Remake (French Edition)",
                platform="PS4",
                condition="new",
                region="IN",
                store="Amazon.in",
                store_id="amazon_in",
                price_local=1258.95,
                currency="INR",
                price_inr=1258.95,
                in_stock=True,
                stock_detail="In Stock",
                url="https://www.amazon.in/dp/B0CRDQPMRW",
            ),
            ScrapedItem(
                title="Final Fantasy VII Remake - PS4 (Pre-owned)",
                platform="PS4",
                condition="used",
                region="IN",
                store="GameNation",
                store_id="gamenation",
                price_local=1199.0,
                currency="INR",
                price_inr=1199.0,
                in_stock=True,
                stock_detail="In Stock",
                url="https://gamenation.in/Products/Games/ff7r",
            ),
        ],
        wishlist_id="final-fantasy-vii-remake-ps4",
    )
    # Post-fix legitimate Console Garage New <= 550 must survive, whereas post-fix BUY BACK is purged by keyword
    db.save_search_results(
        query_key="PS4:tearaway unfolded",
        items=[
            ScrapedItem(
                title="Tearaway Unfolded PS4 (New)",
                platform="PS4",
                condition="new",
                region="IN",
                store="Console Garage",
                store_id="consolegarage",
                price_local=499.0,
                currency="INR",
                price_inr=499.0,
                in_stock=True,
                stock_detail="In Stock",
                url="https://consolegarage.com/products/tearaway-unfolded-ps4",
                scraped_at="2026-12-29T00:00:00+00:00",
            ),
            ScrapedItem(
                title="Tearaway Unfolded PS4 (BUY BACK)",
                platform="PS4",
                condition="used",
                region="IN",
                store="Console Garage",
                store_id="consolegarage",
                price_local=250.0,
                currency="INR",
                price_inr=250.0,
                in_stock=True,
                stock_detail="In Stock",
                url="https://consolegarage.com/products/tearaway-unfolded-ps4",
                scraped_at="2026-12-29T00:00:00+00:00",
            ),
        ],
        wishlist_id="tearaway-unfolded-ps4",
    )

    out_path.write_text(
        json.dumps(
            {
                "games": [
                    {
                        "id": "concrete-genie-ps4",
                        "all_time_low": {
                            "price_inr": 349.0,
                            "price_local": 349.0,
                            "currency": "INR",
                            "store": "Console Garage",
                            "region": "IN",
                            "condition": "new",
                            "url": "https://consolegarage.com/products/concrete-genie-ps4",
                            "scraped_at": "2026-12-22T00:00:00+00:00",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    assert "concrete-genie-ps4" not in load_previous_snapshot_atls(out_path)
    assert not _is_poisoned_atl(
        {
            "price_inr": 499.0,
            "store": "Console Garage",
            "condition": "new",
            "url": "https://consolegarage.com/products/tearaway-unfolded-ps4",
            "scraped_at": "2026-12-29T00:00:00+00:00",
        }
    )

    snap = asyncio.run(
        build_and_write_snapshot(
            wishlist_path=wl_path,
            db_path=db_path,
            purchased_path=pur_path,
            output_path=out_path,
            skip_scrape=True,
        )
    )
    by_id = {g["id"]: g for g in snap["games"]}
    ff7_titles = [o["title"] for o in by_id["final-fantasy-vii-remake-ps4"]["offers"]]
    assert ff7_titles == ["Final Fantasy VII Remake - PS4 (Pre-owned)"]
    assert by_id["final-fantasy-vii-remake-ps4"]["all_time_low"]["price_inr"] == 1199.0
    assert by_id["concrete-genie-ps4"]["all_time_low"] is None
    assert [o["title"] for o in by_id["tearaway-unfolded-ps4"]["offers"]] == ["Tearaway Unfolded PS4 (New)"]
    assert by_id["tearaway-unfolded-ps4"]["all_time_low"]["price_inr"] == 499.0


class _MidRunBlockedShopScraper(BaseScraper):
    store_id = "shopitree_sg"
    store_name = "Shopitree SG"
    region = "SG"
    currency = "SGD"

    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    async def _scrape(self, query, platform, aliases=(), exclude_keywords=(), fx_rates=None):
        self.calls += 1
        if self.calls == 1:
            return [
                ScrapedItem(
                    title=f"{query} ({platform}) Fresh",
                    platform=platform if platform != "ALL" else "PS5",
                    condition="new",
                    region="SG",
                    store=self.store_name,
                    store_id=self.store_id,
                    price_local=39.9,
                    currency="SGD",
                    price_inr=2590.0,
                    in_stock=True,
                    stock_detail="In Stock",
                    url="https://www.shopitree.com/fresh-0",
                )
            ], "ok"
        raise BotBlockedError("Rate limited by site (HTTP 429)")


class _SmallStoreAlwaysBlockedScraper(BaseScraper):
    store_id = "rarewaves_uk"
    store_name = "Rarewaves UK"
    region = "UK"
    currency = "GBP"

    async def _scrape(self, query, platform, aliases=(), exclude_keywords=(), fx_rates=None):
        raise BotBlockedError("Blocked by store anti-bot protection (HTTP 403)")


def test_export_snapshot_preserves_small_and_midrun_blocked_stores_and_prints_summary(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    wl_path = tmp_path / "wishlist.json"
    wl_path.write_text(
        json.dumps(
            [
                {
                    "id": f"item-{i}-ps5",
                    "title": f"Alpha Title {i}",
                    "platform": "PS5",
                    "category": "Popular Third-Party (AAA)",
                    "psn_in_url": "https://store.playstation.com/en-in/concept/123" if i == 0 else None,
                }
                for i in range(4)
            ]
        ),
        encoding="utf-8",
    )
    pur_path = tmp_path / "purchased.json"
    pur_path.write_text("[]", encoding="utf-8")

    out_path = tmp_path / "public" / "prices.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Prior snapshot:
    # - rarewaves_uk has ONLY 2 offers (< 5 threshold previously!)
    # - shopitree_sg has 4 offers (1 per game); mid-run scrape will succeed on 1 then trip HTTP 429!
    # - item-0-ps5 has a cached digital_psn_in entry
    prior_games = []
    for i in range(4):
        offers = [
            {
                "title": f"Alpha Title {i} PS5",
                "platform": "PS5",
                "condition": "new",
                "region": "SG",
                "store": "Shopitree SG",
                "store_id": "shopitree_sg",
                "price_local": 45.0,
                "currency": "SGD",
                "price_inr": 2925.0,
                "in_stock": True,
                "stock_detail": "In Stock",
                "url": f"https://www.shopitree.com/prior-{i}",
            }
        ]
        if i < 2:
            offers.append(
                {
                    "title": f"Alpha Title {i} PS5",
                    "platform": "PS5",
                    "condition": "new",
                    "region": "UK",
                    "store": "Rarewaves UK",
                    "store_id": "rarewaves_uk",
                    "price_local": 22.0,
                    "currency": "GBP",
                    "price_inr": 2596.0,
                    "in_stock": True,
                    "stock_detail": "In Stock",
                    "url": f"https://www.rarewaves.com/prior-{i}",
                }
            )
        g = {
            "id": f"item-{i}-ps5",
            "title": f"Alpha Title {i}",
            "offers": offers,
        }
        if i == 0:
            g["digital_psn_in"] = {
                "base_price_inr": 3999.0,
                "current_price_inr": 1999.0,
                "discount_pct": 50,
                "ps_plus_included": False,
                "edition_title": "Alpha Title 0",
                "url": "https://store.playstation.com/en-in/concept/123",
                "fetched_at": "2026-12-27T00:00:00+00:00",
                "stale": False,
            }
        prior_games.append(g)

    out_path.write_text(json.dumps({"games": prior_games}), encoding="utf-8")

    # Simulate missing Playwright Chromium executable in PSN India scraper
    async def _raise_missing_browser(*_args, **_kwargs):
        raise RuntimeError("Executable doesn't exist at /home/runner/.cache/ms-playwright/chromium")

    monkeypatch.setattr("backend.export_snapshot.probe_or_scrape_psn_entries", _raise_missing_browser)

    mid_shop = _MidRunBlockedShopScraper()
    small_rw = _SmallStoreAlwaysBlockedScraper()
    snap = asyncio.run(
        build_and_write_snapshot(
            wishlist_path=wl_path,
            db_path=tmp_path / "prices.db",
            purchased_path=pur_path,
            output_path=out_path,
            scrapers_override=[mid_shop, small_rw],
            enable_psn_india=True,
        )
    )
    stdout = capsys.readouterr().out

    # 1. Store with < 5 prior offers must keep its 2 offers marked stale=True
    assert "rarewaves_uk" in snap["skipped_blocked_stores"]
    assert "rarewaves_uk" in snap["stale_stores"]
    rw_offers = [o for g in snap["games"] for o in g["offers"] if o["store_id"] == "rarewaves_uk"]
    assert len(rw_offers) == 2
    assert all(o.get("stale") is True for o in rw_offers)

    # 2. Mid-run blocked store keeps fresh offer non-stale and carries missing 3 offers with stale=True
    assert "shopitree_sg" in snap["skipped_blocked_stores"]
    assert "shopitree_sg" in snap["stale_stores"]
    shop_offers = [o for g in snap["games"] for o in g["offers"] if o["store_id"] == "shopitree_sg"]
    assert len(shop_offers) == 4
    fresh_shop = [o for o in shop_offers if not o.get("stale")]
    stale_shop = [o for o in shop_offers if o.get("stale") is True]
    assert len(fresh_shop) == 1
    assert fresh_shop[0]["price_inr"] == 2590.0
    assert len(stale_shop) == 3

    # 3. PSN India Chromium failure preserves digital_psn_in marked stale=True instead of wiping
    psn0 = snap["games"][0].get("digital_psn_in")
    assert psn0 is not None
    assert psn0["current_price_inr"] == 1999.0
    assert psn0.get("stale") is True

    # 4. Per-store summary table printed with required columns & error details
    assert "store_id | in_stock | oos | carried_stale | http_or_error | elapsed_s" in stdout
    assert "shopitree_sg | 1 | 0 | 3 | Rate limited by site (HTTP 429)" in stdout
    assert "rarewaves_uk | 0 | 0 | 2 | Blocked by store anti-bot protection (HTTP 403)" in stdout
    assert "psn_india | 0 | 0 | 1 | RuntimeError: Executable doesn't exist" in stdout


def test_history_json_dedupes_12h_buckets_caps_180_and_excludes_poisoned_rows(tmp_path: Path):
    from datetime import datetime, timedelta, timezone
    from backend.db import PriceDatabase
    from backend.export_snapshot import MAX_HISTORY_POINTS, update_and_write_history
    from backend.models import WishlistEntry
    from backend.scrapers.cex import order_branches_mumbai_first

    # 1. Verify Mumbai-first CeX branch ordering without false matching Bengaluru Phoenix
    ordered = order_branches_mumbai_first(
        ["Pune Phoenix Mall", "Bengaluru Phoenix Mall", "Mumbai Kurla Phoenix Mall", "Mumbai Ghatkopar R City Mall", "Delhi Connaught"],
        region="IN",
    )
    assert ordered[:2] == ["Mumbai Kurla Phoenix Mall", "Mumbai Ghatkopar R City Mall"]
    assert "Pune Phoenix Mall" in ordered and "Bengaluru Phoenix Mall" in ordered

    db_path = tmp_path / "prices.db"
    db = PriceDatabase(db_path=db_path)
    wl_entries = [WishlistEntry(id="god-of-war-ps4", title="God of War", platform="PS4")]

    # Save 1 clean DB snapshot and 2 poisoned historical snapshots (pre-fix ConsoleGarage <= 550 and Amazon book)
    db.save_search_results(
        query_key="PS4:god of war",
        items=[
            ScrapedItem(
                title="God of War PS4 (New)",
                platform="PS4",
                condition="new",
                region="IN",
                store="Console Garage",
                store_id="consolegarage",
                price_local=399.0,
                currency="INR",
                price_inr=399.0,
                in_stock=True,
                stock_detail="In Stock",
                url="https://consolegarage.com/products/god-of-war",
                scraped_at="2026-12-20T05:00:00+00:00",
            ),
            ScrapedItem(
                title="God of War Lore Book Paperback",
                platform="PS4",
                condition="new",
                region="IN",
                store="Amazon.in",
                store_id="amazon_in",
                price_local=299.0,
                currency="INR",
                price_inr=299.0,
                in_stock=True,
                stock_detail="In Stock",
                url="https://www.amazon.in/dp/0744020506",
                scraped_at="2026-12-21T05:00:00+00:00",
            ),
            ScrapedItem(
                title="God of War (PS4) Pre-owned",
                platform="PS4",
                condition="used",
                region="IN",
                store="CeX India",
                store_id="cex_in",
                price_local=900.0,
                currency="INR",
                price_inr=900.0,
                in_stock=True,
                stock_detail="In Store (2 IN stores: Mumbai Kurla Phoenix Mall, Pune Phoenix Mall)",
                url="https://in.webuy.com/product-detail?id=123",
                branches=ordered,
                scraped_at="2026-12-24T04:00:00+00:00",
            ),
        ],
        wishlist_id="god-of-war-ps4",
    )

    # Confirm DB persists & reloads branches cleanly
    reloaded = db.get_latest_for_wishlist("god-of-war-ps4")
    cex_item = next(it for it in reloaded if it.store_id == "cex_in")
    assert cex_item.branches == ordered

    # Seed history.json with 185 prior 12-hour buckets so we test 180-point cap
    hist_path = tmp_path / "history.json"
    base_dt = datetime(2026, 6, 1, 0, 0, tzinfo=timezone.utc)
    prior_pts = []
    for k in range(185):
        t = base_dt + timedelta(hours=12 * k)
        slot_h = 0 if t.hour < 12 else 12
        prior_pts.append([f"{t:%Y-%m-%d}T{slot_h:02d}:00Z", 1200.0 + k, 1100.0 + k, None])
    hist_path.write_text(json.dumps({"god-of-war-ps4": prior_pts}), encoding="utf-8")

    games_payload = [
        {
            "id": "god-of-war-ps4",
            "best_india": {"price_inr": 850.0},
            "cheapest_overall": {"price_inr": 790.0},
            "digital_psn_in": {"current_price_inr": 749.0},
        }
    ]
    # Run twice inside the SAME 12-hour UTC window -> must dedupe into single bucket!
    update_and_write_history(
        entries=wl_entries,
        db=db,
        games_payload=games_payload,
        now_iso="2026-12-29T01:15:00+00:00",
        history_path=hist_path,
    )
    res_hist = update_and_write_history(
        entries=wl_entries,
        db=db,
        games_payload=[
            {
                "id": "god-of-war-ps4",
                "best_india": {"price_inr": 825.0},
                "cheapest_overall": {"price_inr": 790.0},
                "digital_psn_in": {"current_price_inr": 749.0},
            }
        ],
        now_iso="2026-12-29T09:45:00+00:00",
        history_path=hist_path,
    )

    series = res_hist["god-of-war-ps4"]
    assert len(series) == MAX_HISTORY_POINTS
    buckets = [pt[0] for pt in series]
    assert len(buckets) == len(set(buckets))
    # Poisoned pre-fix Console Garage (399) and Amazon book (299) must NEVER appear
    assert all(pt[1] != 399.0 and pt[1] != 299.0 for pt in series)
    # Clean historical 2026-12-24 snapshot preserved
    assert ["2026-12-24T00:00Z", 900.0, 900.0, None] in series
    # Same-bucket update updated price cleanly without duplicating 2026-12-29T00:00Z
    assert series[-1] == ["2026-12-29T00:00Z", 825.0, 790.0, 749.0]


def test_only_stores_scrapes_subset_and_preserves_untargeted_stores(tmp_path: Path):
    wl_path = tmp_path / "wishlist.json"
    wl_path.write_text(
        json.dumps(
            [
                {
                    "id": "game-0-ps4",
                    "title": "Game 0",
                    "platform": "PS4",
                    "category": "Sony First-Party",
                    "hltb_main_hrs": 12.5,
                    "developer": "Test Studio",
                    "steam_url": "https://store.steampowered.com/app/12345/",
                    "steam_appid": 12345,
                    "offline_status": "playable",
                    "critic_score": 88,
                }
            ]
        ),
        encoding="utf-8",
    )
    pur_path = tmp_path / "purchased.json"
    pur_path.write_text("[]", encoding="utf-8")
    out_path = tmp_path / "public" / "prices.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Prior snapshot has both untargeted cex_in (fresh) & cex_uk (stale) AND old gamenation
    out_path.write_text(
        json.dumps(
            {
                "games": [
                    {
                        "id": "game-0-ps4",
                        "title": "Game 0",
                        "offers": [
                            {
                                "title": "Game 0 PS4",
                                "platform": "PS4",
                                "condition": "used",
                                "region": "IN",
                                "store": "CeX India",
                                "store_id": "cex_in",
                                "price_local": 1200.0,
                                "currency": "INR",
                                "price_inr": 1200.0,
                                "in_stock": True,
                                "stock_detail": "In Stock Online",
                                "url": "https://in.webuy.com/keep-me",
                            },
                            {
                                "title": "Game 0 PS4",
                                "platform": "PS4",
                                "condition": "used",
                                "region": "UK",
                                "store": "CeX UK",
                                "store_id": "cex_uk",
                                "price_local": 10.0,
                                "currency": "GBP",
                                "price_inr": 1180.0,
                                "in_stock": True,
                                "stock_detail": "In Stock Online",
                                "url": "https://uk.webuy.com/keep-stale",
                                "stale": True,
                            },
                            {
                                "title": "Game 0 Old GN",
                                "platform": "PS4",
                                "condition": "used",
                                "region": "IN",
                                "store": "GameNation",
                                "store_id": "gamenation",
                                "price_local": 1499.0,
                                "currency": "INR",
                                "price_inr": 1499.0,
                                "in_stock": True,
                                "stock_detail": "In Stock",
                                "url": "https://gamenation.in/old-gn",
                            },
                        ],
                        "digital_psn_in": {
                            "base_price_inr": 2499.0,
                            "current_price_inr": 999.0,
                            "discount_pct": 60,
                            "ps_plus_included": False,
                            "edition_title": "Game 0",
                            "url": "https://store.playstation.com/en-in/product/TEST",
                            "fetched_at": "2026-12-28T00:00:00+00:00",
                            "stale": False,
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    good = _DummyGoodScraper()
    snap = asyncio.run(
        build_and_write_snapshot(
            wishlist_path=wl_path,
            db_path=tmp_path / "prices.db",
            purchased_path=pur_path,
            output_path=out_path,
            only_stores=["gamenation"],
            scrapers_override=[good],
            enable_psn_india=True,
        )
    )
    g0 = snap["games"][0]
    by_sid = {}
    for o in g0["offers"]:
        by_sid.setdefault(o["store_id"], []).append(o)

    # Fresh gamenation replaced old 1499 offer cleanly with 799
    assert [o["price_inr"] for o in by_sid["gamenation"]] == [799.0, 499.0]
    assert all(not o.get("stale") for o in by_sid["gamenation"])
    # Untargeted cex_in and cex_uk preserved verbatim (including stale flag on cex_uk, NOT falsely stale on cex_in)
    assert by_sid["cex_in"][0]["url"] == "https://in.webuy.com/keep-me"
    assert not by_sid["cex_in"][0].get("stale")
    assert by_sid["cex_uk"][0]["stale"] is True
    # Existing PSN offer preserved untagged as stale because only_stores skips PSN scrape safely
    assert g0["digital_psn_in"]["current_price_inr"] == 999.0
    assert not g0["digital_psn_in"].get("stale")
    # Additive Wave 2 fields emitted only when populated (critic_score permanently ignored)
    assert g0["hltb_main_hrs"] == 12.5
    assert g0["developer"] == "Test Studio"
    assert g0["steam_url"] == "https://store.steampowered.com/app/12345/"
    assert g0["steam_appid"] == 12345
    assert g0["offline_status"] == "playable"
    assert "critic_score" not in g0
    assert "title_id" not in g0




