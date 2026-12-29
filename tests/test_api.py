import asyncio
from fastapi.testclient import TestClient

from backend.main import app, load_wishlist
from backend.models import ScrapedItem
from backend.scrapers.base import BaseScraper, BotBlockedError


class _BlockedDummyScraper(BaseScraper):
    store_id = "dummy_blocked"
    store_name = "Dummy Blocked"
    region = "IN"
    currency = "INR"

    async def _scrape(self, query, platform, aliases=(), exclude_keywords=(), fx_rates=None):
        raise BotBlockedError("Simulated Cloudflare gate")


class _UnorderedDummyScraper(BaseScraper):
    store_id = "dummy_unordered"
    store_name = "Dummy Unordered"
    region = "UK"
    currency = "GBP"

    async def _scrape(self, query, platform, aliases=(), exclude_keywords=(), fx_rates=None):
        items = [
            ScrapedItem(
                title=f"{query} OOS", platform="PS4", condition="used", region="UK",
                store=self.store_name, store_id=self.store_id, price_local=1.0, currency="GBP",
                price_inr=110.0, in_stock=False, stock_detail="Out of Stock", url="https://example.com/oos",
            ),
            ScrapedItem(
                title=f"{query} Outlier", platform="PS4", condition="used", region="UK",
                store=self.store_name, store_id=self.store_id, price_local=900.0, currency="GBP",
                price_inr=99000.0, in_stock=True, stock_detail="In Stock Online", url="https://example.com/outlier",
            ),
            ScrapedItem(
                title=f"{query} In Stock", platform="PS4", condition="used", region="UK",
                store=self.store_name, store_id=self.store_id, price_local=5.0, currency="GBP",
                price_inr=550.0, in_stock=True, stock_detail="In Stock Online", url="https://example.com/in",
            ),
        ]
        return items, "ok"


def test_wishlist_cleanup_lost_soul_aside_and_api_routes():
    entries = load_wishlist()
    ids = {e.id for e in entries}
    titles_low = {e.title.lower() for e in entries}

    assert "lost-soul-aside-ps5" in ids
    assert "assassins-creed-ezio-collection-ps4" not in ids
    assert "lost-judgment-ps4" not in ids
    assert "metal-gear-solid-master-collection-vol-1-ps5" not in ids
    assert "bloodborne" not in titles_low
    assert "mgs-v-definitive-experience-ps4" in ids

    client = TestClient(app)
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "DiscVault" in r_home.text
    assert 'class="brand-disc-svg"' in r_home.text
    assert "brand-sub" not in r_home.text
    assert ">DV<" not in r_home.text
    assert 'id="scrape-all-btn"' in r_home.text
    assert 'id="static-scrape-link"' in r_home.text
    assert 'id="tag-filter-btn"' in r_home.text
    assert 'id="tag-filter-popover"' in r_home.text
    assert 'id="pref-tags-grid"' in r_home.text
    assert 'id="github-sync-details"' in r_home.text
    assert 'id="gh-pat-input"' in r_home.text
    assert 'id="gh-pat-status-badge"' in r_home.text
    assert 'id="gh-actions-fallback-link"' in r_home.text
    assert "Refresh Now" in r_home.text
    assert "Last refreshed at:" in r_home.text
    assert "Manage List" in r_home.text
    assert "Best Price in India" in r_home.text
    assert 'id="digest-strip"' not in r_home.text
    assert 'id="near-atl-btn"' not in r_home.text
    assert 'id="mumbai-only-btn"' not in r_home.text
    assert 'id="personal-wishlist-btn"' not in r_home.text
    assert "⏻" not in r_home.text
    assert "Quit App" in r_home.text
    assert "PS4 Games" in r_home.text
    assert "PS5 Games" in r_home.text
    assert "Store Preferences" in r_home.text
    assert "Click any game title or row to open details, compare stores, or mark it as purchased." in r_home.text
    assert "New (Sealed)" not in r_home.text
    assert 'id="tab-new"' not in r_home.text
    assert 'id="detail-copy-summary-btn"' not in r_home.text
    assert 'id="pur-include-incomplete-val"' in r_home.text
    assert ">Disc<" in r_home.text
    assert ">Play Status<" in r_home.text
    assert "Collection / Purchased" in r_home.text
    assert "image/svg+xml" in r_home.text
    assert "Search Snapshot" not in r_home.text
    assert 'id="profile-picker-btn"' in r_home.text
    assert "novalidate" in r_home.text

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert "EUR" in r_health.json()["fx_rates"]
    assert len(r_health.json()["store_prefs"]) == 19

    r_prefs = client.get("/api/store-prefs")
    assert r_prefs.status_code == 200
    assert any(s["store_id"] == "cex_ie" and s["currency"] == "EUR" for s in r_prefs.json()["stores"])

    assert client.get("/styles.css").status_code == 200
    r_js = client.get("/app.js")
    assert r_js.status_code == 200
    assert "https://raw.githubusercontent.com/02Dhruvshah/Game-Searcher/main/public/prices.json" in r_js.text

    r_pur = client.get("/api/purchased")
    assert r_pur.status_code == 200
    assert r_pur.json()["count"] >= 25

    r_wish = client.get("/api/wishlist")
    assert r_wish.status_code == 200
    data = r_wish.json()
    assert data["count"] == len(entries)

    r_ps5 = client.get("/api/wishlist?platform=PS5")
    assert r_ps5.status_code == 200
    assert all(row["game"]["platform"] == "PS5" for row in r_ps5.json()["items"])

    r_exp_json = client.get("/api/wishlist/export?format=json")
    assert r_exp_json.status_code == 200
    assert "Lost Soul Aside" in r_exp_json.text

    r_exp_csv = client.get("/api/wishlist/export?format=csv")
    assert r_exp_csv.status_code == 200
    assert "lost-soul-aside-ps5" in r_exp_csv.text

    r_insights = client.get("/api/insights")
    assert r_insights.status_code == 200
    assert "cards" in r_insights.json()


