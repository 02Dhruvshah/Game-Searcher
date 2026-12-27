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
    assert written["purchased"] == [
        {
            "id": "bloodborne-ps4",
            "title": "Bloodborne",
            "platform": "PS4",
            "disc_status": "complete",
            "notes": "",
        }
    ]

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

