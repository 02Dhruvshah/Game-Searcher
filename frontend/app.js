"use strict";

const GITHUB_SNAPSHOT_URL =
  "https://raw.githubusercontent.com/02Dhruvshah/Game-Searcher/main/public/prices.json";
const GITHUB_HISTORY_URL =
  "https://raw.githubusercontent.com/02Dhruvshah/Game-Searcher/main/public/history.json";
const GH_OWNER = "02Dhruvshah";
const GH_REPO = "Game-Searcher";
const GH_BRANCH = "main";
const GH_WORKFLOW_FILE = "scrape_snapshot.yml";
const GH_PAT_STORAGE_KEY = "discvault_gh_pat";
const STATE_STORAGE_KEY = "discvault_state_v2";
const LEGACY_PROFILE_KEY = "discvault_profiles_v1";
const DIGEST_DISMISSED_KEY = "discvault_digest_dismissed_v1";
const PUR_VIEW_KEY = "discvault_pur_view_v1";
const PUR_GROUP_KEY = "discvault_pur_grp_v1";
const MUMBAI_BRANCH_RE = /\b(?:mumbai|thane|navi\s*mumbai|ghatkopar|kurla|malad|oberoi|lower\s*parel|inorbit)\b/i;

const FRANCHISE_SERIES = [
  { id: "ac", name: "Assassin's Creed", match: (g) => /\bassassin'?s?\s+creed\b/i.test(g.title || "") },
  { id: "uncharted", name: "Uncharted", match: (g) => /\buncharted\b/i.test(g.title || "") },
  { id: "farcry", name: "Far Cry", match: (g) => /\bfar\s+cry\b/i.test(g.title || "") },
  { id: "re", name: "Resident Evil", match: (g) => /\bresident\s+evil\b/i.test(g.title || "") },
  {
    id: "souls",
    name: "Souls / FromSoftware",
    match: (g) => /\b(?:dark\s+souls|bloodborne|sekiro|elden\s+ring|demon'?s\s+souls|armored\s+core)\b/i.test(g.title || ""),
  },
  { id: "persona", name: "Persona / Atlus", match: (g) => /\b(?:persona|metaphor|shin\s+megami\s+tensei)\b/i.test(g.title || "") },
  { id: "batman", name: "Batman / Arkham", match: (g) => /\bbatman\b|\barkham\b/i.test(g.title || "") },
  { id: "lego", name: "LEGO", match: (g) => /\blego\b/i.test(g.title || "") },
  {
    id: "sony-ps4",
    name: "Sony First-Party PS4",
    match: (g) => String(g.category || "").toLowerCase().includes("sony") && g.platform === "PS4",
  },
  {
    id: "sony-ps5",
    name: "Sony First-Party PS5",
    match: (g) => String(g.category || "").toLowerCase().includes("sony") && g.platform === "PS5",
  },
];
const PRESET_FILTERS = [
  "all",
  "My Wishlist",
  "Sony First-Party",
  "Popular Third-Party (AAA)",
  "Collections & Bundles",
  "Third-Party & Rare",
  "Rare Only",
];
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

const SEARCH_BTN_HTML = `
  <svg class="btn-svg-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <circle cx="11" cy="11" r="7"></circle>
    <path d="m20 20-3.5-3.5"></path>
  </svg>
  <span>Search</span>
`;

const AUTODETECT_BTN_HTML = `
  <svg class="btn-svg-icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z"></path>
  </svg>
  <span>Auto-Detect</span>
`;

const SCRAPE_BTN_HTML = `
  <svg class="btn-svg-icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M21 12a9 9 0 1 1-2.64-6.36"></path>
    <path d="M21 3v6h-6"></path>
  </svg>
  <span>Refresh Now</span>
`;

const SCRAPE_RUNNING_HTML = `
  <svg class="btn-svg-icon spin" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M21 12a9 9 0 1 1-2.64-6.36"></path>
    <path d="M21 3v6h-6"></path>
  </svg>
  <span>Refreshing…</span>
`;

const CANONICAL_GENRE_TAGS = [
  "Action",
  "Adventure",
  "Co-op",
  "Fighting",
  "FPS",
  "Horror",
  "LEGO",
  "Open World",
  "Platformer",
  "Racing",
  "RPG",
  "Shooter",
  "Stealth",
  "Story",
];

const BUNDLE_COMPARISON_GROUPS = [
  { id: "batman-arkham-collection", bundleId: "batman-arkham-collection-ps4", memberIds: ["batman-return-to-arkham-ps4", "batman-arkham-knight-ps4"] },
  { id: "mgs-v-definitive", bundleId: "mgs-v-definitive-experience-ps4", memberIds: ["mgs-v-ground-zeroes-ps4", "mgs-v-the-phantom-pain-ps4"] },
  { id: "dishonored-arkane", bundleId: "dishonored-prey-arkane-collection-ps4", memberIds: ["dishonored-definitive-edition-ps4", "dishonored-2-ps4", "dishonored-death-of-the-outsider-ps4", "prey-ps4"] },
  { id: "uncharted-legacy-thieves", bundleId: "uncharted-legacy-of-thieves-collection-ps5", memberIds: ["uncharted-4-a-thiefs-end-ps4", "uncharted-the-lost-legacy-ps4"] },
  { id: "lego-marvel-collection", bundleId: "lego-marvel-collection-ps4", memberIds: ["lego-marvel-super-heroes-ps4", "lego-marvel-super-heroes-2-ps4", "lego-marvels-avengers-ps4"] },
  { id: "kingdom-hearts-all-in-one", bundleId: "kingdom-hearts-all-in-one-package-ps4", memberIds: ["kingdom-hearts-the-story-so-far-ps4"] },
  { id: "bioshock-collection", bundleId: "bioshock-the-collection-ps4", memberIds: ["bioshock-1-ps4", "bioshock-2-ps4", "bioshock-infinite-ps4"] },
  { id: "metro-redux", bundleId: "metro-redux-ps4", memberIds: ["metro-2033-redux-ps4", "metro-last-light-redux-ps4"] },
  { id: "dark-souls-trilogy", bundleId: "dark-souls-trilogy-ps4", memberIds: ["dark-souls-remastered-ps4", "dark-souls-ii-ps4", "dark-souls-iii-ps4"] },
  { id: "nioh-collection", bundleId: "nioh-collection-ps5", memberIds: ["nioh-ps4", "nioh-2-ps4"] },
  { id: "batman-return-to-arkham", bundleId: "batman-return-to-arkham-ps4", memberIds: ["batman-arkham-asylum-ps4", "batman-arkham-city-ps4"] },
  { id: "heavy-rain-beyond", bundleId: "heavy-rain-beyond-two-souls-collection-ps4", memberIds: ["heavy-rain-ps4", "beyond-two-souls-ps4"] },
  { id: "ezio-collection", bundleId: "assassins-creed-ezio-collection-ps4", memberIds: ["assassins-creed-ii-ps4", "assassins-creed-brotherhood-ps4", "assassins-creed-revelations-ps4"] },
  { id: "borderlands-handsome", bundleId: "borderlands-the-handsome-collection-ps4", memberIds: ["borderlands-2-ps4", "borderlands-the-pre-sequel-ps4"] },
  { id: "re-origins-collection", bundleId: "resident-evil-origins-collection-ps4", memberIds: ["resident-evil-0-ps4", "resident-evil-ps4"] },
  { id: "dmc-hd-collection", bundleId: "devil-may-cry-hd-collection-ps4", memberIds: ["devil-may-cry-1-ps4", "devil-may-cry-2-ps4", "devil-may-cry-3-ps4"] },
  { id: "mafia-trilogy", bundleId: "mafia-trilogy-ps4", memberIds: ["mafia-definitive-edition-ps4", "mafia-ii-definitive-edition-ps4", "mafia-iii-ps4"] },
  { id: "crysis-trilogy", bundleId: "crysis-remastered-trilogy-ps4", memberIds: ["crysis-remastered-ps4", "crysis-2-remastered-ps4", "crysis-3-remastered-ps4"] },
  { id: "lego-harry-potter-ps4", bundleId: "lego-harry-potter-collection-ps4", memberIds: ["lego-harry-potter-years-1-4-ps4", "lego-harry-potter-years-5-7-ps4"] },
  { id: "uncharted-nathan-drake", bundleId: "uncharted-the-nathan-drake-collection-ps4", memberIds: ["uncharted-1-ps4", "uncharted-2-ps4", "uncharted-3-ps4"] },
  { id: "bayonetta-vanquish", bundleId: "bayonetta-and-vanquish-ps4", memberIds: ["bayonetta-ps4", "vanquish-ps4"] },
];

const state = {
  staticMode: false,
  snapshotUpdatedAt: null,
  fxRates: { INR: 1, GBP: 119.52, SGD: 72.0, EUR: 99.87 },
  storePrefs: [],
  baseWishlistRows: [],
  rawSnapshotGames: [],
  baseInsights: [],
  serverPurchased: [],
  wishlistRows: [],
  allUnownedWishlistRows: [],
  staticOffersById: {},
  purchased: [],
  insights: [],
  userConfig: null,
  lastQuickSearch: null,
  quickFilterQuery: "",
  searchDebounceTimer: null,
  selectedTags: [],
  nearAtlOnly: false,
  mumbaiOnly: false,
  wlModalFilter: "",
  pwSearchText: "",
  pwShowCatalog: false,
  activeTab: "ps4",
  insightsDirty: true,
  filterIncompletePurchased: false,
  includeIncompleteValue: false,
  purchasedSort: "paid_asc",
  purchasedViewMode: "table",
  purchasedShelfGroup: "platform",
  selectedFranchiseId: null,
  historyMap: null,
  historyPromise: null,
  quickAddExpanded: false,
  lastRouletteId: null,
  searchIndexById: new Map(),
  dedupeIndex: new Map(),
  pollTimer: null,
  toastTimer: null,
  ghSyncQueue: Promise.resolve(),
  ghSyncActiveCount: 0,
  ghSyncHadError: false,
  ghSyncFadeTimer: null,
  activeDetailId: null,
  activeDetailContext: null,
  copyTipTimer: null,
  autodetectTimer: null,
  activateTabById: null,
};

function todayIsoDate() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function defaultUserConfig() {
  return {
    activePreset: "all",
    defaultPreset: "all",
    sortBy: "relevance",
    preferredTags: [],
    autoApplyPreferredTags: false,
    lastSnapshotUpdatedAt: null,
    purchasedOverrides: [],
    unpurchasedSeedIds: [],
    personalWishlistOverrides: {},
    targetPriceOverrides: {},
    enabledStoreOverrides: null,
  };
}

function sanitizePurchasedList(items) {
  if (!Array.isArray(items)) return [];
  const validStatuses = new Set(["complete", "play_disc_only", "data_disc_only", "faulty_play_disc"]);
  const validPlayStatuses = new Set(["unplayed", "playing", "beaten", "100%", "dropped"]);
  return items
    .filter((p) => p && (p.id || p.title))
    .map((p) => {
      const paidVal = p.price_paid_inr ?? p.purchase_price_inr;
      const status = validStatuses.has(p.disc_status) ? p.disc_status : "complete";
      const rawPlay = String(p.play_status || "unplayed").toLowerCase();
      const playStatus = validPlayStatuses.has(rawPlay) ? rawPlay : "unplayed";
      return {
        id: String(p.id || p.title),
        title: String(p.title || p.id),
        platform: p.platform === "PS5" ? "PS5" : "PS4",
        ...(paidVal != null ? { price_paid_inr: Number(paidVal), purchase_price_inr: Number(paidVal) } : {}),
        ...(p.price_paid_raw ? { price_paid_raw: String(p.price_paid_raw) } : {}),
        disc_status: status,
        play_status: playStatus,
        notes: p.notes != null ? String(p.notes) : "",
        ...(p.estimated_value_inr != null ? { estimated_value_inr: Number(p.estimated_value_inr) } : {}),
        ...(p.store ? { store: String(p.store) } : {}),
        ...(p.purchased_at ? { purchased_at: String(p.purchased_at) } : {}),
        ...(p.year != null ? { year: Number(p.year) } : {}),
        ...(p.category ? { category: String(p.category) } : {}),
        ...(Array.isArray(p.tags) && p.tags.length ? { tags: p.tags } : {}),
        ...(p.cover_url ? { cover_url: String(p.cover_url) } : {}),
        ...(p.ps5_upgrade ? { ps5_upgrade: String(p.ps5_upgrade) } : {}),
        ...(p.ps5_upgrade_price_inr != null ? { ps5_upgrade_price_inr: Number(p.ps5_upgrade_price_inr) } : {}),
        ...(p.ps5_upgrade_note ? { ps5_upgrade_note: String(p.ps5_upgrade_note) } : {}),
        ...(p.ps5_perf ? { ps5_perf: String(p.ps5_perf) } : {}),
        ...(Array.isArray(p.ps5_features) && p.ps5_features.length ? { ps5_features: p.ps5_features } : {}),
        ...(p.priority_rank != null ? { priority_rank: Number(p.priority_rank) } : {}),
        ...(p.psn_in_url ? { psn_in_url: String(p.psn_in_url) } : {}),
        ...(p.psn_concept_id ? { psn_concept_id: String(p.psn_concept_id) } : {}),
        ...(p.steam_url ? { steam_url: String(p.steam_url) } : {}),
        ...(p.steam_appid != null ? { steam_appid: Number(p.steam_appid) } : {}),
        ...(p.hltb_main_hrs != null ? { hltb_main_hrs: Number(p.hltb_main_hrs) } : {}),
        ...(p.hltb_extra_hrs != null ? { hltb_extra_hrs: Number(p.hltb_extra_hrs) } : {}),
        ...(p.developer ? { developer: String(p.developer) } : {}),
        ...(p.title_id ? { title_id: String(p.title_id) } : {}),
        ...(p.offline_status ? { offline_status: String(p.offline_status) } : {}),
        ...(p.offline_note ? { offline_note: String(p.offline_note) } : {}),
        ...(p.digital_psn_in ? { digital_psn_in: p.digital_psn_in } : {}),
        ...(Array.isArray(p.offers) && p.offers.length ? { offers: p.offers } : {}),
      };
    });
}

function sanitizeUserConfig(raw) {
  const base = defaultUserConfig();
  if (!raw || typeof raw !== "object") return base;
  const defaultPreset = PRESET_FILTERS.includes(raw.defaultPreset) ? raw.defaultPreset : "all";
  const activePreset = PRESET_FILTERS.includes(raw.activePreset) ? raw.activePreset : defaultPreset;
  const sortBy = ["relevance", "price_asc", "price_desc", "discount_desc", "alpha"].includes(raw.sortBy)
    ? raw.sortBy
    : "relevance";
  const preferredTags = Array.isArray(raw.preferredTags)
    ? [...new Set(raw.preferredTags.map((x) => String(x).trim()).filter((t) => t && t.toLowerCase() !== "rare"))]
    : [];
  const autoApplyPreferredTags = Boolean(raw.autoApplyPreferredTags);
  const pwOverrides = {};
  if (raw.personalWishlistOverrides && typeof raw.personalWishlistOverrides === "object") {
    for (const [k, v] of Object.entries(raw.personalWishlistOverrides)) {
      if (typeof v === "boolean") pwOverrides[String(k)] = v;
    }
  }
  const tpOverrides = {};
  if (raw.targetPriceOverrides && typeof raw.targetPriceOverrides === "object") {
    for (const [k, v] of Object.entries(raw.targetPriceOverrides)) {
      if (v === null) tpOverrides[String(k)] = null;
      else if (Number.isFinite(Number(v)) && Number(v) > 0) tpOverrides[String(k)] = Number(v);
    }
  }
  let enabledStoreOverrides = null;
  if (raw.enabledStoreOverrides && typeof raw.enabledStoreOverrides === "object" && !Array.isArray(raw.enabledStoreOverrides)) {
    enabledStoreOverrides = {};
    for (const [k, v] of Object.entries(raw.enabledStoreOverrides)) {
      if (typeof v === "boolean") enabledStoreOverrides[String(k)] = v;
    }
  }
  return {
    activePreset,
    defaultPreset,
    sortBy,
    preferredTags,
    autoApplyPreferredTags,
    lastSnapshotUpdatedAt: raw.lastSnapshotUpdatedAt ? String(raw.lastSnapshotUpdatedAt) : null,
    purchasedOverrides: sanitizePurchasedList(raw.purchasedOverrides),
    unpurchasedSeedIds: Array.isArray(raw.unpurchasedSeedIds)
      ? raw.unpurchasedSeedIds.map((x) => String(x))
      : [],
    personalWishlistOverrides: pwOverrides,
    targetPriceOverrides: tpOverrides,
    enabledStoreOverrides,
  };
}

function loadUserConfig() {
  let cfg = null;
  try {
    const raw = localStorage.getItem(STATE_STORAGE_KEY);
    if (raw) {
      cfg = sanitizeUserConfig(JSON.parse(raw));
    } else {
      // Remove legacy multi-profile localStorage clutter automatically
      localStorage.removeItem(LEGACY_PROFILE_KEY);
    }
  } catch {
    // ignore corrupted localStorage
  }
  cfg = cfg || defaultUserConfig();
  if (PRESET_FILTERS.includes(cfg.defaultPreset)) {
    cfg.activePreset = cfg.defaultPreset;
  }
  if (cfg.autoApplyPreferredTags && cfg.preferredTags.length) {
    state.selectedTags = [...cfg.preferredTags];
  }
  state.userConfig = cfg;
  saveUserConfig();
  return state.userConfig;
}

function saveUserConfig() {
  if (!state.userConfig) return;
  try {
    localStorage.setItem(STATE_STORAGE_KEY, JSON.stringify(state.userConfig));
  } catch {
    // ignore storage errors
  }
}

function syncSnapshotTimestamp(updatedAt) {
  const cfg = state.userConfig || loadUserConfig();
  if (!updatedAt) return;
  if (cfg.lastSnapshotUpdatedAt && cfg.lastSnapshotUpdatedAt !== updatedAt) {
    // Repo snapshot updated -> never let stale browser overrides overwrite prices.json
    cfg.purchasedOverrides = [];
    cfg.unpurchasedSeedIds = [];
    cfg.personalWishlistOverrides = {};
    cfg.targetPriceOverrides = {};
  }
  cfg.lastSnapshotUpdatedAt = updatedAt;
  saveUserConfig();
}

function resetOverridesToRepoSnapshot() {
  const cfg = state.userConfig || loadUserConfig();
  cfg.purchasedOverrides = [];
  cfg.unpurchasedSeedIds = [];
  cfg.personalWishlistOverrides = {};
  cfg.targetPriceOverrides = {};
  cfg.activePreset = "all";
  saveUserConfig();
  recomputeAndRenderViews();
  announce("Reset browser overrides back to repo snapshot");
}

function getEffectiveTargetPrice(game) {
  if (!game) return null;
  const cfg = state.userConfig || loadUserConfig();
  if (state.staticMode && Object.hasOwn(cfg.targetPriceOverrides || {}, game.id)) {
    const ov = cfg.targetPriceOverrides[game.id];
    return ov != null && Number.isFinite(Number(ov)) && Number(ov) > 0 ? Number(ov) : null;
  }
  const val = game.target_price_inr;
  return val != null && Number.isFinite(Number(val)) && Number(val) > 0 ? Number(val) : null;
}

function isGameInPersonalWishlist(game) {
  if (!game) return false;
  const cfg = state.userConfig || loadUserConfig();
  if (state.staticMode && Object.hasOwn(cfg.personalWishlistOverrides || {}, game.id)) {
    return Boolean(cfg.personalWishlistOverrides[game.id]);
  }
  return game.in_personal_wishlist !== false;
}

function getGamePresets(game) {
  const out = new Set();
  for (const p of game.presets || []) {
    if (p) out.add(p);
  }
  if (game.category) out.add(game.category);
  if ((game.tags || []).includes("rare")) out.add("Rare Only");
  if (isGameInPersonalWishlist(game)) out.add("My Wishlist");
  return [...out];
}

function matchesActivePreset(game) {
  const cfg = state.userConfig || loadUserConfig();
  if (!cfg.activePreset || cfg.activePreset === "all") return true;
  if (cfg.activePreset === "My Wishlist") return isGameInPersonalWishlist(game);
  if (cfg.activePreset === "Rare Only") return (game.tags || []).includes("rare");
  return getGamePresets(game).includes(cfg.activePreset);
}

function getActivePurchasedList() {
  if (!state.staticMode) return state.serverPurchased;
  const cfg = state.userConfig || loadUserConfig();
  const unpurchasedSet = new Set(cfg.unpurchasedSeedIds || []);
  const byId = new Map();
  for (const p of state.serverPurchased) {
    if (!unpurchasedSet.has(p.id)) byId.set(p.id, p);
  }
  for (const p of cfg.purchasedOverrides || []) {
    byId.set(p.id, p);
  }
  return [...byId.values()].sort(
    (a, b) => a.platform.localeCompare(b.platform) || a.title.localeCompare(b.title)
  );
}

function renderProfileHeaderChip() {
  const cfg = state.userConfig || loadUserConfig();
  const av = document.getElementById("profile-avatar-initial");
  const lbl = document.getElementById("profile-picker-label");
  const chip = document.getElementById("profile-filter-summary");
  if (av) {
    av.textContent = "D";
    av.style.background = "#0070d1";
  }
  if (lbl) lbl.textContent = "Dhruv";
  if (chip) {
    if (!cfg.activePreset || cfg.activePreset === "all") {
      chip.hidden = true;
    } else {
      chip.hidden = false;
      chip.textContent = cfg.activePreset;
    }
  }
}

function syncSortToolbarForTab() {
  const sortSel = document.getElementById("wishlist-sort-select");
  if (!sortSel) return;
  const cfg = state.userConfig || loadUserConfig();
  if (state.activeTab === "purchased") {
    const opts = [
      { value: "paid_asc", label: "Sort: Paid Low→High" },
      { value: "paid_desc", label: "Paid High→Low" },
      { value: "est_desc", label: "Est. Value" },
      { value: "alpha", label: "Alphabetical (A–Z)" },
    ];
    sortSel.innerHTML = opts
      .map((o) => `<option value="${escapeHtml(o.value)}">${escapeHtml(o.label)}</option>`)
      .join("");
    sortSel.setAttribute("aria-label", "Sort collection games");
    const cur = ["paid_asc", "paid_desc", "est_desc", "alpha"].includes(state.purchasedSort)
      ? state.purchasedSort
      : "paid_asc";
    state.purchasedSort = cur;
    sortSel.value = cur;
  } else {
    const opts = [
      { value: "relevance", label: "Sort: Relevance" },
      { value: "price_asc", label: "Price: Low to High" },
      { value: "price_desc", label: "Price: High to Low" },
      { value: "discount_desc", label: "Discount: High to Low" },
      { value: "alpha", label: "Alphabetical (A–Z)" },
    ];
    sortSel.innerHTML = opts
      .map((o) => `<option value="${escapeHtml(o.value)}">${escapeHtml(o.label)}</option>`)
      .join("");
    sortSel.setAttribute("aria-label", "Sort games");
    const cur = ["relevance", "price_asc", "price_desc", "discount_desc", "alpha"].includes(cfg.sortBy)
      ? cfg.sortBy
      : "relevance";
    sortSel.value = cur;
  }
}

function renderPresetPillsBar() {
  const bar = document.getElementById("preset-pills-bar");
  if (!bar) return;
  const cfg = state.userConfig || loadUserConfig();
  const active = cfg.activePreset || "all";

  const countForPreset = (preset) => {
    const allRows = state.allUnownedWishlistRows;
    if (preset === "all") return allRows.length;
    if (preset === "My Wishlist") return allRows.filter((r) => isGameInPersonalWishlist(r.game)).length;
    if (preset === "Rare Only") return allRows.filter((r) => (r.game.tags || []).includes("rare")).length;
    return allRows.filter((r) => getGamePresets(r.game).includes(preset)).length;
  };

  bar.querySelectorAll(".preset-pill").forEach((btn) => {
    const p = btn.dataset.preset || "all";
    btn.setAttribute("aria-pressed", String(p === active));
    const n = countForPreset(p);
    const label = p === "all" ? "All Catalog" : p;
    btn.textContent = `${label} (${n})`;
  });

  syncSortToolbarForTab();
}

const DEFUNCT_STORE_IDS = new Set(["gex", "mx2games"]);

const FALLBACK_STORE_PREFS = [
  { store_id: "cex_in", name: "CeX India", region: "IN", currency: "INR", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "gameloot", name: "GameLoot", region: "IN", currency: "INR", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "gamenation", name: "GameNation", region: "IN", currency: "INR", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "dacby", name: "Dacby", region: "IN", currency: "INR", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "hgworld", name: "HGWorld", region: "IN", currency: "INR", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "consolegarage", name: "Console Garage", region: "IN", currency: "INR", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "gex", name: "GEX", region: "IN", currency: "INR", enabled_in_scrape: false, enabled_in_ui: false },
  { store_id: "amazon_in", name: "Amazon.in", region: "IN", currency: "INR", enabled_in_scrape: false, enabled_in_ui: true },
  { store_id: "flipkart", name: "Flipkart", region: "IN", currency: "INR", enabled_in_scrape: false, enabled_in_ui: true },
  { store_id: "mx2games", name: "Mx2Games", region: "IN", currency: "INR", enabled_in_scrape: false, enabled_in_ui: false },
  { store_id: "cex_uk", name: "CeX UK", region: "UK", currency: "GBP", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "rarewaves_uk", name: "Rarewaves", region: "UK", currency: "GBP", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "thegamecollection_uk", name: "The Game Collection", region: "UK", currency: "GBP", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "cashconverters_uk", name: "Cash Converters UK", region: "UK", currency: "GBP", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "cex_ie", name: "CeX Ireland", region: "IE", currency: "EUR", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "tradezone_sg", name: "Tradezone SG", region: "SG", currency: "SGD", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "toyorgame_sg", name: "Toy Or Game", region: "SG", currency: "SGD", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "shopitree_sg", name: "Shopitree", region: "SG", currency: "SGD", enabled_in_scrape: true, enabled_in_ui: true },
  { store_id: "qisahn_sg", name: "Qisahn SG", region: "SG", currency: "SGD", enabled_in_scrape: true, enabled_in_ui: true },
];

function getEffectiveStorePrefs() {
  const list = Array.isArray(state.storePrefs) && state.storePrefs.length ? state.storePrefs : FALLBACK_STORE_PREFS;
  const cfg = state.userConfig || loadUserConfig();
  const overrides = cfg.enabledStoreOverrides;
  return list.map((s) => {
    const isDefunct = DEFUNCT_STORE_IDS.has(s.store_id);
    return {
      ...s,
      enabled_in_ui: isDefunct
        ? false
        : overrides && Object.hasOwn(overrides, s.store_id)
        ? Boolean(overrides[s.store_id])
        : s.enabled_in_ui !== false,
      enabled_in_scrape: isDefunct ? false : s.enabled_in_scrape !== false,
    };
  });
}

function getEnabledStoreSet() {
  const prefs = getEffectiveStorePrefs();
  return new Set(prefs.filter((s) => s.enabled_in_ui !== false).map((s) => s.store_id));
}

function offerAllowedByPrefs(offer, enabledSet) {
  if (!offer) return false;
  if (!enabledSet || !offer.store_id) return true;
  return enabledSet.has(offer.store_id);
}

const CURRENCY_SYMBOLS = { INR: "₹", GBP: "£", EUR: "€", SGD: "S$" };

function announce(msg) {
  const el = document.getElementById("live-announcer");
  if (el) el.textContent = msg;
}

function showToast(msg, kind = "info", durationMs = 5500) {
  announce(msg);
  const banner = document.getElementById("toast-banner");
  const txtEl = document.getElementById("toast-banner-text");
  if (!banner || !txtEl) return;
  clearTimeout(state.toastTimer);
  banner.dataset.kind = kind;
  txtEl.textContent = msg;
  banner.hidden = false;
  if (durationMs > 0) {
    state.toastTimer = setTimeout(() => {
      banner.hidden = true;
    }, durationMs);
  }
}

function getGhPat() {
  try {
    return (localStorage.getItem(GH_PAT_STORAGE_KEY) || "").trim();
  } catch {
    return "";
  }
}

function setGhPat(token) {
  try {
    const clean = String(token || "").trim();
    if (clean) {
      localStorage.setItem(GH_PAT_STORAGE_KEY, clean);
    } else {
      localStorage.removeItem(GH_PAT_STORAGE_KEY);
    }
  } catch {
    // ignore storage restriction errors
  }
  renderGhTokenStatus();
}

function renderGhTokenStatus() {
  const pat = getGhPat();
  const badge = document.getElementById("gh-pat-status-badge");
  const input = document.getElementById("gh-pat-input");
  const clearBtn = document.getElementById("clear-gh-pat-btn");
  if (badge) {
    badge.textContent = pat ? "Connected" : "Not set";
    badge.className = pat ? "tag-chip owned-badge" : "tag-chip";
  }
  if (input && document.activeElement !== input) {
    input.value = pat;
  }
  if (clearBtn) {
    clearBtn.hidden = !pat;
  }
}

function utf8ToBase64(text) {
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}

function base64ToUtf8(b64) {
  const clean = String(b64 || "").replace(/\s+/g, "");
  const binary = atob(clean);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new TextDecoder().decode(bytes);
}

function ghApiHeaders(token) {
  return {
    Accept: "application/vnd.github+json",
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
    "X-GitHub-Api-Version": "2022-11-28",
  };
}

function setGhSyncStatus(syncState, label) {
  const el = document.getElementById("gh-sync-status");
  if (!el) return;
  clearTimeout(state.ghSyncFadeTimer);
  if (!syncState || !label) {
    el.hidden = true;
    el.removeAttribute("data-state");
    el.textContent = "";
    return;
  }
  el.dataset.state = syncState;
  el.textContent = label;
  el.hidden = false;
}

function enqueueGitHubSync(taskFn) {
  state.ghSyncActiveCount += 1;
  setGhSyncStatus(
    "syncing",
    state.ghSyncActiveCount > 1
      ? `Syncing to GitHub (${state.ghSyncActiveCount} queued)...`
      : "Syncing to GitHub..."
  );

  const execute = async () => {
    state.ghSyncHadError = false;
    let taskThrew = false;
    try {
      return await taskFn();
    } catch (err) {
      taskThrew = true;
      throw err;
    } finally {
      state.ghSyncActiveCount = Math.max(0, state.ghSyncActiveCount - 1);
      if (state.ghSyncActiveCount === 0) {
        if (taskThrew || state.ghSyncHadError) {
          setGhSyncStatus("error", "GitHub sync error");
          state.ghSyncFadeTimer = setTimeout(() => {
            if (state.ghSyncActiveCount === 0) setGhSyncStatus(null, "");
          }, 6500);
        } else {
          setGhSyncStatus("synced", "Synced");
          state.ghSyncFadeTimer = setTimeout(() => {
            if (state.ghSyncActiveCount === 0) setGhSyncStatus(null, "");
          }, 4500);
        }
      } else {
        setGhSyncStatus("syncing", `Syncing to GitHub (${state.ghSyncActiveCount} queued)...`);
      }
    }
  };

  const run = state.ghSyncQueue.then(execute, execute);
  state.ghSyncQueue = run.catch(() => {});
  return run;
}

async function ghReadJsonContent(path, token) {
  const url = `https://api.github.com/repos/${GH_OWNER}/${GH_REPO}/contents/${path}?ref=${encodeURIComponent(GH_BRANCH)}&_t=${Date.now()}`;
  const resp = await fetch(url, {
    headers: ghApiHeaders(token),
    cache: "no-store",
  });
  if (resp.status === 401 || resp.status === 403) {
    throw new Error(`HTTP ${resp.status} — token invalid or needs Contents: Read and write`);
  }
  if (!resp.ok) {
    throw new Error(`GitHub GET ${path} failed (HTTP ${resp.status})`);
  }
  const data = await resp.json();
  const parsed = JSON.parse(base64ToUtf8(data.content));
  return { sha: data.sha, items: parsed };
}

async function ghWriteJsonContent(path, sha, items, message, token) {
  const url = `https://api.github.com/repos/${GH_OWNER}/${GH_REPO}/contents/${path}`;
  const serialized = `${JSON.stringify(items, null, 2)}\n`;
  const resp = await fetch(url, {
    method: "PUT",
    headers: ghApiHeaders(token),
    body: JSON.stringify({
      message,
      content: utf8ToBase64(serialized),
      sha,
      branch: GH_BRANCH,
    }),
  });
  if (resp.status === 401 || resp.status === 403) {
    throw new Error(`HTTP ${resp.status} — token needs Contents: Read and write permission`);
  }
  if (!resp.ok) {
    const bodyText = await resp.text().catch(() => "");
    throw new Error(`GitHub PUT ${path} failed (HTTP ${resp.status})${bodyText ? `: ${bodyText.slice(0, 120)}` : ""}`);
  }
  return resp.json();
}

async function ghMutateJsonFile(path, mutatorFn, message, token) {
  for (let attempt = 0; attempt < 2; attempt++) {
    const { sha, items } = await ghReadJsonContent(path, token);
    const res = mutatorFn(items);
    if (!res || !res.changed) return res?.meta ?? null;
    try {
      await ghWriteJsonContent(path, sha, res.items, message, token);
      return res.meta ?? null;
    } catch (err) {
      if (attempt === 0 && String(err?.message || "").includes("HTTP 409")) {
        continue;
      }
      state.ghSyncHadError = true;
      throw err;
    }
  }
  return null;
}

async function triggerGitHubScrapeDispatch() {
  const token = getGhPat();
  if (!token) {
    const profileDlg = document.getElementById("profile-dialog");
    const syncDetails = document.getElementById("github-sync-details");
    const statusEl = document.getElementById("profile-io-status");
    if (statusEl) {
      statusEl.textContent = "Add your GitHub Sync Token under Advanced: GitHub Direct Sync for one-click Refresh Now.";
    }
    renderProfileModal();
    if (syncDetails) syncDetails.open = true;
    if (profileDlg && !profileDlg.open) profileDlg.showModal();
    setTimeout(() => document.getElementById("gh-pat-input")?.focus(), 25);
    return;
  }

  const btn = document.getElementById("static-scrape-link");
  const prevHtml = btn ? btn.innerHTML : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = SCRAPE_RUNNING_HTML;
  }

  try {
    const url = `https://api.github.com/repos/${GH_OWNER}/${GH_REPO}/actions/workflows/${GH_WORKFLOW_FILE}/dispatches`;
    const resp = await fetch(url, {
      method: "POST",
      headers: ghApiHeaders(token),
      body: JSON.stringify({ ref: GH_BRANCH }),
    });
    if (resp.status === 401 || resp.status === 403) {
      showToast(
        `GitHub rejected token (HTTP ${resp.status}) — verify Actions: Read and write permission.`,
        "error",
        7000
      );
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = prevHtml || SCRAPE_BTN_HTML;
      }
      return;
    }
    if (!resp.ok) {
      const txt = await resp.text().catch(() => "");
      showToast(`Scrape trigger failed (HTTP ${resp.status})${txt ? `: ${txt.slice(0, 100)}` : ""}`, "error", 6500);
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = prevHtml || SCRAPE_BTN_HTML;
      }
      return;
    }

    showToast("Scrape triggered — updates in ~5-10 min", "success", 6000);
    setTimeout(() => {
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = prevHtml || SCRAPE_BTN_HTML;
      }
    }, 4500);
  } catch (err) {
    showToast(`Could not reach GitHub Actions: ${err.message}`, "error", 6500);
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = prevHtml || SCRAPE_BTN_HTML;
    }
  }
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text == null ? "" : String(text);
  return div.innerHTML;
}