def test_base_scraper_handles_bot_blocks_outliers_and_availability_first():
    async def run():
        blocked_items, blocked_status = await _BlockedDummyScraper().search("Watch Dogs", "PS4")
        assert blocked_items == []
        assert blocked_status.status == "blocked"
        assert "Cloudflare" in blocked_status.message

        sorted_items, ok_status = await _UnorderedDummyScraper().search("Watch Dogs", "ALL")
        assert ok_status.status == "ok"
        assert ok_status.in_stock_count == 1
        # 99000 outlier must be dropped globally
        assert len(sorted_items) == 2
        assert sorted_items[0].in_stock is True
        assert sorted_items[1].in_stock is False

    asyncio.run(run())


def _isolate_api_storage(tmp_path, monkeypatch):
    import shutil
    import backend.export_snapshot as bes
    import backend.main as bmain
    from backend.config import PURCHASED_PATH, WISHLIST_PATH
    from backend.db import PriceDatabase

    wl_copy = tmp_path / "wishlist.json"
    pur_copy = tmp_path / "purchased.json"
    shutil.copy2(WISHLIST_PATH, wl_copy)
    shutil.copy2(PURCHASED_PATH, pur_copy)
    temp_db = PriceDatabase(db_path=tmp_path / "test_api_prices.db")

    monkeypatch.setattr(bmain, "WISHLIST_PATH", wl_copy)
    monkeypatch.setattr(bmain, "PURCHASED_PATH", pur_copy)
    monkeypatch.setattr(bes, "PURCHASED_PATH", pur_copy)
    monkeypatch.setattr(bmain, "db", temp_db)
    return wl_copy, pur_copy


