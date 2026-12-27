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