function formatInr(amount) {
  return `₹${Math.round(Number(amount)).toLocaleString("en-IN")}`;
}

function formatLocal(amount, currency) {
  const sym = CURRENCY_SYMBOLS[currency] || `${currency} `;
  const val = Number(amount);
  const s = Number.isInteger(val) ? val.toLocaleString("en-US") : val.toFixed(2).replace(/\.00$/, "");
  return `${sym}${s}`;
}

function formatCombinedPrice(item) {
  if (!item) return "";
  const inr = formatInr(item.price_inr);
  if (item.currency === "INR") return inr;
  return `${inr} (${formatLocal(item.price_local, item.currency)})`;
}

function categoryClass(category) {
  const c = (category || "").toLowerCase();
  if (c.includes("sony")) return "cat-sony";
  if (c.includes("popular third-party") || c.includes("aaa")) return "cat-aaa";
  if (c.includes("collection") || c.includes("bundle")) return "cat-bundle";
  return "cat-third";
}

function renderPricePill(item, extraClass = "", options = {}) {
  if (!item) {
    if (options.pendingScrape) {
      return `<span class="pending-scrape-badge" aria-label="Pending first scrape">Pending Scrape</span>`;
    }
    return `<span class="oos-badge" aria-label="Out of stock or not scraped"><span aria-hidden="true">—</span> OOS / N/A</span>`;
  }
  const combined = formatCombinedPrice(item);
  const storeBadge = item.stock_detail && item.stock_detail.includes("In Store") ? " · Store" : "";
  const staleTag = item.stale ? " · Cached" : "";
  const regionBadge =
    options.showRegion && item.region
      ? `<span class="region-mini-pill">${escapeHtml(item.region)}</span> `
      : "";
  const condUpper = String(item.condition || "used").toUpperCase();
  const condBadge = options.showCondition
    ? `<span class="cond-mini-pill ${condUpper === "NEW" ? "new" : "used"}">${escapeHtml(condUpper)}</span> `
    : "";
  const titleHint = `${item.title} — ${item.store} [${item.region}] (${condUpper}, ${formatCleanInStockDetail(item.stock_detail)})${item.stale ? " [Carried forward cached listing]" : ""}`;
  return `
    <a class="price-pill ${extraClass}"
       href="${escapeHtml(item.url)}"
       target="_blank"
       rel="noopener noreferrer"
       title="${escapeHtml(titleHint)}">
      <span class="price-pill-amount">${escapeHtml(combined)}</span>
      <span class="price-pill-store">${regionBadge}${condBadge}${escapeHtml(item.store)}${escapeHtml(storeBadge)}${escapeHtml(staleTag)}</span>
    </a>
  `;
}

function renderAtlCell(atl, row = null) {
  if (!atl) {
    return `<span class="oos-badge">—</span>`;
  }
  const combined = formatCombinedPrice(atl);
  const idx = row ? state.searchIndexById.get(row.game.id) : null;
  let atlTag = "ATL";
  if (idx && idx.atlDeltaPct != null && (state.nearAtlOnly || idx.isNearAtl)) {
    atlTag = idx.atlDeltaPct <= 0 ? "At ATL (0%)" : `+${idx.atlDeltaPct}% vs ATL`;
  }
  return `
    <a class="price-pill"
       href="${escapeHtml(atl.url)}"
       target="_blank"
       rel="noopener noreferrer"
       title="${escapeHtml(`All-time low at ${atl.store} (${atl.condition})`)}">
      <span class="price-pill-amount">${escapeHtml(combined)}</span>
      <span class="price-pill-store">${escapeHtml(atl.store)} · ${escapeHtml(atlTag)}</span>
    </a>
  `;
}

async function apiJson(url, options = {}) {
  const resp = await fetch(url, options);
  if (!resp.ok) {
    const errText = await resp.text();
    throw new Error(errText || `HTTP ${resp.status}`);
  }
  return resp.json();
}

function isLocalEnvironment() {
  if (window.location.search.includes("mode=static")) return false;
  if (window.location.protocol === "file:") return false;
  return window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost";
}

function stripOuterBalancedParens(text) {
  let s = String(text || "").trim();
  while (s.startsWith("(") && s.endsWith(")")) {
    const inner = s.slice(1, -1).trim();
    let depth = 0;
    let balanced = true;
    for (let i = 0; i < inner.length; i += 1) {
      if (inner[i] === "(") depth += 1;
      else if (inner[i] === ")") {
        depth -= 1;
        if (depth < 0) {
          balanced = false;
          break;
        }
      }
    }
    if (!balanced || depth !== 0) break;
    s = inner;
  }
  return s;
}

function formatCleanInStockDetail(detail) {
  const raw = String(detail || "").trim();
  if (!raw || /^in\s+stock$/i.test(raw)) return "Available";
  if (/^in\s+stock\s*\(\s*schema\s*\)$/i.test(raw) || /^\(?\s*schema\s*\)?$/i.test(raw)) {
    return "Available";
  }
  if (/^in\s+store\b/i.test(raw)) return raw;
  const qtyCountMatch = raw.match(/^(\d+)\s+in\s+stock\b(.*)$/i);
  if (qtyCountMatch) {
    const tail = qtyCountMatch[2] ? qtyCountMatch[2].trim() : "";
    return tail ? `${qtyCountMatch[1]} units ${tail}` : `${qtyCountMatch[1]} units`;
  }
  const parenQty = raw.match(/^in\s+stock\s*\((.+)\)$/i);
  if (parenQty) {
    const inner = stripOuterBalancedParens(parenQty[1]);
    return /^schema$/i.test(inner) ? "Available" : inner || "Available";
  }
  const onlineMatch = raw.match(/^in\s+stock\s+(online\b.*)$/i);
  if (onlineMatch) {
    return onlineMatch[1].trim();
  }
  const stripped = stripOuterBalancedParens(
    raw
      .replace(/^in\s+stock[:\s-]*/i, "")
      .replace(/\(?\bschema\b\)?/gi, "")
      .trim()
  );
  return stripped || "Available";
}

function renderSnapshotTimestampPill(updatedAt, isStatic = state.staticMode) {
  const pill = document.getElementById("snapshot-pill");
  if (!pill) return;
  if (!updatedAt) {
    pill.hidden = isStatic;
    if (!isStatic) {
      pill.textContent = "Last refreshed at: Not scraped yet";
      pill.title = "Run Refresh Now to capture local store prices";
    }
    return;
  }
  let formatted = updatedAt;
  try {
    const dt = new Date(updatedAt);
    if (!Number.isNaN(dt.getTime())) {
      formatted = dt.toLocaleString("en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
      });
    }
  } catch {
    // keep raw timestamp
  }
  pill.hidden = false;
  pill.textContent = `Last refreshed at: ${formatted}`;
  pill.title = isStatic
    ? `Static snapshot synced from GitHub Actions (${updatedAt})`
    : `Latest local refresh timestamp (${updatedAt})`;
}

function applyStaticModeUI(updatedAt) {
  state.staticMode = true;
  state.snapshotUpdatedAt = updatedAt;

  // Hide local-only server actions cleanly; show desktop-only GitHub Actions Scrape Now link
  document.getElementById("scrape-all-btn").hidden = true;
  document.getElementById("stop-scrape-btn").hidden = true;
  document.getElementById("quit-app-btn").hidden = true;
  document.getElementById("manage-list-btn").hidden = true;
  document.getElementById("detail-rescrape-btn").hidden = true;
  document.getElementById("refresh-insights-btn").hidden = true;
  document.getElementById("store-health-strip").hidden = true;
  const staticScrapeLink = document.getElementById("static-scrape-link");
  if (staticScrapeLink) staticScrapeLink.hidden = false;

  const qInput = document.getElementById("quick-search-input");
  const qBtn = document.getElementById("quick-search-btn");
  qInput.placeholder = "Search PS4/PS5 games & owned collection…";
  qBtn.innerHTML = SEARCH_BTN_HTML;

  renderSnapshotTimestampPill(updatedAt, true);
}

function pickBestOffer(offers, region = null, condition = null, platform = null) {
  const filtered = (offers || []).filter(
    (it) =>
      it.in_stock &&
      (region === null || it.region === region) &&
      (condition === null || it.condition === condition) &&
      (platform === null || it.platform === platform)
  );
  if (!filtered.length) return null;
  filtered.sort((a, b) => a.price_inr - b.price_inr);
  return filtered[0];
}

function computeDynamicInsights(rows) {
  const byId = Object.fromEntries(rows.map((r) => [r.game.id, r]));
  const cards = [];

  // 1. Bundle vs. Separate Comparison
  for (const grp of BUNDLE_COMPARISON_GROUPS) {
    const bundleRow = byId[grp.bundleId];
    if (!bundleRow || !bundleRow.best_overall_any) continue;
    const memberRows = grp.memberIds.map((id) => byId[id]);
    if (!memberRows.length || memberRows.some((m) => !m || !m.best_overall_any)) continue;

    const bundleOffer = bundleRow.best_overall_any;
    const bundlePrice = Number(bundleOffer.price_inr);
    const indivSum = memberRows.reduce((s, m) => s + Number(m.best_overall_any.price_inr), 0);

    if (bundlePrice + 50 < indivSum) {
      const savings = Math.round(indivSum - bundlePrice);
      cards.push({
        id: `bundle-vs-sep-${grp.id}`,
        type: "bundle_vs_separate",
        badge: `Bundle Saves ₹${savings.toLocaleString("en-IN")}`,
        priority: 102 + Math.min(Math.floor(savings / 200), 15),
        title: `${bundleRow.game.title} Beats Buying Separately`,
        summary: `Bundle at ${bundleOffer.store} [${bundleOffer.region}] is ${formatCombinedPrice(bundleOffer)} vs ₹${Math.round(indivSum).toLocaleString("en-IN")} combined for separate discs — saves ₹${savings.toLocaleString("en-IN")}.`,
        links: [{ label: `Bundle: ${bundleOffer.store} (${formatInr(bundleOffer.price_inr)})`, url: bundleOffer.url, store: bundleOffer.store }],
      });
    } else if (indivSum + 50 < bundlePrice) {
      const savings = Math.round(bundlePrice - indivSum);
      cards.push({
        id: `bundle-vs-sep-${grp.id}`,
        type: "bundle_vs_separate",
        badge: `Separate Discs Save ₹${savings.toLocaleString("en-IN")}`,
        priority: 98 + Math.min(Math.floor(savings / 200), 15),
        title: `Separate Discs Beat ${bundleRow.game.title}`,
        summary: `Buying separate discs totals ₹${Math.round(indivSum).toLocaleString("en-IN")} vs ${formatCombinedPrice(bundleOffer)} for the bundle at ${bundleOffer.store} [${bundleOffer.region}] — separate saves ₹${savings.toLocaleString("en-IN")}.`,
        links: memberRows.map((m) => ({
          label: `${m.game.title} (${formatInr(m.best_overall_any.price_inr)})`,
          url: m.best_overall_any.url,
          store: m.best_overall_any.store,
        })),
      });
    }
  }

  for (const row of rows) {
    const g = row.game;
    const bestIn = row.best_india || row.best_in_used;
    const bestUk = row.best_uk_any || row.best_uk_used;
    const bestOverall = row.best_overall_any;

    // 2. Cheaper in India than UK
    if (bestIn && bestUk && Number(bestIn.price_inr) < Number(bestUk.price_inr)) {
      const savings = Math.round(Number(bestUk.price_inr) - Number(bestIn.price_inr));
      const pct = Math.round(((Number(bestUk.price_inr) - Number(bestIn.price_inr)) / Number(bestUk.price_inr)) * 100);
      cards.push({
        id: `cheaper-in-india-${g.id}`,
        type: "cheaper_in_india",
        badge: `Cheaper in IN · Save ₹${savings.toLocaleString("en-IN")}`,
        priority: 95 + Math.min(Math.floor(pct / 5), 15),
        title: `${g.title} (${g.platform}) — Cheaper in India than UK`,
        summary: `${bestIn.store} (${String(bestIn.condition || "used").toUpperCase()}) is ${formatInr(bestIn.price_inr)} vs UK best ${formatCombinedPrice(bestUk)} at ${bestUk.store} — ${pct}% cheaper locally!`,
        links: [
          { label: `India: ${bestIn.store} (${formatInr(bestIn.price_inr)})`, url: bestIn.url, store: bestIn.store },
          { label: `UK: ${bestUk.store} (${formatLocal(bestUk.price_local, bestUk.currency)})`, url: bestUk.url, store: bestUk.store },
        ],
      });
    }

    // 3. Target Hit (BUY)
    const targetPrice = getEffectiveTargetPrice(g);
    if (targetPrice != null && bestIn && Number(bestIn.price_inr) <= targetPrice) {
      cards.push({
        id: `target-hit-${g.id}`,
        type: "target_hit",
        badge: `BUY Target Hit · ≤ ${formatInr(targetPrice)}`,
        priority: 105,
        title: `${g.title} (${g.platform}) Hit Target — ${formatInr(bestIn.price_inr)}`,
        summary: `Available at ${bestIn.store} (${String(bestIn.condition || "used").toUpperCase()}) for ${formatInr(bestIn.price_inr)}, at or below your ${formatInr(targetPrice)} target.`,
        links: [{ label: `Buy at ${bestIn.store} (${formatInr(bestIn.price_inr)})`, url: bestIn.url, store: bestIn.store }],
      });
    }

    // 4. Near / At All-Time Low
    if (bestOverall && row.all_time_low && Number(row.all_time_low.price_inr) > 0) {
      const atlVal = Number(row.all_time_low.price_inr);
      if (bestOverall.price_inr <= atlVal + 1) {
        cards.push({
          id: `atl-${g.id}`,
          type: "all_time_low",
          badge: "All-Time Low · 0% vs ATL",
          priority: 78 + ((g.tags || []).includes("rare") ? 8 : 0),
          title: `${g.title} (${g.platform}) at All-Time Low — ${formatInr(bestOverall.price_inr)}`,
          summary: `Matches All-Time Low (+0% vs ATL) at ${bestOverall.store} [${bestOverall.region}] (${formatCombinedPrice(bestOverall)}).`,
          links: [{ label: `${bestOverall.store} (${formatInr(bestOverall.price_inr)})`, url: bestOverall.url, store: bestOverall.store }],
        });
      } else if (bestIn && bestIn.price_inr <= atlVal * 1.1) {
        const inPct = Math.max(0, Math.round(((bestIn.price_inr - atlVal) / atlVal) * 100));
        cards.push({
          id: `atl-${g.id}`,
          type: "all_time_low",
          badge: `Near ATL · +${inPct}% vs ATL`,
          priority: 72 + ((g.tags || []).includes("rare") ? 8 : 0),
          title: `${g.title} (${g.platform}) Within ${inPct}% of ATL — ${formatInr(bestIn.price_inr)}`,
          summary: `Best India price ${formatInr(bestIn.price_inr)} (${bestIn.store}) is only +${inPct}% above its ${formatInr(atlVal)} All-Time Low.`,
          links: [{ label: `${bestIn.store} (${formatInr(bestIn.price_inr)})`, url: bestIn.url, store: bestIn.store }],
        });
      }
    }

    // 5. Rare Discs In Stock (India first, then UK / IE / SG)
    if ((g.tags || []).includes("rare")) {
      const rarePick = bestIn || bestOverall;
      if (rarePick) {
        const isIn = rarePick.region === "IN";
        cards.push({
          id: `rare-${g.id}`,
          type: "rare_in_stock",
          badge: isIn ? "Rare Disc In Stock (IN)" : `Rare Disc In Stock (${rarePick.region})`,
          priority: isIn ? 90 : 80,
          title: `${g.title} (${g.platform}) Available — ${formatCombinedPrice(rarePick)}`,
          summary: `Hard-to-find disc is in stock at ${rarePick.store} [${rarePick.region}] (${String(rarePick.condition || "used").toUpperCase()}, ${formatCleanInStockDetail(rarePick.stock_detail)}).`,
          links: [{ label: `Grab at ${rarePick.store} (${formatCombinedPrice(rarePick)})`, url: rarePick.url, store: rarePick.store }],
        });
      }
    }
  }

  const byType = new Map();
  for (const c of cards) {
    if (!byType.has(c.type)) byType.set(c.type, []);
    byType.get(c.type).push(c);
  }
  const quotas = {
    target_hit: 10,
    bundle_vs_separate: 10,
    cheaper_in_india: 12,
    rare_in_stock: 10,
    all_time_low: 10,
  };
  const selected = [];
  for (const [ctype, arr] of byType.entries()) {
    arr.sort((a, b) => b.priority - a.priority || a.title.localeCompare(b.title));
    selected.push(...arr.slice(0, quotas[ctype] || 10));
  }
  selected.sort((a, b) => b.priority - a.priority || a.title.localeCompare(b.title));
  return selected.slice(0, 48);
}

const SNAPSHOT_IDB_NAME = "discvault_cache_db";
const SNAPSHOT_IDB_STORE = "snapshots";
const SNAPSHOT_IDB_KEY = "prices_v1";
const HISTORY_IDB_KEY = "history_v1";