def test_add_and_delete_wishlist_roundtrip(tmp_path, monkeypatch):
    _isolate_api_storage(tmp_path, monkeypatch)
    client = TestClient(app)
    r_add = client.post(
        "/api/wishlist",
        json={"title": "__Temp Test Disc__", "platform": "PS5", "year": 2024, "category": "Custom"},
    )
    assert r_add.status_code == 200
    wid = r_add.json()["entry"]["id"]

    try:
        r_det = client.get(f"/api/wishlist/{wid}/details")
        assert r_det.status_code == 200
        assert r_det.json()["game"]["title"] == "__Temp Test Disc__"

        # Toggle personal wishlist membership
        r_personal_off = client.patch(f"/api/wishlist/{wid}/personal", json={"in_personal_wishlist": False})
        assert r_personal_off.status_code == 200
        assert r_personal_off.json()["entry"]["in_personal_wishlist"] is False

        r_personal_on = client.patch(f"/api/wishlist/{wid}/personal", json={"in_personal_wishlist": True})
        assert r_personal_on.status_code == 200
        assert r_personal_on.json()["entry"]["in_personal_wishlist"] is True

        # Purchase persistence roundtrip: move wishlist -> purchased (JSON + SQLite) -> restore -> delete
        r_buy = client.post(
            "/api/purchased",
            json={
                "id": wid,
                "purchase_price_inr": 1499,
                "store": "CeX India",
                "purchased_at": "2026-12-22",
            },
        )
        assert r_buy.status_code == 200
        assert r_buy.json()["purchased"]["purchase_price_inr"] == 1499.0
        assert r_buy.json()["moved_from_wishlist"] is True

        pur_ids = {p["id"] for p in client.get("/api/purchased").json()["items"]}
        assert wid in pur_ids
        wish_ids = {row["game"]["id"] for row in client.get("/api/wishlist").json()["items"]}
        assert wid not in wish_ids

        # Update disc status, play status & notes via PATCH /api/purchased/{id}
        r_patch = client.patch(
            f"/api/purchased/{wid}",
            json={"disc_status": "play_disc_only", "play_status": "beaten", "notes": "Missing data disc test"},
        )
        assert r_patch.status_code == 200
        assert r_patch.json()["purchased"]["disc_status"] == "play_disc_only"
        assert r_patch.json()["purchased"]["play_status"] == "beaten"
        assert r_patch.json()["purchased"]["notes"] == "Missing data disc test"

        # Details endpoint still works for purchased discs
        r_det_pur = client.get(f"/api/wishlist/{wid}/details")
        assert r_det_pur.status_code == 200
        assert r_det_pur.json()["is_purchased"] is True

        # Move back to wishlist
        r_unbuy = client.delete(f"/api/purchased/{wid}")
        assert r_unbuy.status_code == 200
        assert r_unbuy.json()["restored_entry"]["title"] == "__Temp Test Disc__"
        wish_ids_after = {row["game"]["id"] for row in client.get("/api/wishlist").json()["items"]}
        assert wid in wish_ids_after
    finally:
        client.delete(f"/api/purchased/{wid}")
        r_del = client.delete(f"/api/wishlist/{wid}")
        assert r_del.status_code == 200


def test_catalog_expansion_and_preset_separation():
    entries = load_wishlist()
    by_id = {e.id: e for e in entries}

    for required_id in (
        "batman-arkham-knight-ps4",
        "batman-return-to-arkham-ps4",
        "batman-arkham-collection-ps4",
        "assassins-creed-iv-black-flag-ps4",
        "assassins-creed-shadows-ps5",
        "ghostwire-tokyo-ps5",
        "grand-theft-auto-v-ps5",
        "lords-of-the-fallen-ps5",
        "hitman-3-ps4",
        "hitman-3-ps5",
        "hitman-world-of-assassination-ps5",
        "lego-star-wars-the-skywalker-saga-ps4",
        "lego-star-wars-the-skywalker-saga-ps5",
        "lego-horizon-adventures-ps5",
    ):
        assert required_id in by_id

    # WipEout stays in Collections & Bundles preset without crowding My Wishlist
    assert by_id["wipeout-omega-collection-ps4"].in_personal_wishlist is False
    assert "Collections & Bundles" in by_id["wipeout-omega-collection-ps4"].presets
    # Niche titles carry higher relevance_tier numbers so AAA titles sort first
    assert by_id["gravity-rush-remastered-ps4"].relevance_tier > by_id["grand-theft-auto-v-ps5"].relevance_tier

    # Owned collection has 34 exact discs, zero overlap with wishlist, no FIFA 17
    from backend.export_snapshot import load_purchased

    purchased_items = load_purchased()
    assert len(purchased_items) == 34
    pur_ids = {p["id"] for p in purchased_items}
    assert "fifa-17-ps4" not in pur_ids and "fifa-17-ps4" not in by_id
    for owned_id in (
        "assassins-creed-black-flag-resynced-ps5",
        "grand-theft-auto-v-ps4",
        "god-of-war-iii-remastered-ps4",
        "detroit-become-human-ps4",
        "the-last-of-us-part-ii-ps4",
        "marvels-spider-man-ps4",
        "bloodborne-ps4",
        "get-even-ps4",
        "the-outer-worlds-ps4",
    ):
        assert owned_id in pur_ids
        assert owned_id not in by_id
    assert sum(p["price_paid_inr"] for p in purchased_items) == 31161.0


