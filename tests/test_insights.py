from backend.insights import generate_smart_insights
from backend.models import ScrapedItem, WishlistEntry


def test_insights_detects_uk_bundle_new_beats_used_and_used_oos():
    wishlist = [
        WishlistEntry(id="watch-dogs-ps4", title="Watch Dogs", platform="PS4", tags=["ubisoft"]),
        WishlistEntry(id="watch-dogs-2-ps4", title="Watch Dogs 2", platform="PS4", tags=["ubisoft"]),
        WishlistEntry(id="gravity-rush-remastered-ps4", title="Gravity Rush Remastered", platform="PS4", tags=["rare"]),
        WishlistEntry(id="returnal-ps5", title="Returnal", platform="PS5", tags=[]),
    ]

    latest = {
        "watch-dogs-ps4": [
            ScrapedItem(
                title="Watch Dogs", platform="PS4", condition="used", region="UK",
                store="CeX UK", store_id="cex_uk", price_local=2.0, currency="GBP",
                price_inr=236.0, in_stock=True, stock_detail="In Stock Online", url="https://uk.webuy.com/1",
            ),
            ScrapedItem(
                title="Watch Dogs", platform="PS4", condition="used", region="IN",
                store="GameNation", store_id="gamenation", price_local=899.0, currency="INR",
                price_inr=899.0, in_stock=True, stock_detail="In Stock", url="https://gamenation.in/1",
            ),
        ],
        "watch-dogs-2-ps4": [
            ScrapedItem(
                title="Watch Dogs 2", platform="PS4", condition="used", region="UK",
                store="CeX UK", store_id="cex_uk", price_local=4.0, currency="GBP",
                price_inr=472.0, in_stock=True, stock_detail="In Stock Online", url="https://uk.webuy.com/2",
            ),
            ScrapedItem(
                title="Watch Dogs 2", platform="PS4", condition="used", region="IN",
                store="GameNation", store_id="gamenation", price_local=999.0, currency="INR",
                price_inr=999.0, in_stock=True, stock_detail="In Stock", url="https://gamenation.in/2",
            ),
        ],
        "gravity-rush-remastered-ps4": [
            ScrapedItem(
                title="Gravity Rush Remastered", platform="PS4", condition="used", region="IN",
                store="GameNation", store_id="gamenation", price_local=1599.0, currency="INR",
                price_inr=1599.0, in_stock=False, stock_detail="Out of Stock", url="https://gamenation.in/gr",
            ),
            ScrapedItem(
                title="Gravity Rush Remastered", platform="PS4", condition="new", region="IN",
                store="Amazon.in", store_id="amazon_in", price_local=1799.0, currency="INR",
                price_inr=1799.0, in_stock=True, stock_detail="In Stock", url="https://amazon.in/gr",
            ),
        ],
        "returnal-ps5": [
            ScrapedItem(
                title="Returnal", platform="PS5", condition="used", region="IN",
                store="CeX India", store_id="cex_in", price_local=2200.0, currency="INR",
                price_inr=2200.0, in_stock=True, stock_detail="In Store", url="https://in.webuy.com/ret",
            ),
            ScrapedItem(
                title="Returnal", platform="PS5", condition="new", region="IN",
                store="Flipkart", store_id="flipkart", price_local=1999.0, currency="INR",
                price_inr=1999.0, in_stock=True, stock_detail="In Stock", url="https://flipkart.com/ret",
            ),
        ],
    }

    atl = {"watch-dogs-ps4": {"price_inr": 236.0}}
    cards = generate_smart_insights(wishlist, latest, atl)
    card_types = {c["type"] for c in cards}

    assert "regional_bundle" in card_types
    assert "used_oos_new_only" in card_types
    assert "new_beats_used" in card_types
    assert "all_time_low" in card_types
    assert "import_arbitrage" in card_types

    arb_cards = [c for c in cards if c["type"] == "import_arbitrage"]
    assert any("watch-dogs" in c["id"] and "% Cheaper" in c["badge"] for c in arb_cards)
