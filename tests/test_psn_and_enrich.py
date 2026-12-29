import asyncio
import json
from pathlib import Path
from typing import Any, Dict

import playwright.async_api as pw_async

from backend.export_snapshot import build_and_write_snapshot
from backend.models import PsnIndiaOffer, ScrapedItem, WishlistEntry
from backend.scrapers.base import BaseScraper
from backend.scrapers.psn_india import (
    parse_psn_graphql_payloads,
    parse_psn_html_fallback,
    probe_or_scrape_psn_entries,
)
from scripts.enrich_metadata import extract_bc_data_from_html, pick_best_bc_search_href


def test_parse_psn_graphql_payloads_merges_sale_and_ps_plus():
    payloads = [
        # Early telemetry response without price fields should not block real CTA data
        {
            "data": {
                "productRetrieve": {
                    "name": "God of War Ragnarök",
                    "webctas": [{"action": {"type": "ADD_TO_CART"}, "price": {"currencyCode": "INR"}}],
                }
            }
        },
        # Real CTA payload with sale + endTime + secondary PS Plus CTA at equal price
        {
            "data": {
                "productRetrieve": {
                    "name": "God of War Ragnarök PS4 & PS5",
                    "webctas": [
                        {
                            "action": {"type": "ADD_TO_CART"},
                            "price": {
                                "basePriceValue": 4999,
                                "discountedValue": 2499,
                                "discountText": "-50%",
                                "endTime": "1799452740000",
                                "serviceBranding": ["NONE"],
                                "isTiedToSubscription": False,
                            },
                        },
                        {
                            "action": {"type": "PS_PLUS"},
                            "price": {
                                "basePriceValue": 4999,
                                "discountedValue": 2499,
                                "serviceBranding": ["PS_PLUS"],
                                "isTiedToSubscription": True,
                            },
                        },
                    ],
                }
            }
        },
    ]

    offer = parse_psn_graphql_payloads(
        payloads,
        url="https://store.playstation.com/en-in/concept/10001850",
        fetched_at="2026-12-28T00:00:00+00:00",
    )
    assert offer is not None
    assert offer.base_price_inr == 4999.0
    assert offer.current_price_inr == 2499.0
    assert offer.discount_pct == 50
    assert offer.discount_end_iso == "2027-01-08T23:59:00+00:00"
    assert offer.ps_plus_included is True
    assert offer.edition_title == "God of War Ragnarök"
    assert offer.stale is False


def test_parse_psn_html_fallback_extracts_jsonld_and_rejects_non_inr():
    html_inr = """
    <html><head>
    <script type="application/ld+json">
    {"@type": "Product", "name": "MediEvil", "offers": {"price": "1,999", "priceCurrency": "INR"}}
    </script>
    </head><body><p>Included with PlayStation Plus Extra</p></body></html>
    """
    offer = parse_psn_html_fallback(
        html_inr,
        url="https://store.playstation.com/en-in/product/EP9000-CUSA12982_00-MEDIEVILHD000001",
        fetched_at="2026-12-28T00:00:00+00:00",
    )
    assert offer is not None
    assert offer.current_price_inr == 1999.0
    assert offer.base_price_inr == 1999.0
    assert offer.discount_pct == 0
    assert offer.ps_plus_included is True
    assert offer.edition_title == "MediEvil"

    html_usd = """
    <html><head>
    <script type="application/ld+json">
    {"@type": "Product", "name": "Demo US", "offers": {"price": "19.99", "priceCurrency": "USD"}}
    </script>
    </head><body></body></html>
    """
    assert parse_psn_html_fallback(html_usd, url="https://store.playstation.com/en-in/product/X") is None