def test_api_input_validation_and_error_codes(monkeypatch):
    client = TestClient(app)

    assert client.post("/api/wishlist", json={"title": "   ", "platform": "PS4"}).status_code == 422
    assert client.patch("/api/wishlist/__nonexistent_disc__/personal", json={"in_personal_wishlist": False}).status_code == 404
    assert client.post("/api/purchased", json={"id": "   "}).status_code == 422
    assert client.post("/api/purchased", json={"id": "x", "title": "X", "purchase_price_inr": -10}).status_code == 422
    assert client.post("/api/purchased", json={"id": "x", "title": "X", "purchased_at": "bad-date"}).status_code == 422
    assert client.delete("/api/purchased/__nonexistent_disc__").status_code == 404
    assert client.get("/api/wishlist/autodetect?q=a").status_code == 422
    assert client.get("/api/wishlist/autodetect?q=%20%20").status_code == 422
    assert client.get("/api/wishlist/export?format=xml").status_code == 422
    assert client.get("/api/cover?url=https://evil.example.com/img.jpg").status_code == 400

    called = []
    monkeypatch.setattr("backend.main._trigger_shutdown_exit", lambda: called.append(True))
    r_shut = client.post("/api/shutdown")
    assert r_shut.status_code == 200
    assert r_shut.json()["shutting_down"] is True


def test_duplicate_normalization_guard_and_repo_merge_safeguards(tmp_path, monkeypatch):
    from pathlib import Path
    from backend.matcher import normalize_title_for_dedupe

    _isolate_api_storage(tmp_path, monkeypatch)

    # Roman numerals and edition suffixes collapse consistently
    assert normalize_title_for_dedupe("God of War III Remastered") == normalize_title_for_dedupe("God of War 3")
    assert normalize_title_for_dedupe("Bloodborne: Game of the Year Edition") == normalize_title_for_dedupe("Bloodborne GOTY")
    assert normalize_title_for_dedupe("Tomb Raider: Definitive Edition") == normalize_title_for_dedupe("Tomb Raider")
    assert normalize_title_for_dedupe("The Last of Us Part II") == normalize_title_for_dedupe("Last of Us 2")

    client = TestClient(app)

    # Purchased collision (God of War III Remastered PS4 is in purchased.json)
    r_dup_pur = client.post("/api/wishlist", json={"title": "God of War 3 Remastered", "platform": "PS4"})
    assert r_dup_pur.status_code == 409
    assert "duplicate" in r_dup_pur.json()["detail"].lower()

    # Wishlist collision (Batman: Return to Arkham is in wishlist.json)
    r_dup_wl = client.post("/api/wishlist", json={"title": "Batman: Return to Arkham GOTY", "platform": "PS4"})
    assert r_dup_wl.status_code == 409
    assert "duplicate" in r_dup_wl.json()["detail"].lower()

    # force=True allows intentional override, then clean up
    forced_id = "god-of-war-3-remastered-ps4"
    try:
        r_force = client.post(
            "/api/wishlist",
            json={"title": "God of War 3 Remastered", "platform": "PS4", "force": True},
        )
        assert r_force.status_code == 200
        assert r_force.json()["entry"]["id"] == forced_id
    finally:
        client.delete(f"/api/wishlist/{forced_id}")

    root = Path(__file__).resolve().parent.parent
    gitattrs = (root / ".gitattributes").read_text(encoding="utf-8")
    assert "public/prices.json merge=ours" in gitattrs

    run_bat = (root / "run.bat").read_text(encoding="utf-8")
    assert "git pull --rebase --autostash" in run_bat

    # Catalog exclusions & flagship additions check
    entries = load_wishlist()
    ids = {e.id for e in entries}
    assert not any("fifa" in e.id or "fifa" in e.title.lower() for e in entries)
    assert "assassins-creed-the-rebel-collection-ps4" not in ids
    assert "persona-4-arena-ultimax-ps4" not in ids
    for new_id in (
        "death-stranding-2-on-the-beach-ps5",
        "ghost-of-yotei-ps5",
        "stellar-blade-ps5",
        "elden-ring-ps5",
        "assassins-creed-unity-ps4",
        "dark-souls-trilogy-ps4",
        "devil-may-cry-hd-collection-ps4",
        "persona-3-reload-ps5",
        "metaphor-refantazio-ps5",
    ):
        assert new_id in ids
    by_id = {e.id: e for e in entries}
    assert "days-gone-remastered-ps5" not in by_id
    assert "days-gone-ps4" in by_id
    assert "death-stranding-directors-cut-ps5" in by_id
    assert "uncharted-legacy-of-thieves-collection-ps5" in by_id
    assert by_id["the-last-of-us-part-ii-remastered-ps5"].in_personal_wishlist is False
    assert by_id["horizon-forbidden-west-ps4"].in_personal_wishlist is False
    assert by_id["days-gone-ps4"].ps5_upgrade == "paid"
    assert by_id["final-fantasy-vii-remake-ps4"].ps5_upgrade == "free"
    assert by_id["nier-replicant-ver-1-22474487139-ps4"].search_query == "NieR Replicant"
    assert by_id["nier-automata-ps4"].title == "NieR: Automata: Game of the YoRHa Edition"
    assert by_id["final-fantasy-xv-ps4"].title == "Final Fantasy XV: Royal Edition"
    assert 'id="pur-roulette-btn"' in client.get("/").text
    assert 'id="stats-card-dialog"' in client.get("/").text
    assert 'id="store-prefs-section"' in client.get("/").text

    # Workflow timeout & target price API verification
    wf_text = (root / ".github" / "workflows" / "scrape_snapshot.yml").read_text(encoding="utf-8")
    assert "timeout-minutes: 60" in wf_text

    assert client.patch("/api/wishlist/__missing__/target", json={"target_price_inr": 900}).status_code == 404
    assert client.patch("/api/wishlist/days-gone-ps4/target", json={"target_price_inr": -10}).status_code == 422
    orig_target = by_id["days-gone-ps4"].target_price_inr
    try:
        r_set = client.patch("/api/wishlist/days-gone-ps4/target", json={"target_price_inr": 1150})
        assert r_set.status_code == 200
        assert r_set.json()["entry"]["target_price_inr"] == 1150.0
    finally:
        client.patch("/api/wishlist/days-gone-ps4/target", json={"target_price_inr": orig_target})


