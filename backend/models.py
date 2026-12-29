from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field

Platform = Literal["PS4", "PS5"]
SearchPlatform = Literal["PS4", "PS5", "ALL"]
Condition = Literal["used", "new"]
Region = Literal["IN", "UK", "IE", "SG"]
Currency = Literal["INR", "GBP", "EUR", "SGD"]
DiscStatus = Literal["complete", "play_disc_only", "data_disc_only", "faulty_play_disc"]
PlayStatus = Literal["unplayed", "playing", "beaten", "100%", "dropped"]
UpgradeType = Literal["", "free", "paid", "none"]
PerfType = Literal["", "bc_60", "bc_30", "native_ps5", "ps5_issues", "unverified"]


class PsnIndiaOffer(BaseModel):
    base_price_inr: Optional[float] = None
    current_price_inr: Optional[float] = None
    discount_pct: int = 0
    discount_end_iso: Optional[str] = None
    ps_plus_included: bool = False
    edition_title: str = ""
    url: str
    fetched_at: str
    stale: bool = False


class ScrapedItem(BaseModel):
    title: str
    platform: Platform
    condition: Condition
    region: Region
    store: str
    store_id: str = ""
    price_local: float
    currency: Currency
    price_inr: float
    in_stock: bool
    stock_detail: str
    url: str
    cover_url: Optional[str] = None
    branches: List[str] = Field(default_factory=list)
    wishlist_id: Optional[str] = None
    scraped_at: Optional[str] = None


class StoreResultStatus(BaseModel):
    store_id: str
    store: str
    region: Region
    status: Literal["ok", "empty", "blocked", "error"]
    count: int = 0
    in_stock_count: int = 0
    message: str = ""
    duration_ms: int = 0


class WishlistEntry(BaseModel):
    id: str
    title: str
    year: Optional[int] = None
    platform: Platform
    category: str = "General"
    tags: List[str] = Field(default_factory=list)
    aliases: List[str] = Field(default_factory=list)
    exclude_keywords: List[str] = Field(default_factory=list)
    cover_url: Optional[str] = None
    in_personal_wishlist: bool = True
    presets: List[str] = Field(default_factory=list)
    relevance_tier: int = 10
    search_query: Optional[str] = None
    ps5_upgrade: UpgradeType = ""
    ps5_upgrade_price_inr: Optional[int] = None
    ps5_upgrade_note: str = ""
    ps5_perf: PerfType = ""
    ps5_features: List[str] = Field(default_factory=list)
    psn_in_url: Optional[str] = None
    psn_concept_id: Optional[str] = None
    steam_url: Optional[str] = None
    steam_appid: Optional[int] = None
    target_price_inr: Optional[float] = None
    priority_rank: Optional[int] = None
    hltb_main_hrs: Optional[float] = None
    hltb_extra_hrs: Optional[float] = None
    developer: Optional[str] = None
    title_id: Optional[str] = None
    offline_status: Optional[str] = None
    offline_note: Optional[str] = None


class WishlistCreateRequest(BaseModel):
    title: str
    year: Optional[int] = None
    platform: Platform = "PS4"
    category: str = "Custom"
    tags: List[str] = Field(default_factory=list)
    aliases: List[str] = Field(default_factory=list)
    exclude_keywords: List[str] = Field(default_factory=list)
    cover_url: Optional[str] = None
    in_personal_wishlist: bool = True
    presets: List[str] = Field(default_factory=list)
    relevance_tier: int = 10
    search_query: Optional[str] = None
    ps5_upgrade: UpgradeType = ""
    ps5_upgrade_price_inr: Optional[int] = None
    ps5_upgrade_note: str = ""
    ps5_perf: PerfType = ""
    ps5_features: List[str] = Field(default_factory=list)
    psn_in_url: Optional[str] = None
    psn_concept_id: Optional[str] = None
    steam_url: Optional[str] = None
    steam_appid: Optional[int] = None
    target_price_inr: Optional[float] = None
    priority_rank: Optional[int] = None
    force: bool = False
    hltb_main_hrs: Optional[float] = None
    hltb_extra_hrs: Optional[float] = None
    developer: Optional[str] = None
    title_id: Optional[str] = None
    offline_status: Optional[str] = None
    offline_note: Optional[str] = None


class WishlistPersonalToggleRequest(BaseModel):
    in_personal_wishlist: bool


class WishlistTargetPriceRequest(BaseModel):
    target_price_inr: Optional[float] = None


class PurchaseCreateRequest(BaseModel):
    id: str
    title: Optional[str] = None
    platform: Optional[Platform] = None
    price_paid_inr: Optional[float] = None
    price_paid_raw: Optional[str] = None
    purchase_price_inr: Optional[float] = None
    disc_status: DiscStatus = "complete"
    play_status: PlayStatus = "unplayed"
    notes: Optional[str] = None
    store: Optional[str] = None
    purchased_at: Optional[str] = None
    year: Optional[int] = None
    category: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    aliases: List[str] = Field(default_factory=list)
    exclude_keywords: List[str] = Field(default_factory=list)
    cover_url: Optional[str] = None
    psn_in_url: Optional[str] = None
    psn_concept_id: Optional[str] = None
    steam_url: Optional[str] = None
    steam_appid: Optional[int] = None
    hltb_main_hrs: Optional[float] = None
    hltb_extra_hrs: Optional[float] = None
    developer: Optional[str] = None
    title_id: Optional[str] = None
    offline_status: Optional[str] = None
    offline_note: Optional[str] = None
    priority_rank: Optional[int] = None
    force: bool = False


class PurchaseUpdateRequest(BaseModel):
    price_paid_inr: Optional[float] = None
    price_paid_raw: Optional[str] = None
    disc_status: Optional[DiscStatus] = None
    play_status: Optional[PlayStatus] = None
    notes: Optional[str] = None
    store: Optional[str] = None
    purchased_at: Optional[str] = None


class QuickSearchResponse(BaseModel):
    query: str
    platform: SearchPlatform
    fx_rates: dict[str, float]
    best_in: Optional[ScrapedItem] = None
    best_uk: Optional[ScrapedItem] = None
    best_ie: Optional[ScrapedItem] = None
    best_sg: Optional[ScrapedItem] = None
    best_overall: Optional[ScrapedItem] = None
    best_ps4: Optional[ScrapedItem] = None
    best_ps5: Optional[ScrapedItem] = None
    best_new: Optional[ScrapedItem] = None
    in_stock_items: List[ScrapedItem]
    out_of_stock_items: List[ScrapedItem]
    store_statuses: List[StoreResultStatus]


class ScrapeProgress(BaseModel):
    running: bool = False
    job_id: Optional[str] = None
    total_games: int = 0
    completed_games: int = 0
    current_game: Optional[str] = None
    current_platform: Optional[str] = None
    items_saved: int = 0
    in_stock_saved: int = 0
    blocked_stores: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    status_text: str = "Idle"