def test_probe_or_scrape_psn_entries_anti_wipe_carries_forward_stale(monkeypatch):
    class _FailingPage:
        async def route(self, *_args, **_kwargs):
            return None

        def on(self, *_args, **_kwargs):
            return None

        async def goto(self, *_args, **_kwargs):
            raise RuntimeError("PSN blocked HTTP 403")

        async def close(self):
            return None

    class _DummyContext:
        async def new_page(self):
            return _FailingPage()

        async def close(self):
            return None

    class _DummyBrowser:
        async def new_context(self, **_kwargs):
            return _DummyContext()

        async def close(self):
            return None

    class _DummyChromium:
        async def launch(self, **_kwargs):
            return _DummyBrowser()

    class _DummyPlaywright:
        chromium = _DummyChromium()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(pw_async, "async_playwright", lambda: _DummyPlaywright())

    entries = [
        WishlistEntry(
            id="knack-ii-ps4",
            title="Knack II",
            platform="PS4",
            category="Sony First-Party",
            psn_in_url="https://store.playstation.com/en-in/product/EP9000-CUSA07670_00-KNACK20000000000",
        )
    ]
    prev_map: Dict[str, Dict[str, Any]] = {
        "knack-ii-ps4": {
            "base_price_inr": 2499.0,
            "current_price_inr": 1249.0,
            "discount_pct": 50,
            "discount_end_iso": "2027-01-01T00:00:00+00:00",
            "ps_plus_included": False,
            "edition_title": "KNACK 2",
            "url": "https://store.playstation.com/en-in/product/EP9000-CUSA07670_00-KNACK20000000000",
            "fetched_at": "2026-12-27T00:00:00+00:00",
            "stale": False,
        }
    }

    offers, meta = asyncio.run(
        probe_or_scrape_psn_entries(
            entries,
            prev_psn_by_id=prev_map,
            concurrency=1,
            delay_range=(0.0, 0.0),
            block_threshold=1,
        )
    )
    assert meta["aborted"] is True
    assert meta["stale_carried"] == 1
    assert "knack-ii-ps4" in offers
    assert offers["knack-ii-ps4"].stale is True
    assert offers["knack-ii-ps4"].current_price_inr == 1249.0


def test_backwards_compatible_html_extraction_and_href_matching():
    search_html = """
    <div class="results">
      <a href="/games/god-of-war-iii-remastered/">
        <h3>God of War III Remastered Locked 60 FPS Updated for PS5</h3>
      </a>
      <a href="/games/other-game/"><h3>Other Game</h3></a>
    </div>
    """
    href = pick_best_bc_search_href(search_html, "God of War 3 Remastered")
    assert href == "/games/god-of-war-iii-remastered/"

    bc60_html = """
    <div class="det-tab">
      <div class="det-p">HDR</div><div class="det-a"><i class="fa-check-circle"></i> Yes</div>
      <div class="det-p">Unpatch</div><div class="det-a">Yes</div>
      <div class="det-p">PS5 Issues</div><div class="det-a">No</div>
    </div>
    <h3 class="tab">Playstation 5</h3>
    <div class="info-table">
      <div class="o-res">2160p Dynamic</div><div class="o-fps">Locked 60 FPS</div>
    </div>
    """
    perf, feats = extract_bc_data_from_html(bc60_html)
    assert perf == "bc_60"
    assert "Locked 60 FPS" in feats
    assert "Native 4K" in feats
    assert "HDR" in feats
    assert "Unpatch Available" in feats

    # Playstation 5 Native 60 FPS must not mask a 30 FPS backwards-compatible PS4 disc
    bc30_with_native_html = """
    <div class="det-tab">
      <div class="det-p">Separate PS5 Version</div><div class="det-a">Yes</div>
    </div>
    <h3 class="tab">Playstation 5</h3>
    <div class="info-table">
      <div class="o-res">1080p</div><div class="o-fps">Locked 30 FPS</div>
    </div>
    <h3 class="tab">Playstation 5 Native</h3>
    <div class="info-table">
      <div class="o-res">2160p</div><div class="o-fps">Locked 60 FPS</div>
    </div>
    """
    perf2, feats2 = extract_bc_data_from_html(bc30_with_native_html)
    assert perf2 == "bc_30"
    assert "Locked 30 FPS" in feats2

    issues_html = """
    <div class="det-tab">
      <div class="det-p">PS5 Issues</div><div class="det-a">Yes</div>
    </div>
    <h3 class="tab">Playstation 5</h3>
    <div class="info-table">
      <div class="o-res">1080p</div><div class="o-fps">Locked 60 FPS</div>
    </div>
    """
    perf3, feats3 = extract_bc_data_from_html(issues_html)
    assert perf3 == "ps5_issues"
    assert "PS5 Issues" in feats3


