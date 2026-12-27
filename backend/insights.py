from __future__ import annotations

from typing import Any, Dict, List, Optional

from .models import ScrapedItem, WishlistEntry
from .scrapers.base import sort_items_availability_first


# Canonical Bundle <-> Separate Parts comparison map for Smart Insights.
# When both the bundle and constituent parts have in-stock offers, compares exact total INR.
BUNDLE_COMPARISON_GROUPS: List[Dict[str, Any]] = [
    {
        "id": "batman-arkham-collection",
        "title": "Batman: Arkham Collection vs Return to Arkham + Arkham Knight",
        "bundle_id": "batman-arkham-collection-ps4",
        "member_ids": ["batman-return-to-arkham-ps4", "batman-arkham-knight-ps4"],
    },
    {
        "id": "mgs-v-definitive",
        "title": "MGS V: The Definitive Experience vs Ground Zeroes + Phantom Pain",
        "bundle_id": "mgs-v-definitive-experience-ps4",
        "member_ids": ["mgs-v-ground-zeroes-ps4", "mgs-v-the-phantom-pain-ps4"],
    },
    {
        "id": "dishonored-arkane",
        "title": "Arkane Collection vs Dishonored 1/2/DotO + Prey",
        "bundle_id": "dishonored-prey-arkane-collection-ps4",
        "member_ids": [
            "dishonored-definitive-edition-ps4",
            "dishonored-2-ps4",
            "dishonored-death-of-the-outsider-ps4",
            "prey-ps4",
        ],
    },
    {
        "id": "uncharted-legacy-thieves",
        "title": "Uncharted: Legacy of Thieves (PS5) vs Uncharted 4 + Lost Legacy (PS4)",
        "bundle_id": "uncharted-legacy-of-thieves-collection-ps5",
        "member_ids": ["uncharted-4-a-thiefs-end-ps4", "uncharted-the-lost-legacy-ps4"],
    },
    {
        "id": "lego-marvel-collection",
        "title": "LEGO Marvel Collection vs Super Heroes 1 + 2 + Avengers",
        "bundle_id": "lego-marvel-collection-ps4",
        "member_ids": [
            "lego-marvel-super-heroes-ps4",
            "lego-marvel-super-heroes-2-ps4",
            "lego-marvels-avengers-ps4",
        ],
    },
    {
        "id": "kingdom-hearts-all-in-one",
        "title": "Kingdom Hearts: All-in-One Package vs The Story So Far",
        "bundle_id": "kingdom-hearts-all-in-one-package-ps4",
        "member_ids": ["kingdom-hearts-the-story-so-far-ps4"],
    },
    {
        "id": "bioshock-collection",
        "title": "BioShock: The Collection vs Separate BioShock Discs",
        "bundle_id": "bioshock-the-collection-ps4",
        "member_ids": ["bioshock-1-ps4", "bioshock-2-ps4", "bioshock-infinite-ps4"],
    },
    {
        "id": "metro-redux",
        "title": "Metro Redux vs Metro 2033 + Last Light",
        "bundle_id": "metro-redux-ps4",
        "member_ids": ["metro-2033-redux-ps4", "metro-last-light-redux-ps4"],
    },
    {
        "id": "dark-souls-trilogy",
        "title": "Dark Souls Trilogy vs Dark Souls I + II + III",
        "bundle_id": "dark-souls-trilogy-ps4",
        "member_ids": ["dark-souls-remastered-ps4", "dark-souls-ii-ps4", "dark-souls-iii-ps4"],
    },
    {
        "id": "nioh-collection",
        "title": "The Nioh Collection (PS5) vs Nioh 1 + Nioh 2",
        "bundle_id": "nioh-collection-ps5",
        "member_ids": ["nioh-ps4", "nioh-2-ps4"],
    },
    {
        "id": "batman-return-to-arkham",
        "title": "Batman: Return to Arkham vs Arkham Asylum + City",
        "bundle_id": "batman-return-to-arkham-ps4",
        "member_ids": ["batman-arkham-asylum-ps4", "batman-arkham-city-ps4"],
    },
    {
        "id": "heavy-rain-beyond",
        "title": "Heavy Rain & Beyond: Two Souls Collection vs Separate Discs",
        "bundle_id": "heavy-rain-beyond-two-souls-collection-ps4",
        "member_ids": ["heavy-rain-ps4", "beyond-two-souls-ps4"],
    },
    {
        "id": "ezio-collection",
        "title": "Assassin's Creed: The Ezio Collection vs AC II + Brotherhood + Revelations",
        "bundle_id": "assassins-creed-ezio-collection-ps4",
        "member_ids": ["assassins-creed-ii-ps4", "assassins-creed-brotherhood-ps4", "assassins-creed-revelations-ps4"],
    },
    {
        "id": "borderlands-handsome",
        "title": "Borderlands: The Handsome Collection vs Borderlands 2 + Pre-Sequel",
        "bundle_id": "borderlands-the-handsome-collection-ps4",
        "member_ids": ["borderlands-2-ps4", "borderlands-the-pre-sequel-ps4"],
    },
    {
        "id": "re-origins-collection",
        "title": "Resident Evil Origins Collection vs Resident Evil 0 + Resident Evil",
        "bundle_id": "resident-evil-origins-collection-ps4",
        "member_ids": ["resident-evil-0-ps4", "resident-evil-ps4"],
    },
    {
        "id": "dmc-hd-collection",
        "title": "Devil May Cry HD Collection vs Separate DMC 1/2/3",
        "bundle_id": "devil-may-cry-hd-collection-ps4",
        "member_ids": ["devil-may-cry-1-ps4", "devil-may-cry-2-ps4", "devil-may-cry-3-ps4"],
    },
    {
        "id": "mafia-trilogy",
        "title": "Mafia: Trilogy vs Mafia 1 + 2 + 3",
        "bundle_id": "mafia-trilogy-ps4",
        "member_ids": ["mafia-definitive-edition-ps4", "mafia-ii-definitive-edition-ps4", "mafia-iii-ps4"],
    },
    {
        "id": "crysis-trilogy",
        "title": "Crysis Remastered Trilogy vs Crysis 1 + 2 + 3",
        "bundle_id": "crysis-remastered-trilogy-ps4",
        "member_ids": ["crysis-remastered-ps4", "crysis-2-remastered-ps4", "crysis-3-remastered-ps4"],
    },
    {
        "id": "lego-harry-potter-ps4",
        "title": "LEGO Harry Potter Collection vs Years 1–4 + 5–7",
        "bundle_id": "lego-harry-potter-collection-ps4",
        "member_ids": ["lego-harry-potter-years-1-4-ps4", "lego-harry-potter-years-5-7-ps4"],
    },
    {
        "id": "uncharted-nathan-drake",
        "title": "Uncharted: The Nathan Drake Collection vs Uncharted 1 + 2 + 3",
        "bundle_id": "uncharted-the-nathan-drake-collection-ps4",
        "member_ids": ["uncharted-1-ps4", "uncharted-2-ps4", "uncharted-3-ps4"],
    },
    {
        "id": "bayonetta-vanquish",
        "title": "Bayonetta & Vanquish 10th Anniversary vs Separate Discs",
        "bundle_id": "bayonetta-and-vanquish-ps4",
        "member_ids": ["bayonetta-ps4", "vanquish-ps4"],
    },
]


