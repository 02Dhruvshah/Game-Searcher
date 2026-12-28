import asyncio
import json
from pathlib import Path

from backend.config import FALLBACK_FX_RATES, STORE_METADATA
from backend.db import PriceDatabase
from backend.export_snapshot import build_and_write_snapshot, load_store_prefs
from backend.matcher import is_non_game_product
from backend.models import ScrapedItem
from backend.scrapers import SCRAPER_CLASSES
from backend.scrapers.base import BaseScraper
from backend.scrapers.consolegarage import parse_consolegarage_product_payload


def test_consolegarage_rejects_buyback_and_sell_variants_across_mixed_payloads():
    mixed_payload = {
        "title": "Concrete Genie PS4",
        "options": [{"name": "Condition", "values": ["Pre-Owned (USED)", "New", "BUYBACK (SELL)", "BUY BACK"]}],
        "variants": [
            {"id": 1, "title": "Pre-Owned(USED)", "option1": "Pre-Owned(USED)", "price": 99900, "available": True},
            {"id": 2, "title": "New", "option1": "New", "price": 119900, "available": True},
            {"id": 3, "title": "BUYBACK(SELL)", "option1": "BUYBACK(SELL)", "price": 34900, "available": True},
            {"id": 4, "title": "BUY BACK", "option1": "BUY BACK", "price": 35000, "available": True},
            {"id": 5, "title": "Sell To Us", "option1": "Sell To Us", "price": 36000, "available": True},
            {"id": 6, "title": "Trade-In", "option1": "Trade-In", "price": 37000, "available": True},
            {"id": 7, "title": "Default Title", "option1": "Default Title", "price": 38000, "available": True},
        ],
    }

    offers = parse_consolegarage_product_payload(
        data=mixed_payload,
        path_url="/products/concrete-genie-ps4",
        item_plat="PS4",
        store_name="Console Garage",
        store_id="consolegarage",
        region="IN",
        currency="INR",
        to_inr_fn=lambda amt, _cur: round(float(amt), 2),
    )

    assert len(offers) == 2
    assert {o.condition for o in offers} == {"used", "new"}
    assert all("buyback" not in o.title.lower() and "buy back" not in o.title.lower() for o in offers)
    assert all("sell" not in o.title.lower() and "trade" not in o.title.lower() for o in offers)

    # Product-level BUY BACK listing must return nothing at all
    buyback_prod = {
        "title": "Borderlands The Handsome Collection (PS4) (BUY BACK)",
        "variants": [{"id": 10, "title": "Default Title", "price": 40000, "available": True}],
    }
    assert (
        parse_consolegarage_product_payload(
            data=buyback_prod,
            path_url="/products/borderlands-buy-back",
            item_plat="PS4",
            store_name="Console Garage",
            store_id="consolegarage",
            region="IN",
            currency="INR",
            to_inr_fn=lambda amt, _cur: round(float(amt), 2),
        )
        == []
    )

    assert is_non_game_product("Concrete Genie (PS4) (BUY BACK)")
    assert is_non_game_product("God of War (SELL)")
    assert is_non_game_product("Elden Ring Trade-In Offer")