class _DummyStoreScraper(BaseScraper):
    store_id = "gameloot"
    store_name = "GameLoot"
    region = "IN"
    currency = "INR"

    async def _scrape(self, query, platform, aliases=(), exclude_keywords=(), fx_rates=None):
        return [
            ScrapedItem(
                title=f"{query} ({platform})",
                platform=platform if platform != "ALL" else "PS4",
                condition="used",
                region="IN",
                store=self.store_name,
                store_id=self.store_id,
                price_local=1499.0,
                currency="INR",
                price_inr=1499.0,
                in_stock=True,
                stock_detail="In Stock",
                url="https://gameloot.in/test-item",
            )
        ], "ok"


def test_export_snapshot_digital_psn_is_strictly_additive_and_preserves_flutter_fields(tmp_path: Path):
    wl_path = tmp_path / "wishlist.json"
    wl_path.write_text(
        json.dumps(
            [
                {
                    "id": "days-gone-ps4",
                    "title": "Days Gone",
                    "platform": "PS4",
                    "category": "Sony First-Party",
                    "ps5_upgrade": "paid",
                    "ps5_upgrade_price_inr": 500,
                    "ps5_upgrade_note": "INR 500 upgrade to PS5 Remastered",
                    "ps5_perf": "bc_60",
                    "ps5_features": ["Locked 60 FPS", "HDR"],
                    "psn_in_url": "https://store.playstation.com/en-in/product/EP9000-CUSA09175_00-DAYSGONECOMPLETE",
                    "psn_concept_id": "224937",
                }
            ]
        ),
        encoding="utf-8",
    )
    pur_path = tmp_path / "purchased.json"
    pur_path.write_text("[]", encoding="utf-8")
    out_path = tmp_path / "public" / "prices.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    psn_override = {
        "days-gone-ps4": PsnIndiaOffer(
            base_price_inr=2999.0,
            current_price_inr=999.0,
            discount_pct=67,
            discount_end_iso="2027-01-08T23:59:00+00:00",
            ps_plus_included=True,
            edition_title="Days Gone Standard Edition",
            url="https://store.playstation.com/en-in/product/EP9000-CUSA09175_00-DAYSGONECOMPLETE",
            fetched_at="2026-12-28T00:00:00+00:00",
            stale=False,
        )
    }

    snap = asyncio.run(
        build_and_write_snapshot(
            wishlist_path=wl_path,
            db_path=tmp_path / "prices.db",
            purchased_path=pur_path,
            output_path=out_path,
            scrapers_override=[_DummyStoreScraper()],
            enable_psn_india=True,
            psn_offers_override=psn_override,
        )
    )

    g = snap["games"][0]
    # Required Flutter keys preserved strictly with physical offers untouched
    assert g["best_india"]["price_inr"] == 1499.0
    assert g["cheapest_overall"]["price_inr"] == 1499.0
    assert len(g["offers"]) == 1
    assert len(g["in_stock_offers"]) == 1
    assert all(o["store_id"] == "gameloot" for o in g["offers"])

    # Additive metadata + digital_psn_in preserved under dedicated key
    assert g["ps5_upgrade"] == "paid"
    assert g["ps5_upgrade_price_inr"] == 500
    assert g["ps5_perf"] == "bc_60"
    assert g["ps5_features"] == ["Locked 60 FPS", "HDR"]
    assert g["digital_psn_in"]["current_price_inr"] == 999.0
    assert g["digital_psn_in"]["discount_pct"] == 67
    assert g["digital_psn_in"]["ps_plus_included"] is True