def test_ps5_catalog_additions_priority_ranks_and_default_sort():
    entries = load_wishlist()
    by_id = {e.id: e for e in entries}

    # Forbidden titles must remain absent
    low_titles = [e.title.lower() for e in entries]
    for bad in ("grand theft auto vi", "phantom blade zero", "final fantasy vii revelation"):
        assert all(bad not in t for t in low_titles), f"Unexpected forbidden title {bad}"

    # 11 physical PS5 additions must exist with cover_url & native_ps5
    expected_ps5 = (
        "crimson-desert-ps5",
        "final-fantasy-xvi-ps5",
        "resident-evil-requiem-ps5",
        "pragmata-ps5",
        "onimusha-way-of-the-sword-ps5",
        "silent-hill-2-ps5",
        "silent-hill-f-ps5",
        "silent-hill-townfall-ps5",
        "the-blood-of-dawnwalker-ps5",
        "007-first-light-ps5",
        "black-myth-wukong-ps5",
    )
    for wid in expected_ps5:
        assert wid in by_id, f"Missing {wid}"
        item = by_id[wid]
        assert item.platform == "PS5"
        assert item.category == "Popular Third-Party (AAA)"
        assert item.ps5_perf == "native_ps5"
        assert item.cover_url and item.cover_url.startswith("http")
        assert item.year and item.year >= 2023

    assert "day 1 patch" in by_id["007-first-light-ps5"].ps5_upgrade_note.lower()
    assert "silent hill f" in by_id["silent-hill-2-ps5"].exclude_keywords
    assert "townfall" in by_id["silent-hill-f-ps5"].exclude_keywords
    assert "silent hill 2" in by_id["silent-hill-townfall-ps5"].exclude_keywords

    # Exact pinned priorities
    assert by_id["hitman-3-ps4"].priority_rank == 1
    assert "World of Assassination" in by_id["hitman-3-ps4"].ps5_upgrade_note
    assert by_id["crimson-desert-ps5"].priority_rank == 2
    assert by_id["resident-evil-village-ps4"].priority_rank == 3
    assert by_id["marvels-spider-man-2-ps5"].priority_rank == 4
    assert by_id["batman-arkham-knight-ps4"].priority_rank is None
    assert by_id["days-gone-ps4"].priority_rank is None

    # Server default /api/wishlist sort: Pinned 1..4 -> Category -> Year desc
    client = TestClient(app)
    items = client.get("/api/wishlist").json()["items"]
    assert [it["game"]["id"] for it in items[:4]] == [
        "hitman-3-ps4",
        "crimson-desert-ps5",
        "resident-evil-village-ps4",
        "marvels-spider-man-2-ps5",
    ]
    cat_rank = {
        "Sony First-Party": 0,
        "Popular Third-Party (AAA)": 1,
        "Collections & Bundles": 2,
        "Third-Party & Rare": 3,
    }
    rest = [it["game"] for it in items[4:]]
    cat_ranks = [cat_rank.get(g["category"], 4) for g in rest]
    assert cat_ranks == sorted(cat_ranks)
    for cat_name in cat_rank:
        yrs = [int(g["year"] or 0) for g in rest if g["category"] == cat_name]
        assert yrs == sorted(yrs, reverse=True), f"Years not newest-first inside {cat_name}"