function openSnapshotCacheDb() {
  return new Promise((resolve) => {
    if (typeof indexedDB === "undefined") {
      resolve(null);
      return;
    }
    try {
      const req = indexedDB.open(SNAPSHOT_IDB_NAME, 1);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(SNAPSHOT_IDB_STORE)) {
          db.createObjectStore(SNAPSHOT_IDB_STORE);
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

async function idbGetRecord(key) {
  const db = await openSnapshotCacheDb();
  if (!db) return null;
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(SNAPSHOT_IDB_STORE, "readonly");
      const req = tx.objectStore(SNAPSHOT_IDB_STORE).get(key);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

async function idbSetRecord(key, record) {
  const db = await openSnapshotCacheDb();
  if (!db) return;
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(SNAPSHOT_IDB_STORE, "readwrite");
      tx.objectStore(SNAPSHOT_IDB_STORE).put(record, key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

async function idbGetSnapshot() {
  return idbGetRecord(SNAPSHOT_IDB_KEY);
}

async function idbSetSnapshot(record) {
  return idbSetRecord(SNAPSHOT_IDB_KEY, record);
}

function isMumbaiBranch(branchName) {
  return MUMBAI_BRANCH_RE.test(String(branchName || ""));
}

function getOfferBranches(offer) {
  if (!offer) return [];
  if (Array.isArray(offer.branches) && offer.branches.length) {
    return offer.branches.map((b) => String(b || "").trim()).filter(Boolean);
  }
  const detail = String(offer.stock_detail || "");
  const m = detail.match(/^In Store\s*\([^:]+:\s*(.+)\)$/i);
  if (!m) return [];
  return m[1].split(",").map((s) => s.trim()).filter(Boolean);
}

function getMumbaiBranchesForOffer(offer) {
  if (!offer || !offer.in_stock || offer.store_id !== "cex_in") return [];
  return getOfferBranches(offer).filter((b) => isMumbaiBranch(b));
}

function getRowMumbaiBranches(row, enabledSet = null) {
  const offers =
    (row && Array.isArray(row.in_stock_offers) && row.in_stock_offers.length
      ? row.in_stock_offers
      : state.staticOffersById[row?.game?.id]?.in_stock) || [];
  const seen = new Set();
  for (const off of offers) {
    if (!off || off.store_id !== "cex_in" || !off.in_stock) continue;
    if (enabledSet && !offerAllowedByPrefs(off, enabledSet)) continue;
    for (const b of getMumbaiBranchesForOffer(off)) {
      seen.add(b);
    }
  }
  return [...seen];
}

function applyStaticSnapshotPayload(snapshot) {
  syncSnapshotTimestamp(snapshot.updated_at);
  applyStaticModeUI(snapshot.updated_at);
  if (snapshot.fx_rates || snapshot.fx) {
    const mergedFx = { ...(snapshot.fx_rates || {}) };
    if (snapshot.fx) {
      if (snapshot.fx.GBP_INR != null) mergedFx.GBP = Number(snapshot.fx.GBP_INR);
      if (snapshot.fx.EUR_INR != null) mergedFx.EUR = Number(snapshot.fx.EUR_INR);
      if (snapshot.fx.SGD_INR != null) mergedFx.SGD = Number(snapshot.fx.SGD_INR);
    }
    state.fxRates = mergedFx;
    renderFxBadge();
  }
  if (Array.isArray(snapshot.store_prefs) && snapshot.store_prefs.length) {
    state.storePrefs = snapshot.store_prefs;
  }

  const offersMap = {};
  const rows = (snapshot.games || []).map((g) => {
    const allOffers = g.offers || [];
    const inStockOffers = g.in_stock_offers || allOffers.filter((o) => o.in_stock);
    const outOfStockOffers = g.out_of_stock_offers || allOffers.filter((o) => !o.in_stock);
    offersMap[g.id] = { in_stock: inStockOffers, out_of_stock: outOfStockOffers };

    const bestInAny = pickBestOffer(inStockOffers, "IN") || g.best_india || null;
    const bestInUsed = pickBestOffer(inStockOffers, "IN", "used") || (bestInAny && bestInAny.condition === "used" ? bestInAny : null);
    const bestUkAny = pickBestOffer(inStockOffers, "UK") || g.best_uk || null;
    const bestIeAny = pickBestOffer(inStockOffers, "IE") || g.best_ie || null;
    const bestSgAny = pickBestOffer(inStockOffers, "SG") || g.best_sg || null;
    const bestOverallUsed = pickBestOffer(inStockOffers, null, "used");
    const bestNew = pickBestOffer(inStockOffers, "IN", "new") || pickBestOffer(inStockOffers, null, "new");
    const bestOverallAny = pickBestOffer(inStockOffers) || g.cheapest_overall || null;

    const sanitizeStaticCover = (url) => {
      if (!url) return null;
      if (
        url.startsWith("https://dacby-database.web.app/") ||
        url.startsWith("https://uk.static.webuy.com/") ||
        url.startsWith("https://in.static.webuy.com/")
      ) {
        return null;
      }
      return url;
    };

    return {
      game: {
        id: g.id,
        title: g.title,
        platform: g.platform,
        category: g.category,
        presets: Array.isArray(g.presets) ? g.presets : [g.category],
        in_personal_wishlist: g.in_personal_wishlist !== false,
        relevance_tier: Number.isFinite(Number(g.relevance_tier)) ? Number(g.relevance_tier) : 10,
        tags: Array.isArray(g.tags) ? g.tags : (g.is_rare ? ["rare"] : []),
        cover_url: sanitizeStaticCover(g.cover_url),
        year: g.year || null,
        search_query: g.search_query || null,
        ps5_upgrade: g.ps5_upgrade || "",
        ps5_upgrade_price_inr: g.ps5_upgrade_price_inr != null ? Number(g.ps5_upgrade_price_inr) : null,
        ps5_upgrade_note: g.ps5_upgrade_note || "",
        ps5_perf: g.ps5_perf || "",
        ps5_features: Array.isArray(g.ps5_features) ? g.ps5_features : [],
        psn_in_url: g.psn_in_url || "",
        psn_concept_id: g.psn_concept_id || "",
        steam_url: g.steam_url || "",
        steam_appid: g.steam_appid != null ? Number(g.steam_appid) : null,
        target_price_inr: g.target_price_inr != null ? Number(g.target_price_inr) : null,
        priority_rank: g.priority_rank != null ? Number(g.priority_rank) : null,
        hltb_main_hrs: g.hltb_main_hrs != null ? Number(g.hltb_main_hrs) : null,
        hltb_extra_hrs: g.hltb_extra_hrs != null ? Number(g.hltb_extra_hrs) : null,
        developer: g.developer || "",
        title_id: g.title_id || "",
        offline_status: g.offline_status || "",
        offline_note: g.offline_note || "",
      },
      best_india: bestInAny,
      best_in_used: bestInUsed,
      best_used_in: bestInUsed,
      best_uk_used: bestUkAny,
      best_uk_any: bestUkAny,
      best_ie_any: bestIeAny,
      best_sg_used: bestSgAny,
      best_sg_any: bestSgAny,
      best_overall_used: bestOverallUsed,
      best_new: bestNew,
      best_overall_any: bestOverallAny,
      all_time_low: g.all_time_low,
      digital_psn_in: g.digital_psn_in || null,
      in_stock_offers: inStockOffers,
      out_of_stock_offers: outOfStockOffers,
      in_stock_count: inStockOffers.length,
      oos_count: outOfStockOffers.length,
      total_listings: inStockOffers.length + outOfStockOffers.length,
      last_scraped: snapshot.updated_at,
      has_new_deal: Boolean(bestNew && (!bestInAny || bestNew.price_inr <= bestInAny.price_inr + 100)),
    };
  });

  for (const p of snapshot.purchased || []) {
    if (p && p.id && Array.isArray(p.offers) && p.offers.length) {
      offersMap[p.id] = {
        in_stock: p.offers.filter((o) => o.in_stock),
        out_of_stock: p.offers.filter((o) => !o.in_stock),
      };
    }
  }

  const sanitizePurchasedCover = (url) => {
    if (!url) return null;
    if (
      url.startsWith("https://dacby-database.web.app/") ||
      url.startsWith("https://uk.static.webuy.com/") ||
      url.startsWith("https://in.static.webuy.com/") ||
      url.includes("qisahn-logo") ||
      url.includes("hgworld.in")
    ) {
      return null;
    }
    return url;
  };

  state.staticOffersById = offersMap;
  state.rawSnapshotGames = snapshot.games || [];
  state.baseWishlistRows = rows;
  state.serverPurchased = sanitizePurchasedList(
    (snapshot.purchased || []).map((p) => (p && p.cover_url ? { ...p, cover_url: sanitizePurchasedCover(p.cover_url) } : p))
  );
  state.baseInsights = [];

  const rawgEl = document.getElementById("rawg-attribution");
  if (rawgEl) rawgEl.hidden = !Boolean(snapshot.rawg_attribution);

  recomputeAndRenderViews();
}

async function fetchNetworkSnapshot() {
  const cacheBust = `?t=${Date.now()}`;
  const isLocalHost = window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost";
  const urls = isLocalHost
    ? [`./prices.json${cacheBust}`, `../public/prices.json${cacheBust}`, `${GITHUB_SNAPSHOT_URL}${cacheBust}`]
    : [`${GITHUB_SNAPSHOT_URL}${cacheBust}`, `./prices.json${cacheBust}`, `../public/prices.json${cacheBust}`];
  let lastErr = null;
  for (const u of urls) {
    try {
      const resp = await fetch(u, { cache: "no-store" });
      if (resp.ok) {
        const etag = resp.headers.get("etag") || null;
        const snapshot = await resp.json();
        return { snapshot, etag };
      }
    } catch (err) {
      lastErr = err;
    }
  }
  throw lastErr || new Error("Could not load public/prices.json snapshot");
}

async function fetchStaticSnapshot() {
  const cached = await idbGetSnapshot();
  const hasCache = Boolean(cached && cached.snapshot && Array.isArray(cached.snapshot.games));
  if (hasCache) {
    applyStaticSnapshotPayload(cached.snapshot);
    if (typeof navigator !== "undefined" && navigator.onLine === false) {
      return;
    }
    // Revalidate silently in background (stale-while-revalidate)
    fetchNetworkSnapshot()
      .then(async ({ snapshot, etag }) => {
        const sameStamp = snapshot.updated_at && snapshot.updated_at === cached.updated_at;
        const sameEtag = etag && cached.etag && etag === cached.etag;
        const sameLen =
          (snapshot.games || []).length === (cached.snapshot.games || []).length &&
          (snapshot.purchased || []).length === (cached.snapshot.purchased || []).length;
        if (!sameStamp || !sameEtag || !sameLen) {
          await idbSetSnapshot({ snapshot, updated_at: snapshot.updated_at || null, etag, cached_at: Date.now() });
          applyStaticSnapshotPayload(snapshot);
        }
      })
      .catch(() => {
        // Offline or network transient failure: cached snapshot stays live cleanly
      });
    return;
  }

  const { snapshot, etag } = await fetchNetworkSnapshot();
  await idbSetSnapshot({ snapshot, updated_at: snapshot.updated_at || null, etag, cached_at: Date.now() });
  applyStaticSnapshotPayload(snapshot);
}

function applyStoreFilterToRow(row, enabledSet) {
  const bucket = state.staticOffersById[row.game.id];
  const rawIn = Array.isArray(row.in_stock_offers)
    ? row.in_stock_offers
    : bucket
    ? bucket.in_stock || []
    : [];
  const rawOos = Array.isArray(row.out_of_stock_offers)
    ? row.out_of_stock_offers
    : bucket
    ? bucket.out_of_stock || []
    : [];

  if (!rawIn.length && !rawOos.length) {
    const bestIn = offerAllowedByPrefs(row.best_india || row.best_in_used, enabledSet)
      ? row.best_india || row.best_in_used
      : null;
    const bestUk = offerAllowedByPrefs(row.best_uk_any || row.best_uk_used, enabledSet)
      ? row.best_uk_any || row.best_uk_used
      : null;
    const bestIe = offerAllowedByPrefs(row.best_ie_any || row.best_ie_used, enabledSet)
      ? row.best_ie_any || row.best_ie_used
      : null;
    const bestSg = offerAllowedByPrefs(row.best_sg_any || row.best_sg_used, enabledSet)
      ? row.best_sg_any || row.best_sg_used
      : null;
    const candidates = [bestIn, bestUk, bestIe, bestSg, row.best_overall_any, row.best_new]
      .filter((x) => offerAllowedByPrefs(x, enabledSet))
      .sort((a, b) => Number(a.price_inr) - Number(b.price_inr));
    const bestAll = candidates[0] || null;
    const bestNew = offerAllowedByPrefs(row.best_new, enabledSet) ? row.best_new : null;
    return {
      ...row,
      best_india: bestIn,
      best_in_used: bestIn,
      best_uk_any: bestUk,
      best_ie_any: bestIe,
      best_sg_any: bestSg,
      best_overall_any: bestAll,
      best_new: bestNew,
    };
  }

  const filtIn = rawIn.filter((o) => offerAllowedByPrefs(o, enabledSet));
  const filtOos = rawOos.filter((o) => offerAllowedByPrefs(o, enabledSet));
  const bestIn = pickBestOffer(filtIn, "IN");
  const bestInUsed = pickBestOffer(filtIn, "IN", "used");
  const bestUk = pickBestOffer(filtIn, "UK");
  const bestIe = pickBestOffer(filtIn, "IE");
  const bestSg = pickBestOffer(filtIn, "SG");
  const bestAll = pickBestOffer(filtIn);
  const bestUsedAll = pickBestOffer(filtIn, null, "used");
  const bestNew = pickBestOffer(filtIn, "IN", "new") || pickBestOffer(filtIn, null, "new");

  return {
    ...row,
    best_india: bestIn,
    best_in_used: bestInUsed || bestIn,
    best_used_in: bestInUsed || bestIn,
    best_uk_used: bestUk,
    best_uk_any: bestUk,
    best_ie_any: bestIe,
    best_sg_used: bestSg,
    best_sg_any: bestSg,
    best_overall_used: bestUsedAll,
    best_overall_any: bestAll,
    best_new: bestNew,
    in_stock_count: filtIn.length,
    oos_count: filtOos.length,
    total_listings: rawIn.length + rawOos.length,
    has_new_deal: Boolean(bestNew && (!bestIn || bestNew.price_inr <= bestIn.price_inr + 100)),
  };
}

function recomputeAndRenderViews() {
  const cfg = state.userConfig || loadUserConfig();
  const enabledStores = getEnabledStoreSet();
  const purchasedList = getActivePurchasedList();
  const purchasedIds = new Set(purchasedList.map((p) => p.id));

  // If a previously repo-seeded owned item was moved back to wishlist temporarily in static mode
  // and does not already exist in baseWishlistRows, synthesize a clean wishlist row so it shows up.
  const baseById = new Map(state.baseWishlistRows.map((r) => [r.game.id, r]));
  const unownedRows = state.baseWishlistRows
    .filter((r) => !purchasedIds.has(r.game.id))
    .map((r) => applyStoreFilterToRow(r, enabledStores));

  if (state.staticMode) {
    for (const pid of cfg.unpurchasedSeedIds || []) {
      if (!purchasedIds.has(pid) && !baseById.has(pid)) {
        const seedItem = state.serverPurchased.find((p) => p.id === pid);
        if (seedItem) {
          unownedRows.push({
            game: {
              id: seedItem.id,
              title: seedItem.title,
              platform: seedItem.platform,
              category: seedItem.category || "Third-Party & Rare",
              presets: seedItem.presets || [seedItem.category || "Third-Party & Rare"],
              in_personal_wishlist: seedItem.in_personal_wishlist !== false,
              relevance_tier: seedItem.relevance_tier ?? 10,
              tags: seedItem.tags || [],
              cover_url: seedItem.cover_url || null,
              year: seedItem.year || null,
            },
            best_india: null,
            best_in_used: null,
            best_used_in: null,
            best_uk_used: null,
            best_uk_any: null,
            best_ie_any: null,
            best_sg_used: null,
            best_sg_any: null,
            best_overall_used: null,
            best_new: null,
            best_overall_any: null,
            all_time_low: null,
            in_stock_count: 0,
            oos_count: 0,
            total_listings: 0,
            last_scraped: null,
            has_new_deal: false,
          });
        }
      }
    }
  }

  state.allUnownedWishlistRows = unownedRows;
  const visibleRows = unownedRows.filter((r) => matchesActivePreset(r.game));

  state.wishlistRows = visibleRows;
  state.purchased = purchasedList;
  buildSearchAndFilterIndexes(unownedRows, purchasedList);

  state.insights = computeDynamicInsights(visibleRows);

  renderProfileHeaderChip();
  renderPresetPillsBar();
  renderTagFilterControls();
  renderAllTables();
  state.insightsDirty = true;
  document.getElementById("badge-insights").textContent = String(state.insights.length);
  if (state.activeTab === "insights") {
    renderInsights();
  }
  renderPurchasedTable();
  if (document.getElementById("profile-dialog")?.open) {
    renderProfileModal();
  }
  if (document.getElementById("personal-wishlist-dialog")?.open) {
    renderPersonalWishlistModal();
  }
  if (document.getElementById("wishlist-manager-dialog")?.open) {
    renderWishlistManagerRows();
  }
}

async function loadHealth() {
  try {
    const data = await apiJson("/api/health");
    if (data.fx_rates) {
      state.fxRates = data.fx_rates;
      renderFxBadge();
    }
    if (Array.isArray(data.store_prefs) && data.store_prefs.length) {
      state.storePrefs = data.store_prefs;
    }
    renderStoreHealth(data.store_health || [], data.stores || {});
    return true;
  } catch (err) {
    console.warn("Local API unavailable, switching to static snapshot mode:", err);
    return false;
  }
}

function renderFxBadge() {
  const gbp = Number(state.fxRates.GBP || 119.52).toFixed(2);
  const sgd = Number(state.fxRates.SGD || 72.0).toFixed(2);
  const eur = Number(state.fxRates.EUR || 99.87).toFixed(2);
  const text = `£1 ≈ ₹${gbp} · S$1 ≈ ₹${sgd} · €1 ≈ ₹${eur}`;
  const badge = document.getElementById("fx-badge");
  if (badge) {
    badge.textContent = text;
    badge.title = "Currency conversion rates applied across UK, Singapore & Ireland prices";
  }
  const profileBadge = document.getElementById("profile-fx-badge");
  if (profileBadge) profileBadge.textContent = text;
}

function renderStoreHealth(healthRows, storeMeta) {
  const strip = document.getElementById("store-health-strip");
  if (!strip) return;
  const byId = Object.fromEntries(healthRows.map((h) => [h.store_id, h]));
  const ids = Object.keys(storeMeta);
  strip.innerHTML = ids
    .map((id) => {
      const meta = storeMeta[id];
      const h = byId[id];
      const cls = h ? (h.last_status === "ok" || h.last_status === "empty" ? "ok" : h.last_status) : "";
      const icon = cls === "ok" ? "●" : cls === "blocked" ? "▲" : cls === "error" ? "✕" : "○";
      const tip = h ? `${meta.name}: ${h.last_message}` : `${meta.name}: Ready`;
      return `<span class="health-pill ${cls}" title="${escapeHtml(tip)}"><span aria-hidden="true">${icon}</span> ${escapeHtml(meta.name)}</span>`;
    })
    .join("");
}

async function loadWishlistAndInsights() {
  if (state.staticMode) {
    await fetchStaticSnapshot();
    return;
  }
  const [wishData, insightData, purchasedData] = await Promise.all([
    apiJson("/api/wishlist"),
    apiJson("/api/insights"),
    apiJson("/api/purchased").catch(() => ({ items: [] })),
  ]);
  if (wishData.fx_rates) {
    state.fxRates = wishData.fx_rates;
    renderFxBadge();
  }
  const rawgEl = document.getElementById("rawg-attribution");
  if (rawgEl) rawgEl.hidden = !Boolean(wishData.rawg_attribution);
  const staticScrapeLink = document.getElementById("static-scrape-link");
  if (staticScrapeLink) staticScrapeLink.hidden = true;
  const localScrapeBtn = document.getElementById("scrape-all-btn");
  if (localScrapeBtn) localScrapeBtn.hidden = false;

  if (Array.isArray(wishData.store_prefs) && wishData.store_prefs.length) {
    state.storePrefs = wishData.store_prefs;
  }
  state.baseWishlistRows = wishData.items || [];
  const offersMap = {};
  for (const row of state.baseWishlistRows) {
    if (row && row.game && row.game.id) {
      offersMap[row.game.id] = {
        in_stock: row.in_stock_offers || [],
        out_of_stock: row.out_of_stock_offers || [],
      };
    }
  }
  state.staticOffersById = offersMap;
  state.baseInsights = insightData.cards || [];
  state.serverPurchased = purchasedData.items || [];

  const newestLocalTs = (wishData.scrape_progress && wishData.scrape_progress.finished_at) ||
    state.baseWishlistRows.reduce((best, row) => {
      const ts = row.last_scraped || "";
      return ts > best ? ts : best;
    }, "");
  state.snapshotUpdatedAt = newestLocalTs || null;
  renderSnapshotTimestampPill(newestLocalTs || null, false);

  updateProgressUI(wishData.scrape_progress);
  recomputeAndRenderViews();
}

function getDisplayGenreTags(game) {
  return (game?.tags || []).filter((t) => t && t.toLowerCase() !== "rare");
}

function getAvailableGenreTags() {
  const present = new Set();
  const sourceList =
    state.activeTab === "purchased"
      ? state.purchased.map((p) => ({ game: p }))
      : [...state.allUnownedWishlistRows, ...state.purchased.map((p) => ({ game: p }))];
  for (const row of sourceList) {
    for (const t of getDisplayGenreTags(row.game)) {
      present.add(t);
    }
  }
  if (!present.size) return [...CANONICAL_GENRE_TAGS];
  return [...present].sort((a, b) => collator.compare(a, b));
}

function renderTagFilterControls() {
  const grid = document.getElementById("tag-filter-grid");
  const labelEl = document.getElementById("tag-filter-label");
  const btn = document.getElementById("tag-filter-btn");
  const tags = getAvailableGenreTags();
  const selectedSet = new Set(state.selectedTags);

  if (grid) {
    grid.innerHTML = tags
      .map((tag) => {
        const checked = selectedSet.has(tag) ? "checked" : "";
        return `
          <label class="tag-check-item">
            <input type="checkbox" class="tag-filter-cb" value="${escapeHtml(tag)}" ${checked}>
            <span>${escapeHtml(tag)}</span>
          </label>
        `;
      })
      .join("");
  }

  const activeCount = state.selectedTags.filter((t) => tags.includes(t) || state.allUnownedWishlistRows.length === 0).length;
  if (labelEl) {
    labelEl.textContent = activeCount > 0 ? `Tags (${activeCount})` : "Tags";
  }
  if (btn) {
    btn.classList.toggle("has-filters", activeCount > 0);
  }
}

function buildSearchAndFilterIndexes(unownedRows, purchasedList) {
  const rowIndex = new Map();
  const dedupeMap = new Map();

  const addDedupeEntry = (rec) => {
    const key = rec.normDedupe;
    if (!key) return;
    const arr = dedupeMap.get(key) || [];
    arr.push(rec);
    dedupeMap.set(key, arr);
  };

  for (const row of unownedRows) {
    const g = row.game;
    const genreTags = getDisplayGenreTags(g);
    const inBest = row.best_india || row.best_in_used || row.best_used_in;
    const bestUk = row.best_uk_any || row.best_uk_used;
    const atl = row.all_time_low;
    let isNearAtl = false;
    let atlDeltaPct = null;
    if (inBest && atl && Number(atl.price_inr) > 0) {
      const inP = Number(inBest.price_inr);
      const atlP = Number(atl.price_inr);
      if (Number.isFinite(inP) && Number.isFinite(atlP)) {
        isNearAtl = inP <= atlP * 1.1;
        atlDeltaPct = Math.round(((inP - atlP) / atlP) * 100);
      }
    }

    let cheaperInInfo = null;
    if (inBest && bestUk && Number(inBest.price_inr) > 0 && Number(inBest.price_inr) < Number(bestUk.price_inr)) {
      const diffInr = Math.round(Number(bestUk.price_inr) - Number(inBest.price_inr));
      cheaperInInfo = {
        diffInr,
        inPrice: formatInr(inBest.price_inr),
        ukPrice: formatCombinedPrice(bestUk),
        ukStore: bestUk.store,
      };
    }

    const targetPrice = getEffectiveTargetPrice(g);
    const targetHit = Boolean(inBest && targetPrice != null && Number(inBest.price_inr) <= targetPrice);
    const enabledSet = getEnabledStoreSet();
    const mumbaiBranches = getRowMumbaiBranches(row, enabledSet);

    const normKey = normalizeSearchKey(g.title);
    const normDedupe = normalizeTitleForDedupe(g.title);
    const searchHay = `${g.title} ${g.year || ""} ${g.platform} ${g.category} ${genreTags.join(" ")}`.toLowerCase();
    rowIndex.set(g.id, {
      tagSet: new Set(genreTags),
      isNearAtl,
      atlDeltaPct,
      cheaperInInfo,
      targetPrice,
      targetHit,
      mumbaiBranches,
      inBestInr: inBest ? Number(inBest.price_inr) : null,
      normKey,
      normDedupe,
      searchHay,
    });
    addDedupeEntry({
      id: g.id,
      title: g.title,
      platform: g.platform,
      source: "Wishlist / Catalog",
      normDedupe,
      normKey,
    });
  }

  for (const p of purchasedList) {
    const normKey = normalizeSearchKey(p.title);
    const normDedupe = normalizeTitleForDedupe(p.title);
    rowIndex.set(`pur:${p.id}`, {
      tagSet: new Set(getDisplayGenreTags(p)),
      normKey,
      normDedupe,
      searchHay: `${p.title} ${p.platform || "PS4"} ${p.notes || ""} ${(p.tags || []).join(" ")}`.toLowerCase(),
    });
    addDedupeEntry({
      id: p.id,
      title: p.title,
      platform: p.platform || "PS4",
      source: "Purchased",
      normDedupe,
      normKey,
    });
  }

  state.searchIndexById = rowIndex;
  state.dedupeIndex = dedupeMap;
}

function isNearAtlRow(row) {
  const cached = state.searchIndexById.get(row?.game?.id);
  if (cached) return cached.isNearAtl;
  const inBest = row?.best_india || row?.best_in_used || row?.best_used_in;
  const atl = row?.all_time_low;
  if (!inBest || !atl) return false;
  const inPrice = Number(inBest.price_inr);
  const atlPrice = Number(atl.price_inr);
  if (!Number.isFinite(inPrice) || !Number.isFinite(atlPrice) || atlPrice <= 0) return false;
  return inPrice <= atlPrice * 1.1;
}

function filterRow(row) {
  const idx = state.searchIndexById.get(row?.game?.id);
  if (state.quickFilterQuery && !(idx ? idx.searchHay.includes(state.quickFilterQuery) : row.game.title.toLowerCase().includes(state.quickFilterQuery))) {
    return false;
  }
  if (!state.selectedTags.length) return true;
  const gameTags = idx ? idx.tagSet : new Set(getDisplayGenreTags(row.game));
  return state.selectedTags.some((t) => gameTags.has(t));
}

function rowBestPriceInr(row) {
  if (row.best_overall_any) return Number(row.best_overall_any.price_inr);
  if (row.best_overall_used) return Number(row.best_overall_used.price_inr);
  return Infinity;
}

const CATEGORY_SORT_ORDER = {
  "Sony First-Party": 0,
  "Popular Third-Party (AAA)": 1,
  "Collections & Bundles": 2,
  "Third-Party & Rare": 3,
};

function rowDiscountScorePct(row) {
  let best = Number(row?.digital_psn_in?.discount_pct || 0);
  if (!Number.isFinite(best)) best = 0;
  const psnBase = Number(row?.digital_psn_in?.base_price_inr || 0);
  const inBest = row?.best_india || row?.best_in_used;
  if (psnBase > 0 && inBest && Number(inBest.price_inr) > 0 && Number(inBest.price_inr) < psnBase) {
    const discVsMsrp = ((psnBase - Number(inBest.price_inr)) / psnBase) * 100;
    if (discVsMsrp > best) best = discVsMsrp;
  }
  return best;
}

function sortWishlistRows(rows) {
  const mode = (state.userConfig && state.userConfig.sortBy) || "relevance";
  return [...rows].sort((a, b) => {
    if (mode === "alpha") {
      return collator.compare(a.game.title, b.game.title);
    }

    const aHas = a.in_stock_count > 0 ? 0 : 1;
    const bHas = b.in_stock_count > 0 ? 0 : 1;
    const ap = rowBestPriceInr(a);
    const bp = rowBestPriceInr(b);

    if (mode === "price_asc") {
      if (aHas !== bHas) return aHas - bHas;
      if (ap !== bp) return ap - bp;
      return collator.compare(a.game.title, b.game.title);
    }

    if (mode === "price_desc") {
      if (aHas !== bHas) return aHas - bHas;
      const apDesc = Number.isFinite(ap) ? ap : -1;
      const bpDesc = Number.isFinite(bp) ? bp : -1;
      if (apDesc !== bpDesc) return bpDesc - apDesc;
      return collator.compare(a.game.title, b.game.title);
    }

    if (mode === "discount_desc") {
      const ad = rowDiscountScorePct(a);
      const bd = rowDiscountScorePct(b);
      if (ad !== bd) return bd - ad;
      if (aHas !== bHas) return aHas - bHas;
      if (ap !== bp) return ap - bp;
      return collator.compare(a.game.title, b.game.title);
    }

    // Default ("relevance"): Pinned Priority -> Category -> Year (newest first) -> relevance_tier -> A-Z
    const aPrio =
      a.game.priority_rank != null && Number(a.game.priority_rank) > 0 ? Number(a.game.priority_rank) : Infinity;
    const bPrio =
      b.game.priority_rank != null && Number(b.game.priority_rank) > 0 ? Number(b.game.priority_rank) : Infinity;
    if (aPrio !== bPrio) return aPrio - bPrio;

    const aCat = Object.hasOwn(CATEGORY_SORT_ORDER, a.game.category) ? CATEGORY_SORT_ORDER[a.game.category] : 4;
    const bCat = Object.hasOwn(CATEGORY_SORT_ORDER, b.game.category) ? CATEGORY_SORT_ORDER[b.game.category] : 4;
    if (aCat !== bCat) return aCat - bCat;

    const aYear = Number.isFinite(Number(a.game.year)) ? Number(a.game.year) : 0;
    const bYear = Number.isFinite(Number(b.game.year)) ? Number(b.game.year) : 0;
    if (aYear !== bYear) return bYear - aYear;

    const aTier = Number.isFinite(Number(a.game.relevance_tier)) ? Number(a.game.relevance_tier) : 10;
    const bTier = Number.isFinite(Number(b.game.relevance_tier)) ? Number(b.game.relevance_tier) : 10;
    if (aTier !== bTier) return aTier - bTier;
    return collator.compare(a.game.title, b.game.title);
  });
}

function buildThumbHtml(game) {
  if (game.cover_url) {
    return `
      <div class="game-thumb-box">
        <img class="game-thumb"
             src="${escapeHtml(game.cover_url)}"
             width="40"
             height="50"
             loading="lazy"
             decoding="async"
             referrerpolicy="no-referrer"
             alt=""
             onerror="this.replaceWith(Object.assign(document.createElement('span'), {className:'game-thumb-fallback', textContent:'${escapeHtml(game.platform)}'}))">
      </div>
    `;
  }
  return `
    <div class="game-thumb-box" aria-hidden="true">
      <span class="game-thumb-fallback">${escapeHtml(game.platform)}</span>
    </div>
  `;
}

function buildUpgradeBadgeHtml(g) {
  if (!g || g.platform !== "PS4") return "";
  if (g.ps5_upgrade === "free") {
    const tip = g.ps5_upgrade_note || "PS4 disc includes free PS5 upgrade";
    return `<span class="tag-chip upgrade-badge free" title="${escapeHtml(tip)}">Free PS5</span>`;
  }
  if (g.ps5_upgrade === "paid") {
    const fee =
      g.ps5_upgrade_price_inr != null && Number(g.ps5_upgrade_price_inr) > 0
        ? ` · ₹${Math.round(Number(g.ps5_upgrade_price_inr)).toLocaleString("en-IN")}`
        : "";
    const tip = g.ps5_upgrade_note || "PS4 disc supports paid PS5 upgrade";
    return `<span class="tag-chip upgrade-badge paid" title="${escapeHtml(tip)}">Paid PS5${escapeHtml(fee)}</span>`;
  }
  if (g.ps5_upgrade === "none") {
    const feats = Array.isArray(g.ps5_features) && g.ps5_features.length ? g.ps5_features.join(" · ") : "";
    const baseNote = g.ps5_upgrade_note || "No native PS5 version or upgrade path";
    const tip = feats ? `${baseNote} (${feats})` : baseNote;
    if (g.ps5_perf === "bc_60") {
      return `<span class="tag-chip upgrade-badge ps4-only bc60" title="${escapeHtml(tip)}">PS4 Only · 60 FPS</span>`;
    }
    if (g.ps5_perf === "bc_30") {
      return `<span class="tag-chip upgrade-badge ps4-only bc30" title="${escapeHtml(tip)}">PS4 Only · 30 FPS</span>`;
    }
    if (g.ps5_perf === "ps5_issues") {
      return `<span class="tag-chip upgrade-badge issues" title="${escapeHtml(tip)}">PS4 Only · PS5 Issues</span>`;
    }
    return `<span class="tag-chip upgrade-badge none" title="${escapeHtml(tip)}">PS4 Only</span>`;
  }
  return "";
}

function buildPerfBadgeHtml(g) {
  if (!g || g.platform !== "PS4") return "";
  // Already folded into combined "PS4 Only · XX FPS" badge when ps5_upgrade === "none"
  if (g.ps5_upgrade === "none") return "";
  const feats = Array.isArray(g.ps5_features) && g.ps5_features.length ? g.ps5_features.join(" · ") : "";
  const makeTip = (base) => (feats ? `${base}: ${feats}` : base);
  if (g.ps5_perf === "bc_60") {
    return `<span class="tag-chip perf-badge bc60" title="${escapeHtml(makeTip("Runs at 60 FPS on PS5 via backwards compatibility"))}">BC 60</span>`;
  }
  if (g.ps5_perf === "bc_30") {
    return `<span class="tag-chip perf-badge bc30" title="${escapeHtml(makeTip("Runs at 30 FPS on PS5 via backwards compatibility"))}">BC 30</span>`;
  }
  if (g.ps5_perf === "ps5_issues") {
    return `<span class="tag-chip perf-badge issues" title="${escapeHtml(makeTip("Reported backwards-compatibility issues on PS5"))}">PS5 Issues</span>`;
  }
  return "";
}

function buildPsnInlineHtml(row) {
  const psn = row && row.digital_psn_in;
  if (!psn) return "";
  const g = row.game || {};
  const rawCurr = psn.current_price_inr != null ? Number(psn.current_price_inr) : null;
  const currVal = rawCurr != null && Number.isFinite(rawCurr) && rawCurr > 0 ? rawCurr : null;
  const rawBase = psn.base_price_inr != null ? Number(psn.base_price_inr) : null;
  const baseVal = rawBase != null && Number.isFinite(rawBase) && rawBase > 0 ? rawBase : null;
  if (currVal == null && !psn.ps_plus_included) return "";
  const hasSale = baseVal != null && currVal != null && baseVal > currVal;
  const mrpHtml = hasSale
    ? `<del class="psn-mrp"><span class="visually-hidden">MRP </span>${escapeHtml(formatInr(baseVal))}</del>`
    : "";
  const currHtml =
    currVal != null
      ? `<span class="psn-curr">${escapeHtml(formatInr(currVal))}</span>`
      : psn.ps_plus_included
      ? `<span class="psn-curr muted">Included with PS Plus</span>`
      : "";
  const discHtml =
    currVal != null && Number(psn.discount_pct) > 0
      ? `<span class="psn-disc">-${Math.round(Number(psn.discount_pct))}%</span>`
      : "";
  const plusHtml = psn.ps_plus_included ? `<span class="psn-plus-tag">PS Plus</span>` : "";

  const tipParts = [`PlayStation Store India${psn.edition_title ? ` — ${psn.edition_title}` : ""}`];
  if (currVal != null) tipParts.push(`Price: ${formatInr(currVal)}`);
  if (hasSale) tipParts.push(`MRP: ${formatInr(baseVal)} (-${Math.round(Number(psn.discount_pct || 0))}%)`);
  if (psn.ps_plus_included) tipParts.push("Included with PS Plus");
  if (psn.stale) tipParts.push("Cached snapshot");
  const tipStr = tipParts.join(" · ");

  const targetUrl = psn.url || g.psn_in_url || "";
  const pillHtml = targetUrl
    ? `<a href="${escapeHtml(targetUrl)}" target="_blank" rel="noopener noreferrer" class="psn-in-pill" title="${escapeHtml(tipStr)}"><span>PSN IN:</span>${mrpHtml}${currHtml}${discHtml}${plusHtml}</a>`
    : `<span class="psn-in-pill" title="${escapeHtml(tipStr)}"><span>PSN IN:</span>${mrpHtml}${currHtml}${discHtml}${plusHtml}</span>`;

  const bestInUsed = row.best_in_used || row.best_used_in;
  const digitalCheaper =
    currVal != null &&
    currVal > 0 &&
    bestInUsed &&
    Number.isFinite(Number(bestInUsed.price_inr)) &&
    currVal < Number(bestInUsed.price_inr);
  const cheaperBadge = digitalCheaper
    ? `<span class="tag-chip digital-cheaper-badge" title="${escapeHtml(`Digital PSN India (${formatInr(currVal)}) is cheaper than best physical IN used (${formatInr(bestInUsed.price_inr)})`)}">Digital Cheaper</span>`
    : "";
  return `${pillHtml}${cheaperBadge}`;
}

function buildWave2BadgesHtml(g) {
  if (!g) return "";
  const parts = [];
  if (g.offline_status) {
    const map = {
      playable: { label: "Offline Playable", cls: "upgrade-badge free" },
      patch_required: { label: "Patch Req.", cls: "upgrade-badge paid" },
      online_required: { label: "Online Req.", cls: "status-bad" },
    };
    const meta = map[g.offline_status];
    if (meta) {
      parts.push(
        `<span class="tag-chip ${meta.cls}" title="${escapeHtml(g.offline_note || meta.label)}">${escapeHtml(meta.label)}</span>`
      );
    }
  }
  return parts.join("");
}

function buildGameCellHtml(row) {
  const g = row.game;
  const upgBadge = buildUpgradeBadgeHtml(g);
  const perfBadge = buildPerfBadgeHtml(g);
  const catCls = categoryClass(g.category);
  const yearStr = g.year ? `(${g.year})` : "";
  return `
    <div class="game-row-wrap">
      ${buildThumbHtml(g)}
      <div class="game-cell">
        <button type="button" class="game-title-btn" data-detail-id="${escapeHtml(g.id)}">
          ${escapeHtml(g.title)} ${escapeHtml(yearStr)}
        </button>
        <div class="game-meta">
          <span class="tag-chip ${catCls}">${escapeHtml(g.category)}</span>
          ${upgBadge}
          ${perfBadge}
        </div>
      </div>
    </div>
  `;
}

const TABLE_CHUNK_SIZE = 40;
const tableChunkRegistry = new WeakMap();

function disconnectChunkObserver(entry) {
  if (entry && entry.observer) {
    entry.observer.disconnect();
    entry.observer = null;
  }
}

function appendNextChunk(tbody) {
  const entry = tableChunkRegistry.get(tbody);
  if (!entry) return;
  const sentinel = tbody.querySelector("tr.table-chunk-sentinel-row");
  if (sentinel) sentinel.remove();

  const nextEnd = Math.min(entry.renderedCount + TABLE_CHUNK_SIZE, entry.items.length);
  if (nextEnd > entry.renderedCount) {
    const html = entry.items.slice(entry.renderedCount, nextEnd).map(entry.renderFn).join("");
    tbody.insertAdjacentHTML("beforeend", html);
    entry.renderedCount = nextEnd;
  }

  if (entry.renderedCount < entry.items.length) {
    const remaining = entry.items.length - entry.renderedCount;
    const tr = document.createElement("tr");
    tr.className = "table-chunk-sentinel-row";
    const td = document.createElement("td");
    td.colSpan = entry.colCount;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-secondary btn-compact table-show-more-btn";
    btn.textContent = `Show more (${remaining} remaining)`;
    btn.addEventListener("click", () => appendNextChunk(tbody));
    td.appendChild(btn);
    tr.appendChild(td);
    tbody.appendChild(tr);

    if (typeof IntersectionObserver !== "undefined") {
      disconnectChunkObserver(entry);
      const scrollRoot = tbody.closest(".table-wrapper");
      const obs = new IntersectionObserver(
        (entries) => {
          if (entries.some((e) => e.isIntersecting)) {
            appendNextChunk(tbody);
          }
        },
        { root: scrollRoot, rootMargin: "220px" }
      );
      obs.observe(tr);
      entry.observer = obs;
    }
  } else {
    disconnectChunkObserver(entry);
  }
}

function flushAllChunkedRows(tbody) {
  const entry = tableChunkRegistry.get(tbody);
  if (!entry) return;
  disconnectChunkObserver(entry);
  const sentinel = tbody.querySelector("tr.table-chunk-sentinel-row");
  if (sentinel) sentinel.remove();
  if (entry.renderedCount < entry.items.length) {
    const html = entry.items.slice(entry.renderedCount).map(entry.renderFn).join("");
    tbody.insertAdjacentHTML("beforeend", html);
    entry.renderedCount = entry.items.length;
  }
}

function renderChunkedTable(tbody, items, renderFn, colCount, emptyHtml) {
  const prev = tableChunkRegistry.get(tbody);
  if (prev) disconnectChunkObserver(prev);
  tbody.innerHTML = "";
  if (!items.length) {
    tableChunkRegistry.delete(tbody);
    tbody.innerHTML = emptyHtml;
    return;
  }
  const initialCount = Math.min(TABLE_CHUNK_SIZE, items.length);
  tbody.innerHTML = items.slice(0, initialCount).map(renderFn).join("");
  const entry = { items, renderFn, colCount, renderedCount: initialCount, observer: null };
  tableChunkRegistry.set(tbody, entry);
  if (initialCount < items.length) {
    // Render sentinel for remaining rows via IntersectionObserver or click
    entry.renderedCount = initialCount;
    const remaining = items.length - initialCount;
    const tr = document.createElement("tr");
    tr.className = "table-chunk-sentinel-row";
    const td = document.createElement("td");
    td.colSpan = colCount;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-secondary btn-compact table-show-more-btn";
    btn.textContent = `Show more (${remaining} remaining)`;
    btn.addEventListener("click", () => appendNextChunk(tbody));
    td.appendChild(btn);
    tr.appendChild(td);
    tbody.appendChild(tr);

    if (typeof IntersectionObserver !== "undefined") {
      const scrollRoot = tbody.closest(".table-wrapper");
      const obs = new IntersectionObserver(
        (entries) => {
          if (entries.some((e) => e.isIntersecting)) {
            appendNextChunk(tbody);
          }
        },
        { root: scrollRoot, rootMargin: "220px" }
      );
      obs.observe(tr);
      entry.observer = obs;
    }
  }
}

function buildCatalogTableRows(tbody, rows) {
  const sorted = sortWishlistRows(rows.filter(filterRow));
  renderChunkedTable(
    tbody,
    sorted,
    (row) => {
      const g = row.game;
      const bestIn = row.best_india || row.best_in_used || null;
      const bestAll = row.best_overall_any || row.best_overall_used || null;
      const bestNew = row.best_new || null;
      const inVal = bestIn ? bestIn.price_inr : 999999999;
      const ovVal = bestAll ? bestAll.price_inr : 999999999;
      const newVal = bestNew ? bestNew.price_inr : 999999999;
      const isPending = Number(row.total_listings || 0) === 0;
      const showNewRegion = Boolean(bestNew && bestNew.region && bestNew.region !== "IN");

      return `
        <tr data-id="${escapeHtml(g.id)}" data-row-detail-id="${escapeHtml(g.id)}">
          <td data-value="${escapeHtml(g.title)}">${buildGameCellHtml(row)}</td>
          <td data-label="Best Price in India" data-value="${inVal}">${renderPricePill(bestIn, "", { pendingScrape: isPending, showCondition: true })}</td>
          <td data-label="Cheapest Overall" data-value="${ovVal}">${renderPricePill(bestAll, "best-overall", { pendingScrape: isPending, showRegion: true, showCondition: true })}</td>
          <td data-label="New" data-value="${newVal}">${renderPricePill(bestNew, row.has_new_deal ? "new-deal" : "", { pendingScrape: isPending, showRegion: showNewRegion, showCondition: true })}</td>
        </tr>
      `;
    },
    4,
    `<tr><td colspan="4" class="muted">No matching games.</td></tr>`
  );
}

function getPaidInr(p) {
  if (!p) return null;
  const v = p.price_paid_inr != null ? p.price_paid_inr : p.purchase_price_inr;
  return v != null && Number.isFinite(Number(v)) ? Number(v) : null;
}

function formatPaidLabel(p) {
  const inr = getPaidInr(p);
  const raw = p?.price_paid_raw ? String(p.price_paid_raw).trim() : "";
  if (inr == null && !raw) return "—";
  if (inr != null) {
    const inrStr = formatInr(inr);
    if (raw && !raw.startsWith("₹")) {
      return `${inrStr} (${raw})`;
    }
    return inrStr;
  }
  return raw;
}

function discStatusMeta(status) {
  switch (status) {
    case "play_disc_only":
      return { label: "Play Disc Only", cls: "status-warn" };
    case "data_disc_only":
      return { label: "Data Disc Only", cls: "status-warn" };
    case "faulty_play_disc":
      return { label: "Faulty Play Disc", cls: "status-bad" };
    default:
      return { label: "Intact", cls: "status-complete" };
  }
}

const PLAY_STATUS_OPTIONS = [
  { value: "unplayed", label: "Unplayed" },
  { value: "playing", label: "Playing" },
  { value: "beaten", label: "Beaten" },
  { value: "100%", label: "100%" },
  { value: "dropped", label: "Dropped" },
];

function playStatusMeta(status) {
  const norm = String(status || "unplayed").toLowerCase();
  return PLAY_STATUS_OPTIONS.find((o) => o.value === norm) || PLAY_STATUS_OPTIONS[0];
}

function buildPlayStatusSelectHtml(p) {
  const cur = playStatusMeta(p.play_status).value;
  const opts = PLAY_STATUS_OPTIONS.map(
    (o) => `<option value="${escapeHtml(o.value)}" ${o.value === cur ? "selected" : ""}>${escapeHtml(o.label)}</option>`
  ).join("");
  return `<select class="pur-play-select" data-play-id="${escapeHtml(p.id)}" data-play-status="${escapeHtml(cur)}" aria-label="Play status for ${escapeHtml(p.title)}">${opts}</select>`;
}

function formatPurchaseMeta(p) {
  const parts = [];
  const paid = formatPaidLabel(p);
  if (paid !== "—") parts.push(`Paid ${paid}`);
  if (p.estimated_value_inr != null && Number.isFinite(Number(p.estimated_value_inr))) {
    parts.push(`Est. ${formatInr(p.estimated_value_inr)}`);
  }
  if (p.store) parts.push(p.store);
  if (p.purchased_at) parts.push(p.purchased_at);
  return parts.length ? parts.join(" · ") : "Collected";
}

function sortPurchasedItems(items) {
  const mode = state.purchasedSort || "paid_asc";
  return [...items].sort((a, b) => {
    if (mode === "alpha") {
      return collator.compare(a.title, b.title);
    }
    if (mode === "est_desc") {
      const ae = a.estimated_value_inr != null ? Number(a.estimated_value_inr) : -1;
      const be = b.estimated_value_inr != null ? Number(b.estimated_value_inr) : -1;
      if (ae !== be) return be - ae;
      return collator.compare(a.title, b.title);
    }
    const ap = getPaidInr(a);
    const bp = getPaidInr(b);
    if (mode === "paid_desc") {
      const an = ap != null ? ap : -1;
      const bn = bp != null ? bp : -1;
      if (an !== bn) return bn - an;
      return collator.compare(a.title, b.title);
    }
    // paid_asc
    const an = ap != null ? ap : 999999999;
    const bn = bp != null ? bp : 999999999;
    if (an !== bn) return an - bn;
    return collator.compare(a.title, b.title);
  });
}

function renderPurchasedTable() {
  const tbody = document.getElementById("tbody-purchased");
  const badge = document.getElementById("badge-purchased");
  if (!tbody || !badge) return;

  const totalCount = state.purchased.length;
  badge.textContent = String(totalCount);

  const totalSpent = state.purchased.reduce((s, p) => s + (getPaidInr(p) || 0), 0);
  const avgSpent = totalCount > 0 ? Math.round(totalSpent / totalCount) : 0;
  const includeInc = Boolean(state.includeIncompleteValue);
  const matchedWithValue = state.purchased.filter(
    (p) => Number(p.estimated_value_inr) > 0 && (includeInc || (p.disc_status || "complete") === "complete")
  );
  const estTotal = matchedWithValue.reduce((s, p) => s + Number(p.estimated_value_inr), 0);
  const incompleteCount = state.purchased.filter((p) => (p.disc_status || "complete") !== "complete").length;

  const spentEl = document.getElementById("pur-total-spent");
  const spentMeta = document.getElementById("pur-total-meta");
  const estEl = document.getElementById("pur-est-value");
  const estMeta = document.getElementById("pur-est-meta");
  const estToggle = document.getElementById("pur-include-incomplete-val");
  const incEl = document.getElementById("pur-incomplete-count");
  const incBtn = document.getElementById("pur-filter-incomplete-btn");
  if (spentEl) spentEl.textContent = formatInr(totalSpent);
  if (spentMeta) spentMeta.textContent = `across ${totalCount} discs · avg ${formatInr(avgSpent)}/disc`;
  if (estEl) estEl.textContent = matchedWithValue.length ? formatInr(estTotal) : "—";
  if (estMeta) {
    estMeta.textContent = `${matchedWithValue.length} / ${totalCount} matched · ${includeInc ? "incl. incomplete/faulty" : "excl. incomplete/faulty"}`;
  }
  if (estToggle) estToggle.checked = includeInc;
  if (incEl) incEl.textContent = String(incompleteCount);
  if (incBtn) incBtn.setAttribute("aria-pressed", String(Boolean(state.filterIncompletePurchased)));

  populateRouletteTagOptions();
  updateWave2BacklogControls();

  const selectedTags = state.selectedTags || [];
  const filtered = sortPurchasedItems(
    state.purchased.filter((p) => {
      if (state.filterIncompletePurchased && (p.disc_status || "complete") === "complete") {
        return false;
      }
      if (state.quickFilterQuery) {
        const pidx = state.searchIndexById.get(`pur:${p.id}`);
        const hit = pidx ? pidx.searchHay.includes(state.quickFilterQuery) : p.title.toLowerCase().includes(state.quickFilterQuery);
        if (!hit) return false;
      }
      if (!selectedTags.length) return true;
      const pidx = state.searchIndexById.get(`pur:${p.id}`);
      if (pidx) return selectedTags.some((t) => pidx.tagSet.has(t));
      const tags = p.tags || [];
      return selectedTags.some((t) => tags.includes(t));
    })
  );

  renderChunkedTable(
    tbody,
    filtered,
    (p) => {
      const platCls = p.platform === "PS5" ? "plat-ps5" : "plat-ps4";
      const paidVal = getPaidInr(p);
      const paidSort = paidVal != null ? paidVal : 999999999;
      const paidStr = formatPaidLabel(p);
      const estVal = p.estimated_value_inr != null ? Number(p.estimated_value_inr) : null;
      const estSort = estVal != null ? estVal : 999999999;
      const estStr = estVal != null ? formatInr(estVal) : "—";
      const stMeta = discStatusMeta(p.disc_status);
      const pMeta = playStatusMeta(p.play_status);
      const noteHtml = p.notes
        ? `<span class="pur-note-preview">${escapeHtml(p.notes)}</span>`
        : "";
      return `
        <tr data-id="${escapeHtml(p.id)}" data-row-detail-id="${escapeHtml(p.id)}">
          <td data-value="${escapeHtml(p.title)}">
            <div class="game-cell">
              ${buildThumbHtml(p)}
              <div class="game-cell-info">
                <button type="button" class="game-title-btn" data-detail-id="${escapeHtml(p.id)}">
                  ${escapeHtml(p.title)}
                </button>
                ${noteHtml}
              </div>
            </div>
          </td>
          <td data-label="Platform" data-value="${escapeHtml(p.platform)}"><span class="tag-chip ${platCls}">${escapeHtml(p.platform)}</span></td>
          <td data-label="Paid" data-value="${paidSort}" class="mono">${escapeHtml(paidStr)}</td>
          <td data-label="Est. Value" data-value="${estSort}" class="mono">${escapeHtml(estStr)}</td>
          <td data-label="Disc" data-value="${escapeHtml(stMeta.label)}"><span class="tag-chip ${stMeta.cls}">${escapeHtml(stMeta.label)}</span></td>
          <td data-label="Play Status" data-value="${escapeHtml(pMeta.label)}">${buildPlayStatusSelectHtml(p)}</td>
        </tr>
      `;
    },
    6,
    `<tr><td colspan="6" class="muted">No owned discs match the active filter.</td></tr>`
  );

  renderFranchiseProgress();
  renderPurchasedViewMode(filtered);
}

function getFranchiseStatsList() {
  const allById = new Map();
  for (const p of state.purchased || []) {
    if (p && p.id) allById.set(p.id, { game: p, owned: true, row: null });
  }
  for (const r of state.allUnownedWishlistRows || []) {
    const g = r?.game;
    if (g && g.id && !allById.has(g.id)) {
      allById.set(g.id, { game: g, owned: false, row: r });
    }
  }
  const combined = [...allById.values()];
  return FRANCHISE_SERIES.map((series) => {
    const members = combined.filter((item) => series.match(item.game));
    const ownedItems = members.filter((m) => m.owned).sort((a, b) => collator.compare(a.game.title, b.game.title));
    const missingItems = members.filter((m) => !m.owned).sort((a, b) => collator.compare(a.game.title, b.game.title));
    const pct = members.length ? Math.round((ownedItems.length / members.length) * 100) : 0;
    return {
      ...series,
      total: members.length,
      ownedCount: ownedItems.length,
      pct,
      ownedItems,
      missingItems,
    };
  }).filter((s) => s.total > 0);
}

function renderFranchiseProgress() {
  const grid = document.getElementById("franchise-progress-grid");
  const overview = document.getElementById("franchise-progress-overview");
  const detailBox = document.getElementById("franchise-detail-box");
  if (!grid || !detailBox) return;

  const list = getFranchiseStatsList();
  if (!list.length) {
    grid.innerHTML = `<p class="muted" style="font-size:0.8rem;margin:0">No series metadata loaded yet.</p>`;
    detailBox.hidden = true;
    return;
  }

  const totalOwned = list.reduce((s, f) => s + f.ownedCount, 0);
  if (overview) {
    overview.textContent = `${list.length} core series tracked · ${totalOwned} owned placements`;
  }

  grid.innerHTML = list
    .map((f) => {
      const selected = state.selectedFranchiseId === f.id;
      const done = f.ownedCount === f.total;
      return `
        <button type="button"
                class="franchise-bar-btn${done ? " is-complete" : ""}"
                data-franchise-id="${escapeHtml(f.id)}"
                aria-pressed="${String(selected)}">
          <div class="franchise-bar-head">
            <span class="franchise-bar-name">${escapeHtml(f.name)}</span>
            <span class="franchise-bar-counts mono">${f.ownedCount} / ${f.total} owned</span>
          </div>
          <div class="franchise-track" aria-hidden="true">
            <div class="franchise-fill" style="width:${f.pct}%"></div>
          </div>
        </button>
      `;
    })
    .join("");

  const active = list.find((f) => f.id === state.selectedFranchiseId) || null;
  if (!active) {
    detailBox.hidden = true;
    detailBox.innerHTML = "";
    return;
  }

  const ownedChips = active.ownedItems.length
    ? active.ownedItems
        .map(
          (m) => `
          <button type="button" class="franchise-chip is-owned" data-detail-id="${escapeHtml(m.game.id)}">
            ✓ ${escapeHtml(m.game.title)} (${escapeHtml(m.game.platform || "PS4")})
          </button>
        `
        )
        .join("")
    : `<span class="muted" style="font-size:0.78rem">None owned yet</span>`;

  const missingChips = active.missingItems.length
    ? active.missingItems
        .map((m) => {
          const bestIn = m.row && (m.row.best_india || m.row.best_in_used);
          const priceStr = bestIn ? ` · ${formatInr(bestIn.price_inr)}` : "";
          return `
            <button type="button" class="franchise-chip is-missing" data-detail-id="${escapeHtml(m.game.id)}">
              ${escapeHtml(m.game.title)} (${escapeHtml(m.game.platform || "PS4")})${escapeHtml(priceStr)}
            </button>
          `;
        })
        .join("")
    : `<span class="tag-chip owned-badge">All catalog discs owned!</span>`;

  const firstMissingPlat = active.missingItems[0]?.game?.platform === "PS5" ? "PS5" : "PS4";
  detailBox.hidden = false;
  detailBox.innerHTML = `
    <div class="franchise-detail-head">
      <strong>${escapeHtml(active.name)} (${active.ownedCount} / ${active.total} owned)</strong>
      <div class="row-actions">
        ${
          active.missingItems.length
            ? `<button type="button" class="btn btn-xs btn-accent" data-jump-franchise-id="${escapeHtml(active.id)}" data-jump-plat="${escapeHtml(firstMissingPlat)}">Browse Missing in ${escapeHtml(firstMissingPlat)} ↗</button>`
            : ""
        }
        <button type="button" class="btn btn-xs btn-ghost" id="close-franchise-detail-btn">Close ✕</button>
      </div>
    </div>
    <div class="franchise-detail-cols">
      <div>
        <span class="franchise-sub-label">Owned (${active.ownedItems.length})</span>
        <div class="franchise-chip-wrap">${ownedChips}</div>
      </div>
      <div>
        <span class="franchise-sub-label">Missing (${active.missingItems.length})</span>
        <div class="franchise-chip-wrap">${missingChips}</div>
      </div>
    </div>
  `;
}

function getShelfGroupLabel(p, groupBy) {
  if (groupBy === "play_status") {
    return playStatusMeta(p.play_status).label;
  }
  if (groupBy === "franchise") {
    const hit = FRANCHISE_SERIES.find((s) => s.match(p));
    return hit ? hit.name : "Other Titles";
  }
  return p.platform === "PS5" ? "PS5 Discs" : "PS4 Discs";
}

function renderPurchasedShelf(filteredItems) {
  const container = document.getElementById("pur-shelf-container");
  if (!container) return;
  if (!filteredItems.length) {
    container.innerHTML = `<div class="panel-card" style="padding:1rem"><p class="muted">No owned discs match the active filter.</p></div>`;
    return;
  }
  const groupBy = state.purchasedShelfGroup || "platform";
  const groups = new Map();
  for (const p of filteredItems) {
    const lbl = getShelfGroupLabel(p, groupBy);
    if (!groups.has(lbl)) groups.set(lbl, []);
    groups.get(lbl).push(p);
  }
  const orderedLabels = [...groups.keys()].sort((a, b) => {
    if (groupBy === "platform") {
      if (a === "PS5 Discs") return -1;
      if (b === "PS5 Discs") return 1;
    }
    if (a === "Other Titles") return 1;
    if (b === "Other Titles") return -1;
    return collator.compare(a, b);
  });

  container.innerHTML = orderedLabels
    .map((lbl) => {
      const items = groups.get(lbl) || [];
      const tilesHtml = items
        .map((p) => {
          const stMeta = discStatusMeta(p.disc_status);
          const pMeta = playStatusMeta(p.play_status);
          const paidStr = formatPaidLabel(p);
          const coverHtml = p.cover_url
            ? `<img class="shelf-cover-img" src="${escapeHtml(p.cover_url)}" width="140" height="175" loading="lazy" decoding="async" referrerpolicy="no-referrer" alt="" onerror="this.replaceWith(Object.assign(document.createElement('div'), {className:'shelf-cover-fallback', textContent:'${escapeHtml(p.platform || "PS4")}'}))">`
            : `<div class="shelf-cover-fallback">${escapeHtml(p.platform || "PS4")}</div>`;
          return `
            <button type="button" class="shelf-tile" data-detail-id="${escapeHtml(p.id)}">
              <div class="shelf-cover-wrap">
                ${coverHtml}
                <span class="shelf-plat-badge ${p.platform === "PS5" ? "plat-ps5" : "plat-ps4"}">${escapeHtml(p.platform || "PS4")}</span>
              </div>
              <div class="shelf-tile-body">
                <span class="shelf-tile-title">${escapeHtml(p.title)}</span>
                <div class="shelf-tile-pills">
                  <span class="tag-chip ${stMeta.cls}">${escapeHtml(stMeta.label)}</span>
                  <span class="tag-chip shelf-play-chip">${escapeHtml(pMeta.label)}</span>
                </div>
                ${paidStr !== "—" ? `<span class="shelf-tile-paid mono">Paid ${escapeHtml(paidStr)}</span>` : ""}
              </div>
            </button>
          `;
        })
        .join("");
      return `
        <section class="shelf-group-section" aria-label="${escapeHtml(lbl)}">
          <h3 class="shelf-group-heading">${escapeHtml(lbl)} <span class="tab-count">${items.length}</span></h3>
          <div class="pur-shelf-grid">${tilesHtml}</div>
        </section>
      `;
    })
    .join("");
}

function renderPurchasedViewMode(filteredItems = null) {
  const mode = state.purchasedViewMode === "shelf" ? "shelf" : "table";
  const tableBtn = document.getElementById("pur-view-table-btn");
  const shelfBtn = document.getElementById("pur-view-shelf-btn");
  const groupSel = document.getElementById("pur-shelf-group-select");
  const tableCard = document.getElementById("pur-table-card");
  const shelfCont = document.getElementById("pur-shelf-container");

  if (tableBtn) tableBtn.setAttribute("aria-pressed", String(mode === "table"));
  if (shelfBtn) shelfBtn.setAttribute("aria-pressed", String(mode === "shelf"));
  if (groupSel) {
    groupSel.hidden = mode !== "shelf";
    groupSel.value = state.purchasedShelfGroup || "platform";
  }
  if (tableCard) tableCard.hidden = mode !== "table";
  if (shelfCont) {
    shelfCont.hidden = mode !== "shelf";
    if (mode === "shelf") {
      const items = filteredItems || sortPurchasedItems(state.purchased || []);
      renderPurchasedShelf(items);
    }
  }
}

function isDigestDismissedForCurrentSnapshot() {
  try {
    const key = String(state.snapshotUpdatedAt || "local");
    return localStorage.getItem(DIGEST_DISMISSED_KEY) === key;
  } catch {
    return false;
  }
}

function computeDigestSignals() {
  const rows = state.allUnownedWishlistRows || [];
  const enabledSet = getEnabledStoreSet();
  const chips = [];
  const usedIds = new Set();

  const buyHits = [];
  const mumbaiWishlist = [];
  const rareInStock = [];
  const within5Atl = [];
  const psnCheaper = [];

  for (const row of rows) {
    const g = row.game;
    const idx = state.searchIndexById.get(g.id);
    const inBest = row.best_india || row.best_in_used || null;
    const bestOverall = row.best_overall_any || null;
    const atl = row.all_time_low;
    const mumbaiList = idx ? idx.mumbaiBranches : getRowMumbaiBranches(row, enabledSet);

    if (idx && idx.targetHit) {
      buyHits.push({ row, price: Number(inBest.price_inr), target: idx.targetPrice });
    }
    if (isGameInPersonalWishlist(g) && mumbaiList.length > 0) {
      mumbaiWishlist.push({ row, branches: mumbaiList });
    }
    if ((g.tags || []).includes("rare") && bestOverall) {
      rareInStock.push({ row, isIndia: Boolean(inBest), price: Number((inBest || bestOverall).price_inr) });
    }
    if (inBest && atl && Number(atl.price_inr) > 0 && Number(inBest.price_inr) <= Number(atl.price_inr) * 1.05) {
      const pct = Math.max(0, Math.round(((Number(inBest.price_inr) - Number(atl.price_inr)) / Number(atl.price_inr)) * 100));
      within5Atl.push({ row, pct, price: Number(inBest.price_inr) });
    }
    const psn = row.digital_psn_in;
    const inUsed = row.best_in_used || row.best_used_in;
    if (
      psn &&
      psn.current_price_inr != null &&
      Number(psn.current_price_inr) > 0 &&
      inUsed &&
      Number(psn.current_price_inr) < Number(inUsed.price_inr)
    ) {
      const diff = Math.round(Number(inUsed.price_inr) - Number(psn.current_price_inr));
      if (Number(psn.discount_pct) > 0 || diff >= 50) {
        psnCheaper.push({ row, psnPrice: Number(psn.current_price_inr), diff });
      }
    }
  }

  // 1. Target BUY hits (individual chips, highest urgency)
  buyHits.sort((a, b) => a.price - b.price);
  for (const hit of buyHits.slice(0, 3)) {
    usedIds.add(hit.row.game.id);
    chips.push({
      kind: "buy",
      action: "detail",
      gameId: hit.row.game.id,
      label: `BUY · ${hit.row.game.title} (${formatInr(hit.price)})`,
      title: `Target <= ${formatInr(hit.target)} hit in India`,
    });
  }

  // 2. Wishlist discs in stock at Mumbai CeX branches
  if (mumbaiWishlist.length > 0) {
    const firstPlat = mumbaiWishlist[0].row.game.platform;
    chips.push({
      kind: "mumbai",
      action: "filter_mumbai",
      platform: firstPlat,
      label: `Wishlist in Mumbai (${mumbaiWishlist.length})`,
      title: "Filter to My Wishlist discs available at Mumbai CeX branches",
    });
    for (const mw of mumbaiWishlist.slice(0, 2)) {
      if (!usedIds.has(mw.row.game.id)) {
        usedIds.add(mw.row.game.id);
        chips.push({
          kind: "mumbai",
          action: "detail",
          gameId: mw.row.game.id,
          label: `Mumbai · ${mw.row.game.title}`,
          title: mw.branches.join(", "),
        });
      }
    }
  }

  // 3. Rare discs in stock (India prioritized)
  rareInStock.sort((a, b) => Number(b.isIndia) - Number(a.isIndia) || a.price - b.price);
  if (rareInStock.length > 0) {
    chips.push({
      kind: "rare",
      action: "filter_rare",
      platform: rareInStock[0].row.game.platform,
      label: `Rare In Stock (${rareInStock.length})`,
      title: "Jump to Rare Only discs currently in stock",
    });
    const topRare = rareInStock.find((r) => !usedIds.has(r.row.game.id));
    if (topRare) {
      usedIds.add(topRare.row.game.id);
      chips.push({
        kind: "rare",
        action: "detail",
        gameId: topRare.row.game.id,
        label: `Rare · ${topRare.row.game.title} (${formatInr(topRare.price)})`,
        title: topRare.isIndia ? "In stock in India" : "In stock overseas",
      });
    }
  }

  // 4. India offers <= 5% of ATL
  within5Atl.sort((a, b) => a.pct - b.pct || a.price - b.price);
  if (within5Atl.length > 0) {
    chips.push({
      kind: "atl",
      action: "filter_atl",
      platform: within5Atl[0].row.game.platform,
      label: `Within 5% of ATL (${within5Atl.length})`,
      title: "Activate Near ATL filter",
    });
  }

  // 5. PSN IN sales cheaper than India used physical
  psnCheaper.sort((a, b) => b.diff - a.diff);
  for (const pc of psnCheaper.slice(0, 2)) {
    if (!usedIds.has(pc.row.game.id)) {
      usedIds.add(pc.row.game.id);
      chips.push({
        kind: "psn",
        action: "detail",
        gameId: pc.row.game.id,
        label: `PSN < Used · ${pc.row.game.title} (${formatInr(pc.psnPrice)})`,
        title: `Saves ${formatInr(pc.diff)} vs India used physical`,
      });
    }
  }

  return chips.slice(0, 9);
}

function renderDigestStrip() {
  const strip = document.getElementById("digest-strip");
  const chipsEl = document.getElementById("digest-chips");
  if (!strip || !chipsEl) return;

  if (isDigestDismissedForCurrentSnapshot()) {
    strip.hidden = true;
    return;
  }

  const chips = computeDigestSignals();
  if (!chips.length) {
    strip.hidden = true;
    chipsEl.innerHTML = "";
    return;
  }

  strip.hidden = false;
  chipsEl.innerHTML = chips
    .map((c, idx) => {
      return `
        <button type="button"
                class="digest-chip digest-${escapeHtml(c.kind)}"
                data-digest-idx="${idx}"
                data-digest-action="${escapeHtml(c.action)}"
                ${c.gameId ? `data-digest-game-id="${escapeHtml(c.gameId)}"` : ""}
                ${c.platform ? `data-digest-plat="${escapeHtml(c.platform)}"` : ""}
                title="${escapeHtml(c.title || "")}">
          ${escapeHtml(c.label)}
        </button>
      `;
    })
    .join("");
}

function toUtc12hBucket(isoTs) {
  const dt = new Date(isoTs);
  if (Number.isNaN(dt.getTime())) return null;
  const y = dt.getUTCFullYear();
  const m = String(dt.getUTCMonth() + 1).padStart(2, "0");
  const d = String(dt.getUTCDate()).padStart(2, "0");
  const h = dt.getUTCHours() < 12 ? "00" : "12";
  return `${y}-${m}-${d}T${h}:00Z`;
}

async function fetchNetworkHistory() {
  const cacheBust = `?t=${Date.now()}`;
  const isLocalHost = window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost";
  const urls = state.staticMode
    ? isLocalHost
      ? [`./history.json${cacheBust}`, `../public/history.json${cacheBust}`, `${GITHUB_HISTORY_URL}${cacheBust}`]
      : [`${GITHUB_HISTORY_URL}${cacheBust}`, `./history.json${cacheBust}`, `../public/history.json${cacheBust}`]
    : [`/history.json${cacheBust}`, `./history.json${cacheBust}`];
  for (const u of urls) {
    try {
      const resp = await fetch(u, { cache: "no-store" });
      if (resp.ok) {
        const data = await resp.json();
        if (data && typeof data === "object" && !Array.isArray(data)) {
          return data;
        }
      }
    } catch {
      // try next URL
    }
  }
  return {};
}

async function loadHistoryLazy() {
  if (state.historyMap !== null) return state.historyMap;
  if (state.historyPromise) return state.historyPromise;

  state.historyPromise = (async () => {
    const cached = await idbGetRecord(HISTORY_IDB_KEY);
    if (cached && cached.data && typeof cached.data === "object") {
      state.historyMap = cached.data;
      if (typeof navigator === "undefined" || navigator.onLine !== false) {
        fetchNetworkHistory()
          .then(async (fresh) => {
            if (fresh && Object.keys(fresh).length) {
              state.historyMap = fresh;
              await idbSetRecord(HISTORY_IDB_KEY, { data: fresh, cached_at: Date.now() });
            }
          })
          .catch(() => {});
      }
      return state.historyMap;
    }

    const fresh = await fetchNetworkHistory();
    state.historyMap = fresh || {};
    if (fresh && Object.keys(fresh).length) {
      await idbSetRecord(HISTORY_IDB_KEY, { data: fresh, cached_at: Date.now() });
    }
    return state.historyMap;
  })().finally(() => {
    state.historyPromise = null;
  });

  return state.historyPromise;
}

function buildCombinedSeriesPoints(wishlistId, fallbackRows, curInBest, curOverall, curPsn) {
  const byBucket = new Map();
  const basePts = (state.historyMap && state.historyMap[wishlistId]) || [];
  for (const pt of basePts) {
    if (!Array.isArray(pt) || pt.length < 4) continue;
    const pIn = pt[1] != null && Number(pt[1]) > 0 ? Number(pt[1]) : null;
    const pAll = pt[2] != null && Number(pt[2]) > 0 ? Number(pt[2]) : null;
    const pPsn = pt[3] != null && Number(pt[3]) > 0 ? Number(pt[3]) : null;
    if (pIn == null && pAll == null && pPsn == null) continue;
    byBucket.set(String(pt[0]), [String(pt[0]), pIn, pAll, pPsn]);
  }
  if (Array.isArray(fallbackRows) && fallbackRows.length) {
    const agg = new Map();
    for (const h of fallbackRows) {
      if (!h || !h.in_stock || !(Number(h.price_inr) > 0)) continue;
      const bkt = toUtc12hBucket(h.scraped_at);
      if (!bkt) continue;
      const slot = agg.get(bkt) || { inMin: null, allMin: null };
      const pinr = Number(h.price_inr);
      if (String(h.region || "").toUpperCase() === "IN") {
        if (slot.inMin == null || pinr < slot.inMin) slot.inMin = pinr;
      }
      if (slot.allMin == null || pinr < slot.allMin) slot.allMin = pinr;
      agg.set(bkt, slot);
    }
    for (const [bkt, slot] of agg.entries()) {
      if (!byBucket.has(bkt)) {
        byBucket.set(bkt, [bkt, slot.inMin, slot.allMin, null]);
      }
    }
  }
  const validCurPsn =
    curPsn && curPsn.current_price_inr != null && Number(curPsn.current_price_inr) > 0
      ? Number(curPsn.current_price_inr)
      : null;
  if (curInBest || curOverall || validCurPsn != null) {
    const curBkt = toUtc12hBucket(state.snapshotUpdatedAt || new Date().toISOString());
    if (curBkt && !byBucket.has(curBkt)) {
      byBucket.set(curBkt, [
        curBkt,
        curInBest ? Number(curInBest.price_inr) : null,
        curOverall ? Number(curOverall.price_inr) : null,
        validCurPsn,
      ]);
    }
  }
  return [...byBucket.values()]
    .filter((pt) => pt[1] != null || pt[2] != null || pt[3] != null)
    .sort((a, b) => a[0].localeCompare(b[0]));
}

function buildSparklineHtml(wishlistId, fallbackRows, curInBest, curOverall, curPsn) {
  const pts = buildCombinedSeriesPoints(wishlistId, fallbackRows, curInBest, curOverall, curPsn);
  if (pts.length < 2) {
    return `
      <div id="detail-sparkline-card" class="detail-sparkline-card">
        <div class="sparkline-hdr">
          <strong>Price Trend</strong>
          <span class="muted" style="font-size:0.78rem">${pts.length} snapshot point</span>
        </div>
        <p class="muted" style="font-size:0.82rem;margin:0">Trend builds automatically with each daily (24-hour) refresh.</p>
      </div>
    `;
  }

  const allVals = [];
  for (const pt of pts) {
    if (pt[1] != null) allVals.push(pt[1]);
    if (pt[2] != null) allVals.push(pt[2]);
    if (pt[3] != null) allVals.push(pt[3]);
  }
  if (!allVals.length) {
    return "";
  }
  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const span = Math.max(100, maxVal - minVal);
  const padMin = Math.max(0, minVal - span * 0.12);
  const padMax = maxVal + span * 0.12;
  const w = 560;
  const h = 112;
  const pxLeft = 14;
  const pxRight = w - 14;
  const pyTop = 14;
  const pyBottom = h - 18;
  const xFor = (i) => (pts.length <= 1 ? w / 2 : pxLeft + (i / (pts.length - 1)) * (pxRight - pxLeft));
  const yFor = (val) => pyBottom - ((val - padMin) / Math.max(1, padMax - padMin)) * (pyBottom - pyTop);

  const buildSeries = (colIdx, cls, label, strokeColor, dashed = false) => {
    const coords = [];
    const circles = [];
    for (let i = 0; i < pts.length; i += 1) {
      const v = pts[i][colIdx];
      if (v == null) continue;
      const cx = xFor(i).toFixed(1);
      const cy = yFor(v).toFixed(1);
      coords.push(`${cx},${cy}`);
      const tip = `${pts[i][0].slice(0, 13).replace("T", " ")} UTC · ${label}: ${formatInr(v)}`;
      circles.push(
        `<circle class="spark-dot ${cls}" cx="${cx}" cy="${cy}" r="3.4" fill="${strokeColor}" tabindex="0" data-spark-tip="${escapeHtml(tip)}"><title>${escapeHtml(tip)}</title></circle>`
      );
    }
    if (!coords.length) return "";
    const lineHtml =
      coords.length >= 2
        ? `<polyline fill="none" stroke="${strokeColor}" stroke-width="2" ${dashed ? 'stroke-dasharray="4 3"' : ""} stroke-linecap="round" stroke-linejoin="round" points="${coords.join(" ")}"/>`
        : "";
    return `${lineHtml}${circles.join("")}`;
  };

  const inVals = pts.map((p) => p[1]).filter((v) => v != null);
  const allOverallVals = pts.map((p) => p[2]).filter((v) => v != null);
  const psnVals = pts.map((p) => p[3]).filter((v) => v != null);
  const primaryStatsVals = inVals.length ? inVals : allOverallVals;
  const statMin = Math.min(...primaryStatsVals);
  const statMax = Math.max(...primaryStatsVals);
  const statLast = primaryStatsVals[primaryStatsVals.length - 1];
  const firstLabel = pts[0][0].slice(0, 10);
  const lastLabel = pts[pts.length - 1][0].slice(0, 10);

  return `
    <div id="detail-sparkline-card" class="detail-sparkline-card">
      <div class="sparkline-hdr">
        <div class="sparkline-legend">
          <strong>Price Trend</strong>
          ${inVals.length ? `<span class="spark-key spark-in">India Physical</span>` : ""}
          ${allOverallVals.length ? `<span class="spark-key spark-all">Cheapest Overall</span>` : ""}
          ${psnVals.length ? `<span class="spark-key spark-psn">PSN India</span>` : ""}
        </div>
        <div class="sparkline-minmax mono">
          <span>Min ${escapeHtml(formatInr(statMin))}</span>
          <span>Now ${escapeHtml(formatInr(statLast))}</span>
          <span>Max ${escapeHtml(formatInr(statMax))}</span>
        </div>
      </div>
      <svg class="sparkline-svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="Historical price trend chart">
        <line x1="${pxLeft}" y1="${pyTop}" x2="${pxRight}" y2="${pyTop}" stroke="rgba(148,163,184,0.16)" stroke-dasharray="2 3"/>
        <line x1="${pxLeft}" y1="${(pyTop + pyBottom) / 2}" x2="${pxRight}" y2="${(pyTop + pyBottom) / 2}" stroke="rgba(148,163,184,0.12)" stroke-dasharray="2 3"/>
        <line x1="${pxLeft}" y1="${pyBottom}" x2="${pxRight}" y2="${pyBottom}" stroke="rgba(148,163,184,0.22)"/>
        ${buildSeries(2, "dot-all", "Overall", "#0070D1", false)}
        ${buildSeries(1, "dot-in", "India", "#1FAA8C", false)}
        ${buildSeries(3, "dot-psn", "PSN IN", "#A363D9", true)}
      </svg>
      <div class="sparkline-footer">
        <span class="muted mono" style="font-size:0.72rem">${escapeHtml(firstLabel)} -> ${escapeHtml(lastLabel)} (${pts.length} pts)</span>
        <span id="sparkline-hover-readout" class="sparkline-readout muted">Hover or focus any point for exact snapshot price</span>
      </div>
    </div>
  `;
}

function populateRouletteTagOptions() {
  const sel = document.getElementById("pur-roulette-tag");
  if (!sel) return;
  const prev = sel.value || "ALL";
  const present = new Set();
  for (const p of state.purchased) {
    for (const t of getDisplayGenreTags(p)) present.add(t);
  }
  const sorted = [...present].sort((a, b) => collator.compare(a, b));
  sel.innerHTML = `<option value="ALL">Any Genre</option>${sorted
    .map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`)
    .join("")}`;
  sel.value = sorted.includes(prev) ? prev : "ALL";
}

function updateWave2BacklogControls() {
  const list = state.purchased || [];
  const withHltb = list.filter((p) => Number(p.hltb_main_hrs) > 0);
  const clockEl = document.getElementById("pur-backlog-clock-chip");
  const u15Wrap = document.getElementById("pur-roulette-under15-wrap");
  const u15Cb = document.getElementById("pur-roulette-under15");

  if (!withHltb.length) {
    if (clockEl) clockEl.hidden = true;
    if (u15Wrap) u15Wrap.hidden = true;
    if (u15Cb) {
      u15Cb.checked = false;
      u15Cb.disabled = true;
    }
    return;
  }

  const remainingHrs = list
    .filter((p) => {
      const st = playStatusMeta(p.play_status).value;
      return (st === "unplayed" || st === "playing") && Number(p.hltb_main_hrs) > 0;
    })
    .reduce((sum, p) => sum + Number(p.hltb_main_hrs), 0);

  if (clockEl) {
    clockEl.hidden = false;
    clockEl.textContent = `Backlog Clock: ${Math.round(remainingHrs)}h remaining`;
    clockEl.title = `Remaining main story hours across ${withHltb.length} HLTB-tagged owned discs`;
  }
  if (u15Wrap) u15Wrap.hidden = false;
  if (u15Cb) u15Cb.disabled = false;
}

function rollPlayNextRoulette() {
  const box = document.getElementById("pur-roulette-result");
  if (!box) return;
  const plat = document.getElementById("pur-roulette-plat")?.value || "ALL";
  const tag = document.getElementById("pur-roulette-tag")?.value || "ALL";
  const includeFaulty = Boolean(document.getElementById("pur-roulette-include-faulty")?.checked);
  const under15Cb = document.getElementById("pur-roulette-under15");
  const under15Only = Boolean(under15Cb && !under15Cb.disabled && under15Cb.checked);

  let pool = state.purchased.filter((p) => {
    if (!includeFaulty && p.disc_status === "faulty_play_disc") return false;
    if (under15Only && !(Number(p.hltb_main_hrs) > 0 && Number(p.hltb_main_hrs) < 15)) return false;
    if (plat !== "ALL" && (p.platform || "PS4") !== plat) return false;
    if (tag !== "ALL" && !getDisplayGenreTags(p).includes(tag)) return false;
    return true;
  });

  if (!pool.length) {
    box.hidden = false;
    box.innerHTML = `
      <div class="roulette-pick-info">
        <span class="roulette-pick-kicker">Play Next Roulette</span>
        <strong>No owned discs match that filter (${escapeHtml(plat)} / ${escapeHtml(tag)}).</strong>
      </div>
    `;
    return;
  }

  if (pool.length > 1 && state.lastRouletteId) {
    pool = pool.filter((p) => p.id !== state.lastRouletteId);
  }
  const pick = pool[Math.floor(Math.random() * pool.length)];
  state.lastRouletteId = pick.id;
  const st = discStatusMeta(pick.disc_status);
  const genres = getDisplayGenreTags(pick).slice(0, 3).join(" · ");
  const paidStr = formatPaidLabel(pick);

  box.hidden = false;
  box.innerHTML = `
    <div class="roulette-pick-info">
      <span class="roulette-pick-kicker">Tonight's Disc Pick (${pool.length} candidate${pool.length === 1 ? "" : "s"})</span>
      <div style="display:flex;flex-wrap:wrap;align-items:center;gap:0.45rem;">
        <button type="button" class="game-title-btn" data-detail-id="${escapeHtml(pick.id)}">${escapeHtml(pick.title)}</button>
        <span class="tag-chip ${pick.platform === "PS5" ? "plat-ps5" : "plat-ps4"}">${escapeHtml(pick.platform)}</span>
        <span class="tag-chip ${st.cls}">${escapeHtml(st.label)}</span>
        ${genres ? `<span class="muted" style="font-size:0.78rem;">${escapeHtml(genres)}</span>` : ""}
        ${paidStr !== "—" ? `<span class="mono muted" style="font-size:0.78rem;">Paid ${escapeHtml(paidStr)}</span>` : ""}
      </div>
    </div>
    <div class="row-actions">
      <button type="button" id="pur-roulette-reroll-btn" class="btn btn-xs btn-accent">Re-roll</button>
      <button type="button" class="btn btn-xs btn-secondary" data-detail-id="${escapeHtml(pick.id)}">Details</button>
    </div>
  `;
  document.getElementById("pur-roulette-reroll-btn")?.addEventListener("click", rollPlayNextRoulette);
  announce(`Play Next picked ${pick.title} (${pick.platform})`);
}

function getCollectionStatsSummary() {
  const list = state.purchased || [];
  const totalCount = list.length;
  const ps4Count = list.filter((p) => (p.platform || "PS4") === "PS4").length;
  const ps5Count = list.filter((p) => p.platform === "PS5").length;
  const totalSpent = list.reduce((s, p) => s + (getPaidInr(p) || 0), 0);
  const completeCount = list.filter((p) => (p.disc_status || "complete") === "complete").length;
  const incompleteCount = totalCount - completeCount;
  const estMatched = list.filter((p) => (p.disc_status || "complete") === "complete" && Number(p.estimated_value_inr) > 0);
  const estTotal = estMatched.reduce((s, p) => s + Number(p.estimated_value_inr), 0);
  const avg = totalCount > 0 ? Math.round(totalSpent / totalCount) : 0;

  const tagCounts = new Map();
  for (const p of list) {
    for (const t of getDisplayGenreTags(p)) {
      tagCounts.set(t, (tagCounts.get(t) || 0) + 1);
    }
  }
  const topTags = [...tagCounts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, 4)
    .map(([t, c]) => `${t} (${c})`);

  return {
    totalCount,
    ps4Count,
    ps5Count,
    totalSpent,
    avg,
    completeCount,
    incompleteCount,
    estMatchedCount: estMatched.length,
    estTotal,
    topTags,
  };
}

function escapeCsvCell(val) {
  if (val === null || val === undefined) return "";
  const s = String(val);
  if (/[",\r\n]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

function buildPurchasedCsv(items) {
  const headers = [
    "title",
    "platform",
    "title_id",
    "price_paid_inr",
    "estimated_value_inr",
    "disc_status",
    "play_status",
    "hltb_main_hrs",
    "psn_in_url",
    "steam_url",
    "notes",
  ];
  const sorted = [...(items || [])].sort(
    (a, b) => collator.compare(a.platform || "", b.platform || "") || collator.compare(a.title || "", b.title || "")
  );
  const rows = [headers.join(",")];
  for (const p of sorted) {
    const paid = getPaidInr(p);
    const est = p.estimated_value_inr != null ? Number(p.estimated_value_inr) : null;
    const vals = [
      p.title || "",
      p.platform || "PS4",
      p.title_id || "",
      paid != null ? Math.round(paid) : "",
      est != null ? Math.round(est) : "",
      p.disc_status || "complete",
      playStatusMeta(p.play_status).value,
      p.hltb_main_hrs != null ? p.hltb_main_hrs : "",
      p.psn_in_url || "",
      p.steam_url || "",
      p.notes || "",
    ];
    rows.push(vals.map(escapeCsvCell).join(","));
  }
  return rows.join("\r\n");
}

function downloadPurchasedCsv() {
  const csvText = buildPurchasedCsv(state.purchased || []);
  const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "discvault-collection.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  announce(`Exported ${(state.purchased || []).length} owned discs to discvault-collection.csv`);
}

function buildCollectionStatsShareText() {
  const s = getCollectionStatsSummary();
  const estStr = s.estMatchedCount ? `${formatInr(s.estTotal)} (${s.estMatchedCount} matched)` : "Pending scrape";
  return `DiscVault Collection — ${s.totalCount} Discs (${s.ps4Count} PS4 / ${s.ps5Count} PS5) | Spent: ${formatInr(s.totalSpent)} (Avg ${formatInr(s.avg)}/disc) | Est. Value: ${estStr} | Health: ${s.completeCount} Complete, ${s.incompleteCount} Incomplete/Faulty`;
}

function drawCollectionStatsCard() {
  const canvas = document.getElementById("stats-card-canvas");
  if (!canvas || typeof canvas.getContext !== "function") return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const s = getCollectionStatsSummary();
  const w = canvas.width;
  const h = canvas.height;

  // Authentic PlayStation Dark Theme Canvas backdrop
  ctx.fillStyle = "#0A0A0D";
  ctx.fillRect(0, 0, w, h);

  ctx.fillStyle = "#131418";
  ctx.fillRect(20, 20, w - 40, h - 40);

  // Outer card frame
  ctx.strokeStyle = "#2B2E38";
  ctx.lineWidth = 2;
  ctx.strokeRect(20, 20, w - 40, h - 40);

  // Vector Optical Disc emblem
  const cx = 80;
  const cy = 76;
  const discGrad = ctx.createLinearGradient(cx - 28, cy - 28, cx + 28, cy + 28);
  discGrad.addColorStop(0, "#0070D1");
  discGrad.addColorStop(1, "#003791");
  ctx.beginPath();
  ctx.arc(cx, cy, 28, 0, Math.PI * 2);
  ctx.fillStyle = discGrad;
  ctx.fill();
  ctx.strokeStyle = "#4A90E2";
  ctx.lineWidth = 2;
  ctx.stroke();

  ctx.beginPath();
  ctx.arc(cx, cy, 10, 0, Math.PI * 2);
  ctx.fillStyle = "#0A0A0D";
  ctx.fill();
  ctx.strokeStyle = "#2B2E38";
  ctx.lineWidth = 1.5;
  ctx.stroke();

  // Header typography
  ctx.fillStyle = "#FFFFFF";
  ctx.font = "700 32px system-ui, -apple-system, Segoe UI, sans-serif";
  ctx.fillText("DiscVault Collection", 124, 72);
  ctx.fillStyle = "#A1A6B3";
  ctx.font = "500 16px system-ui, -apple-system, Segoe UI, sans-serif";
  ctx.fillText("Physical PS4 & PS5 Library Snapshot · Dhruv", 124, 98);

  // 4 Stat Cards
  const cards = [
    { label: "TOTAL DISCS", value: `${s.totalCount}`, sub: `${s.ps4Count} PS4  ·  ${s.ps5Count} PS5`, color: "#0070D1" },
    { label: "TOTAL SPENT", value: formatInr(s.totalSpent), sub: `Avg ${formatInr(s.avg)} per disc`, color: "#A363D9" },
    { label: "EST. ONLINE VALUE", value: s.estMatchedCount ? formatInr(s.estTotal) : "N/A", sub: `${s.estMatchedCount} complete matched`, color: "#1FAA8C" },
    { label: "DISC HEALTH", value: `${s.completeCount} / ${s.totalCount}`, sub: `${s.incompleteCount} incomplete / faulty`, color: s.incompleteCount ? "#D99B26" : "#1FAA8C" },
  ];

  const boxW = 210;
  const boxH = 148;
  const gap = 16;
  const startX = 48;
  const boxY = 144;

  cards.forEach((c, idx) => {
    const bx = startX + idx * (boxW + gap);
    ctx.fillStyle = "#1C1E24";
    ctx.fillRect(bx, boxY, boxW, boxH);
    ctx.strokeStyle = "#2B2E38";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(bx, boxY, boxW, boxH);

    ctx.fillStyle = c.color;
    ctx.fillRect(bx, boxY, boxW, 4);

    ctx.fillStyle = "#94a3b8";
    ctx.font = "700 12px system-ui, sans-serif";
    ctx.fillText(c.label, bx + 16, boxY + 34);

    ctx.fillStyle = "#ffffff";
    ctx.font = "800 30px ui-monospace, Consolas, monospace";
    ctx.fillText(c.value, bx + 16, boxY + 84);

    ctx.fillStyle = "#cbd5e1";
    ctx.font = "500 13px system-ui, sans-serif";
    ctx.fillText(c.sub, bx + 16, boxY + 122);
  });

  // PS4 vs PS5 Split Bar
  const barX = 48;
  const barY = 334;
  const barW = w - 96;
  const barH = 26;
  ctx.fillStyle = "#94a3b8";
  ctx.font = "700 13px system-ui, sans-serif";
  ctx.fillText("PLATFORM BREAKDOWN", barX, barY - 12);

  const ps4Ratio = s.totalCount > 0 ? s.ps4Count / s.totalCount : 0.5;
  const ps4W = Math.round(barW * ps4Ratio);
  ctx.fillStyle = "#0070d1";
  ctx.fillRect(barX, barY, ps4W, barH);
  ctx.fillStyle = "#64748b";
  ctx.fillRect(barX + ps4W, barY, barW - ps4W, barH);

  ctx.fillStyle = "#e2e8f0";
  ctx.font = "600 14px system-ui, sans-serif";
  ctx.fillText(`PS4: ${s.ps4Count} (${Math.round(ps4Ratio * 100)}%)   |   PS5: ${s.ps5Count} (${Math.round((1 - ps4Ratio) * 100)}%)`, barX, barY + 52);

  // Top Genre Tags + Date Footer
  ctx.fillStyle = "#94a3b8";
  ctx.font = "600 15px system-ui, sans-serif";
  ctx.fillText(`Top Genres: ${s.topTags.length ? s.topTags.join(" · ") : "Action · Adventure"}`, barX, 444);

  ctx.fillStyle = "#64748b";
  ctx.font = "500 13px ui-monospace, Consolas, monospace";
  ctx.fillText(`Generated ${todayIsoDate()} · DiscVault Physical Tracker`, barX, 494);
}

function renderAllTables() {
  const ps4Rows = state.wishlistRows.filter((r) => r.game.platform === "PS4");
  const ps5Rows = state.wishlistRows.filter((r) => r.game.platform === "PS5");
  document.getElementById("badge-ps4").textContent = String(ps4Rows.length);
  document.getElementById("badge-ps5").textContent = String(ps5Rows.length);
  document.getElementById("badge-insights").textContent = String(state.insights.length);

  buildCatalogTableRows(document.getElementById("tbody-ps4"), ps4Rows);
  buildCatalogTableRows(document.getElementById("tbody-ps5"), ps5Rows);
  renderPurchasedTable();
}

function renderInsights() {
  state.insightsDirty = false;
  const grid = document.getElementById("insights-grid");
  document.getElementById("badge-insights").textContent = String(state.insights.length);
  if (!state.insights.length) {
    grid.innerHTML = `
      <div class="insight-card">
        <span class="insight-badge">Waiting for Data</span>
        <h3>No Insights Computed Yet</h3>
        <p>Run "Refresh Now" or Quick Search games across IN / UK / IE / SG to automatically surface Cheaper in India deals, bundle comparisons, rare in-stock discs, and target hits.</p>
      </div>
    `;
    return;
  }

  grid.innerHTML = state.insights
    .map((card) => {
      const linksHtml = (card.links || [])
        .map(
          (lnk) => `
          <a class="btn btn-xs btn-secondary"
             href="${escapeHtml(lnk.url)}"
             target="_blank"
             rel="noopener noreferrer">
            ${escapeHtml(lnk.label)} · ${escapeHtml(lnk.store)} ↗
          </a>
        `
        )
        .join("");

      return `
        <article class="insight-card" data-type="${escapeHtml(card.type)}">
          <span class="insight-badge">${escapeHtml(card.badge)}</span>
          <h3>${escapeHtml(card.title)}</h3>
          <p>${escapeHtml(card.summary)}</p>
          <div class="insight-links">${linksHtml}</div>
        </article>
      `;
    })
    .join("");
}

const DEDUPE_ROMAN_MAP = {
  ii: "2",
  iii: "3",
  iv: "4",
  v: "5",
  vi: "6",
  vii: "7",
  viii: "8",
  ix: "9",
  x: "10",
  xv: "15",
};

const DEDUPE_EDITION_RE =
  /\b(?:game of the year edition|game of the year|goty edition|goty|game of the yorha edition|game of the yorha|royal edition|definitive edition|complete edition|director s cut|directors cut|10th anniversary bundle|anniversary edition|anniversary|collector s edition|collectors edition|special edition|deluxe edition|ultimate edition|standard edition|remastered|remake|playstation\s*[45]|ps\s*[45])\b/g;

function normalizeTitleForDedupe(title) {
  let s = String(title || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/['’]/g, "")
    .replace(/[–-]/g, " ")
    .replace(/[^a-z0-9\s]/g, " ")
    .trim();
  if (!s) return "";
  const toks = s.split(/\s+/).map((t) => DEDUPE_ROMAN_MAP[t] || t);
  if (toks.length >= 2 && toks[toks.length - 1] === "i") {
    toks[toks.length - 1] = "1";
  }
  for (let i = 0; i < toks.length - 1; i++) {
    if (["part", "vol", "volume", "chapter"].includes(toks[i]) && toks[i + 1] === "i") {
      toks[i + 1] = "1";
    }
  }
  s = toks.join(" ");
  s = s.replace(/\bpart\s+(\d+)\b/g, "$1");
  s = s.replace(DEDUPE_EDITION_RE, " ");
  s = s.replace(/\bedition\b/g, " ");
  let cleaned = s.trim().split(/\s+/).filter(Boolean);
  if (cleaned.length > 1 && cleaned[0] === "the") {
    cleaned = cleaned.slice(1);
  }
  return cleaned.join(" ");
}

function findDuplicateTitleMatches(title, platform = null) {
  const norm = normalizeTitleForDedupe(title);
  if (!norm) return [];
  const indexed = state.dedupeIndex.get(norm);
  if (indexed) {
    return indexed
      .map((m) => ({
        ...m,
        samePlatform: !platform || m.platform === platform,
      }))
      .sort((a, b) => Number(b.samePlatform) - Number(a.samePlatform));
  }
  const matches = [];
  for (const r of state.allUnownedWishlistRows) {
    if (normalizeTitleForDedupe(r.game.title) === norm) {
      matches.push({
        id: r.game.id,
        title: r.game.title,
        platform: r.game.platform,
        source: "Wishlist / Catalog",
        samePlatform: !platform || r.game.platform === platform,
      });
    }
  }
  for (const p of state.purchased) {
    if (normalizeTitleForDedupe(p.title) === norm) {
      matches.push({
        id: p.id,
        title: p.title,
        platform: p.platform || "PS4",
        source: "Purchased",
        samePlatform: !platform || (p.platform || "PS4") === platform,
      });
    }
  }
  matches.sort((a, b) => Number(b.samePlatform) - Number(a.samePlatform));
  return matches;
}

function normalizeSearchKey(text) {
  return String(text || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function slugifyGameId(title, platform) {
  const base = String(title || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return `${base || "game"}-${String(platform || "PS4").toLowerCase()}`;
}

function hasExactCatalogOrOwnedMatch(query) {
  const normRaw = normalizeSearchKey(query);
  if (!normRaw) return false;
  if (findDuplicateTitleMatches(query).length > 0) return true;
  for (const r of state.allUnownedWishlistRows) {
    if (normalizeSearchKey(r.game.title) === normRaw) return true;
  }
  for (const p of state.purchased) {
    if (normalizeSearchKey(p.title) === normRaw) return true;
  }
  return false;
}

/* Quick Live Search (Local API or Static Snapshot) */
async function handleQuickSearch(event) {
  event.preventDefault();
  const input = document.getElementById("quick-search-input");
  const btn = document.getElementById("quick-search-btn");
  const section = document.getElementById("quick-search-section");
  const meta = document.getElementById("quick-results-meta");

  const q = input.value.trim();
  if (!q) {
    if (!section.hidden) {
      section.hidden = true;
      state.lastQuickSearch = null;
      state.quickAddExpanded = false;
      announce("Cleared search results");
    }
    input.focus();
    return;
  }

  state.quickAddExpanded = !hasExactCatalogOrOwnedMatch(q);

  if (state.staticMode) {
    const qLow = q.toLowerCase();
    const matchedOffers = [];
    for (const row of state.allUnownedWishlistRows) {
      const g = row.game;
      const gameMatches = g.title.toLowerCase().includes(qLow);
      const bucket = state.staticOffersById[g.id];
      const allG = bucket ? [...(bucket.in_stock || []), ...(bucket.out_of_stock || [])] : [];
      for (const off of allG) {
        if (gameMatches || off.title.toLowerCase().includes(qLow)) {
          matchedOffers.push(off);
        }
      }
    }
    matchedOffers.sort((a, b) => a.price_inr - b.price_inr);
    const ownedMatches = state.purchased.filter((p) => p.title.toLowerCase().includes(qLow));
    const ownedNote = ownedMatches.length
      ? ` · Already owned: ${ownedMatches.map((p) => `${p.title} (${p.platform})`).join(", ")}`
      : "";

    section.hidden = false;
    renderQuickSearchResults({
      raw_query: q,
      query: `${q}${ownedNote}`,
      fx_rates: state.fxRates,
      best_overall: pickBestOffer(matchedOffers),
      best_ps4: pickBestOffer(matchedOffers, null, null, "PS4"),
      best_ps5: pickBestOffer(matchedOffers, null, null, "PS5"),
      best_in: pickBestOffer(matchedOffers, "IN"),
      best_uk: pickBestOffer(matchedOffers, "UK"),
      best_ie: pickBestOffer(matchedOffers, "IE"),
      best_sg: pickBestOffer(matchedOffers, "SG"),
      best_new: pickBestOffer(matchedOffers, "IN", "new") || pickBestOffer(matchedOffers, null, "new"),
      in_stock_items: matchedOffers,
      out_of_stock_items: [],
      store_statuses: [],
    });
    announce(`Found ${matchedOffers.length} matching offers for ${q}`);
    return;
  }

  btn.disabled = true;
  btn.textContent = "Scraping…";
  section.hidden = false;
  meta.textContent = `Live-scraping all regional stores (PS4 & PS5) for "${q}"…`;
  document.getElementById("quick-best-grid").innerHTML = "";
  document.getElementById("quick-store-badges").innerHTML = "";
  document.getElementById("quick-instock-body").innerHTML = `<tr><td colspan="6" class="muted">Querying CeX IN/UK/IE, GameLoot, GameNation, Dacby, HGWorld, Console Garage, GEX, Rarewaves, The Game Collection, Cash Converters UK, Tradezone SG, Toy Or Game, Shopitree, Qisahn SG, Amazon.in, Flipkart, Mx2Games…</td></tr>`;

  try {
    const res = await apiJson(`/api/search?q=${encodeURIComponent(q)}&platform=ALL`);
    res.raw_query = q;
    if (res.fx_rates) {
      state.fxRates = res.fx_rates;
      renderFxBadge();
    }
    renderQuickSearchResults(res);
    announce(`Found ${res.in_stock_items.length} in-stock listings for ${q}`);
    loadHealth();
    loadWishlistAndInsights();
  } catch (err) {
    renderQuickSearchResults({
      raw_query: q,
      query: q,
      in_stock_items: [],
      out_of_stock_items: [],
      store_statuses: [],
    });
    meta.textContent = `Search for "${q}" finished offline/unavailable (${err.message}). You can add it below.`;
  } finally {
    btn.disabled = false;
    btn.innerHTML = SEARCH_BTN_HTML;
  }
}

function renderQuickAddDuplicateWarning() {
  const warnEl = document.getElementById("qa-duplicate-warn");
  const titleEl = document.getElementById("qa-title");
  const platEl = document.getElementById("qa-platform");
  if (!warnEl || !titleEl) return;

  const title = titleEl.value.trim();
  const platform = platEl?.value || "PS4";
  if (!title) {
    warnEl.hidden = true;
    warnEl.innerHTML = "";
    return;
  }
  const matches = findDuplicateTitleMatches(title, platform);
  const samePlat = matches.filter((m) => m.samePlatform);
  if (samePlat.length) {
    const first = samePlat[0];
    warnEl.hidden = false;
    warnEl.innerHTML = `
      <span>Possible duplicate already in ${escapeHtml(first.source)} (${escapeHtml(first.platform)}): <strong>${escapeHtml(first.title)}</strong></span>
      <label class="qa-force-label">
        <input type="checkbox" id="qa-force-add">
        <span>Add anyway</span>
      </label>
    `;
    return;
  }
  if (matches.length) {
    const first = matches[0];
    warnEl.hidden = false;
    warnEl.innerHTML = `<span>Also tracked on ${escapeHtml(first.platform)} in ${escapeHtml(first.source)}: <strong>${escapeHtml(first.title)}</strong></span>`;
    return;
  }
  warnEl.hidden = true;
  warnEl.innerHTML = "";
}

function updateQuickAddPanelUI(rawQuery) {
  const panel = document.getElementById("quick-add-panel");
  const titleIn = document.getElementById("qa-title");
  const echoEl = document.getElementById("qa-query-echo");
  const destSel = document.getElementById("qa-dest");
  const paidWrap = document.getElementById("qa-paid-wrap");
  if (!panel) return;
  const cleanQ = String(rawQuery || "").trim();
  panel.hidden = !state.quickAddExpanded;
  if (echoEl) echoEl.textContent = cleanQ || "New Game";
  if (titleIn && cleanQ && state.quickAddExpanded) {
    titleIn.value = cleanQ;
  }
  if (paidWrap && destSel) {
    paidWrap.hidden = destSel.value !== "purchased";
  }
  renderQuickAddDuplicateWarning();
}

function renderQuickSearchResults(res) {
  state.lastQuickSearch = res;
  const rawQuery = res.raw_query || res.query || "";
  updateQuickAddPanelUI(rawQuery);
  const meta = document.getElementById("quick-results-meta");
  meta.textContent = `${res.query} (PS4 & PS5) — ${res.in_stock_items.length} in stock, ${res.out_of_stock_items.length} out of stock`;

  const bestCards = [
    { label: "Cheapest Overall (In Stock)", item: res.best_overall, cls: "highlight" },
    { label: "Best PS4 (In Stock)", item: res.best_ps4, cls: "" },
    { label: "Best PS5 (In Stock)", item: res.best_ps5, cls: "" },
    { label: "Best India (In Stock)", item: res.best_in, cls: "" },
    { label: "Best UK (In Stock)", item: res.best_uk, cls: "" },
    { label: "Best Ireland (In Stock)", item: res.best_ie, cls: "" },
    { label: "Best SG (In Stock)", item: res.best_sg, cls: "" },
    { label: "Best New / Sealed", item: res.best_new, cls: "" },
  ];

  document.getElementById("quick-best-grid").innerHTML = bestCards
    .map((c) => {
      if (!c.item) {
        return `
          <div class="best-card">
            <span class="best-label">${escapeHtml(c.label)}</span>
            <span class="oos-badge">✕ None In Stock</span>
          </div>
        `;
      }
      return `
        <div class="best-card ${c.cls}">
          <span class="best-label">${escapeHtml(c.label)}</span>
          <span class="best-price">${escapeHtml(formatCombinedPrice(c.item))}</span>
          <a class="best-store-link" href="${escapeHtml(c.item.url)}" target="_blank" rel="noopener noreferrer">
            ${escapeHtml(c.item.store)} · ${escapeHtml(c.item.platform)} (${escapeHtml(c.item.condition.toUpperCase())}) ↗
          </a>
          <span class="muted" style="font-size:0.73rem">${escapeHtml(c.item.stock_detail)}</span>
        </div>
      `;
    })
    .join("");

  document.getElementById("quick-store-badges").innerHTML = (res.store_statuses || [])
    .map((st) => {
      const cls = st.status === "ok" || st.status === "empty" ? "ok" : st.status;
      return `<span class="health-pill ${cls}" title="${escapeHtml(st.message)}">${escapeHtml(st.store)}: ${escapeHtml(st.status)} (${st.in_stock_count}/${st.count})</span>`;
    })
    .join("");

  const inBody = document.getElementById("quick-instock-body");
  if (!res.in_stock_items.length) {
    inBody.innerHTML = `<tr><td colspan="6" class="muted">No verified in-stock listings found right now.</td></tr>`;
  } else {
    inBody.innerHTML = res.in_stock_items
      .map(
        (it) => `
        <tr>
          <td><strong>${escapeHtml(it.store)}</strong> <span class="tag-chip">${escapeHtml(it.region)}</span></td>
          <td><span class="tag-chip ${it.platform === "PS5" ? "plat-ps5" : "plat-ps4"}">${escapeHtml(it.platform)}</span></td>
          <td>${escapeHtml(it.title)}</td>
          <td><span class="tag-chip">${escapeHtml(it.condition.toUpperCase())}</span></td>
          <td><span class="stock-badge in">✓ ${escapeHtml(it.stock_detail)}</span></td>
          <td>${renderPricePill(it)}</td>
        </tr>
      `
      )
      .join("");
  }

  document.getElementById("quick-oos-count").textContent = String(res.out_of_stock_items.length);
  const oosDetails = document.getElementById("quick-oos-details");
  if (state.staticMode && !res.out_of_stock_items.length) {
    oosDetails.hidden = true;
  } else {
    oosDetails.hidden = false;
  }
  const oosBody = document.getElementById("quick-oos-body");
  oosBody.innerHTML = res.out_of_stock_items
    .map(
      (it) => `
      <tr>
        <td>${escapeHtml(it.store)} <span class="tag-chip">${escapeHtml(it.region)}</span></td>
        <td><span class="tag-chip ${it.platform === "PS5" ? "plat-ps5" : "plat-ps4"}">${escapeHtml(it.platform)}</span></td>
        <td>${escapeHtml(it.title)}</td>
        <td>${escapeHtml(it.condition.toUpperCase())}</td>
        <td><span class="stock-badge out">✕ ${escapeHtml(it.stock_detail)}</span></td>
        <td><a href="${escapeHtml(it.url)}" target="_blank" rel="noopener noreferrer" class="oos-badge">${escapeHtml(formatCombinedPrice(it))} ↗</a></td>
      </tr>
    `
    )
    .join("");
}

/* Scrape All Progress & Polling */
function updateProgressUI(prog) {
  if (!prog || state.staticMode) return;
  const panel = document.getElementById("scrape-progress-panel");
  const startBtn = document.getElementById("scrape-all-btn");
  const stopBtn = document.getElementById("stop-scrape-btn");
  const txt = document.getElementById("scrape-progress-text");
  const cnt = document.getElementById("scrape-progress-counts");
  const bar = document.getElementById("scrape-progress-bar");

  if (prog.running) {
    panel.hidden = false;
    startBtn.disabled = true;
    startBtn.innerHTML = SCRAPE_RUNNING_HTML;
    stopBtn.hidden = false;
    txt.textContent = prog.status_text || "Scraping wishlist…";
    cnt.textContent = `${prog.completed_games} / ${prog.total_games} (${prog.in_stock_saved} in-stock found)`;
    bar.max = Math.max(prog.total_games, 1);
    bar.value = prog.completed_games;
    startPollingScrape();
  } else {
    startBtn.disabled = false;
    startBtn.innerHTML = SCRAPE_BTN_HTML;
    stopBtn.hidden = true;
    if (prog.finished_at) {
      renderSnapshotTimestampPill(prog.finished_at, false);
    }
    if (prog.finished_at && prog.total_games > 0) {
      panel.hidden = false;
      txt.textContent = `${prog.status_text} · ${prog.in_stock_saved} in-stock / ${prog.items_saved} total`;
      cnt.textContent = `${prog.completed_games} / ${prog.total_games}`;
      bar.max = Math.max(prog.total_games, 1);
      bar.value = prog.completed_games;
    } else {
      panel.hidden = true;
    }
    stopPollingScrape();
  }
}

function startPollingScrape() {
  if (state.pollTimer) return;
  state.pollTimer = setInterval(async () => {
    try {
      const prog = await apiJson("/api/scrape/status");
      updateProgressUI(prog);
      if (!prog.running) {
        await loadWishlistAndInsights();
        await loadHealth();
        announce("Scrape completed");
      } else if (prog.completed_games % 3 === 0) {
        await loadWishlistAndInsights();
      }
    } catch (err) {
      console.error("Poll error:", err);
    }
  }, 2000);
}

function stopPollingScrape() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

async function startScrapeAll() {
  if (state.staticMode) return;
  const startBtn = document.getElementById("scrape-all-btn");
  if (startBtn) {
    startBtn.disabled = true;
    startBtn.innerHTML = SCRAPE_RUNNING_HTML;
  }
  try {
    const res = await apiJson("/api/scrape/all", { method: "POST" });
    updateProgressUI(res.progress);
    announce("Started scraping all wishlist games");
  } catch (err) {
    if (startBtn) {
      startBtn.disabled = false;
      startBtn.innerHTML = SCRAPE_BTN_HTML;
    }
    announce(`Failed to start scrape: ${err.message}`);
  }
}

async function stopScrapeAll() {
  if (state.staticMode) return;
  const res = await apiJson("/api/scrape/stop", { method: "POST" });
  updateProgressUI(res.progress);
}

async function quitApp() {
  if (state.staticMode) return;
  if (!confirm("Shut down the local DiscVault backend server?")) return;
  try {
    await apiJson("/api/shutdown", { method: "POST" });
  } catch {
    // Expected if server exits immediately
  }
  stopPollingScrape();
  document.getElementById("shutdown-banner").hidden = false;
}

/* Single Game Scrape & Details Modal */
async function scrapeSingleGame(wishlistId) {
  if (state.staticMode) return;
  announce("Scraping game...");
  const btn = document.querySelector(`button[data-scrape-id="${CSS.escape(wishlistId)}"]`);
  if (btn) {
    btn.disabled = true;
    btn.textContent = "…";
  }
  try {
    await apiJson(`/api/scrape/game/${encodeURIComponent(wishlistId)}`, { method: "POST" });
    await loadWishlistAndInsights();
    await loadHealth();
    if (state.activeDetailId === wishlistId) {
      await openGameDetail(wishlistId);
    }
    announce("Updated game prices");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "↻";
    }
  }
}

async function togglePersonalWishlist(game, nextVal) {
  const targetVal = typeof nextVal === "boolean" ? nextVal : !isGameInPersonalWishlist(game);
  if (!state.staticMode) {
    await apiJson(`/api/wishlist/${encodeURIComponent(game.id)}/personal`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ in_personal_wishlist: targetVal }),
    });
    await loadWishlistAndInsights();
    showToast(
      targetVal ? `Added ${game.title} to My Wishlist` : `Removed ${game.title} from My Wishlist`,
      "success",
      3500
    );
    return;
  }

  const cfg = state.userConfig || loadUserConfig();
  cfg.personalWishlistOverrides[game.id] = targetVal;
  saveUserConfig();
  recomputeAndRenderViews();
  announce(targetVal ? `Added ${game.title} to My Wishlist` : `Removed ${game.title} from My Wishlist`);

  const pat = getGhPat();
  if (pat) {
    enqueueGitHubSync(async () => {
      try {
        const res = await ghMutateJsonFile(
          "data/wishlist.json",
          (items) => {
            const idx = items.findIndex((it) => it && it.id === game.id);
            if (idx === -1) return { changed: false, items };
            const copy = [...items];
            copy[idx] = { ...copy[idx], in_personal_wishlist: targetVal };
            return { changed: true, items: copy };
          },
          `Update wishlist.json from DiscVault web (${game.title})`,
          pat
        );
        void res;
        showToast("Synced to GitHub", "success", 3500);
      } catch (err) {
        showToast(`GitHub sync failed: ${err.message}`, "error", 6500);
      }
    });
  }
}

async function markGameAsPurchased(game, priceVal, storeVal, dateVal) {
  const record = {
    id: game.id,
    title: game.title,
    platform: game.platform,
    ...(priceVal != null ? { price_paid_inr: Number(priceVal), purchase_price_inr: Number(priceVal), price_paid_raw: `₹${Math.round(Number(priceVal)).toLocaleString("en-IN")}` } : {}),
    disc_status: game.disc_status || "complete",
    notes: game.notes || "",
    ...(storeVal ? { store: storeVal } : {}),
    purchased_at: dateVal || todayIsoDate(),
    ...(game.year != null ? { year: game.year } : {}),
    ...(game.category ? { category: game.category } : {}),
    ...(Array.isArray(game.tags) && game.tags.length ? { tags: game.tags } : {}),
    ...(game.cover_url ? { cover_url: game.cover_url } : {}),
    ...(game.psn_in_url ? { psn_in_url: game.psn_in_url } : {}),
    ...(game.psn_concept_id ? { psn_concept_id: game.psn_concept_id } : {}),
    ...(game.priority_rank != null ? { priority_rank: Number(game.priority_rank) } : {}),
    ...(game.steam_url ? { steam_url: game.steam_url } : {}),
    ...(game.steam_appid != null ? { steam_appid: Number(game.steam_appid) } : {}),
    ...(game.hltb_main_hrs != null ? { hltb_main_hrs: Number(game.hltb_main_hrs) } : {}),
    ...(game.hltb_extra_hrs != null ? { hltb_extra_hrs: Number(game.hltb_extra_hrs) } : {}),
    ...(game.developer ? { developer: game.developer } : {}),
    ...(game.title_id ? { title_id: game.title_id } : {}),
    ...(game.offline_status ? { offline_status: game.offline_status } : {}),
    ...(game.offline_note ? { offline_note: game.offline_note } : {}),
  };

  if (!state.staticMode) {
    await apiJson("/api/purchased", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(record),
    });
    await loadWishlistAndInsights();
    announce(`Moved ${game.title} to Collection / Purchased`);
    await openGameDetail(game.id);
    return;
  }

  const cfg = state.userConfig || loadUserConfig();
  cfg.purchasedOverrides = (cfg.purchasedOverrides || []).filter((p) => p.id !== game.id);
  cfg.purchasedOverrides.push(record);
  cfg.unpurchasedSeedIds = (cfg.unpurchasedSeedIds || []).filter((id) => id !== game.id);
  saveUserConfig();
  recomputeAndRenderViews();
  announce(`Moved ${game.title} to Collection / Purchased`);
  await openGameDetail(game.id);

  const pat = getGhPat();
  if (pat) {
    enqueueGitHubSync(async () => {
      try {
        let removedMeta = null;
        await ghMutateJsonFile(
          "data/wishlist.json",
          (items) => {
            const match = items.find((it) => it && it.id === game.id);
            if (!match) return { changed: false, items };
            removedMeta = match;
            return {
              changed: true,
              items: items.filter((it) => it && it.id !== game.id),
            };
          },
          `Move ${game.title} to purchased from DiscVault web`,
          pat
        );

        await ghMutateJsonFile(
          "data/purchased.json",
          (items) => {
            const fullRecord = {
              id: record.id,
              title: record.title,
              platform: record.platform,
              ...(record.price_paid_inr != null ? { price_paid_inr: record.price_paid_inr, purchase_price_inr: record.price_paid_inr, price_paid_raw: record.price_paid_raw } : {}),
              disc_status: record.disc_status || "complete",
              notes: record.notes || "",
              ...(record.store ? { store: record.store } : {}),
              ...(record.purchased_at ? { purchased_at: record.purchased_at } : {}),
              ...(removedMeta?.year != null ? { year: removedMeta.year } : record.year != null ? { year: record.year } : {}),
              ...(removedMeta?.category ? { category: removedMeta.category } : record.category ? { category: record.category } : {}),
              ...(Array.isArray(removedMeta?.tags) && removedMeta.tags.length ? { tags: removedMeta.tags } : record.tags ? { tags: record.tags } : {}),
              ...(Array.isArray(removedMeta?.aliases) && removedMeta.aliases.length ? { aliases: removedMeta.aliases } : {}),
              ...(Array.isArray(removedMeta?.exclude_keywords) && removedMeta.exclude_keywords.length ? { exclude_keywords: removedMeta.exclude_keywords } : {}),
              ...(removedMeta?.cover_url ? { cover_url: removedMeta.cover_url } : record.cover_url ? { cover_url: record.cover_url } : {}),
              ...(removedMeta && typeof removedMeta.in_personal_wishlist === "boolean" ? { in_personal_wishlist: removedMeta.in_personal_wishlist } : {}),
              ...(Array.isArray(removedMeta?.presets) && removedMeta.presets.length ? { presets: removedMeta.presets } : {}),
              ...(removedMeta?.relevance_tier != null ? { relevance_tier: removedMeta.relevance_tier } : {}),
              ...((removedMeta?.priority_rank ?? record.priority_rank) != null ? { priority_rank: Number(removedMeta?.priority_rank ?? record.priority_rank) } : {}),
              ...((removedMeta?.psn_in_url || record.psn_in_url) ? { psn_in_url: removedMeta?.psn_in_url || record.psn_in_url } : {}),
              ...((removedMeta?.steam_url || record.steam_url) ? { steam_url: removedMeta?.steam_url || record.steam_url } : {}),
              ...((removedMeta?.steam_appid ?? record.steam_appid) != null ? { steam_appid: Number(removedMeta?.steam_appid ?? record.steam_appid) } : {}),
              ...((removedMeta?.hltb_main_hrs ?? record.hltb_main_hrs) != null ? { hltb_main_hrs: Number(removedMeta?.hltb_main_hrs ?? record.hltb_main_hrs) } : {}),
              ...((removedMeta?.hltb_extra_hrs ?? record.hltb_extra_hrs) != null ? { hltb_extra_hrs: Number(removedMeta?.hltb_extra_hrs ?? record.hltb_extra_hrs) } : {}),
              ...((removedMeta?.developer || record.developer) ? { developer: removedMeta?.developer || record.developer } : {}),
              ...((removedMeta?.title_id || record.title_id) ? { title_id: removedMeta?.title_id || record.title_id } : {}),
              ...((removedMeta?.offline_status || record.offline_status) ? { offline_status: removedMeta?.offline_status || record.offline_status } : {}),
              ...((removedMeta?.offline_note || record.offline_note) ? { offline_note: removedMeta?.offline_note || record.offline_note } : {}),
            };
            const filtered = items.filter((p) => p && p.id !== record.id);
            filtered.push(fullRecord);
            filtered.sort((a, b) => collator.compare(a.platform || "", b.platform || "") || collator.compare(a.title || "", b.title || ""));
            return { changed: true, items: filtered };
          },
          `Update purchased.json from DiscVault web`,
          pat
        );
        showToast("Synced to GitHub", "success", 3500);
      } catch (err) {
        showToast(`GitHub sync failed: ${err.message}`, "error", 6500);
      }
    });
  }
}

async function updatePurchasedMetadata(
  purchaseRecord,
  nextPaidInr,
  nextStatus,
  nextNotes,
  nextPlayStatus = null,
  reopenModal = true
) {
  const cleanNotes = String(nextNotes || "").trim();
  const validStatus = nextStatus || "complete";
  const validPlayStatus = playStatusMeta(nextPlayStatus ?? purchaseRecord.play_status).value;
  if (!state.staticMode) {
    await apiJson(`/api/purchased/${encodeURIComponent(purchaseRecord.id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        price_paid_inr: nextPaidInr,
        ...(nextPaidInr != null ? { price_paid_raw: `₹${Math.round(nextPaidInr).toLocaleString("en-IN")}` } : {}),
        disc_status: validStatus,
        play_status: validPlayStatus,
        notes: cleanNotes,
      }),
    });
    await loadWishlistAndInsights();
    showToast(`Updated ${purchaseRecord.title}`, "success", 3200);
    if (reopenModal) await openGameDetail(purchaseRecord.id);
    return;
  }

  const cfg = state.userConfig || loadUserConfig();
  const updatedRec = sanitizePurchasedList([
    {
      ...purchaseRecord,
      ...(nextPaidInr != null
        ? {
            price_paid_inr: nextPaidInr,
            purchase_price_inr: nextPaidInr,
            price_paid_raw:
              purchaseRecord.price_paid_inr === nextPaidInr && purchaseRecord.price_paid_raw
                ? purchaseRecord.price_paid_raw
                : `₹${Math.round(nextPaidInr).toLocaleString("en-IN")}`,
          }
        : {}),
      disc_status: validStatus,
      play_status: validPlayStatus,
      notes: cleanNotes,
    },
  ])[0];
  cfg.purchasedOverrides = (cfg.purchasedOverrides || []).filter((p) => p.id !== purchaseRecord.id);
  cfg.purchasedOverrides.push(updatedRec);
  saveUserConfig();
  recomputeAndRenderViews();
  showToast(`Updated ${purchaseRecord.title}`, "success", 3200);
  if (reopenModal) await openGameDetail(purchaseRecord.id);

  const pat = getGhPat();
  if (pat) {
    enqueueGitHubSync(async () => {
      try {
        await ghMutateJsonFile(
          "data/purchased.json",
          (items) => {
            const idx = items.findIndex((p) => p && p.id === purchaseRecord.id);
            if (idx === -1) return { changed: false, items };
            const copy = [...items];
            copy[idx] = {
              ...copy[idx],
              disc_status: validStatus,
              play_status: validPlayStatus,
              notes: cleanNotes,
              ...(updatedRec.price_paid_inr != null
                ? {
                    price_paid_inr: updatedRec.price_paid_inr,
                    purchase_price_inr: updatedRec.price_paid_inr,
                    price_paid_raw: updatedRec.price_paid_raw,
                  }
                : {}),
            };
            return { changed: true, items: copy };
          },
          `Update ${purchaseRecord.title} disc/play status from DiscVault web`,
          pat
        );
        showToast("Synced to GitHub", "success", 3500);
      } catch (err) {
        showToast(`GitHub sync failed: ${err.message}`, "error", 6500);
      }
    });
  }
}

async function addNewGameFromQuickSearch(event) {
  event.preventDefault();
  const titleEl = document.getElementById("qa-title");
  const platEl = document.getElementById("qa-platform");
  const destEl = document.getElementById("qa-dest");
  const paidEl = document.getElementById("qa-paid-price");
  const submitBtn = document.getElementById("qa-submit-btn");

  const title = (titleEl?.value || "").trim();
  if (!title) {
    titleEl?.focus();
    return;
  }
  const platform = platEl?.value === "PS5" ? "PS5" : "PS4";
  const dest = destEl?.value || "my_wishlist";
  const rawPaid = (paidEl?.value || "").trim();
  const paidVal = rawPaid !== "" && Number.isFinite(Number(rawPaid)) ? Number(rawPaid) : null;
  const slug = slugifyGameId(title, platform);
  const samePlatDupes = findDuplicateTitleMatches(title, platform).filter((m) => m.samePlatform);
  const forceCb = document.getElementById("qa-force-add");
  const forceAdd = Boolean(forceCb?.checked);

  if (samePlatDupes.length && !forceAdd) {
    renderQuickAddDuplicateWarning();
    const cbAfter = document.getElementById("qa-force-add");
    cbAfter?.focus();
    showToast(
      `Already exists in ${samePlatDupes[0].source} (${samePlatDupes[0].platform}): "${samePlatDupes[0].title}". Check "Add anyway" to confirm.`,
      "warn",
      4500
    );
    return;
  }

  if (submitBtn) submitBtn.disabled = true;
  try {
    if (dest === "purchased") {
      const rec = {
        id: slug,
        title,
        platform,
        ...(paidVal != null
          ? {
              price_paid_inr: paidVal,
              purchase_price_inr: paidVal,
              price_paid_raw: `₹${Math.round(paidVal).toLocaleString("en-IN")}`,
            }
          : {}),
        disc_status: "complete",
        notes: "",
        category: "Popular Third-Party (AAA)",
        force: forceAdd,
      };
      if (!state.staticMode) {
        await apiJson("/api/purchased", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(rec),
        });
        await loadWishlistAndInsights();
        showToast(`Added ${title} (${platform}) to Purchased`, "success", 3800);
      } else {
        const cfg = state.userConfig || loadUserConfig();
        cfg.purchasedOverrides = (cfg.purchasedOverrides || []).filter((p) => p.id !== slug);
        cfg.purchasedOverrides.push(sanitizePurchasedList([rec])[0]);
        saveUserConfig();
        recomputeAndRenderViews();
        showToast(`Added ${title} (${platform}) to Purchased`, "success", 3800);
        const pat = getGhPat();
        if (pat) {
          enqueueGitHubSync(async () => {
            try {
              await ghMutateJsonFile(
                "data/purchased.json",
                (items) => {
                  const filtered = items.filter((p) => p && p.id !== slug);
                  filtered.push(rec);
                  filtered.sort((a, b) => collator.compare(a.platform || "", b.platform || "") || collator.compare(a.title || "", b.title || ""));
                  return { changed: true, items: filtered };
                },
                `Add ${title} (${platform}) to purchased.json from DiscVault web`,
                pat
              );
              showToast("Synced to GitHub", "success", 3500);
            } catch (err) {
              showToast(`GitHub sync failed: ${err.message}`, "error", 6500);
            }
          });
        }
      }
    } else {
      const inPersonal = dest === "my_wishlist";
      const wlEntry = {
        id: slug,
        title,
        year: null,
        platform,
        category: "Popular Third-Party (AAA)",
        tags: [],
        aliases: [],
        exclude_keywords: [],
        cover_url: null,
        in_personal_wishlist: inPersonal,
        presets: ["Popular Third-Party (AAA)"],
        relevance_tier: 10,
      };
      if (!state.staticMode) {
        await apiJson("/api/wishlist", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...wlEntry, force: forceAdd }),
        });
        await loadWishlistAndInsights();
        showToast(
          `Added ${title} (${platform}) to ${inPersonal ? "My Wishlist" : "Master Catalog"}`,
          "success",
          3800
        );
      } else {
        if (!state.baseWishlistRows.some((r) => r.game.id === slug)) {
          state.baseWishlistRows.push({
            game: {
              id: slug,
              title,
              platform,
              category: wlEntry.category,
              presets: wlEntry.presets,
              in_personal_wishlist: inPersonal,
              relevance_tier: 10,
              tags: [],
              cover_url: null,
              year: null,
            },
            best_in_used: null,
            best_used_in: null,
            best_uk_used: null,
            best_sg_used: null,
            best_overall_used: null,
            best_new: null,
            best_overall_any: null,
            all_time_low: null,
            in_stock_count: 0,
            oos_count: 0,
            total_listings: 0,
            last_scraped: null,
            has_new_deal: false,
          });
        }
        recomputeAndRenderViews();
        showToast(
          `Added ${title} (${platform}) to ${inPersonal ? "My Wishlist" : "Master Catalog"}`,
          "success",
          3800
        );
        const pat = getGhPat();
        if (pat) {
          enqueueGitHubSync(async () => {
            try {
              await ghMutateJsonFile(
                "data/wishlist.json",
                (items) => {
                  if (items.some((e) => e && e.id === slug)) return { changed: false, items };
                  return { changed: true, items: [...items, wlEntry] };
                },
                `Add ${title} (${platform}) to wishlist.json from DiscVault web`,
                pat
              );
              showToast("Synced to GitHub", "success", 3500);
            } catch (err) {
              showToast(`GitHub sync failed: ${err.message}`, "error", 6500);
            }
          });
        }
      }
    }
    state.quickAddExpanded = false;
    updateQuickAddPanelUI(title);
  } catch (err) {
    showToast(`Could not add ${title}: ${err.message}`, "error", 5500);
  } finally {
    if (submitBtn) submitBtn.disabled = false;
  }
}