def test_parse_psn_graphql_payloads_handles_free_and_rupee_strings():
    # Scenario A: Genuine non-subscription free title
    free_payload = [
        {
            "data": {
                "productRetrieve": {
                    "name": "PSN Free Title",
                    "webctas": [
                        {
                            "action": {"type": "DOWNLOAD"},
                            "price": {
                                "discountedPrice": "Free",
                                "isFree": True,
                                "isTiedToSubscription": False,
                            },
                        }
                    ],
                }
            }
        }
    ]
    free_offer = parse_psn_graphql_payloads(
        free_payload,
        url="https://store.playstation.com/en-in/concept/999",
        fetched_at="2026-12-28T00:00:00+00:00",
    )
    assert free_offer is not None
    assert free_offer.current_price_inr == 0.0
    assert free_offer.ps_plus_included is False

    # Scenario B: PS Plus included CTA with string MRP should keep buy price, not overwrite with ₹0
    psplus_payload = [
        {
            "data": {
                "productRetrieve": {
                    "name": "PSN Plus Catalog Title",
                    "webctas": [
                        {
                            "action": {"type": "ADD_TO_CART"},
                            "price": {
                                "basePrice": "Rs 3,499",
                                "discountedPrice": "Rs 3,499",
                                "isTiedToSubscription": False,
                            },
                        },
                        {
                            "action": {"type": "PS_PLUS"},
                            "price": {
                                "basePrice": "Rs 3,499",
                                "discountedPrice": "Included",
                                "serviceBranding": ["PS_PLUS"],
                                "isTiedToSubscription": True,
                            },
                        },
                    ],
                }
            }
        }
    ]
    offer = parse_psn_graphql_payloads(
        psplus_payload,
        url="https://store.playstation.com/en-in/concept/998",
        fetched_at="2026-12-28T00:00:00+00:00",
    )
    assert offer is not None
    assert offer.base_price_inr == 3499.0
    assert offer.current_price_inr == 3499.0
    assert offer.ps_plus_included is True


def test_steam_payload_parsing_and_nongame_rejection(tmp_path: Path, monkeypatch):
    import scripts.enrich_wave2 as ew2

    monkeypatch.setattr(ew2, "CACHE_DIR", tmp_path / "cache")

    search_payload = {
        "items": [
            {"type": "app", "id": 111, "name": "The Witcher 3: Wild Hunt - Soundtrack"},
            {"type": "app", "id": 222, "name": "The Witcher 3: Wild Hunt - Expansion Pass (DLC)"},
            {"type": "app", "id": 333, "name": "Watch Dogs 2"},
            {"type": "app", "id": 444, "name": "The Witcher 3: Wild Hunt Demo"},
            {"type": "app", "id": 292030, "name": "The Witcher® 3: Wild Hunt"},
        ]
    }
    cands = ew2.select_best_steam_candidates("The Witcher 3: Wild Hunt", search_payload)
    assert [int(c["id"]) for c in cands] == [292030]

    # Reject unrelated sequels & DLC/demos cleanly
    assert ew2.select_best_steam_candidates("Watch Dogs", {"items": [{"type": "app", "id": 333, "name": "Watch Dogs 2"}]}) == []
    assert ew2.select_best_steam_candidates("The Last of Us Part I", {"items": [{"type": "app", "id": 999, "name": "The Last of Us Part II Remastered"}]}) == []

    # appdetails validation: success: false -> None
    assert ew2.parse_steam_appdetails(292030, {"292030": {"success": False}}, "The Witcher 3: Wild Hunt") is None

    # appdetails validation: type != "game" -> None
    dlc_details = {"222": {"success": True, "data": {"type": "dlc", "steam_appid": 222, "name": "The Witcher 3: Wild Hunt"}}}
    assert ew2.parse_steam_appdetails(222, dlc_details, "The Witcher 3: Wild Hunt") is None

    music_details = {"111": {"success": True, "data": {"type": "music", "steam_appid": 111, "name": "The Witcher 3: Wild Hunt"}}}
    assert ew2.parse_steam_appdetails(111, music_details, "The Witcher 3: Wild Hunt") is None

    # appdetails validation: type == "game" with price_overview: None succeeds & extracts zero critic data
    valid_details = {
        "292030": {
            "success": True,
            "data": {
                "type": "game",
                "steam_appid": 292030,
                "name": "The Witcher 3: Wild Hunt",
                "developers": ["CD PROJEKT RED"],
                "metacritic": {"score": 93},
                "price_overview": None,
            },
        }
    }
    parsed = ew2.parse_steam_appdetails(292030, valid_details, "The Witcher 3: Wild Hunt")
    assert parsed == {
        "steam_appid": 292030,
        "steam_url": "https://store.steampowered.com/app/292030/",
        "developer": "CD PROJEKT RED",
    }
    assert "critic_score" not in parsed

    # Run-once idempotency: already populated entries are skipped without touching HTTP
    already = {
        "id": "the-witcher-3-ps4",
        "title": "The Witcher 3: Wild Hunt",
        "steam_url": "https://store.steampowered.com/app/292030/",
        "steam_appid": 292030,
        "developer": "CD PROJEKT RED",
    }
    assert ew2.enrich_steam_entry(already, force=False) is False


