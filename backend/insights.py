from __future__ import annotations

from typing import Any, Dict, List, Optional

from .models import ScrapedItem, WishlistEntry
from .scrapers.base import sort_items_availability_first


BUNDLE_GROUPS: List[Dict[str, Any]] = [
    {
        "id": "watch-dogs-duo",
        "title": "Watch Dogs 1 + Watch Dogs 2 Regional Bundle",
        "description": "Compare buying Watch Dogs & Watch Dogs 2 together abroad vs India",
        "members": ["watch-dogs-ps4", "watch-dogs-2-ps4"],
    },
    {
        "id": "mgs-v-duo",
        "title": "Metal Gear Solid V: Ground Zeroes + Phantom Pain",
        "description": "Compare individual MGS V discs vs India & Definitive Experience",
        "members": ["mgs-v-ground-zeroes-ps4", "mgs-v-the-phantom-pain-ps4"],
        "single_pack_alternative": "mgs-v-definitive-experience-ps4",
    },
    {
        "id": "dishonored-arkane",
        "title": "Arkane Dishonored + Prey Bundle",
        "description": "Individual Arkane titles vs Arkane Collection / regional bundle",
        "members": ["dishonored-definitive-edition-ps4", "dishonored-2-ps4", "dishonored-death-of-the-outsider-ps4", "prey-ps4"],
        "single_pack_alternative": "dishonored-prey-arkane-collection-ps4",
    },
    {
        "id": "tomb-raider-trilogy",
        "title": "Tomb Raider Survivor Trilogy (3 Discs)",
        "description": "Tomb Raider Definitive + Rise + Shadow combined regional price",
        "members": [
            "tomb-raider-definitive-edition-ps4",
            "rise-of-the-tomb-raider-20-year-celebration-ps4",
            "shadow-of-the-tomb-raider-definitive-edition-ps4",
        ],
    },
    {
        "id": "gravity-rush-duo",
        "title": "Gravity Rush Remastered + Gravity Rush 2",
        "description": "Rare Sony Japan Studio duo regional availability & price comparison",
        "members": ["gravity-rush-remastered-ps4", "gravity-rush-2-ps4"],
    },
    {
        "id": "tlou-duo",
        "title": "The Last of Us Remastered + Part II",
        "description": "PS4 two-part bundle comparison across IN / UK / SG",
        "members": ["the-last-of-us-remastered-ps4", "the-last-of-us-part-ii-ps4"],
    },
    {
        "id": "uncharted-ps4-duo",
        "title": "Uncharted 4 + Lost Legacy vs Legacy of Thieves",
        "description": "Compare buying PS4 discs individually vs PS5 Legacy of Thieves",
        "members": ["uncharted-4-a-thiefs-end-ps4", "uncharted-the-lost-legacy-ps4"],
        "single_pack_alternative": "uncharted-legacy-of-thieves-collection-ps5",
    },
    {
        "id": "re-remake-trilogy",
        "title": "Resident Evil 2 + 3 + 4 Bundle",
        "description": "Modern Resident Evil remake discs compared across regions",
        "members": ["resident-evil-2-ps4", "resident-evil-3-ps4", "resident-evil-4-ps4"],
    },
    {
        "id": "re-5-6-duo",
        "title": "Resident Evil 5 + Resident Evil 6",
        "description": "Co-op Resident Evil PS4 discs combined regional price",
        "members": ["resident-evil-5-ps4", "resident-evil-6-ps4"],
    },
    {
        "id": "plague-tale-duo",
        "title": "A Plague Tale: Innocence + Requiem",
        "description": "Both Plague Tale discs combined regional availability & savings",
        "members": ["a-plague-tale-innocence-ps4", "a-plague-tale-requiem-ps5"],
    },
    {
        "id": "ff7-duo",
        "title": "Final Fantasy VII Remake + Rebirth",
        "description": "FF7 Remake (PS4) + Rebirth (PS5) regional bundle check",
        "members": ["final-fantasy-vii-remake-ps4", "final-fantasy-vii-rebirth-ps5"],
    },
    {
        "id": "batman-arkham",
        "title": "Batman: Return to Arkham vs Arkham Collection",
        "description": "Collection comparison across IN / UK / SG",
        "members": ["batman-return-to-arkham-ps4"],
        "single_pack_alternative": "batman-arkham-collection-ps4",
    },
    {
        "id": "kingdom-hearts-bundle",
        "title": "Kingdom Hearts: Story So Far vs All-In-One",
        "description": "Compare Story So Far against All-In-One Package",
        "members": ["kingdom-hearts-the-story-so-far-ps4"],
        "single_pack_alternative": "kingdom-hearts-all-in-one-package-ps4",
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
    sym = {"INR": "₹", "GBP": "£", "SGD": "S$"}.get(item.currency, item.currency + " ")
    val = f"{item.price_local:,.0f}" if item.currency == "INR" else f"{item.price_local:,.2f}".rstrip("0").rstrip(".")
    return f"{sym}{val}"


def generate_smart_insights(
    wishlist: List[WishlistEntry],
    latest_by_id: Dict[str, List[ScrapedItem]],
    atl_by_id: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build categorized Smart Insights cards from latest & historical SQLite data."""
    entry_map = {w.id: w for w in wishlist}
    cards: List[Dict[str, Any]] = []

    # 1. Regional Multi-Game Bundle Opportunities
    for grp in BUNDLE_GROUPS:
        member_ids = [mid for mid in grp["members"] if mid in entry_map]
        if len(member_ids) < 1:
            continue

        # Check UK and SG bundles vs India
        in_items = {mid: _best_for_region_condition(latest_by_id.get(mid, []), "IN", "used") for mid in member_ids}
        in_any = {mid: _best_for_region_condition(latest_by_id.get(mid, []), "IN", None) for mid in member_ids}

        for ext_region, cur_sym in (("UK", "£"), ("SG", "S$")):
            ext_items = {mid: _best_for_region_condition(latest_by_id.get(mid, []), ext_region, "used") for mid in member_ids}
            if len(member_ids) >= 2 and all(ext_items[m] is not None for m in member_ids):
                ext_local_sum = sum(ext_items[m].price_local for m in member_ids if ext_items[m] is not None)
                ext_inr_sum = sum(ext_items[m].price_inr for m in member_ids if ext_items[m] is not None)
                in_complete = all(in_any[m] is not None for m in member_ids)
                in_inr_sum = sum(in_any[m].price_inr for m in member_ids if in_any[m] is not None) if in_complete else None

                parts_str = " + ".join(
                    f"{entry_map[m].title} ({_fmt_local(ext_items[m])})"  # type: ignore[arg-type]
                    for m in member_ids
                )
                ext_store = ext_items[member_ids[0]].store  # type: ignore[union-attr]
                local_disp = f"{cur_sym}{ext_local_sum:,.2f}".rstrip("0").rstrip(".")

                if in_inr_sum is not None and (in_inr_sum - ext_inr_sum) >= 250:
                    savings = round(in_inr_sum - ext_inr_sum)
                    cards.append(
                        {
                            "id": f"bundle-{grp['id']}-{ext_region.lower()}",
                            "type": "regional_bundle",
                            "badge": f"{ext_region} Bundle Savings",
                            "priority": 100 + min(savings // 100, 50),
                            "title": f"{grp['title']} — Save ₹{savings:,} in {ext_region}",
                            "summary": (
                                f"{parts_str} = {local_disp} (≈₹{ext_inr_sum:,.0f}) at {ext_store} "
                                f"vs ₹{in_inr_sum:,.0f} in India."
                            ),
                            "links": [
                                {
                                    "label": f"{entry_map[m].title} ({_fmt_local(ext_items[m])})",  # type: ignore[arg-type]
                                    "url": ext_items[m].url,  # type: ignore[union-attr]
                                    "store": ext_items[m].store,  # type: ignore[union-attr]
                                }
                                for m in member_ids
                            ],
                        }
                    )
                elif not in_complete:
                    missing_in = [entry_map[m].title for m in member_ids if in_any[m] is None]
                    cards.append(
                        {
                            "id": f"bundle-avail-{grp['id']}-{ext_region.lower()}",
                            "type": "regional_bundle",
                            "badge": f"In Stock in {ext_region}",
                            "priority": 85,
                            "title": f"{grp['title']} — Full Set Available in {ext_region}",
                            "summary": (
                                f"{parts_str} = {local_disp} (≈₹{ext_inr_sum:,.0f}) in {ext_region}. "
                                f"In India, {', '.join(missing_in)} currently out of stock."
                            ),
                            "links": [
                                {
                                    "label": f"{entry_map[m].title} ({_fmt_local(ext_items[m])})",  # type: ignore[arg-type]
                                    "url": ext_items[m].url,  # type: ignore[union-attr]
                                    "store": ext_items[m].store,  # type: ignore[union-attr]
                                }
                                for m in member_ids
                            ],
                        }
                    )

        # Single-pack collection vs buying discs separately
        alt_id = grp.get("single_pack_alternative")
        if alt_id and alt_id in entry_map:
            alt_best = _best_for_region_condition(latest_by_id.get(alt_id, []), None, None)
            indiv_best = [
                _best_for_region_condition(latest_by_id.get(m, []), None, None)
                for m in member_ids
            ]
            if alt_best and len(member_ids) >= 2 and all(x is not None for x in indiv_best):
                indiv_sum = sum(x.price_inr for x in indiv_best if x is not None)
                if alt_best.price_inr + 150 < indiv_sum:
                    diff = round(indiv_sum - alt_best.price_inr)
                    cards.append(
                        {
                            "id": f"collection-deal-{alt_id}",
                            "type": "collection_deal",
                            "badge": "Bundle Pack Smarter",
                            "priority": 90,
                            "title": f"Buy {entry_map[alt_id].title} Instead of Separate Discs",
                            "summary": (
                                f"{entry_map[alt_id].title} is ₹{alt_best.price_inr:,.0f} ({_fmt_local(alt_best)} at {alt_best.store}), "
                                f"saving ₹{diff:,} vs ₹{indiv_sum:,.0f} for the individual discs."
                            ),
                            "links": [
                                {
                                    "label": f"{entry_map[alt_id].title} ({_fmt_local(alt_best)})",
                                    "url": alt_best.url,
                                    "store": alt_best.store,
                                }
                            ],
                        }
                    )

    # 2. Used OOS -> New (Sealed) is Only Option, AND New Cheaper Than Used
    for w in wishlist:
        items = latest_by_id.get(w.id, [])
        if not items:
            continue
        best_used_any = _best_for_region_condition(items, None, "used")
        best_used_in = _best_for_region_condition(items, "IN", "used")
        best_new_in = _best_for_region_condition(items, "IN", "new")
        best_new_any = _best_for_region_condition(items, None, "new")

        if best_used_any is None and (best_new_in or best_new_any):
            pick = best_new_in or best_new_any
            assert pick is not None
            cards.append(
                {
                    "id": f"used-oos-new-{w.id}",
                    "type": "used_oos_new_only",
                    "badge": "Used OOS — New Only",
                    "priority": 82,
                    "title": f"{w.title} ({w.platform}) — Pre-Owned Sold Out Everywhere",
                    "summary": (
                        f"All tracked pre-owned stores are out of stock, but New (Sealed) is in stock at "
                        f"{pick.store} for {_fmt_local(pick)} (₹{pick.price_inr:,.0f})."
                    ),
                    "links": [{"label": f"Buy New at {pick.store} ({_fmt_local(pick)})", "url": pick.url, "store": pick.store}],
                }
            )
        elif best_used_in and best_new_in and best_new_in.price_inr <= best_used_in.price_inr + 100:
            diff = round(best_used_in.price_inr - best_new_in.price_inr)
            summary_tail = f"₹{diff:,} cheaper than used!" if diff > 0 else "almost the exact same price as used!"
            cards.append(
                {
                    "id": f"new-beats-used-{w.id}",
                    "type": "new_beats_used",
                    "badge": "Buy New Smarter",
                    "priority": 88,
                    "title": f"{w.title} ({w.platform}) — Sealed Beats Pre-Owned",
                    "summary": (
                        f"New (Sealed) at {best_new_in.store} is ₹{best_new_in.price_inr:,.0f} vs "
                        f"cheapest IN used ₹{best_used_in.price_inr:,.0f} ({best_used_in.store}) — {summary_tail}"
                    ),
                    "links": [
                        {"label": f"New: {best_new_in.store} ({_fmt_local(best_new_in)})", "url": best_new_in.url, "store": best_new_in.store},
                        {"label": f"Used: {best_used_in.store} ({_fmt_local(best_used_in)})", "url": best_used_in.url, "store": best_used_in.store},
                    ],
                }
            )

        # 2.5 Import Arbitrage Alert (>50% cheaper abroad in UK/SG vs best IN in-stock)
        best_any_in = _best_for_region_condition(items, "IN", None)
        if best_any_in and best_any_in.price_inr > 0:
            ext_candidates = [
                c
                for c in (
                    _best_for_region_condition(items, "UK", None),
                    _best_for_region_condition(items, "SG", None),
                )
                if c is not None and c.price_inr < best_any_in.price_inr * 0.5
            ]
            if ext_candidates:
                ext_pick = min(ext_candidates, key=lambda x: x.price_inr)
                pct_off = round(((best_any_in.price_inr - ext_pick.price_inr) / best_any_in.price_inr) * 100)
                savings_inr = round(best_any_in.price_inr - ext_pick.price_inr)
                cards.append(
                    {
                        "id": f"import-arbitrage-{w.id}",
                        "type": "import_arbitrage",
                        "badge": f"Import Arbitrage · {pct_off}% Cheaper",
                        "priority": 95 + min(pct_off // 10, 10),
                        "title": f"{w.title} ({w.platform}) — {pct_off}% Cheaper in {ext_pick.region}",
                        "summary": (
                            f"{_fmt_local(ext_pick)} (≈₹{ext_pick.price_inr:,.0f}) at {ext_pick.store} [{ext_pick.region}] "
                            f"vs ₹{best_any_in.price_inr:,.0f} at {best_any_in.store} [IN] — save ₹{savings_inr:,}!"
                        ),
                        "links": [
                            {"label": f"Import: {ext_pick.store} ({_fmt_local(ext_pick)})", "url": ext_pick.url, "store": ext_pick.store},
                            {"label": f"India: {best_any_in.store} (₹{best_any_in.price_inr:,.0f})", "url": best_any_in.url, "store": best_any_in.store},
                        ],
                    }
                )

        # 3. Historical All-Time Low & Near-ATL Deal Score Alert
        best_overall = _best_for_region_condition(items, None, None)
        atl = atl_by_id.get(w.id)
        if best_overall and atl and float(atl["price_inr"]) > 0:
            atl_val = float(atl["price_inr"])
            pct_vs_atl = round(((best_overall.price_inr - atl_val) / atl_val) * 100)
            if best_overall.price_inr <= atl_val + 1.0:
                cards.append(
                    {
                        "id": f"atl-{w.id}",
                        "type": "all_time_low",
                        "badge": "All-Time Low · 0% vs ATL",
                        "priority": 75 + (10 if "rare" in w.tags else 0),
                        "title": f"{w.title} ({w.platform}) at All-Time Low — ₹{best_overall.price_inr:,.0f}",
                        "summary": (
                            f"Matches 100% All-Time Low (+0% vs ATL) at "
                            f"{best_overall.store} [{best_overall.region}] ({_fmt_local(best_overall)}, {best_overall.stock_detail})."
                        ),
                        "links": [
                            {"label": f"{best_overall.store} ({_fmt_local(best_overall)})", "url": best_overall.url, "store": best_overall.store}
                        ],
                    }
                )
            elif best_any_in and best_any_in.price_inr <= atl_val * 1.10:
                in_pct = max(0, round(((best_any_in.price_inr - atl_val) / atl_val) * 100))
                cards.append(
                    {
                        "id": f"atl-{w.id}",
                        "type": "all_time_low",
                        "badge": f"Near ATL · +{in_pct}% vs ATL",
                        "priority": 70 + (10 if "rare" in w.tags else 0),
                        "title": f"{w.title} ({w.platform}) Within {in_pct}% of ATL — ₹{best_any_in.price_inr:,.0f}",
                        "summary": (
                            f"Best India price ₹{best_any_in.price_inr:,.0f} ({best_any_in.store}) is only +{in_pct}% above "
                            f"its ₹{atl_val:,.0f} All-Time Low."
                        ),
                        "links": [
                            {"label": f"{best_any_in.store} (₹{best_any_in.price_inr:,.0f})", "url": best_any_in.url, "store": best_any_in.store}
                        ],
                    }
                )

        # 4. Rare Title In-Stock Alert
        if "rare" in w.tags and best_overall:
            cards.append(
                {
                    "id": f"rare-{w.id}",
                    "type": "rare_in_stock",
                    "badge": "Rare Disc In Stock",
                    "priority": 84,
                    "title": f"{w.title} ({w.platform}) Available — {_fmt_local(best_overall)}",
                    "summary": (
                        f"Hard-to-find disc is in stock at {best_overall.store} ({best_overall.region}) for "
                        f"₹{best_overall.price_inr:,.0f} ({best_overall.stock_detail})."
                    ),
                    "links": [
                        {"label": f"Grab at {best_overall.store} ({_fmt_local(best_overall)})", "url": best_overall.url, "store": best_overall.store}
                    ],
                }
            )

    cards.sort(key=lambda c: (-int(c["priority"]), c["title"]))
    return cards[:40]
