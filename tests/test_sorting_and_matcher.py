from backend.matcher import (
    detect_platform,
    is_carousell_excluded,
    is_non_game_product,
    is_price_valid,
    matches_game,
    parse_price_number,
)
from backend.models import ScrapedItem
from backend.scrapers.base import sort_items_availability_first


def _item(store: str, price_inr: float, in_stock: bool, condition: str = "used") -> ScrapedItem:
    return ScrapedItem(
        title="Watch Dogs",
        platform="PS4",
        condition=condition,  # type: ignore[arg-type]
        region="IN",
        store=store,
        store_id=store.lower().replace(" ", "_"),
        price_local=price_inr,
        currency="INR",
        price_inr=price_inr,
        in_stock=in_stock,
        stock_detail="In Stock" if in_stock else "Out of Stock",
        url=f"https://example.com/{store}",
    )


def test_availability_first_sorting_never_puts_oos_first():
    items = [
        _item("CheapestOOS", 199.0, in_stock=False),
        _item("ExpensiveInStock", 1299.0, in_stock=True),
        _item("MidInStock", 699.0, in_stock=True),
        _item("AnotherOOS", 499.0, in_stock=False),
    ]
    sorted_items = sort_items_availability_first(items)
    assert [it.store for it in sorted_items] == [
        "MidInStock",
        "ExpensiveInStock",
        "CheapestOOS",
        "AnotherOOS",
    ]
    assert sorted_items[0].in_stock is True
    assert sorted_items[-1].in_stock is False


def test_matcher_disambiguates_sequels_editions_and_accessories():
    assert matches_game("Watch Dogs (PS4)", "Watch Dogs", "PS4", exclude_keywords=["watch dogs 2", "legion"])[0]
    assert not matches_game("Watch Dogs 2 (PS4)", "Watch Dogs", "PS4", exclude_keywords=["watch dogs 2", "legion"])[0]
    assert not matches_game("Watch Dogs (Xbox One)", "Watch Dogs", "PS4")[0]
    assert not matches_game("Watch Dogs Silicone Controller Case PS4", "Watch Dogs", "PS4")[0]

    assert matches_game("God of War | PS4 Game (PlayStation 4)", "God of War", "PS4", exclude_keywords=["ragnarok", "iii", "remastered"])[0]
    assert not matches_game("God of War Ragnarok PS4", "God of War", "PS4", exclude_keywords=["ragnarok", "iii", "remastered"])[0]
    assert matches_game("Returnal | Sci-Fi Roguelike | PS5 Game for PlayStation 5", "Returnal", "PS5")[0]
    assert matches_game("Knack 2 - PS4", "Knack II", "PS4", aliases=["Knack 2"])[0]


def test_matcher_rejects_books_kindle_guides_comics_and_outliers():
    assert is_non_game_product("Assassin's Creed Valhalla: Official Strategy Guide", check_dvd=True)
    assert is_non_game_product("Assassin's Creed Valhalla (Kindle Edition)", check_dvd=True)
    assert is_non_game_product("Horizon Forbidden West Paperback Novel", check_dvd=True)
    assert is_non_game_product("Resident Evil #1 (of 6)", check_dvd=True)
    assert is_non_game_product("Resident Evil Movie DVD", check_dvd=True)
    assert is_non_game_product("Gaming Desktop PC Mid Tower RTX 3070")
    assert is_non_game_product("Sony PlayStation 4 Pro 1TB Death Stranding Limited Edition PS4")

    assert not matches_game("Assassin's Creed Valhalla Paperback Book", "Assassin's Creed Valhalla", "PS4", check_dvd=True)[0]
    assert not matches_game("Red Dead Redemption - 2 (PS4)+Watch Dogs 2 (PS4)", "Watch Dogs 2", "PS4")[0]
    assert is_non_game_product("La saga Final Fantasy VII Remake (French Edition)", check_dvd=True)
    assert is_non_game_product("Grand Theft Auto V - Guia Não-Oficial (Portuguese Edition)", check_dvd=True)
    assert is_non_game_product("The Last of Us Part 1 für PS5 (uncut Edition) (Deutsche Verpackung)")
    assert is_non_game_product("Final Fantasy XV Official Works", check_dvd=True)

    assert is_price_valid(1499.0, "amazon_in")
    assert not is_price_valid(199.0, "amazon_in", verified_disc=False)
    assert is_price_valid(240.0, "amazon_in", verified_disc=True)
    assert not is_price_valid(94999.0, "gameloot")
    assert not is_price_valid(15001.0, "cex_uk")


def test_platform_and_carousell_filters():
    assert detect_platform("God of War PS4 (Free PS5 Upgrade)") == "PS4"
    assert detect_platform("Returnal PS5 Disc") == "PS5"
    assert detect_platform("Halo Infinite Xbox Series X") == "OTHER"
    assert is_non_game_product("PlayStation 4 500GB Console (No Game)")
    assert is_carousell_excluded("Watch Dogs PS4 [RESERVED]")
    assert is_carousell_excluded("WTS Watch Dogs 2 SOLD OUT")
    assert not is_carousell_excluded("Watch Dogs 2 PS4 Physical Disc Mint Condition")
    assert parse_price_number("Rs. 1,499.00") == 1499.0
    assert parse_price_number("S$19.90") == 19.9