def test_new_enrichment_fields_preserved_across_purchased_and_api(tmp_path: Path, monkeypatch):
    from fastapi.testclient import TestClient
    import backend.export_snapshot as bes
    import backend.main as bmain
    from backend.db import PriceDatabase
    from backend.export_snapshot import _normalize_purchased_record

    # Normalization preserves all additive fields & drops critic_score
    norm = _normalize_purchased_record(
        {
            "id": "test-disc-ps4",
            "title": "Test Disc",
            "platform": "PS4",
            "price_paid_inr": 800,
            "psn_in_url": "https://store.playstation.com/en-in/product/TEST",
            "steam_url": "https://store.steampowered.com/app/1234/",
            "steam_appid": 1234,
            "hltb_main_hrs": 15.0,
            "hltb_extra_hrs": 28.5,
            "developer": "Test Dev",
            "title_id": "CUSA00001",
            "offline_status": "playable",
            "offline_note": "Full game on disc",
            "critic_score": 90,
        }
    )
    assert norm["psn_in_url"] == "https://store.playstation.com/en-in/product/TEST"
    assert norm["steam_url"] == "https://store.steampowered.com/app/1234/"
    assert norm["steam_appid"] == 1234
    assert norm["hltb_main_hrs"] == 15.0
    assert norm["hltb_extra_hrs"] == 28.5
    assert norm["developer"] == "Test Dev"
    assert norm["title_id"] == "CUSA00001"
    assert norm["offline_status"] == "playable"
    assert norm["offline_note"] == "Full game on disc"
    assert "critic_score" not in norm

    # Full isolated API roundtrip wishlist -> purchased -> patch -> restore -> export snapshot
    wl_path = tmp_path / "wishlist.json"
    pur_path = tmp_path / "purchased.json"
    snap_path = tmp_path / "public" / "prices.json"
    snap_path.parent.mkdir(parents=True, exist_ok=True)
    wl_path.write_text("[]", encoding="utf-8")
    pur_path.write_text("[]", encoding="utf-8")
    temp_db = PriceDatabase(db_path=tmp_path / "prices.db")

    monkeypatch.setattr(bmain, "WISHLIST_PATH", wl_path)
    monkeypatch.setattr(bmain, "PURCHASED_PATH", pur_path)
    monkeypatch.setattr(bes, "PURCHASED_PATH", pur_path)
    monkeypatch.setattr(bmain, "db", temp_db)

    client = TestClient(bmain.app)
    r_add = client.post(
        "/api/wishlist",
        json={
            "title": "Preserved Enrichment Disc",
            "platform": "PS5",
            "psn_in_url": "https://store.playstation.com/en-in/product/PPSA99999",
            "steam_url": "https://store.steampowered.com/app/77777/",
            "steam_appid": 77777,
            "hltb_main_hrs": 11.5,
            "hltb_extra_hrs": 19.0,
            "developer": "Sample Studio",
            "title_id": "PPSA99999",
            "offline_status": "playable",
            "offline_note": "Offline complete on disc",
            "critic_score": 85,
        },
    )
    assert r_add.status_code == 200
    wid = r_add.json()["entry"]["id"]

    # Move wishlist -> purchased and check preservation
    r_buy = client.post("/api/purchased", json={"id": wid, "price_paid_inr": 1150, "store": "CeX India"})
    assert r_buy.status_code == 200
    pur_obj = r_buy.json()["purchased"]
    assert pur_obj["psn_in_url"] == "https://store.playstation.com/en-in/product/PPSA99999"
    assert pur_obj["steam_url"] == "https://store.steampowered.com/app/77777/"
    assert pur_obj["steam_appid"] == 77777
    assert pur_obj["hltb_main_hrs"] == 11.5
    assert pur_obj["developer"] == "Sample Studio"
    assert pur_obj["title_id"] == "PPSA99999"
    assert pur_obj["offline_status"] == "playable"
    assert "critic_score" not in pur_obj

    # Patch notes/play_status and confirm nothing was stripped
    r_patch = client.patch(f"/api/purchased/{wid}", json={"play_status": "playing", "notes": "Mint disc"})
    assert r_patch.status_code == 200
    patched = r_patch.json()["purchased"]
    assert patched["steam_url"] == "https://store.steampowered.com/app/77777/"
    assert patched["steam_appid"] == 77777
    assert patched["psn_in_url"] == "https://store.playstation.com/en-in/product/PPSA99999"
    assert patched["title_id"] == "PPSA99999"

    # Details endpoint for purchased disc preserves fields too
    r_det = client.get(f"/api/wishlist/{wid}/details")
    assert r_det.status_code == 200
    det_g = r_det.json()["game"]
    assert det_g["steam_url"] == "https://store.steampowered.com/app/77777/"
    assert det_g["psn_in_url"] == "https://store.playstation.com/en-in/product/PPSA99999"
    assert det_g["title_id"] == "PPSA99999"

    # Export snapshot in skip-scrape mode exports psn_in_url & steam_url on purchased rows cleanly
    snap = asyncio.run(
        build_and_write_snapshot(
            wishlist_path=wl_path,
            db_path=tmp_path / "prices.db",
            purchased_path=pur_path,
            output_path=snap_path,
            skip_scrape=True,
        )
    )
    assert len(snap["purchased"]) == 1
    sp = snap["purchased"][0]
    assert sp["psn_in_url"] == "https://store.playstation.com/en-in/product/PPSA99999"
    assert sp["steam_url"] == "https://store.steampowered.com/app/77777/"
    assert sp["steam_appid"] == 77777
    assert sp["hltb_main_hrs"] == 11.5

    # Move back to wishlist preserves all fields
    r_del = client.delete(f"/api/purchased/{wid}")
    assert r_del.status_code == 200
    restored = r_del.json()["restored_entry"]
    assert restored["steam_url"] == "https://store.steampowered.com/app/77777/"
    assert restored["steam_appid"] == 77777
    assert restored["psn_in_url"] == "https://store.playstation.com/en-in/product/PPSA99999"
    assert restored["title_id"] == "PPSA99999"
    assert restored["hltb_main_hrs"] == 11.5