async function moveGameBackToWishlist(game) {
  if (!state.staticMode) {
    await apiJson(`/api/purchased/${encodeURIComponent(game.id)}`, { method: "DELETE" });
    await loadWishlistAndInsights();
    announce(`Moved ${game.title} back to Wishlist`);
    await openGameDetail(game.id);
    return;
  }

  const cfg = state.userConfig || loadUserConfig();
  cfg.purchasedOverrides = (cfg.purchasedOverrides || []).filter((p) => p.id !== game.id);
  if (state.serverPurchased.some((p) => p.id === game.id)) {
    if (!(cfg.unpurchasedSeedIds || []).includes(game.id)) {
      cfg.unpurchasedSeedIds = [...(cfg.unpurchasedSeedIds || []), game.id];
    }
  }
  saveUserConfig();
  recomputeAndRenderViews();
  announce(`Moved ${game.title} back to Wishlist`);
  await openGameDetail(game.id);

  const pat = getGhPat();
  if (pat) {
    enqueueGitHubSync(async () => {
      try {
        let removedPurchased = null;
        await ghMutateJsonFile(
          "data/purchased.json",
          (items) => {
            const target = items.find((p) => p && p.id === game.id);
            if (!target) return { changed: false, items };
            removedPurchased = target;
            return {
              changed: true,
              items: items.filter((p) => p && p.id !== game.id),
            };
          },
          `Update purchased.json from DiscVault web`,
          pat
        );

        await ghMutateJsonFile(
          "data/wishlist.json",
          (items) => {
            if (items.some((e) => e && e.id === game.id)) {
              return { changed: false, items };
            }
            const src = removedPurchased || game;
            const restored = {
              id: String(src.id),
              title: String(src.title),
              year: src.year ?? null,
              platform: src.platform || "PS4",
              category: src.category || "Popular Third-Party (AAA)",
              tags: Array.isArray(src.tags) ? src.tags : [],
              aliases: Array.isArray(src.aliases) ? src.aliases : [],
              exclude_keywords: Array.isArray(src.exclude_keywords) ? src.exclude_keywords : [],
              cover_url: src.cover_url ?? null,
              in_personal_wishlist: src.in_personal_wishlist !== false,
              presets: Array.isArray(src.presets) && src.presets.length ? src.presets : [src.category || "Popular Third-Party (AAA)"],
              relevance_tier: Number.isFinite(Number(src.relevance_tier)) ? Number(src.relevance_tier) : 10,
              ...(src.priority_rank != null ? { priority_rank: Number(src.priority_rank) } : {}),
              ...(src.psn_in_url ? { psn_in_url: src.psn_in_url } : {}),
              ...(src.steam_url ? { steam_url: src.steam_url } : {}),
              ...(src.steam_appid != null ? { steam_appid: Number(src.steam_appid) } : {}),
              ...(src.hltb_main_hrs != null ? { hltb_main_hrs: Number(src.hltb_main_hrs) } : {}),
              ...(src.hltb_extra_hrs != null ? { hltb_extra_hrs: Number(src.hltb_extra_hrs) } : {}),
              ...(src.developer ? { developer: src.developer } : {}),
              ...(src.title_id ? { title_id: src.title_id } : {}),
              ...(src.offline_status ? { offline_status: src.offline_status } : {}),
              ...(src.offline_note ? { offline_note: src.offline_note } : {}),
            };
            return { changed: true, items: [...items, restored] };
          },
          `Restore ${game.title} to wishlist.json from DiscVault web`,
          pat
        );
        showToast("Synced to GitHub", "success", 3500);
      } catch (err) {
        showToast(`GitHub sync failed: ${err.message}`, "error", 6500);
      }
    });
  }
}