def test_store_registry_eur_prefs_and_snapshot_wiring(tmp_path: Path):
    # Probed-healthy stores must be registered; blocked/excluded stores must not slip in
    for sid in ("cex_ie", "rarewaves_uk", "thegamecollection_uk", "cashconverters_uk", "toyorgame_sg", "shopitree_sg", "qisahn_sg"):
        assert sid in STORE_METADATA
        assert sid in SCRAPER_CLASSES

    assert "musicmagpie" not in SCRAPER_CLASSES
    assert "carousell_sg" not in SCRAPER_CLASSES
    assert "smyths" not in SCRAPER_CLASSES
    assert STORE_METADATA["cex_ie"]["region"] == "IE"
    assert STORE_METADATA["cex_ie"]["currency"] == "EUR"

    prefs = load_store_prefs()
    assert len(prefs) == len(STORE_METADATA)
    by_sid = {p["store_id"]: p for p in prefs}
    assert by_sid["cex_ie"]["enabled_in_scrape"] is True
    assert by_sid["amazon_in"]["enabled_in_scrape"] is False

    class _DummyIeScraper(BaseScraper):
        store_id = "cex_ie"
        store_name = "CeX Ireland"
        region = "IE"
        currency = "EUR"

        async def _scrape(self, query, platform, aliases=(), exclude_keywords=(), fx_rates=None):
            price_local = 20.0
            return [
                ScrapedItem(
                    title=f"{query} ({platform})",
                    platform=platform if platform != "ALL" else "PS4",
                    condition="used",
                    region="IE",
                    store=self.store_name,
                    store_id=self.store_id,
                    price_local=price_local,
                    currency="EUR",
                    price_inr=self.convert_to_inr(price_local, "EUR", fx_rates),
                    in_stock=True,
                    stock_detail="In Stock Online",
                    url="https://ie.webuy.com/product-detail?id=123",
                )
            ], "ok"

    wl_path = tmp_path / "wishlist.json"
    wl_path.write_text(
        json.dumps([{"id": "knack-ii-ps4", "title": "Knack II", "platform": "PS4", "category": "Sony First-Party"}]),
        encoding="utf-8",
    )
    pur_path = tmp_path / "purchased.json"
    pur_path.write_text("[]", encoding="utf-8")
    out_path = tmp_path / "prices.json"
    db_path = tmp_path / "prices.db"

    # Seed bogus BUY BACK row in DB before export to confirm purge_invalid_rows deletes it
    seed_db = PriceDatabase(db_path=db_path)
    seed_db.save_search_results(
        query_key="PS4:knack ii",
        items=[
            ScrapedItem(
                title="Knack II (PS4) (BUY BACK)",
                platform="PS4",
                condition="used",
                region="IN",
                store="Console Garage",
                store_id="consolegarage",
                price_local=200.0,
                currency="INR",
                price_inr=200.0,
                in_stock=True,
                stock_detail="In Stock",
                url="https://consolegarage.com/buyback",
            )
        ],
        wishlist_id="knack-ii-ps4",
    )

    snap = asyncio.run(
        build_and_write_snapshot(
            wishlist_path=wl_path,
            db_path=db_path,
            purchased_path=pur_path,
            output_path=out_path,
            scrapers_override=[_DummyIeScraper()],
            enable_psn_india=False,
        )
    )

    assert "fx" in snap and "EUR_INR" in snap["fx"]
    assert snap["fx"]["EUR_INR"] >= FALLBACK_FX_RATES["EUR"] * 0.5
    assert "EUR" in snap["fx_rates"]
    assert "store_prefs" in snap and len(snap["store_prefs"]) == len(STORE_METADATA)

    g = snap["games"][0]
    assert g["best_ie"] is not None
    assert g["best_ie"]["currency"] == "EUR"
    assert g["cheapest_overall"]["store_id"] == "cex_ie"
    # Purged BUY BACK row must not remain anywhere
    assert all("buy back" not in o["title"].lower() for o in g["offers"])


def test_cashconverters_strips_redundant_outer_parens(monkeypatch):
    from backend.scrapers.cashconverters_uk import CashConvertersUKScraper

    sample_json = {
        "Value": {
            "ProductList": {
                "ProductListItems": [
                    {
                        "Code": "CC-123",
                        "Title": "Batman Arkham Knight Playstation 4",
                        "Category": "PlayStation 4",
                        "ItemType": "PlayStation Game Disc",
                        "Sp": "£4.50",
                        "Url": "/shop/gaming/batman",
                        "StoreNameWithState": "(Southampton (Shirley), South East)",
                        "AbsoluteImageUrl": "https://cdn.example.com/batman.jpg",
                    }
                ]
            }
        }
    }

    class _FakeResp:
        status_code = 200
        text = "{}"

        def json(self):
            return sample_json

    class _FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            return _FakeResp()

    sc = CashConvertersUKScraper()
    monkeypatch.setattr(sc, "build_client", lambda **_kwargs: _FakeClient())

    items, msg = asyncio.run(sc._scrape("Batman: Arkham Knight", "PS4", fx_rates={"INR": 1.0, "GBP": 110.0}))
    assert len(items) == 1
    assert items[0].stock_detail == "In Stock (Southampton (Shirley), South East)"
