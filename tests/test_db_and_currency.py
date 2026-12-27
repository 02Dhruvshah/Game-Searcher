from pathlib import Path

from backend.currency import CurrencyConverter
from backend.db import PriceDatabase
from backend.models import ScrapedItem


def test_db_all_time_low_ignores_out_of_stock(tmp_path: Path):
    db = PriceDatabase(db_path=tmp_path / "test_prices.db")

    oos_cheap = ScrapedItem(
        title="Gravity Rush 2",
        platform="PS4",
        condition="used",
        region="IN",
        store="Dacby",
        store_id="dacby",
        price_local=499.0,
        currency="INR",
        price_inr=499.0,
        in_stock=False,
        stock_detail="Out of Stock",
        url="https://dacby.com/gr2",
    )
    in_stock_real = ScrapedItem(
        title="Gravity Rush 2",
        platform="PS4",
        condition="used",
        region="IN",
        store="GameNation",
        store_id="gamenation",
        price_local=1599.0,
        currency="INR",
        price_inr=1599.0,
        in_stock=True,
        stock_detail="In Stock (2 qty)",
        url="https://gamenation.in/gr2",
    )

    db.save_search_results(
        query_key="PS4:gravity rush 2",
        items=[in_stock_real, oos_cheap],
        wishlist_id="gravity-rush-2-ps4",
        succeeded_store_ids=["dacby", "gamenation"],
    )

    latest = db.get_latest_for_wishlist("gravity-rush-2-ps4")
    assert len(latest) == 2
    assert latest[0].in_stock is True
    assert latest[0].price_inr == 1599.0

    atl = db.get_all_time_lows()
    assert "gravity-rush-2-ps4" in atl
    # OOS ₹499 must NEVER poison All-Time Low!
    assert atl["gravity-rush-2-ps4"]["price_inr"] == 1599.0


def test_currency_fallback_and_cache(tmp_path: Path):
    from backend.config import FALLBACK_FX_RATES

    assert "EUR" in FALLBACK_FX_RATES and FALLBACK_FX_RATES["EUR"] > 0

    db = PriceDatabase(db_path=tmp_path / "fx.db")
    db.save_fx_rate("GBP", 112.0, "test")
    db.save_fx_rate("EUR", 94.0, "test")
    db.save_fx_rate("SGD", 65.0, "test")

    conv = CurrencyConverter(db)
    rates = {"GBP": 112.0, "EUR": 94.0, "SGD": 65.0}
    assert conv.to_inr(10.0, "GBP", rates) == 1120.0
    assert conv.to_inr(10.0, "EUR", rates) == 940.0
    assert conv.to_inr(10.0, "SGD", rates) == 650.0
    assert conv.to_inr(500.0, "INR") == 500.0