async function updateGameTargetPrice(game, nextTargetInr) {
  const cleanVal =
    nextTargetInr != null && Number.isFinite(Number(nextTargetInr)) && Number(nextTargetInr) > 0
      ? Math.round(Number(nextTargetInr))
      : null;

  if (!state.staticMode) {
    await apiJson(`/api/wishlist/${encodeURIComponent(game.id)}/target`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target_price_inr: cleanVal }),
    });
    await loadWishlistAndInsights();
    showToast(
      cleanVal != null
        ? `Target price for ${game.title} set to ${formatInr(cleanVal)}`
        : `Cleared target price for ${game.title}`,
      "success",
      3200
    );
    await openGameDetail(game.id);
    return;
  }

  const cfg = state.userConfig || loadUserConfig();
  cfg.targetPriceOverrides = cfg.targetPriceOverrides || {};
  cfg.targetPriceOverrides[game.id] = cleanVal;
  saveUserConfig();
  recomputeAndRenderViews();
  showToast(
    cleanVal != null
      ? `Target price for ${game.title} set to ${formatInr(cleanVal)}`
      : `Cleared target price for ${game.title}`,
    "success",
    3200
  );
  await openGameDetail(game.id);

  const pat = getGhPat();
  if (pat) {
    enqueueGitHubSync(async () => {
      try {
        await ghMutateJsonFile(
          "data/wishlist.json",
          (items) => {
            const idx = items.findIndex((it) => it && it.id === game.id);
            if (idx === -1) return { changed: false, items };
            const copy = [...items];
            if (cleanVal != null) {
              copy[idx] = { ...copy[idx], target_price_inr: cleanVal };
            } else {
              const nextObj = { ...copy[idx] };
              delete nextObj.target_price_inr;
              copy[idx] = nextObj;
            }
            return { changed: true, items: copy };
          },
          cleanVal != null
            ? `Set target price ₹${cleanVal} for ${game.title} from DiscVault web`
            : `Clear target price for ${game.title} from DiscVault web`,
          pat
        );
        showToast("Synced to GitHub", "success", 3500);
      } catch (err) {
        showToast(`GitHub sync failed: ${err.message}`, "error", 6500);
      }
    });
  }
}