def _best_for_region_condition(
    items: List[ScrapedItem], region: Optional[str] = None, condition: Optional[str] = None
) -> Optional[ScrapedItem]:
    filtered = [
        it
        for it in items
        if it.in_stock
        and (region is None or it.region == region)
        and (condition is None or it.condition == condition)
    ]
    if not filtered:
        return None
    return sort_items_availability_first(filtered)[0]


def _fmt_local(item: ScrapedItem) -> str:
    sym = {"INR": "₹", "GBP": "£", "EUR": "€", "SGD": "S$"}.get(item.currency, item.currency + " ")
    val = f"{item.price_local:,.0f}" if item.currency == "INR" else f"{item.price_local:,.2f}".rstrip("0").rstrip(".")
    return f"{sym}{val}"


def generate_smart_insights(
    wishlist: List[WishlistEntry],
    latest_by_id: Dict[str, List[ScrapedItem]],
    atl_by_id: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build categorized Smart Insights cards (Cheaper IN vs UK, Bundle vs Separate, Rare In Stock, ATL, Target BUY)."""
    entry_map = {w.id: w for w in wishlist}
    cards: List[Dict[str, Any]] = []

    # 1. Bundle vs. Separate Comparison
    for grp in BUNDLE_COMPARISON_GROUPS:
        bundle_id = grp["bundle_id"]
        if bundle_id not in entry_map:
            continue
        bundle_best = _best_for_region_condition(latest_by_id.get(bundle_id, []), None, None)
        if bundle_best is None:
            continue
        member_ids = [mid for mid in grp["member_ids"] if mid in entry_map]
        if len(member_ids) != len(grp["member_ids"]) or not member_ids:
            continue
        indiv_best = [_best_for_region_condition(latest_by_id.get(mid, []), None, None) for mid in member_ids]
        if any(x is None for x in indiv_best):
            continue

        indiv_sum = sum(x.price_inr for x in indiv_best if x is not None)
        bundle_price = float(bundle_best.price_inr)
        if bundle_price + 50 < indiv_sum:
            savings = round(indiv_sum - bundle_price)
            cards.append(
                {
                    "id": f"bundle-vs-sep-{grp['id']}",
                    "type": "bundle_vs_separate",
                    "badge": f"Bundle Saves ₹{savings:,}",
                    "priority": 102 + min(savings // 200, 15),
                    "title": f"{entry_map[bundle_id].title} Beats Buying Separately",
                    "summary": (
                        f"Bundle at {bundle_best.store} [{bundle_best.region}] is ₹{bundle_price:,.0f} ({_fmt_local(bundle_best)}) "
                        f"vs ₹{indiv_sum:,.0f} combined for separate discs — saves ₹{savings:,}."
                    ),
                    "links": [
                        {
                            "label": f"Bundle: {bundle_best.store} ({_fmt_local(bundle_best)})",
                            "url": bundle_best.url,
                            "store": bundle_best.store,
                        }
                    ],
                }
            )
        elif indiv_sum + 50 < bundle_price:
            savings = round(bundle_price - indiv_sum)
            cards.append(
                {
                    "id": f"bundle-vs-sep-{grp['id']}",
                    "type": "bundle_vs_separate",
                    "badge": f"Separate Discs Save ₹{savings:,}",
                    "priority": 98 + min(savings // 200, 15),
                    "title": f"Separate Discs Beat {entry_map[bundle_id].title}",
                    "summary": (
                        f"Buying separate discs totals ₹{indiv_sum:,.0f} vs ₹{bundle_price:,.0f} for the bundle at "
                        f"{bundle_best.store} [{bundle_best.region}] — separate saves ₹{savings:,}."
                    ),
                    "links": [
                        {
                            "label": f"{entry_map[mid].title} ({_fmt_local(indiv_best[i])})",  # type: ignore[arg-type]
                            "url": indiv_best[i].url,  # type: ignore[union-attr]
                            "store": indiv_best[i].store,  # type: ignore[union-attr]
                        }
                        for i, mid in enumerate(member_ids)
                    ],
                }
            )

    for w in wishlist:
        items = latest_by_id.get(w.id, [])
        if not items:
            continue

        best_in = _best_for_region_condition(items, "IN", None)
        best_uk = _best_for_region_condition(items, "UK", None)
        best_overall = _best_for_region_condition(items, None, None)

        # 2. Cheaper in India than UK (New or Used in-stock comparison)
        if best_in and best_uk and best_in.price_inr < best_uk.price_inr:
            savings = round(best_uk.price_inr - best_in.price_inr)
            pct = round(((best_uk.price_inr - best_in.price_inr) / best_uk.price_inr) * 100)
            cards.append(
                {
                    "id": f"cheaper-in-india-{w.id}",
                    "type": "cheaper_in_india",
                    "badge": f"Cheaper in IN · Save ₹{savings:,}",
                    "priority": 95 + min(pct // 5, 15),
                    "title": f"{w.title} ({w.platform}) — Cheaper in India than UK",
                    "summary": (
                        f"{best_in.store} ({best_in.condition.upper()}) is ₹{best_in.price_inr:,.0f} vs "
                        f"UK best {_fmt_local(best_uk)} (≈₹{best_uk.price_inr:,.0f} at {best_uk.store}) — {pct}% cheaper locally!"
                    ),
                    "links": [
                        {"label": f"India: {best_in.store} (₹{best_in.price_inr:,.0f})", "url": best_in.url, "store": best_in.store},
                        {"label": f"UK: {best_uk.store} ({_fmt_local(best_uk)})", "url": best_uk.url, "store": best_uk.store},
                    ],
                }
            )

        # 3. Target Hit (BUY)
        if w.target_price_inr and w.target_price_inr > 0 and best_in and best_in.price_inr <= float(w.target_price_inr):
            cards.append(
                {
                    "id": f"target-hit-{w.id}",
                    "type": "target_hit",
                    "badge": f"BUY Target Hit · ≤ ₹{round(w.target_price_inr):,}",
                    "priority": 105,
                    "title": f"{w.title} ({w.platform}) Hit Target — ₹{best_in.price_inr:,.0f}",
                    "summary": (
                        f"Available at {best_in.store} ({best_in.condition.upper()}) for ₹{best_in.price_inr:,.0f}, "
                        f"at or below your ₹{round(w.target_price_inr):,} buy target."
                    ),
                    "links": [
                        {"label": f"Buy at {best_in.store} (₹{best_in.price_inr:,.0f})", "url": best_in.url, "store": best_in.store}
                    ],
                }
            )

        # 4. Near / At All-Time Low
        atl = atl_by_id.get(w.id)
        if best_overall and atl and float(atl["price_inr"]) > 0:
            atl_val = float(atl["price_inr"])
            if best_overall.price_inr <= atl_val + 1.0:
                cards.append(
                    {
                        "id": f"atl-{w.id}",
                        "type": "all_time_low",
                        "badge": "All-Time Low · 0% vs ATL",
                        "priority": 78 + (8 if "rare" in w.tags else 0),
                        "title": f"{w.title} ({w.platform}) at All-Time Low — ₹{best_overall.price_inr:,.0f}",
                        "summary": (
                            f"Matches All-Time Low (+0% vs ATL) at "
                            f"{best_overall.store} [{best_overall.region}] ({_fmt_local(best_overall)}, {best_overall.stock_detail})."
                        ),
                        "links": [
                            {"label": f"{best_overall.store} ({_fmt_local(best_overall)})", "url": best_overall.url, "store": best_overall.store}
                        ],
                    }
                )
            elif best_in and best_in.price_inr <= atl_val * 1.10:
                in_pct = max(0, round(((best_in.price_inr - atl_val) / atl_val) * 100))
                cards.append(
                    {
                        "id": f"atl-{w.id}",
                        "type": "all_time_low",
                        "badge": f"Near ATL · +{in_pct}% vs ATL",
                        "priority": 72 + (8 if "rare" in w.tags else 0),
                        "title": f"{w.title} ({w.platform}) Within {in_pct}% of ATL — ₹{best_in.price_inr:,.0f}",
                        "summary": (
                            f"Best India price ₹{best_in.price_inr:,.0f} ({best_in.store}) is only +{in_pct}% above "
                            f"its ₹{atl_val:,.0f} All-Time Low."
                        ),
                        "links": [
                            {"label": f"{best_in.store} (₹{best_in.price_inr:,.0f})", "url": best_in.url, "store": best_in.store}
                        ],
                    }
                )

        # 5. Rare Discs In Stock (India first, then UK / IE / SG)
        if "rare" in w.tags:
            rare_pick = best_in or best_overall
            if rare_pick:
                is_in = rare_pick.region == "IN"
                cards.append(
                    {
                        "id": f"rare-{w.id}",
                        "type": "rare_in_stock",
                        "badge": "Rare Disc In Stock (IN)" if is_in else f"Rare Disc In Stock ({rare_pick.region})",
                        "priority": 90 if is_in else 80,
                        "title": f"{w.title} ({w.platform}) Available — {_fmt_local(rare_pick)}",
                        "summary": (
                            f"Hard-to-find disc is in stock at {rare_pick.store} [{rare_pick.region}] "
                            f"({rare_pick.condition.upper()}) for ₹{rare_pick.price_inr:,.0f}."
                        ),
                        "links": [
                            {"label": f"Grab at {rare_pick.store} ({_fmt_local(rare_pick)})", "url": rare_pick.url, "store": rare_pick.store}
                        ],
                    }
                )

    by_type: Dict[str, List[Dict[str, Any]]] = {}
    for c in cards:
        by_type.setdefault(c["type"], []).append(c)

    quotas = {
        "target_hit": 10,
        "bundle_vs_separate": 10,
        "cheaper_in_india": 12,
        "rare_in_stock": 10,
        "all_time_low": 10,
    }
    selected: List[Dict[str, Any]] = []
    for ctype, arr in by_type.items():
        arr.sort(key=lambda c: (-int(c["priority"]), c["title"]))
        selected.extend(arr[: quotas.get(ctype, 10)])

    selected.sort(key=lambda c: (-int(c["priority"]), c["title"]))
    return selected[:48]
