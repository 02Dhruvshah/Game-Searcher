from backend.insights import generate_smart_insights
from backend.models import ScrapedItem, WishlistEntry


def test_insights_cheaper_in_india_bundle_vs_separate_rare_atl_and_target_hit():
    wishlist = [
        WishlistEntry(
            id="returnal-ps5",
            title="Returnal",
            platform="PS5",
            target_price_inr=1600.0,
            tags=[],
        ),
        WishlistEntry(
            id="batman-arkham-collection-ps4",
            title="Batman: Arkham Collection",
            platform="PS4",
            tags=[],
        ),
        WishlistEntry(
            id="batman-return-to-arkham-ps4",
            title="Batman: Return to Arkham",
            platform="PS4",
            tags=[],
        ),
        WishlistEntry(
            id="batman-arkham-knight-ps4",
            title="Batman: Arkham Knight",
            platform="PS4",
            tags=[],
        ),
        WishlistEntry(
            id="gravity-rush-remastered-ps4",
            title="Gravity Rush Remastered",
            platform="PS4",
            tags=["rare"],
        ),
        WishlistEntry(
            id="watch-dogs-ps4",
            title="Watch Dogs",
            platform="PS4",
            tags=[],
        ),
    ]

    latest = {
        # Returnal: India cheaper than UK AND hits target_price_inr <= 1600
        "returnal-ps5": [
            ScrapedItem(
                title="Returnal", platform="PS5", condition="used", region="IN",
                store="GameNation", store_id="gamenation", price_local=1500.0, currency="INR",
                price_inr=1500.0, in_stock=True, stock_detail="In Stock", url="https://gamenation.in/ret",
            ),
            ScrapedItem(
                title="Returnal", platform="PS5", condition="new", region="UK",
                store="The Game Collection", store_id="thegamecollection_uk", price_local=29.95, currency="GBP",
                price_inr=3249.0, in_stock=True, stock_detail="In Stock", url="https://thegamecollection.net/ret",
            ),
        ],
        # Bundle vs Separate: Batman Arkham Collection (1499) vs Return to Arkham (999) + Knight (999) = 1998
        "batman-arkham-collection-ps4": [
            ScrapedItem(
                title="Batman: Arkham Collection", platform="PS4", condition="new", region="IN",
                store="HGWorld", store_id="hgworld", price_local=1499.0, currency="INR",
                price_inr=1499.0, in_stock=True, stock_detail="In Stock", url="https://hgworld.in/bac",
            ),
        ],
        "batman-return-to-arkham-ps4": [
            ScrapedItem(
                title="Batman: Return to Arkham", platform="PS4", condition="used", region="IN",
                store="CeX India", store_id="cex_in", price_local=999.0, currency="INR",
                price_inr=999.0, in_stock=True, stock_detail="In Stock Online", url="https://in.webuy.com/rta",
            ),
        ],
        "batman-arkham-knight-ps4": [
            ScrapedItem(
                title="Batman: Arkham Knight", platform="PS4", condition="used", region="IN",
                store="GameLoot", store_id="gameloot", price_local=999.0, currency="INR",
                price_inr=999.0, in_stock=True, stock_detail="In Stock", url="https://gameloot.in/ak",
            ),
        ],
        # Rare disc available in India
        "gravity-rush-remastered-ps4": [
            ScrapedItem(
                title="Gravity Rush Remastered", platform="PS4", condition="used", region="IN",
                store="CeX India", store_id="cex_in", price_local=2800.0, currency="INR",
                price_inr=2800.0, in_stock=True, stock_detail="In Stock Online", url="https://in.webuy.com/gr",
            ),
        ],
        # Watch Dogs cheaper in UK must NOT emit removed import_arbitrage or uk_bundle cards
        "watch-dogs-ps4": [
            ScrapedItem(
                title="Watch Dogs", platform="PS4", condition="used", region="UK",
                store="CeX UK", store_id="cex_uk", price_local=2.0, currency="GBP",
                price_inr=217.0, in_stock=True, stock_detail="In Stock Online", url="https://uk.webuy.com/wd",
            ),
            ScrapedItem(
                title="Watch Dogs", platform="PS4", condition="used", region="IN",
                store="GameNation", store_id="gamenation", price_local=899.0, currency="INR",
                price_inr=899.0, in_stock=True, stock_detail="In Stock", url="https://gamenation.in/wd",
            ),
        ],
    }

    atl = {"returnal-ps5": {"price_inr": 1500.0}}
    cards = generate_smart_insights(wishlist, latest, atl)
    card_types = {c["type"] for c in cards}

    assert "cheaper_in_india" in card_types
    assert "bundle_vs_separate" in card_types
    assert "rare_in_stock" in card_types
    assert "all_time_low" in card_types
    assert "target_hit" in card_types

    # Removed UK arbitrage / UK regional bundle cards must not exist
    assert "import_arbitrage" not in card_types
    assert "regional_bundle" not in card_types

    bundle_cards = [c for c in cards if c["type"] == "bundle_vs_separate"]
    assert any("Bundle Saves ₹499" in c["badge"] for c in bundle_cards)