async function copyTextWithFeedback(text, tipEl) {
  if (!text) return;
  let ok = false;
  if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    try {
      await navigator.clipboard.writeText(text);
      ok = true;
    } catch {
      ok = false;
    }
  }
  if (!ok) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    ta.remove();
  }
  if (tipEl) {
    clearTimeout(state.copyTipTimer);
    tipEl.textContent = ok ? "Copied" : "Copy failed";
    tipEl.classList.add("is-visible");
    state.copyTipTimer = setTimeout(() => {
      tipEl.classList.remove("is-visible");
    }, 2000);
  }
  announce(ok ? "Copied stats summary to clipboard" : "Failed to copy stats summary");
}

async function openGameDetail(wishlistId) {
  state.activeDetailId = wishlistId;
  state.activeDetailContext = null;
  const dlg = document.getElementById("game-detail-dialog");
  const titleEl = document.getElementById("detail-modal-title");
  const subEl = document.getElementById("detail-modal-subtitle");
  const bodyEl = document.getElementById("detail-modal-body");

  titleEl.textContent = "Loading…";
  subEl.textContent = "";
  bodyEl.innerHTML = `<p class="muted">Loading latest prices…</p>`;
  if (!dlg.open) dlg.showModal();

  let data = null;
  if (!state.staticMode) {
    try {
      data = await apiJson(`/api/wishlist/${encodeURIComponent(wishlistId)}/details`);
    } catch {
      data = null;
    }
  }

  if (!data) {
    const row =
      state.allUnownedWishlistRows.find((r) => r.game.id === wishlistId) ||
      state.baseWishlistRows.find((r) => r.game.id === wishlistId);
    const pur = state.purchased.find((p) => p.id === wishlistId);
    const gameObj = row
      ? row.game
      : pur
      ? {
          id: pur.id,
          title: pur.title,
          platform: pur.platform || "PS4",
          category: pur.category || "Owned Collection",
          presets: pur.presets || [],
          in_personal_wishlist: pur.in_personal_wishlist !== false,
          tags: pur.tags || [],
          year: pur.year || null,
          cover_url: pur.cover_url || null,
          ps5_upgrade: pur.ps5_upgrade || "",
          ps5_upgrade_price_inr: pur.ps5_upgrade_price_inr != null ? Number(pur.ps5_upgrade_price_inr) : null,
          ps5_upgrade_note: pur.ps5_upgrade_note || "",
          ps5_perf: pur.ps5_perf || "",
          ps5_features: Array.isArray(pur.ps5_features) ? pur.ps5_features : [],
          psn_in_url: pur.psn_in_url || "",
          psn_concept_id: pur.psn_concept_id || "",
          priority_rank: pur.priority_rank != null ? Number(pur.priority_rank) : null,
          steam_url: pur.steam_url || "",
          steam_appid: pur.steam_appid != null ? Number(pur.steam_appid) : null,
          hltb_main_hrs: pur.hltb_main_hrs != null ? Number(pur.hltb_main_hrs) : null,
          hltb_extra_hrs: pur.hltb_extra_hrs != null ? Number(pur.hltb_extra_hrs) : null,
          developer: pur.developer || "",
          title_id: pur.title_id || "",
          offline_status: pur.offline_status || "",
          offline_note: pur.offline_note || "",
        }
      : null;

    if (!gameObj) {
      titleEl.textContent = "Game Not Found";
      bodyEl.innerHTML = `<p class="muted">Could not find listing details for this title.</p>`;
      return;
    }

    const staticBucket = state.staticOffersById[wishlistId] || { in_stock: [], out_of_stock: [] };
    data = {
      game: gameObj,
      in_stock: staticBucket.in_stock || [],
      out_of_stock: staticBucket.out_of_stock || [],
      all_time_low: row ? row.all_time_low : null,
      digital_psn_in: (row && row.digital_psn_in) || (pur && pur.digital_psn_in) || null,
      history: [],
    };
  }

  const g = data.game;
  const enabledStores = getEnabledStoreSet();
  const visibleInStock = (data.in_stock || []).filter((o) => offerAllowedByPrefs(o, enabledStores));
  const visibleOutStock = (data.out_of_stock || []).filter((o) => offerAllowedByPrefs(o, enabledStores));
  data = { ...data, in_stock: visibleInStock, out_of_stock: visibleOutStock };

  const purchaseRecord = state.purchased.find((p) => p.id === g.id) || null;
  const detailUpgBadge = buildUpgradeBadgeHtml(g);
  const detailPerfBadge = buildPerfBadgeHtml(g);
  const detailWave2Badges = buildWave2BadgesHtml(g);
  const detailTitleIdTxt = g.title_id ? `<span class="tag-chip mono">${escapeHtml(g.title_id)}</span>` : "";
  const compatNotesList = [];
  if (Array.isArray(g.ps5_features) && g.ps5_features.length) {
    compatNotesList.push(...g.ps5_features);
  }
  if (g.ps5_upgrade_note) {
    compatNotesList.push(g.ps5_upgrade_note);
  }
  if (g.offline_note) {
    compatNotesList.push(g.offline_note);
  }
  if (g.developer) {
    compatNotesList.push(`Dev: ${g.developer}`);
  }
  const detailNotesHtml = compatNotesList.length
    ? `<span class="muted" style="font-size:0.78rem">${escapeHtml(compatNotesList.join(" · "))}</span>`
    : "";
  const detailCompatHtml =
    detailUpgBadge || detailPerfBadge || detailWave2Badges || detailTitleIdTxt || detailNotesHtml
      ? `<div class="detail-compat-strip">${detailUpgBadge}${detailPerfBadge}${detailWave2Badges}${detailTitleIdTxt}${detailNotesHtml}</div>`
      : "";

  const psn = data.digital_psn_in || null;
  let detailPsnBarHtml = "";
  const psnRawCurr = psn && psn.current_price_inr != null ? Number(psn.current_price_inr) : null;
  const psnCurrVal = psnRawCurr != null && Number.isFinite(psnRawCurr) && psnRawCurr > 0 ? psnRawCurr : null;
  const psnRawBase = psn && psn.base_price_inr != null ? Number(psn.base_price_inr) : null;
  const psnBaseVal = psnRawBase != null && Number.isFinite(psnRawBase) && psnRawBase > 0 ? psnRawBase : null;
  if (psn && (psnCurrVal != null || psn.ps_plus_included)) {
    const hasSale = psnBaseVal != null && psnCurrVal != null && psnBaseVal > psnCurrVal;
    const mrpHtml = hasSale
      ? `<del class="psn-mrp" style="font-size:0.84rem"><span class="visually-hidden">MRP </span>${escapeHtml(formatInr(psnBaseVal))}</del>`
      : "";
    const currHtml =
      psnCurrVal != null
        ? `<strong style="font-family:var(--font-mono);color:#fff">${escapeHtml(formatInr(psnCurrVal))}</strong>`
        : psn.ps_plus_included
        ? `<span class="muted" style="font-size:0.85rem">Included with PS Plus</span>`
        : "";
    const discHtml =
      psnCurrVal != null && Number(psn.discount_pct) > 0
        ? `<span class="psn-disc">-${Math.round(Number(psn.discount_pct))}%</span>`
        : "";
    const plusHtml = psn.ps_plus_included ? `<span class="psn-plus-tag">PS Plus Included</span>` : "";
    let endsHtml = "";
    if (psnCurrVal != null && psn.discount_end_iso) {
      try {
        const dt = new Date(psn.discount_end_iso);
        if (!Number.isNaN(dt.getTime())) {
          endsHtml = `<span class="muted" style="font-size:0.78rem">Sale ends ${escapeHtml(dt.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }))}</span>`;
        }
      } catch {
        // ignore unparseable date
      }
    }
    const staleHtml = psn.stale ? `<span class="muted" style="font-size:0.75rem">(cached)</span>` : "";
    const bestPhysicalIn = (data.in_stock || []).find((o) => o.region === "IN" && o.condition === "used") || null;
    const digitalCheaperBadge =
      psnCurrVal != null &&
      psnCurrVal > 0 &&
      bestPhysicalIn &&
      Number.isFinite(Number(bestPhysicalIn.price_inr)) &&
      psnCurrVal < Number(bestPhysicalIn.price_inr)
        ? `<span class="tag-chip digital-cheaper-badge">Digital Cheaper than Used IN</span>`
        : "";
    const psnStoreUrl = psn.url || g.psn_in_url || "";
    const psnLinkHtml = psnStoreUrl
      ? `<a href="${escapeHtml(psnStoreUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-compact">Open PS Store IN ↗</a>`
      : "";
    detailPsnBarHtml = `
      <div id="detail-psn-bar" class="detail-psn-card">
        <div class="detail-psn-main">
          <div class="detail-psn-title-row">
            <strong>Digital (PSN India)</strong>
            ${psn.edition_title ? `<span class="muted" style="font-size:0.8rem">${escapeHtml(psn.edition_title)}</span>` : ""}
            ${plusHtml}
            ${digitalCheaperBadge}
            ${staleHtml}
          </div>
          <div class="detail-psn-price-row">
            ${mrpHtml}${currHtml}${discHtml}${endsHtml}
          </div>
        </div>
        ${psnLinkHtml}
      </div>
    `;
  }
  const isPurchased = Boolean(purchaseRecord);
  state.activeDetailContext = { game: g, data, isPurchased, purchaseRecord };
  const inPersonalWl = isGameInPersonalWishlist(g);

  const rescrapeBtn = document.getElementById("detail-rescrape-btn");
  if (rescrapeBtn) {
    rescrapeBtn.hidden = state.staticMode || isPurchased;
  }

  titleEl.textContent = `${g.title} (${g.platform})`;
  subEl.textContent = `${g.category}${g.year ? ` · ${g.year}` : ""}`;

  const atlStr = data.all_time_low
    ? `${formatCombinedPrice(data.all_time_low)} at ${data.all_time_low.store}`
    : "No historical ATL yet";

  const cheapestInStock = (data.in_stock || [])[0] || null;
  const bestInStock = pickBestOffer(data.in_stock || [], "IN");
  const currentTarget = getEffectiveTargetPrice(g);
  const targetHitInModal = Boolean(bestInStock && currentTarget != null && Number(bestInStock.price_inr) <= currentTarget);
  const suggestedPrice = cheapestInStock ? Math.round(cheapestInStock.price_inr) : "";
  const suggestedStore = cheapestInStock ? cheapestInStock.store : "";

  const stMeta = isPurchased ? discStatusMeta(purchaseRecord.disc_status) : null;
  const paidVal = isPurchased ? getPaidInr(purchaseRecord) : null;

  const hltbMainHrs = g.hltb_main_hrs != null && Number(g.hltb_main_hrs) > 0 ? Number(g.hltb_main_hrs) : null;
  const hltbExtraHrs = g.hltb_extra_hrs != null && Number(g.hltb_extra_hrs) > 0 ? Number(g.hltb_extra_hrs) : null;
  const refCostInr = isPurchased
    ? paidVal != null && Number(paidVal) > 0
      ? Number(paidVal)
      : null
    : bestInStock && Number(bestInStock.price_inr) > 0
    ? Number(bestInStock.price_inr)
    : null;
  const formatHltbHrs = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(1).replace(/\.0$/, ""));
  const HLTB_BAR_CAP = 90;
  const buildHltbTierRow = (label, hrs, isExtra) => {
    const hrsStr = formatHltbHrs(hrs);
    const barPct = Math.min(100, Math.max(4, Math.round((hrs / HLTB_BAR_CAP) * 100)));
    const rphHtml =
      refCostInr != null
        ? `<span class="hltb-rph">~₹${Math.round(refCostInr / hrs).toLocaleString("en-IN")}/hr</span>`
        : "";
    return `
      <div class="hltb-tier-row">
        <div class="hltb-tier-top">
          <span class="hltb-tier-label">${escapeHtml(label)}</span>
          <span class="hltb-tier-val">
            <span class="hltb-hrs">${escapeHtml(hrsStr)} hrs</span>
            ${rphHtml}
          </span>
        </div>
        <div class="hltb-bar-track" aria-hidden="true">
          <div class="hltb-bar-fill${isExtra ? " is-extra" : ""}" style="inline-size:${barPct}%"></div>
        </div>
      </div>
    `;
  };
  let detailHltbCardHtml = "";
  if (hltbMainHrs != null || hltbExtraHrs != null) {
    const tiers = [];
    if (hltbMainHrs != null) tiers.push(buildHltbTierRow("Main Story", hltbMainHrs, false));
    if (hltbExtraHrs != null) tiers.push(buildHltbTierRow("Main + Extras", hltbExtraHrs, true));
    const basisNote =
      refCostInr != null
        ? `${isPurchased ? "Paid" : "Best IN"} ${formatInr(refCostInr)} ÷ hours`
        : "Runtime scale (90h cap)";
    detailHltbCardHtml = `
      <div id="detail-hltb-card" class="detail-hltb-card">
        <div class="hltb-hdr">
          <strong>HowLongToBeat</strong>
          <span class="hltb-hdr-sub mono">${escapeHtml(basisNote)}</span>
        </div>
        <div class="hltb-tier-grid">${tiers.join("")}</div>
      </div>
    `;
  }

  const quickPsnUrl = (psn && psn.url) || g.psn_in_url || "";
  const quickSteamUrl = g.steam_url || "";
  const ytQuery = encodeURIComponent(`${g.title || ""} ${g.platform || ""} gameplay`.trim()).replace(/%20/g, "+");
  const ebayQuery = encodeURIComponent(`${g.title || ""} ${g.platform || ""}`.trim()).replace(/%20/g, "+");
  const carousellQuery = encodeURIComponent(`${g.title || ""} ${g.platform || ""}`.trim());
  const quickLinkBtns = [];
  if (quickPsnUrl) {
    quickLinkBtns.push(
      `<a href="${escapeHtml(quickPsnUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-compact">PlayStation Store ↗</a>`
    );
  }
  if (quickSteamUrl) {
    quickLinkBtns.push(
      `<a href="${escapeHtml(quickSteamUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-compact">Steam ↗</a>`
    );
  }
  quickLinkBtns.push(
    `<a href="https://www.youtube.com/results?search_query=${ytQuery}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-compact">YouTube Gameplay ↗</a>`
  );
  quickLinkBtns.push(
    `<a href="https://www.ebay.com/sch/i.html?_nkw=${ebayQuery}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-compact">eBay Search ↗</a>`
  );
  quickLinkBtns.push(
    `<a href="https://www.carousell.sg/search/${carousellQuery}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-compact">Carousell SG ↗</a>`
  );
  const detailQuickLinksHtml = `<div id="detail-quick-links" class="detail-quick-links" role="group" aria-label="External game links">${quickLinkBtns.join("")}</div>`;

  const purchaseBarHtml = isPurchased
    ? `
      <div class="purchase-bar" id="detail-purchase-bar">
        <div class="purchase-bar-top">
          <div class="purchase-meta-summary">
            <span class="tag-chip ${stMeta.cls}">${escapeHtml(stMeta.label)}</span>
            <span>${escapeHtml(formatPurchaseMeta(purchaseRecord))}</span>
          </div>
          <button type="button" id="detail-move-wishlist-btn" class="btn btn-secondary">
            ↩ Move Back to Wishlist
          </button>
        </div>
        <form id="detail-edit-purchased-form" class="edit-purchased-form" novalidate>
          <div class="edit-purchased-row">
            <div class="field">
              <label for="edit-pur-price">Paid Price (INR)</label>
              <input id="edit-pur-price" type="number" min="0" step="1" value="${paidVal != null ? escapeHtml(String(Math.round(paidVal))) : ""}" placeholder="Optional ₹">
            </div>
            <div class="field">
              <label for="edit-pur-status">Disc</label>
              <select id="edit-pur-status">
                <option value="complete" ${purchaseRecord.disc_status === "complete" ? "selected" : ""}>Intact</option>
                <option value="play_disc_only" ${purchaseRecord.disc_status === "play_disc_only" ? "selected" : ""}>Play Disc Only</option>
                <option value="data_disc_only" ${purchaseRecord.disc_status === "data_disc_only" ? "selected" : ""}>Data Disc Only</option>
                <option value="faulty_play_disc" ${purchaseRecord.disc_status === "faulty_play_disc" ? "selected" : ""}>Faulty Play Disc</option>
              </select>
            </div>
            <div class="field">
              <label for="edit-pur-play-status">Play Status</label>
              <select id="edit-pur-play-status">
                ${PLAY_STATUS_OPTIONS.map((o) => `<option value="${escapeHtml(o.value)}" ${playStatusMeta(purchaseRecord.play_status).value === o.value ? "selected" : ""}>${escapeHtml(o.label)}</option>`).join("")}
              </select>
            </div>
          </div>
          <div class="field">
            <label for="edit-pur-notes">Disc Notes</label>
            <textarea id="edit-pur-notes" rows="2" placeholder="Optional condition, sleeve, or resale notes…">${escapeHtml(purchaseRecord.notes || "")}</textarea>
          </div>
          <div class="purchase-inline-actions">
            <button type="submit" id="save-pur-edit-btn" class="btn btn-accent">Save Disc Info</button>
          </div>
        </form>
      </div>
    `
    : `
      <div class="purchase-bar" id="detail-purchase-bar">
        <div class="purchase-bar-top">
          <div class="purchase-meta-summary">
            <button type="button" id="detail-wishlist-toggle-btn" class="btn ${inPersonalWl ? "btn-accent" : "btn-secondary"}">
              ${inPersonalWl ? "✓ In My Wishlist" : "+ Add to My Wishlist"}
            </button>
            <span class="muted">Bought this physical disc?</span>
          </div>
          <button type="button" id="detail-mark-purchased-btn" class="btn btn-success">
            ✓ Mark as Purchased
          </button>
        </div>
        <form id="detail-purchase-form" class="purchase-inline-form" novalidate hidden>
          <div class="field">
            <label for="purchase-price-input">Purchase Price (INR)</label>
            <input id="purchase-price-input" type="number" min="0" step="1" placeholder="${escapeHtml(suggestedPrice ? String(suggestedPrice) : "Optional ₹")}">
          </div>
          <div class="field">
            <label for="purchase-store-input">Store / Source</label>
            <input id="purchase-store-input" type="text" placeholder="${escapeHtml(suggestedStore || "e.g. CeX India, GameLoot")}" autocomplete="off">
          </div>
          <div class="field">
            <label for="purchase-date-input">Purchase Date</label>
            <input id="purchase-date-input" type="date" value="${escapeHtml(todayIsoDate())}">
          </div>
          <div class="purchase-inline-actions">
            <button type="submit" id="save-purchase-btn" class="btn btn-success">Save</button>
            <button type="button" id="cancel-purchase-btn" class="btn btn-ghost">Cancel</button>
          </div>
        </form>
        <div class="target-price-row">
          <form id="detail-target-form" class="target-price-form" novalidate>
            <label for="detail-target-input">Target Buy Price (INR):</label>
            <input id="detail-target-input" type="number" min="0" step="50" value="${currentTarget != null ? escapeHtml(String(Math.round(currentTarget))) : ""}" placeholder="e.g. 999">
            <button type="submit" id="save-target-btn" class="btn btn-xs btn-accent">Set Target</button>
            <button type="button" id="clear-target-btn" class="btn btn-xs btn-ghost" ${currentTarget == null ? "hidden" : ""}>Clear</button>
          </form>
          ${targetHitInModal ? `<span id="detail-buy-hit-badge" class="tag-chip buy-target-badge">BUY · Best IN ${escapeHtml(formatInr(bestInStock.price_inr))} ≤ ${escapeHtml(formatInr(currentTarget))}</span>` : ""}
        </div>
      </div>
    `;

  const inOffersIndia = visibleInStock.filter((it) => it.region === "IN");
  const inOffersUk = visibleInStock.filter((it) => it.region === "UK");
  const inOffersIe = visibleInStock.filter((it) => it.region === "IE");
  const inOffersSg = visibleInStock.filter((it) => it.region === "SG");

  const renderDetailOfferRows = (offers, emptyMsg) =>
    offers.length
      ? offers
          .map((it) => {
            const branches = it.store_id === "cex_in" ? getOfferBranches(it) : [];
            const mumbaiList = it.store_id === "cex_in" ? branches.filter((b) => isMumbaiBranch(b)) : [];
            const mumbaiCountNote = mumbaiList.length > 0 ? ` (${mumbaiList.length} in Mumbai)` : "";
            const branchesCollapseHtml =
              branches.length > 0
                ? `<details class="cex-branches-collapse"><summary>All ${branches.length} CeX branches${mumbaiCountNote}</summary><div class="cex-branch-list">${branches
                    .map((b) => `<span class="cex-branch-chip${isMumbaiBranch(b) ? " is-mumbai" : ""}">${escapeHtml(b)}</span>`)
                    .join("")}</div></details>`
                : "";
            return `
          <tr>
            <td>${escapeHtml(it.title)}</td>
            <td><strong>${escapeHtml(it.store)}</strong> <span class="region-mini-pill">${escapeHtml(it.region)}</span></td>
            <td><span class="cond-mini-pill ${String(it.condition).toLowerCase() === "new" ? "new" : "used"}">${escapeHtml(String(it.condition).toUpperCase())}</span></td>
            <td>
              <span class="stock-badge in">${escapeHtml(formatCleanInStockDetail(it.stock_detail))}</span>
              ${branchesCollapseHtml}
            </td>
            <td>${renderPricePill(it, "", { showCondition: false })}</td>
          </tr>
        `;
          })
          .join("")
      : `<tr><td colspan="5" class="muted">${escapeHtml(emptyMsg)}</td></tr>`;

  const outsideGroupsHtml = [
    { label: "UK", code: "UK", items: inOffersUk },
    { label: "Ireland", code: "IE", items: inOffersIe },
    { label: "Singapore", code: "SG", items: inOffersSg },
  ]
    .filter((grp) => grp.items.length > 0)
    .map((grp) => {
      let visibleItems = grp.items;
      let extraCcItems = [];
      if (grp.code === "UK") {
        visibleItems = [];
        let ccShown = 0;
        for (const it of grp.items) {
          if (it.store_id === "cashconverters_uk") {
            if (ccShown < 3) {
              visibleItems.push(it);
              ccShown += 1;
            } else {
              extraCcItems.push(it);
            }
          } else {
            visibleItems.push(it);
          }
        }
      }
      const extraCcHtml =
        extraCcItems.length > 0
          ? `
            <details class="oos-collapse cc-extra-collapse">
              <summary>Show ${extraCcItems.length} more Cash Converters offer${extraCcItems.length === 1 ? "" : "s"}</summary>
              <div tabindex="0" role="region" aria-label="Additional Cash Converters UK offers" class="table-wrapper">
                <table class="data-table">
                  <thead><tr><th>Title</th><th>Store</th><th>Cond</th><th>Stock</th><th>Price</th></tr></thead>
                  <tbody>${renderDetailOfferRows(extraCcItems, "")}</tbody>
                </table>
              </div>
            </details>
          `
          : "";
      return `
      <div class="detail-region-subsection">
        <h4 class="detail-region-heading">${escapeHtml(grp.label)} <span class="region-mini-pill">${escapeHtml(grp.code)}</span> (${grp.items.length})</h4>
        <div tabindex="0" role="region" aria-label="${escapeHtml(`${grp.label} in-stock offers`)}" class="table-wrapper">
          <table class="data-table">
            <thead><tr><th>Title</th><th>Store</th><th>Cond</th><th>Stock</th><th>Price</th></tr></thead>
            <tbody>${renderDetailOfferRows(visibleItems, `No in-stock offers in ${grp.label}.`)}</tbody>
          </table>
        </div>
        ${extraCcHtml}
      </div>
    `;
    })
    .join("");

  const outsideCount = inOffersUk.length + inOffersIe.length + inOffersSg.length;

  const cleanOosDetail = (d) =>
    String(d || "Out of Stock")
      .replace(/\(?\bschema\b\)?/gi, "")
      .trim() || "Out of Stock";

  const oosRows = visibleOutStock
    .map(
      (it) => `
      <tr>
        <td>${escapeHtml(it.title)}</td>
        <td>${escapeHtml(it.store)} <span class="region-mini-pill">${escapeHtml(it.region)}</span></td>
        <td>${escapeHtml(String(it.condition).toUpperCase())}</td>
        <td><span class="stock-badge out">✕ ${escapeHtml(cleanOosDetail(it.stock_detail))}</span></td>
        <td><a href="${escapeHtml(it.url)}" target="_blank" rel="noopener noreferrer" class="oos-badge">${escapeHtml(formatCombinedPrice(it))} ↗</a></td>
      </tr>
    `
    )
    .join("");

  const histRows = (data.history || [])
    .slice(0, 15)
    .map(
      (h) => `
      <tr>
        <td class="mono">${escapeHtml((h.scraped_at || "").slice(0, 16).replace("T", " "))}</td>
        <td>${escapeHtml(h.store)} (${escapeHtml(h.region)})</td>
        <td>${escapeHtml(String(h.condition).toUpperCase())}</td>
        <td>${h.in_stock ? "In Stock" : "OOS"}</td>
        <td class="mono">${escapeHtml(formatCombinedPrice(h))}</td>
      </tr>
    `
    )
    .join("");

  const oosSection = `
    <details class="oos-collapse">
      <summary>Out-of-Stock Offers (${visibleOutStock.length})</summary>
      <div tabindex="0" role="region" aria-label="Out-of-stock offers" class="table-wrapper">
        <table class="data-table data-table-muted">
          <thead><tr><th>Title</th><th>Store</th><th>Cond</th><th>Stock</th><th>Price</th></tr></thead>
          <tbody>${oosRows || '<tr><td colspan="5" class="muted">None</td></tr>'}</tbody>
        </table>
      </div>
    </details>
  `;

  const historySection = state.staticMode
    ? ""
    : `
      <details class="oos-collapse">
        <summary>Price Snapshot History (${(data.history || []).length})</summary>
        <div tabindex="0" role="region" aria-label="Historical price snapshots" class="table-wrapper">
          <table class="data-table">
            <thead><tr><th>Timestamp (UTC)</th><th>Store</th><th>Cond</th><th>Stock</th><th>Price</th></tr></thead>
            <tbody>${histRows || '<tr><td colspan="5" class="muted">No snapshots yet</td></tr>'}</tbody>
          </table>
        </div>
      </details>
    `;

  const sparkSlotHtml = `<div id="detail-sparkline-slot">${buildSparklineHtml(g.id, data.history, bestInStock, cheapestInStock, psn)}</div>`;

  bodyEl.innerHTML = `
    ${purchaseBarHtml}
    ${detailCompatHtml}
    <div class="meta-chip" style="align-self:flex-start">All-Time Low (In Stock): ${escapeHtml(atlStr)}</div>
    ${detailQuickLinksHtml}
    ${detailHltbCardHtml}
    ${sparkSlotHtml}
    ${detailPsnBarHtml}
    <h3 style="margin:0">India Stores (In Stock) (${inOffersIndia.length})</h3>
    <div tabindex="0" role="region" aria-label="India in-stock offers" class="table-wrapper">
      <table class="data-table">
        <thead><tr><th>Title</th><th>Store</th><th>Cond</th><th>Stock</th><th>Price</th></tr></thead>
        <tbody>${renderDetailOfferRows(inOffersIndia, "No enabled India stores have this in stock right now.")}</tbody>
      </table>
    </div>
    <h3 style="margin:0.35rem 0 0">Outside India (In Stock) (${outsideCount})</h3>
    ${outsideGroupsHtml || `<p class="muted" style="margin:0;font-size:0.84rem">No enabled UK, Ireland, or Singapore stores have this in stock right now.</p>`}
    ${oosSection}
    ${historySection}
  `;

  if (state.historyMap === null) {
    loadHistoryLazy()
      .then(() => {
        if (state.activeDetailId !== g.id) return;
        const slot = document.getElementById("detail-sparkline-slot");
        if (slot) {
          slot.innerHTML = buildSparklineHtml(g.id, data.history, bestInStock, cheapestInStock, psn);
        }
      })
      .catch(() => {});
  }

  if (isPurchased) {
    document.getElementById("detail-move-wishlist-btn")?.addEventListener("click", async (ev) => {
      ev.currentTarget.disabled = true;
      try {
        await moveGameBackToWishlist(g);
      } finally {
        if (document.body.contains(ev.currentTarget)) ev.currentTarget.disabled = false;
      }
    });
    document.getElementById("detail-edit-purchased-form")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const saveBtn = document.getElementById("save-pur-edit-btn");
      const rawPaid = document.getElementById("edit-pur-price").value.trim();
      const nextPaid = rawPaid !== "" && Number.isFinite(Number(rawPaid)) ? Number(rawPaid) : null;
      const nextStatus = document.getElementById("edit-pur-status").value;
      const nextPlayStatus = document.getElementById("edit-pur-play-status")?.value || purchaseRecord.play_status || "unplayed";
      const nextNotes = document.getElementById("edit-pur-notes").value;
      if (saveBtn) saveBtn.disabled = true;
      try {
        await updatePurchasedMetadata(purchaseRecord, nextPaid, nextStatus, nextNotes, nextPlayStatus, true);
      } finally {
        if (saveBtn && document.body.contains(saveBtn)) saveBtn.disabled = false;
      }
    });
  } else {
    document.getElementById("detail-wishlist-toggle-btn")?.addEventListener("click", async (ev) => {
      ev.currentTarget.disabled = true;
      try {
        await togglePersonalWishlist(g);
        await openGameDetail(g.id);
      } finally {
        if (document.body.contains(ev.currentTarget)) ev.currentTarget.disabled = false;
      }
    });

    document.getElementById("detail-target-form")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const saveBtn = document.getElementById("save-target-btn");
      const rawVal = document.getElementById("detail-target-input")?.value.trim() || "";
      const nextTarget = rawVal !== "" && Number.isFinite(Number(rawVal)) && Number(rawVal) > 0 ? Number(rawVal) : null;
      if (saveBtn) saveBtn.disabled = true;
      try {
        await updateGameTargetPrice(g, nextTarget);
      } finally {
        if (saveBtn && document.body.contains(saveBtn)) saveBtn.disabled = false;
      }
    });

    document.getElementById("clear-target-btn")?.addEventListener("click", async (ev) => {
      ev.currentTarget.disabled = true;
      try {
        await updateGameTargetPrice(g, null);
      } finally {
        if (document.body.contains(ev.currentTarget)) ev.currentTarget.disabled = false;
      }
    });

    const toggleBtn = document.getElementById("detail-mark-purchased-btn");
    const formEl = document.getElementById("detail-purchase-form");
    const cancelBtn = document.getElementById("cancel-purchase-btn");
    toggleBtn?.addEventListener("click", () => {
      formEl.hidden = false;
      toggleBtn.hidden = true;
      document.getElementById("purchase-price-input")?.focus();
    });
    cancelBtn?.addEventListener("click", () => {
      formEl.hidden = true;
      toggleBtn.hidden = false;
    });
    formEl?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const saveBtn = document.getElementById("save-purchase-btn");
      const rawPrice = document.getElementById("purchase-price-input").value.trim();
      const priceVal = rawPrice !== "" && Number.isFinite(Number(rawPrice)) ? Number(rawPrice) : null;
      const storeVal = document.getElementById("purchase-store-input").value.trim() || null;
      const dateVal = document.getElementById("purchase-date-input").value || todayIsoDate();
      saveBtn.disabled = true;
      try {
        await markGameAsPurchased(g, priceVal, storeVal, dateVal);
      } finally {
        if (document.body.contains(saveBtn)) saveBtn.disabled = false;
      }
    });
  }
}