def test_strict_hltb_candidate_selection_and_serialstation_removed():
    from types import SimpleNamespace
    import scripts.enrich_wave2 as ew2

    assert not hasattr(ew2, "enrich_serialstation_entry")

    # Even if noisy/partial matches have higher HLTB similarity scores, "Days Gone" must pick exact match
    noisy_with_exact = [
        SimpleNamespace(game_name="Seven: The Days Long Gone", similarity=0.95, main_story=24.0, main_extra=32.0),
        SimpleNamespace(game_name="Long Gone Days", similarity=0.90, main_story=6.5, main_extra=8.0),
        SimpleNamespace(game_name="Days Gone", similarity=0.72, main_story=36.0, main_extra=50.5),
    ]
    picked = ew2.select_best_hltb_result("Days Gone", noisy_with_exact)
    assert picked is not None
    assert picked.game_name == "Days Gone"

    # When only false-positive candidates exist, return None instead of wrong game
    only_false = [
        SimpleNamespace(game_name="Seven: The Days Long Gone", similarity=0.95, main_story=24.0, main_extra=32.0),
        SimpleNamespace(game_name="Long Gone Days", similarity=0.90, main_story=6.5, main_extra=8.0),
    ]
    assert ew2.select_best_hltb_result("Days Gone", only_false) is None

    # Disambiguate numeric/Roman sequel entries cleanly
    assert (
        ew2.select_best_hltb_result(
            "The Last of Us Part I",
            [SimpleNamespace(game_name="The Last of Us Part II", similarity=0.92, main_story=24.0, main_extra=30.0)],
        )
        is None
    )
    assert (
        ew2.select_best_hltb_result(
            "Resident Evil Village",
            [SimpleNamespace(game_name="Resident Evil 7: Biohazard", similarity=0.88, main_story=9.5, main_extra=12.0)],
        )
        is None
    )

    # Alias matching for standalone titles ("Dragon's Crown Pro", "NieR: Automata", "The LEGO Ninjago Movie Videogame")
    assert (
        ew2.select_best_hltb_result(
            "Dragon's Crown Pro",
            [SimpleNamespace(game_name="Dragon's Crown", similarity=0.75, main_story=14.0, main_extra=20.8)],
            alias_title=ew2.HLTB_SEARCH_ALIASES["dragons-crown-pro-ps4"],
        ).game_name
        == "Dragon's Crown"
    )
    assert (
        ew2.select_best_hltb_result(
            "NieR: Automata: Game of the YoRHa Edition",
            [SimpleNamespace(game_name="NieR:Automata", similarity=0.8, main_story=21.3, main_extra=37.6)],
            alias_title=ew2.HLTB_SEARCH_ALIASES["nier-automata-ps4"],
        ).game_name
        == "NieR:Automata"
    )
    assert (
        ew2.select_best_hltb_result(
            "LEGO Ninjago Movie Video Game",
            [SimpleNamespace(game_name="The LEGO Ninjago Movie Videogame", similarity=0.54, main_story=6.25, main_extra=10.06)],
            alias_title=ew2.HLTB_SEARCH_ALIASES["lego-ninjago-movie-video-game-ps4"],
        ).game_name
        == "The LEGO Ninjago Movie Videogame"
    )