/* Single-User Sync Profile Modal + Preferences + Personal Wishlist Modal */
function renderProfileModal() {
  const cfg = state.userConfig || loadUserConfig();
  renderGhTokenStatus();
  renderFxBadge();
  const cardEl = document.getElementById("profile-summary-card");
  const ownedCount = state.purchased.length;
  const catalogCount = state.allUnownedWishlistRows.length;
  const pwCount = state.allUnownedWishlistRows.filter((r) => isGameInPersonalWishlist(r.game)).length;
  const overrideCount = state.staticMode
    ? (cfg.purchasedOverrides || []).length +
      (cfg.unpurchasedSeedIds || []).length +
      Object.keys(cfg.personalWishlistOverrides || {}).length
    : 0;
  const syncSrc = state.staticMode
    ? `Static Snapshot (${state.snapshotUpdatedAt ? String(state.snapshotUpdatedAt).slice(0, 16).replace("T", " ") + " UTC" : "pending"})`
    : "Local FastAPI + SQLite";

  if (cardEl) {
    cardEl.innerHTML = `
      <span class="profile-card-avatar" style="background:#0070d1" aria-hidden="true">D</span>
      <span class="profile-card-info">
        <span class="profile-card-name">Dhruv · Single User Sync</span>
        <span class="profile-card-meta">${ownedCount} Owned · ${pwCount} In My Wishlist · ${catalogCount} Catalog Discs</span>
        <span class="profile-card-meta">Source: ${escapeHtml(syncSrc)}${overrideCount ? ` · ${overrideCount} temporary browser change(s)` : ""}</span>
      </span>
    `;
  }

  const prefGrid = document.getElementById("pref-tags-grid");
  if (prefGrid) {
    const tags = getAvailableGenreTags();
    const prefSet = new Set(cfg.preferredTags || []);
    prefGrid.innerHTML = tags
      .map((tag) => {
        const checked = prefSet.has(tag) ? "checked" : "";
        return `
          <label class="pref-tag-chip">
            <input type="checkbox" class="pref-tag-cb" value="${escapeHtml(tag)}" ${checked}>
            <span>${escapeHtml(tag)}</span>
          </label>
        `;
      })
      .join("");
  }

  const autoCb = document.getElementById("pref-auto-apply-tags");
  if (autoCb) autoCb.checked = Boolean(cfg.autoApplyPreferredTags);

  const defSel = document.getElementById("pref-default-preset");
  if (defSel) defSel.value = cfg.defaultPreset || "all";

  const openPwBtn = document.getElementById("profile-open-pw-btn");
  if (openPwBtn) openPwBtn.textContent = `Edit My Wishlist (${pwCount})`;

  const openWlMgrBtn = document.getElementById("profile-open-wl-mgr-btn");
  if (openWlMgrBtn) openWlMgrBtn.hidden = state.staticMode;

  renderStorePreferencesUI();
}

const REGION_LABELS = {
  IN: "India (IN)",
  UK: "United Kingdom (UK)",
  IE: "Ireland (IE)",
  SG: "Singapore (SG)",
};

function renderStorePreferencesUI() {
  const container = document.getElementById("store-prefs-regions");
  if (!container) return;
  const prefs = getEffectiveStorePrefs().filter((s) => !DEFUNCT_STORE_IDS.has(s.store_id));
  const byRegion = { IN: [], UK: [], IE: [], SG: [] };
  for (const s of prefs) {
    if (byRegion[s.region]) byRegion[s.region].push(s);
  }

  container.innerHTML = Object.entries(byRegion)
    .filter(([, stores]) => stores.length > 0)
    .map(([region, stores]) => {
      const checkedCount = stores.filter((s) => s.enabled_in_ui !== false).length;
      const allOn = checkedCount === stores.length;
      const rowsHtml = stores
        .map(
          (s) => `
          <label class="store-pref-item">
            <input type="checkbox" class="store-pref-cb" data-store-id="${escapeHtml(s.store_id)}" data-region="${escapeHtml(region)}" ${s.enabled_in_ui !== false ? "checked" : ""}>
            <span>${escapeHtml(s.name)}</span>
          </label>
        `
        )
        .join("");
      return `
        <div class="store-pref-group">
          <div class="store-pref-group-hdr">
            <label class="store-pref-item" style="font-weight:700;color:#bae6fd">
              <input type="checkbox" class="store-region-cb" data-region="${escapeHtml(region)}" ${allOn ? "checked" : ""}>
              <span>${escapeHtml(REGION_LABELS[region] || region)}</span>
            </label>
            <span class="muted" style="font-size:0.72rem">${checkedCount}/${stores.length}</span>
          </div>
          <div class="store-pref-list">${rowsHtml}</div>
        </div>
      `;
    })
    .join("");

  container.querySelectorAll(".store-region-cb").forEach((regCb) => {
    const reg = regCb.dataset.region;
    const regStores = byRegion[reg] || [];
    const on = regStores.filter((s) => s.enabled_in_ui !== false).length;
    regCb.indeterminate = on > 0 && on < regStores.length;
  });
}

async function persistStorePreferencesMap(nextMap) {
  const cfg = state.userConfig || loadUserConfig();
  cfg.enabledStoreOverrides = nextMap;
  saveUserConfig();
  recomputeAndRenderViews();

  if (!state.staticMode) {
    try {
      await apiJson("/api/store-prefs", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled_in_ui: nextMap || {} }),
      });
    } catch {
      // keep local browser choice even if offline
    }
    return;
  }

  const pat = getGhPat();
  if (pat && nextMap) {
    enqueueGitHubSync(async () => {
      try {
        await ghMutateJsonFile(
          "data/store_prefs.json",
          (doc) => {
            if (!doc || typeof doc !== "object" || !Array.isArray(doc.stores)) {
              return { changed: false, items: doc };
            }
            let changed = false;
            const updatedStores = doc.stores.map((s) => {
              if (!s || !s.store_id || DEFUNCT_STORE_IDS.has(s.store_id) || !Object.hasOwn(nextMap, s.store_id)) return s;
              const nextVal = Boolean(nextMap[s.store_id]);
              if (Boolean(s.enabled_in_ui) !== nextVal || Boolean(s.enabled_in_scrape) !== nextVal) {
                changed = true;
                return { ...s, enabled_in_ui: nextVal, enabled_in_scrape: nextVal };
              }
              return s;
            });
            return { changed, items: { ...doc, stores: updatedStores } };
          },
          "Update store_prefs.json from DiscVault web",
          pat
        );
        showToast("Synced store preferences to GitHub", "success", 3200);
      } catch (err) {
        showToast(`GitHub sync failed: ${err.message}`, "error", 5500);
      }
    });
  }
}

function renderPersonalWishlistModal() {
  const container = document.getElementById("pw-modal-items");
  const countEl = document.getElementById("pw-count");
  if (!container || !countEl) return;

  const pwRows = state.allUnownedWishlistRows.filter((r) => isGameInPersonalWishlist(r.game));
  countEl.textContent = String(pwRows.length);

  const q = state.pwSearchText.trim().toLowerCase();
  const pool = state.pwShowCatalog || q ? state.allUnownedWishlistRows : pwRows;
  const filtered = pool
    .filter((r) => {
      if (!state.pwShowCatalog && q && !isGameInPersonalWishlist(r.game)) return false;
      if (!q) return true;
      return `${r.game.title} ${r.game.platform} ${r.game.category}`.toLowerCase().includes(q);
    })
    .sort((a, b) => {
      const aPw = isGameInPersonalWishlist(a.game) ? 0 : 1;
      const bPw = isGameInPersonalWishlist(b.game) ? 0 : 1;
      if (aPw !== bPw) return aPw - bPw;
      const at = Number.isFinite(Number(a.game.relevance_tier)) ? Number(a.game.relevance_tier) : 10;
      const bt = Number.isFinite(Number(b.game.relevance_tier)) ? Number(b.game.relevance_tier) : 10;
      if (at !== bt) return at - bt;
      return collator.compare(a.game.title, b.game.title);
    });

  if (!filtered.length) {
    container.innerHTML = `<p class="muted">No matching games found.</p>`;
    return;
  }

  container.innerHTML = filtered
    .map((r) => {
      const g = r.game;
      const inWl = isGameInPersonalWishlist(g);
      const best = r.best_overall_used || r.best_overall_any;
      const priceLabel = best ? formatInr(best.price_inr) : "No stock";
      const catCls = categoryClass(g.category);
      const thumb = g.cover_url
        ? `<img class="wl-item-thumb" src="${escapeHtml(g.cover_url)}" width="28" height="36" loading="lazy" decoding="async" alt="">`
        : `<span class="tag-chip ${g.platform === "PS5" ? "plat-ps5" : "plat-ps4"}">${escapeHtml(g.platform)}</span>`;
      return `
        <div class="wl-item-row">
          <div class="wl-item-left">
            ${thumb}
            <button type="button" class="game-title-btn" data-detail-id="${escapeHtml(g.id)}">
              ${escapeHtml(g.title)}
            </button>
            <span class="tag-chip ${g.platform === "PS5" ? "plat-ps5" : "plat-ps4"}">${escapeHtml(g.platform)}</span>
            <span class="tag-chip ${catCls}">${escapeHtml(g.category)}</span>
            <span class="mono muted" style="font-size:0.78rem">${escapeHtml(priceLabel)}</span>
          </div>
          <div class="row-actions">
            <button type="button"
                    class="btn btn-xs ${inWl ? "btn-danger" : "btn-accent"}"
                    data-toggle-personal-id="${escapeHtml(g.id)}"
                    data-next-personal="${inWl ? "0" : "1"}">
              ${inWl ? "Remove" : "+ Add"}
            </button>
          </div>
        </div>
      `;
    })
    .join("");
}

function exportActiveProfileJson() {
  const cfg = sanitizeUserConfig(state.userConfig || loadUserConfig());
  const payload = {
    discvault_profile_version: 2,
    exported_at: new Date().toISOString(),
    profile: {
      id: "dhruv",
      name: "Dhruv",
      activePreset: cfg.activePreset,
      sortBy: cfg.sortBy,
      purchased: getActivePurchasedList(),
      unpurchasedSeedIds: cfg.unpurchasedSeedIds,
      personalWishlistOverrides: cfg.personalWishlistOverrides,
    },
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "discvault-dhruv-backup.json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  const statusEl = document.getElementById("profile-io-status");
  if (statusEl) statusEl.textContent = `Exported Dhruv backup (${payload.profile.purchased.length} owned discs).`;
}

async function importProfileFromFile(file) {
  const statusEl = document.getElementById("profile-io-status");
  try {
    const text = await file.text();
    const parsed = JSON.parse(text);
    const rawProf = parsed?.profile && typeof parsed.profile === "object" ? parsed.profile : parsed;
    if (!rawProf || typeof rawProf !== "object") {
      throw new Error("Invalid DiscVault backup JSON file.");
    }
    const cfg = state.userConfig || loadUserConfig();
    if (PRESET_FILTERS.includes(rawProf.activePreset)) cfg.activePreset = rawProf.activePreset;
    if (["relevance", "price_asc", "price_desc", "discount_desc", "alpha"].includes(rawProf.sortBy)) cfg.sortBy = rawProf.sortBy;
    if (Array.isArray(rawProf.purchased)) cfg.purchasedOverrides = sanitizePurchasedList(rawProf.purchased);
    if (Array.isArray(rawProf.unpurchasedSeedIds)) cfg.unpurchasedSeedIds = rawProf.unpurchasedSeedIds.map(String);
    if (rawProf.personalWishlistOverrides && typeof rawProf.personalWishlistOverrides === "object") {
      const cleanPw = {};
      for (const [k, v] of Object.entries(rawProf.personalWishlistOverrides)) {
        if (typeof v === "boolean") cleanPw[String(k)] = v;
      }
      cfg.personalWishlistOverrides = cleanPw;
    }
    saveUserConfig();
    recomputeAndRenderViews();
    if (statusEl) {
      statusEl.textContent = `Imported Dhruv backup (${getActivePurchasedList().length} owned discs).`;
    }
    announce("Imported DiscVault backup JSON");
  } catch (err) {
    if (statusEl) statusEl.textContent = `Import failed: ${err.message}`;
  }
}

/* View / Edit Wishlist Modal + Auto-Detect (Local Mode) */
function renderWishlistManagerRows() {
  const container = document.getElementById("wl-modal-items");
  const countEl = document.getElementById("wl-manager-count");
  countEl.textContent = String(state.baseWishlistRows.length);

  const q = state.wlModalFilter.trim().toLowerCase();
  const filtered = state.baseWishlistRows.filter((r) => {
    if (!q) return true;
    return `${r.game.title} ${r.game.platform} ${r.game.category}`.toLowerCase().includes(q);
  });

  if (!filtered.length) {
    container.innerHTML = `<p class="muted">No matching games in wishlist.</p>`;
    return;
  }

  container.innerHTML = filtered
    .map((r) => {
      const g = r.game;
      const thumb = g.cover_url
        ? `<img class="wl-item-thumb" src="${escapeHtml(g.cover_url)}" width="28" height="36" loading="lazy" decoding="async" alt="">`
        : `<span class="tag-chip ${g.platform === "PS5" ? "plat-ps5" : "plat-ps4"}">${escapeHtml(g.platform)}</span>`;
      const catCls = categoryClass(g.category);
      return `
        <div class="wl-item-row">
          <div class="wl-item-left">
            ${thumb}
            <span class="wl-item-title">${escapeHtml(g.title)}${g.year ? ` (${g.year})` : ""}</span>
            <span class="tag-chip ${g.platform === "PS5" ? "plat-ps5" : "plat-ps4"}">${escapeHtml(g.platform)}</span>
            <span class="tag-chip ${catCls}">${escapeHtml(g.category)}</span>
          </div>
          <button type="button" class="btn btn-xs btn-danger" data-delete-wl-id="${escapeHtml(g.id)}" title="Remove from wishlist">Delete</button>
        </div>
      `;
    })
    .join("");
}

async function runAutoDetect() {
  if (state.staticMode) return;
  const titleInput = document.getElementById("add-title");
  const box = document.getElementById("autodetect-results");
  const q = titleInput.value.trim();
  if (q.length < 2) {
    box.hidden = true;
    return;
  }

  const btn = document.getElementById("autodetect-btn");
  btn.disabled = true;
  btn.textContent = "Detecting…";
  try {
    const res = await apiJson(`/api/wishlist/autodetect?q=${encodeURIComponent(q)}`);
    const items = res.suggestions || [];
    if (!items.length) {
      box.hidden = false;
      box.innerHTML = `<span class="muted" style="font-size:0.8rem">No metadata match found — you can fill Platform, Year &amp; Category manually.</span>`;
      return;
    }

    box.hidden = false;
    box.innerHTML = items
      .map((s) => {
        const platButtons = (s.platforms || ["PS4"])
          .map(
            (pl) => `
            <button type="button"
                    class="btn btn-xs btn-accent"
                    data-fill-title="${escapeHtml(s.title)}"
                    data-fill-plat="${escapeHtml(pl)}"
                    data-fill-year="${escapeHtml(s.year || "")}"
                    data-fill-cat="${escapeHtml(s.category || "Third-Party & Rare")}"
                    data-fill-cover="${escapeHtml(s.cover_url || "")}">
              Select ${escapeHtml(pl)}
            </button>
          `
          )
          .join("");
        const img = s.cover_url
          ? `<img src="${escapeHtml(s.cover_url)}" width="24" height="30" loading="lazy" decoding="async" style="object-fit:cover;border-radius:3px" alt="">`
          : "";
        return `
          <div class="autodetect-item">
            <div class="autodetect-info">
              ${img}
              <div>
                <strong style="font-size:0.85rem">${escapeHtml(s.title)}</strong>
                <span class="muted" style="font-size:0.76rem"> · ${escapeHtml(s.year || "?")} · ${escapeHtml(s.category)} (${escapeHtml(s.source)})</span>
              </div>
            </div>
            <div class="autodetect-chips">${platButtons}</div>
          </div>
        `;
      })
      .join("");
  } catch (err) {
    box.hidden = false;
    box.innerHTML = `<span class="muted" style="font-size:0.8rem">Auto-detect error: ${escapeHtml(err.message)}</span>`;
  } finally {
    btn.disabled = false;
    btn.innerHTML = AUTODETECT_BTN_HTML;
  }
}

/* Accessible Tabs & Sorting */
function setupTabs() {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const panels = [...document.querySelectorAll('[role="tabpanel"]')];

  function activateTab(selectedTab, focusTab = false) {
    tabs.forEach((tab) => {
      const isSelected = tab === selectedTab;
      tab.setAttribute("aria-selected", String(isSelected));
      tab.tabIndex = isSelected ? 0 : -1;
    });
    panels.forEach((panel) => {
      const match = panel.getAttribute("aria-labelledby") === selectedTab.id;
      if (match) {
        panel.removeAttribute("hidden");
      } else {
        panel.hidden = "until-found";
      }
    });
    state.activeTab = selectedTab.id.replace("tab-", "");
    const isPur = state.activeTab === "purchased";
    const presetBar = document.getElementById("preset-pills-bar");
    if (presetBar) {
      presetBar.hidden = isPur;
    }
    syncSortToolbarForTab();
    renderTagFilterControls();
    if (state.activeTab === "insights" && state.insightsDirty) {
      renderInsights();
    }
    if (focusTab) selectedTab.focus();
  }

  state.activateTabById = (tabId, focusTab = false) => {
    const target = document.getElementById(tabId);
    if (target) activateTab(target, focusTab);
  };

  tabs.forEach((tab, idx) => {
    tab.addEventListener("click", () => activateTab(tab));
    tab.addEventListener("keydown", (e) => {
      let nextIdx = idx;
      if (e.key === "ArrowRight") nextIdx = (idx + 1) % tabs.length;
      else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + tabs.length) % tabs.length;
      else if (e.key === "Home") nextIdx = 0;
      else if (e.key === "End") nextIdx = tabs.length - 1;
      else return;
      e.preventDefault();
      activateTab(tabs[nextIdx], true);
    });
  });

  panels.forEach((panel) => {
    panel.addEventListener("beforematch", () => {
      const owner = document.getElementById(panel.getAttribute("aria-labelledby"));
      if (owner) activateTab(owner);
    });
  });
}

function setupSortableTables() {
  document.querySelectorAll("button.sort-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const th = btn.closest("th");
      const table = btn.closest("table");
      const tbody = table.tBodies[0];
      if (!th || !tbody) return;

      const direction = th.getAttribute("aria-sort") === "ascending" ? "descending" : "ascending";
      for (const h of table.tHead.rows[0].cells) h.removeAttribute("aria-sort");
      th.setAttribute("aria-sort", direction);

      const colIdx = th.cellIndex;
      const colType = th.dataset.type || "text";
      const factor = direction === "ascending" ? 1 : -1;
      flushAllChunkedRows(tbody);
      const rows = [...tbody.rows].filter((r) => !r.classList.contains("table-chunk-sentinel-row"));

      rows.sort((a, b) => {
        const av = a.cells[colIdx]?.dataset.value ?? a.cells[colIdx]?.textContent.trim() ?? "";
        const bv = b.cells[colIdx]?.dataset.value ?? b.cells[colIdx]?.textContent.trim() ?? "";
        if (colType === "number") {
          const an = Number(av);
          const bn = Number(bv);
          const aMissing = !Number.isFinite(an) || an >= 999999999;
          const bMissing = !Number.isFinite(bn) || bn >= 999999999;
          if (aMissing !== bMissing) return aMissing ? 1 : -1;
          return factor * (an - bn);
        }
        return factor * collator.compare(av, bv);
      });

      const moveRow = typeof tbody.moveBefore === "function"
        ? (r) => tbody.moveBefore(r, null)
        : (r) => tbody.appendChild(r);
      rows.forEach(moveRow);
      announce(`Sorted by ${btn.textContent.trim()}, ${direction}`);
    });
  });
}

function installDialogLightDismissFallback() {
  if ("closedBy" in HTMLDialogElement.prototype) return;
  const outside = (e, dialog) => {
    const r = dialog.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };
  for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
    let pressedOutside = false;
    dialog.addEventListener("pointerdown", (e) => {
      pressedOutside = outside(e, dialog);
    });
    dialog.addEventListener("pointerup", (e) => {
      if (pressedOutside && outside(e, dialog)) dialog.close();
    });
  }
}

function wireEvents() {
  installDialogLightDismissFallback();

  document.getElementById("quick-search-form").addEventListener("submit", handleQuickSearch);
  document.getElementById("quick-search-input")?.addEventListener("input", (e) => {
    clearTimeout(state.searchDebounceTimer);
    const val = e.target.value;
    state.searchDebounceTimer = setTimeout(() => {
      const nextQ = val.trim().toLowerCase();
      if (nextQ !== state.quickFilterQuery) {
        state.quickFilterQuery = nextQ;
        renderAllTables();
      }
    }, 120);
  });
  document.getElementById("quick-add-toggle-btn")?.addEventListener("click", () => {
    state.quickAddExpanded = !state.quickAddExpanded;
    const rawQ = state.lastQuickSearch?.raw_query || document.getElementById("quick-search-input")?.value.trim() || "";
    updateQuickAddPanelUI(rawQ);
    if (state.quickAddExpanded) {
      document.getElementById("qa-title")?.focus();
    }
  });
  document.getElementById("qa-dest")?.addEventListener("change", (e) => {
    const paidWrap = document.getElementById("qa-paid-wrap");
    if (paidWrap) paidWrap.hidden = e.target.value !== "purchased";
  });
  document.getElementById("qa-title")?.addEventListener("input", renderQuickAddDuplicateWarning);
  document.getElementById("qa-platform")?.addEventListener("change", renderQuickAddDuplicateWarning);
  document.getElementById("quick-add-new-form")?.addEventListener("submit", addNewGameFromQuickSearch);
  document.getElementById("close-quick-search").addEventListener("click", () => {
    document.getElementById("quick-search-section").hidden = true;
    state.lastQuickSearch = null;
    state.quickAddExpanded = false;
    const inp = document.getElementById("quick-search-input");
    if (inp) inp.value = "";
    if (state.quickFilterQuery) {
      state.quickFilterQuery = "";
      renderAllTables();
    }
  });

  document.getElementById("pur-filter-incomplete-btn")?.addEventListener("click", () => {
    state.filterIncompletePurchased = !state.filterIncompletePurchased;
    renderPurchasedTable();
    announce(
      state.filterIncompletePurchased
        ? "Filtered Collection to incomplete or faulty discs"
        : "Showing all discs in Collection"
    );
  });
  document.getElementById("pur-include-incomplete-val")?.addEventListener("change", (e) => {
    state.includeIncompleteValue = Boolean(e.target.checked);
    renderPurchasedTable();
    announce(
      state.includeIncompleteValue
        ? "Including incomplete and faulty discs in estimated online value"
        : "Excluding incomplete and faulty discs from estimated online value"
    );
  });
  document.getElementById("tbody-purchased")?.addEventListener("change", async (e) => {
    const sel = e.target.closest("select.pur-play-select");
    if (!sel) return;
    const pid = sel.dataset.playId;
    const nextPlay = sel.value;
    const rec = state.purchased.find((p) => p.id === pid);
    if (!rec) return;
    sel.dataset.playStatus = nextPlay;
    sel.disabled = true;
    try {
      await updatePurchasedMetadata(rec, getPaidInr(rec), rec.disc_status, rec.notes, nextPlay, false);
    } catch (err) {
      showToast(`Failed to update play status: ${err.message}`, "error", 4500);
      renderPurchasedTable();
    } finally {
      if (document.body.contains(sel)) sel.disabled = false;
    }
  });
  document.getElementById("pur-roulette-btn")?.addEventListener("click", rollPlayNextRoulette);
  document.getElementById("pur-export-csv-btn")?.addEventListener("click", downloadPurchasedCsv);
  document.getElementById("pur-share-card-btn")?.addEventListener("click", () => {
    drawCollectionStatsCard();
    const tip = document.getElementById("stats-copy-tip");
    if (tip) {
      tip.classList.remove("is-visible");
      tip.textContent = "";
    }
    document.getElementById("stats-card-dialog")?.showModal();
  });
  document.getElementById("stats-close-btn")?.addEventListener("click", () => {
    document.getElementById("stats-card-dialog")?.close();
  });
  document.getElementById("stats-download-btn")?.addEventListener("click", () => {
    const canvas = document.getElementById("stats-card-canvas");
    if (!canvas) return;
    const a = document.createElement("a");
    a.href = canvas.toDataURL("image/png");
    a.download = "discvault-collection-stats.png";
    document.body.appendChild(a);
    a.click();
    a.remove();
    announce("Downloaded collection stats PNG");
  });
  document.getElementById("stats-copy-btn")?.addEventListener("click", () => {
    const tip = document.getElementById("stats-copy-tip");
    copyTextWithFeedback(buildCollectionStatsShareText(), tip);
  });

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const activeEl = document.activeElement;
    const inEditable =
      activeEl &&
      (activeEl.tagName === "INPUT" ||
        activeEl.tagName === "TEXTAREA" ||
        activeEl.tagName === "SELECT" ||
        activeEl.isContentEditable);

    if (e.key === "Escape") {
      const tagPopover = document.getElementById("tag-filter-popover");
      if (tagPopover && tagPopover.matches(":popover-open")) {
        tagPopover.hidePopover();
        return;
      }
      const openDlg = document.querySelector("dialog[open]");
      if (openDlg && typeof openDlg.close === "function") {
        openDlg.close();
        return;
      }
      if (inEditable) activeEl.blur();
      return;
    }

    if (inEditable || document.querySelector("dialog[open]")) return;

    if (e.key === "/") {
      e.preventDefault();
      const inp = document.getElementById("quick-search-input");
      inp?.focus();
      inp?.select();
    } else if (e.key >= "1" && e.key <= "4") {
      const ids = ["tab-ps4", "tab-ps5", "tab-insights", "tab-purchased"];
      state.activateTabById?.(ids[Number(e.key) - 1], false);
    } else if (e.key === "?") {
      e.preventDefault();
      document.getElementById("profile-io-status").textContent = "";
      renderProfileModal();
      document.getElementById("profile-dialog")?.showModal();
    }
  });

  document.getElementById("scrape-all-btn").addEventListener("click", startScrapeAll);
  document.getElementById("stop-scrape-btn").addEventListener("click", stopScrapeAll);
  document.getElementById("quit-app-btn").addEventListener("click", quitApp);
  document.getElementById("refresh-insights-btn").addEventListener("click", loadWishlistAndInsights);

  document.getElementById("wishlist-sort-select")?.addEventListener("change", (e) => {
    if (state.activeTab === "purchased") {
      state.purchasedSort = e.target.value;
      renderPurchasedTable();
      announce("Sorted owned collection");
      return;
    }
    const cfg = state.userConfig || loadUserConfig();
    cfg.sortBy = e.target.value;
    saveUserConfig();
    renderAllTables();
  });

  document.getElementById("tag-filter-grid")?.addEventListener("change", () => {
    const checked = [...document.querySelectorAll(".tag-filter-cb:checked")].map((el) => el.value);
    state.selectedTags = checked;
    renderTagFilterControls();
    renderAllTables();
    announce(checked.length ? `Filtered by tags: ${checked.join(", ")}` : "Cleared tag filter");
  });

  document.getElementById("tag-filter-clear-btn")?.addEventListener("click", () => {
    state.selectedTags = [];
    renderTagFilterControls();
    renderAllTables();
    announce("Cleared tag filters");
  });

  document.getElementById("pur-view-table-btn")?.addEventListener("click", () => {
    state.purchasedViewMode = "table";
    try {
      localStorage.setItem(PUR_VIEW_KEY, "table");
    } catch {}
    renderPurchasedTable();
    announce("Switched Collection to Table view");
  });

  document.getElementById("pur-view-shelf-btn")?.addEventListener("click", () => {
    state.purchasedViewMode = "shelf";
    try {
      localStorage.setItem(PUR_VIEW_KEY, "shelf");
    } catch {}
    renderPurchasedTable();
    announce("Switched Collection to Virtual Shelf view");
  });

  document.getElementById("pur-shelf-group-select")?.addEventListener("change", (e) => {
    state.purchasedShelfGroup = e.target.value || "platform";
    try {
      localStorage.setItem(PUR_GROUP_KEY, state.purchasedShelfGroup);
    } catch {}
    renderPurchasedTable();
  });

  document.getElementById("franchise-progress-grid")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-franchise-id]");
    if (!btn) return;
    const fid = btn.dataset.franchiseId;
    state.selectedFranchiseId = state.selectedFranchiseId === fid ? null : fid;
    renderFranchiseProgress();
  });

  document.getElementById("franchise-detail-box")?.addEventListener("click", (e) => {
    if (e.target.closest("#close-franchise-detail-btn")) {
      state.selectedFranchiseId = null;
      renderFranchiseProgress();
      return;
    }
    const jumpBtn = e.target.closest("[data-jump-franchise-id]");
    if (jumpBtn) {
      const fid = jumpBtn.dataset.jumpFranchiseId;
      const plat = jumpBtn.dataset.jumpPlat || "PS4";
      const series = FRANCHISE_SERIES.find((s) => s.id === fid);
      if (series) {
        const cfg = state.userConfig || loadUserConfig();
        cfg.activePreset = "all";
        saveUserConfig();
        const searchTerm = fid === "sony-ps4" || fid === "sony-ps5" ? "" : series.name.split(" / ")[0];
        const qIn = document.getElementById("quick-search-input");
        if (qIn && searchTerm) qIn.value = searchTerm;
        state.quickFilterQuery = searchTerm.toLowerCase();
        if (fid === "sony-ps4" || fid === "sony-ps5") {
          cfg.activePreset = "Sony First-Party";
          saveUserConfig();
        }
        state.activateTabById?.(plat === "PS5" ? "tab-ps5" : "tab-ps4", false);
        recomputeAndRenderViews();
      }
    }
  });

  document.getElementById("detail-modal-body")?.addEventListener("mouseover", (e) => {
    const dot = e.target.closest("[data-spark-tip]");
    if (!dot) return;
    const out = document.getElementById("sparkline-hover-readout");
    if (out) out.textContent = dot.dataset.sparkTip || "";
  });

  document.getElementById("detail-modal-body")?.addEventListener("focusin", (e) => {
    const dot = e.target.closest("[data-spark-tip]");
    if (!dot) return;
    const out = document.getElementById("sparkline-hover-readout");
    if (out) out.textContent = dot.dataset.sparkTip || "";
  });

  document.getElementById("pref-tags-grid")?.addEventListener("change", () => {
    const cfg = state.userConfig || loadUserConfig();
    cfg.preferredTags = [...document.querySelectorAll(".pref-tag-cb:checked")].map((el) => el.value);
    saveUserConfig();
    if (cfg.autoApplyPreferredTags) {
      state.selectedTags = [...cfg.preferredTags];
      renderTagFilterControls();
    }
    renderAllTables();
  });

  document.getElementById("apply-pref-tags-btn")?.addEventListener("click", () => {
    const cfg = state.userConfig || loadUserConfig();
    state.selectedTags = [...(cfg.preferredTags || [])];
    renderTagFilterControls();
    renderAllTables();
    showToast(
      state.selectedTags.length
        ? `Applied ${state.selectedTags.length} preferred tag(s) to filter`
        : "No preferred tags selected",
      "info",
      3500
    );
  });

  document.getElementById("clear-pref-tags-btn")?.addEventListener("click", () => {
    const cfg = state.userConfig || loadUserConfig();
    cfg.preferredTags = [];
    saveUserConfig();
    if (cfg.autoApplyPreferredTags) {
      state.selectedTags = [];
      renderTagFilterControls();
    }
    renderProfileModal();
    renderAllTables();
  });

  document.getElementById("pref-auto-apply-tags")?.addEventListener("change", (e) => {
    const cfg = state.userConfig || loadUserConfig();
    cfg.autoApplyPreferredTags = Boolean(e.target.checked);
    saveUserConfig();
    if (cfg.autoApplyPreferredTags && cfg.preferredTags.length) {
      state.selectedTags = [...cfg.preferredTags];
      renderTagFilterControls();
      renderAllTables();
    }
  });

  document.getElementById("pref-default-preset")?.addEventListener("change", (e) => {
    const cfg = state.userConfig || loadUserConfig();
    cfg.defaultPreset = e.target.value;
    cfg.activePreset = e.target.value;
    saveUserConfig();
    recomputeAndRenderViews();
  });

  document.getElementById("profile-open-pw-btn")?.addEventListener("click", () => {
    document.getElementById("profile-dialog")?.close();
    renderPersonalWishlistModal();
    document.getElementById("personal-wishlist-dialog")?.showModal();
  });

  document.getElementById("profile-open-wl-mgr-btn")?.addEventListener("click", () => {
    if (state.staticMode) return;
    document.getElementById("profile-dialog")?.close();
    renderWishlistManagerRows();
    document.getElementById("wishlist-manager-dialog")?.showModal();
  });

  document.getElementById("preset-pills-bar")?.addEventListener("click", (e) => {
    const pill = e.target.closest("[data-preset]");
    if (!pill) return;
    const cfg = state.userConfig || loadUserConfig();
    cfg.activePreset = pill.dataset.preset || "all";
    saveUserConfig();
    recomputeAndRenderViews();
    announce(`Filtered by ${cfg.activePreset === "all" ? "All Catalog" : cfg.activePreset}`);
  });

  document.getElementById("store-prefs-regions")?.addEventListener("change", (e) => {
    const prefs = getEffectiveStorePrefs().filter((s) => !DEFUNCT_STORE_IDS.has(s.store_id));
    const map = Object.fromEntries(prefs.map((s) => [s.store_id, s.enabled_in_ui !== false]));
    const regCb = e.target.closest(".store-region-cb");
    const storeCb = e.target.closest(".store-pref-cb");
    if (regCb) {
      const reg = regCb.dataset.region;
      const checked = Boolean(regCb.checked);
      for (const s of prefs) {
        if (s.region === reg) map[s.store_id] = checked;
      }
    } else if (storeCb) {
      map[storeCb.dataset.storeId] = Boolean(storeCb.checked);
    } else {
      return;
    }
    persistStorePreferencesMap(map);
  });

  document.getElementById("reset-store-prefs-btn")?.addEventListener("click", async () => {
    const cfg = state.userConfig || loadUserConfig();
    cfg.enabledStoreOverrides = null;
    saveUserConfig();
    const basePrefs = (Array.isArray(state.storePrefs) && state.storePrefs.length ? state.storePrefs : FALLBACK_STORE_PREFS);
    const resetMap = Object.fromEntries(basePrefs.map((s) => [s.store_id, !DEFUNCT_STORE_IDS.has(s.store_id)]));
    state.storePrefs = basePrefs.map((s) => ({
      ...s,
      enabled_in_ui: !DEFUNCT_STORE_IDS.has(s.store_id),
      enabled_in_scrape: DEFUNCT_STORE_IDS.has(s.store_id) ? false : s.enabled_in_scrape,
    }));
    recomputeAndRenderViews();
    if (!state.staticMode) {
      try {
        await apiJson("/api/store-prefs", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ enabled_in_ui: resetMap }),
        });
      } catch {
        // ignore offline
      }
    }
    showToast("Reset store preferences to defaults", "info", 3000);
  });

  document.addEventListener("click", async (e) => {
    const detailBtn = e.target.closest("[data-detail-id]");
    if (detailBtn) {
      openGameDetail(detailBtn.dataset.detailId);
      return;
    }
    const rowDetailTr = e.target.closest("tr[data-row-detail-id]");
    if (rowDetailTr && !e.target.closest("a, button, input, select, label")) {
      openGameDetail(rowDetailTr.dataset.rowDetailId);
      return;
    }
    const scrapeBtn = e.target.closest("[data-scrape-id]");
    if (scrapeBtn) {
      scrapeSingleGame(scrapeBtn.dataset.scrapeId);
      return;
    }
    const personalBtn = e.target.closest("[data-toggle-personal-id]");
    if (personalBtn) {
      const gid = personalBtn.dataset.togglePersonalId;
      const nextVal = personalBtn.dataset.nextPersonal === "1";
      const row = state.allUnownedWishlistRows.find((r) => r.game.id === gid);
      if (row) {
        personalBtn.disabled = true;
        try {
          await togglePersonalWishlist(row.game, nextVal);
        } finally {
          if (document.body.contains(personalBtn)) personalBtn.disabled = false;
        }
      }
      return;
    }
    const delBtn = e.target.closest("[data-delete-wl-id]");
    if (delBtn && !state.staticMode) {
      const wid = delBtn.dataset.deleteWlId;
      delBtn.disabled = true;
      try {
        await apiJson(`/api/wishlist/${encodeURIComponent(wid)}`, { method: "DELETE" });
        await loadWishlistAndInsights();
        announce("Removed game from wishlist");
      } finally {
        delBtn.disabled = false;
      }
      return;
    }
    const fillBtn = e.target.closest("[data-fill-title]");
    if (fillBtn) {
      document.getElementById("add-title").value = fillBtn.dataset.fillTitle || "";
      document.getElementById("add-platform").value = fillBtn.dataset.fillPlat || "PS4";
      document.getElementById("add-year").value = fillBtn.dataset.fillYear || "";
      document.getElementById("add-category").value = fillBtn.dataset.fillCat || "Popular Third-Party (AAA)";
      document.getElementById("add-cover-url").value = fillBtn.dataset.fillCover || "";
      announce(`Selected ${fillBtn.dataset.fillTitle} (${fillBtn.dataset.fillPlat})`);
    }
  });

  document.getElementById("game-detail-dialog").addEventListener("close", () => {
    state.activeDetailId = null;
    state.activeDetailContext = null;
  });
  document.getElementById("detail-close-btn").addEventListener("click", () => {
    document.getElementById("game-detail-dialog").close();
    state.activeDetailId = null;
    state.activeDetailContext = null;
  });
  document.getElementById("detail-rescrape-btn").addEventListener("click", () => {
    if (state.activeDetailId && !state.staticMode) scrapeSingleGame(state.activeDetailId);
  });

  const pwDlg = document.getElementById("personal-wishlist-dialog");
  document.getElementById("pw-close-btn")?.addEventListener("click", () => pwDlg.close());
  document.getElementById("pw-search-input")?.addEventListener("input", (e) => {
    state.pwSearchText = e.target.value;
    renderPersonalWishlistModal();
  });
  document.getElementById("pw-show-catalog")?.addEventListener("change", (e) => {
    state.pwShowCatalog = Boolean(e.target.checked);
    renderPersonalWishlistModal();
  });

  const profileDlg = document.getElementById("profile-dialog");
  document.getElementById("profile-picker-btn").addEventListener("click", () => {
    document.getElementById("profile-io-status").textContent = "";
    renderProfileModal();
    profileDlg.showModal();
  });
  document.getElementById("profile-close-btn").addEventListener("click", () => profileDlg.close());
  document.getElementById("static-scrape-link")?.addEventListener("click", triggerGitHubScrapeDispatch);
  document.getElementById("toast-close-btn")?.addEventListener("click", () => {
    clearTimeout(state.toastTimer);
    document.getElementById("toast-banner").hidden = true;
  });
  document.getElementById("save-gh-pat-btn")?.addEventListener("click", () => {
    const input = document.getElementById("gh-pat-input");
    const val = (input?.value || "").trim();
    if (!val) {
      input?.focus();
      showToast("Paste a GitHub Personal Access Token first.", "warn", 3500);
      return;
    }
    setGhPat(val);
    showToast("Saved GitHub Sync Token in local browser storage.", "success", 4000);
  });
  document.getElementById("clear-gh-pat-btn")?.addEventListener("click", () => {
    setGhPat("");
    const input = document.getElementById("gh-pat-input");
    if (input) input.value = "";
    showToast("Cleared GitHub Sync Token from browser.", "info", 3500);
  });
  document.getElementById("reset-snapshot-btn")?.addEventListener("click", () => {
    resetOverridesToRepoSnapshot();
    const statusEl = document.getElementById("profile-io-status");
    if (statusEl) statusEl.textContent = "Cleared browser overrides — synced to repo snapshot.";
  });

  document.getElementById("export-profile-btn").addEventListener("click", exportActiveProfileJson);
  const fileInput = document.getElementById("import-profile-file");
  document.getElementById("import-profile-btn").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (file) {
      await importProfileFromFile(file);
      fileInput.value = "";
    }
  });

  const wlDlg = document.getElementById("wishlist-manager-dialog");
  document.getElementById("manage-list-btn").addEventListener("click", () => {
    renderWishlistManagerRows();
    wlDlg.showModal();
  });
  document.getElementById("wl-close-btn").addEventListener("click", () => wlDlg.close());
  document.getElementById("wl-modal-filter").addEventListener("input", (e) => {
    state.wlModalFilter = e.target.value;
    renderWishlistManagerRows();
  });

  document.getElementById("autodetect-btn").addEventListener("click", runAutoDetect);
  document.getElementById("add-title").addEventListener("input", () => {
    clearTimeout(state.autodetectTimer);
    state.autodetectTimer = setTimeout(() => {
      if (document.getElementById("add-title").value.trim().length >= 3) {
        runAutoDetect();
      }
    }, 500);
  });

  document.getElementById("add-game-form").addEventListener("submit", async (e) => {
    if (state.staticMode) return;
    e.preventDefault();
    const title = document.getElementById("add-title").value.trim();
    const platform = document.getElementById("add-platform").value;
    const yearRaw = document.getElementById("add-year").value.trim();
    const category = document.getElementById("add-category").value;
    const coverUrl = document.getElementById("add-cover-url").value.trim() || null;
    if (!title) return;

    await apiJson("/api/wishlist", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title,
        platform,
        year: yearRaw ? Number(yearRaw) : null,
        category,
        cover_url: coverUrl,
      }),
    });
    e.target.reset();
    document.getElementById("add-cover-url").value = "";
    document.getElementById("autodetect-results").hidden = true;
    await loadWishlistAndInsights();
    announce(`Added ${title} (${platform}) to wishlist`);
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  try {
    const savedView = localStorage.getItem(PUR_VIEW_KEY);
    if (savedView === "shelf" || savedView === "table") state.purchasedViewMode = savedView;
    const savedGroup = localStorage.getItem(PUR_GROUP_KEY);
    if (["platform", "franchise", "play_status"].includes(savedGroup)) state.purchasedShelfGroup = savedGroup;
  } catch {}
  loadUserConfig();
  renderFxBadge();
  renderProfileHeaderChip();
  renderPresetPillsBar();
  renderTagFilterControls();
  setupTabs();
  setupSortableTables();
  wireEvents();

  if (isLocalEnvironment()) {
    const apiOk = await loadHealth();
    if (apiOk) {
      await loadWishlistAndInsights();
      return;
    }
  }

  // Static / GitHub Pages mode
  try {
    await fetchStaticSnapshot();
  } catch (err) {
    console.error("Static snapshot load failed:", err);
    applyStaticModeUI("Failed to load");
    const pill = document.getElementById("snapshot-pill");
    if (pill) pill.textContent = `Snapshot load failed: ${err.message}`;
  }
});