def test_psn_ps_plus_zero_scrubbed_and_never_plots_zero_in_history(tmp_path: Path):
    wl_path = tmp_path / "wishlist.json"
    wl_path.write_text(
        json.dumps(
            [
                {
                    "id": "prey-ps4",
                    "title": "Prey",
                    "platform": "PS4",
                    "category": "Popular Third-Party (AAA)",
                    "psn_in_url": "https://store.playstation.com/en-in/product/EP1003-CUSA06559_00-PREYPS4FULLGAME1",
                }
            ]
        ),
        encoding="utf-8",
    )
    pur_path = tmp_path / "purchased.json"
    pur_path.write_text("[]", encoding="utf-8")
    out_path = tmp_path / "public" / "prices.json"
    hist_path = tmp_path / "public" / "history.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Seed corrupted ₹0 PSN entry in both prior snapshot & prior history.json
    out_path.write_text(
        json.dumps(
            {
                "games": [
                    {
                        "id": "prey-ps4",
                        "title": "Prey",
                        "digital_psn_in": {
                            "base_price_inr": 0.0,
                            "current_price_inr": 0.0,
                            "discount_pct": 0,
                            "ps_plus_included": True,
                            "edition_title": "Prey",
                            "url": "https://store.playstation.com/en-in/product/EP1003-CUSA06559_00-PREYPS4FULLGAME1",
                            "fetched_at": "2026-12-28T00:00:00+00:00",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    hist_path.write_text(
        json.dumps({"prey-ps4": [["2026-12-28T00:00Z", 1199.0, 999.0, 0.0]]}),
        encoding="utf-8",
    )

    # Also verify GraphQL parser ignores PS Plus / upsell / Included CTAs with ₹0
    gql_offer = parse_psn_graphql_payloads(
        [
            {
                "data": {
                    "productRetrieve": {
                        "name": "Prey",
                        "webctas": [
                            {
                                "action": {"type": "PS_PLUS"},
                                "price": {
                                    "basePriceValue": 0,
                                    "discountedPrice": "Included",
                                    "upsellServiceBranding": ["PS_PLUS"],
                                    "isFree": True,
                                    "isTiedToSubscription": False,
                                },
                            }
                        ],
                    }
                }
            }
        ],
        url="https://store.playstation.com/en-in/product/EP1003-CUSA06559_00-PREYPS4FULLGAME1",
        fetched_at="2026-12-29T00:00:00+00:00",
    )
    assert gql_offer is not None
    assert gql_offer.ps_plus_included is True
    assert gql_offer.current_price_inr is None

    snap = asyncio.run(
        build_and_write_snapshot(
            wishlist_path=wl_path,
            db_path=tmp_path / "prices.db",
            purchased_path=pur_path,
            output_path=out_path,
            history_path=hist_path,
            scrapers_override=[_DummyStoreScraper()],
            enable_psn_india=True,
            psn_offers_override={"prey-ps4": gql_offer},
        )
    )
    psn = snap["games"][0]["digital_psn_in"]
    assert psn["ps_plus_included"] is True
    assert psn["current_price_inr"] is None
    assert psn["base_price_inr"] is None
    assert psn["discount_pct"] == 0

    hist_doc = json.loads(hist_path.read_text(encoding="utf-8"))
    for pt in hist_doc.get("prey-ps4", []):
        assert pt[3] is None or pt[3] > 0, f"₹0 PSN leaked into history.json: {pt}"




