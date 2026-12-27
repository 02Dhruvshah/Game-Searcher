"use strict";

const GITHUB_SNAPSHOT_URL =
  "https://raw.githubusercontent.com/02Dhruvshah/Game-Searcher/main/public/prices.json";
const GH_OWNER = "02Dhruvshah";
const GH_REPO = "Game-Searcher";
const GH_BRANCH = "main";
const GH_WORKFLOW_FILE = "scrape_snapshot.yml";
const GH_PAT_STORAGE_KEY = "discvault_gh_pat";
const STATE_STORAGE_KEY = "discvault_state_v2";
const LEGACY_PROFILE_KEY = "discvault_profiles_v1";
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

const BUNDLE_GROUPS = [
  { id: "watch-dogs-duo", title: "Watch Dogs 1 + Watch Dogs 2 Regional Bundle", members: ["watch-dogs-ps4", "watch-dogs-2-ps4"] },
  { id: "mgs-v-duo", title: "Metal Gear Solid V: Ground Zeroes + Phantom Pain", members: ["mgs-v-ground-zeroes-ps4", "mgs-v-the-phantom-pain-ps4"], alt: "mgs-v-definitive-experience-ps4" },
  { id: "dishonored-arkane", title: "Arkane Dishonored + Prey Bundle", members: ["dishonored-definitive-edition-ps4", "dishonored-2-ps4", "dishonored-death-of-the-outsider-ps4", "prey-ps4"], alt: "dishonored-prey-arkane-collection-ps4" },
  { id: "tomb-raider-trilogy", title: "Tomb Raider Survivor Trilogy (3 Discs)", members: ["tomb-raider-definitive-edition-ps4", "rise-of-the-tomb-raider-20-year-celebration-ps4", "shadow-of-the-tomb-raider-definitive-edition-ps4"] },
  { id: "gravity-rush-duo", title: "Gravity Rush Remastered + Gravity Rush 2", members: ["gravity-rush-remastered-ps4", "gravity-rush-2-ps4"] },
  { id: "tlou-duo", title: "The Last of Us Remastered + Part II", members: ["the-last-of-us-remastered-ps4", "the-last-of-us-part-ii-ps4"] },
  { id: "uncharted-ps4-duo", title: "Uncharted 4 + Lost Legacy vs Legacy of Thieves", members: ["uncharted-4-a-thiefs-end-ps4", "uncharted-the-lost-legacy-ps4"], alt: "uncharted-legacy-of-thieves-collection-ps5" },
  { id: "re-remake-trilogy", title: "Resident Evil 2 + 3 + 4 Bundle", members: ["resident-evil-2-ps4", "resident-evil-3-ps4", "resident-evil-4-ps4"] },
  { id: "re-5-6-duo", title: "Resident Evil 5 + Resident Evil 6", members: ["resident-evil-5-ps4", "resident-evil-6-ps4"] },
  { id: "plague-tale-duo", title: "A Plague Tale: Innocence + Requiem", members: ["a-plague-tale-innocence-ps4", "a-plague-tale-requiem-ps5"] },
  { id: "ff7-duo", title: "Final Fantasy VII Remake + Rebirth", members: ["final-fantasy-vii-remake-ps4", "final-fantasy-vii-rebirth-ps5"] },
  { id: "batman-arkham", title: "Batman: Return to Arkham vs Arkham Collection", members: ["batman-return-to-arkham-ps4"], alt: "batman-arkham-collection-ps4" },
  { id: "kingdom-hearts-bundle", title: "Kingdom Hearts: Story So Far vs All-In-One", members: ["kingdom-hearts-the-story-so-far-ps4"], alt: "kingdom-hearts-all-in-one-package-ps4" },
];

const state = {
  staticMode: false,
  snapshotUpdatedAt: null,
  fxRates: { INR: 1, GBP: 108.5, SGD: 63.5 },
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
  wlModalFilter: "",
  pwSearchText: "",
  pwShowCatalog: false,
  activeTab: "ps4",
  insightsDirty: true,
  filterIncompletePurchased: false,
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
  };
}

function sanitizePurchasedList(items) {
  if (!Array.isArray(items)) return [];
  const validStatuses = new Set(["complete", "play_disc_only", "data_disc_only", "faulty_play_disc"]);
  return items
    .filter((p) => p && (p.id || p.title))
    .map((p) => {
      const paidVal = p.price_paid_inr ?? p.purchase_price_inr;
      const status = validStatuses.has(p.disc_status) ? p.disc_status : "complete";
      return {
        id: String(p.id || p.title),
        title: String(p.title || p.id),
        platform: p.platform === "PS5" ? "PS5" : "PS4",
        ...(paidVal != null ? { price_paid_inr: Number(paidVal), purchase_price_inr: Number(paidVal) } : {}),
        ...(p.price_paid_raw ? { price_paid_raw: String(p.price_paid_raw) } : {}),
        disc_status: status,
        notes: p.notes != null ? String(p.notes) : "",
        ...(p.estimated_value_inr != null ? { estimated_value_inr: Number(p.estimated_value_inr) } : {}),
        ...(p.store ? { store: String(p.store) } : {}),
        ...(p.purchased_at ? { purchased_at: String(p.purchased_at) } : {}),
        ...(p.year != null ? { year: Number(p.year) } : {}),
        ...(p.category ? { category: String(p.category) } : {}),
        ...(Array.isArray(p.tags) && p.tags.length ? { tags: p.tags } : {}),
        ...(p.cover_url ? { cover_url: String(p.cover_url) } : {}),
      };
    });
}

function sanitizeUserConfig(raw) {
  const base = defaultUserConfig();
  if (!raw || typeof raw !== "object") return base;
  const defaultPreset = PRESET_FILTERS.includes(raw.defaultPreset) ? raw.defaultPreset : "all";
  const activePreset = PRESET_FILTERS.includes(raw.activePreset) ? raw.activePreset : defaultPreset;
  const sortBy = ["relevance", "price_asc", "price_desc", "alpha"].includes(raw.sortBy)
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
  const pwCountEl = document.getElementById("personal-wishlist-count");
  if (pwCountEl) {
    const pwCount = state.allUnownedWishlistRows.filter((r) => isGameInPersonalWishlist(r.game)).length;
    pwCountEl.textContent = String(pwCount);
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

  const sortSel = document.getElementById("wishlist-sort-select");
  if (sortSel && sortSel.value !== cfg.sortBy) {
    sortSel.value = cfg.sortBy;
  }
}

const CURRENCY_SYMBOLS = { INR: "₹", GBP: "£", SGD: "S$" };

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
  return { sha: data.sha, items: Array.isArray(parsed) ? parsed : [] };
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
  const titleHint = `${item.title} — ${item.store} (${item.stock_detail})${item.stale ? " [Carried forward cached listing]" : ""}`;
  return `
    <a class="price-pill ${extraClass}"
       href="${escapeHtml(item.url)}"
       target="_blank"
       rel="noopener noreferrer"
       title="${escapeHtml(titleHint)}">
      <span class="price-pill-amount">${escapeHtml(combined)}</span>
      <span class="price-pill-store">${escapeHtml(item.store)}${escapeHtml(storeBadge)}${escapeHtml(staleTag)}</span>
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

function formatCleanInStockDetail(detail) {
  const raw = String(detail || "").trim();
  if (!raw || /^in\s+stock$/i.test(raw)) return "Available";
  if (/^in\s+store\b/i.test(raw)) return raw;
  const qtyCountMatch = raw.match(/^(\d+)\s+in\s+stock\b(.*)$/i);
  if (qtyCountMatch) {
    const tail = qtyCountMatch[2] ? qtyCountMatch[2].trim() : "";
    return tail ? `${qtyCountMatch[1]} units ${tail}` : `${qtyCountMatch[1]} units`;
  }
  const parenQty = raw.match(/^in\s+stock\s*\(([^)]+)\)$/i);
  if (parenQty) {
    return parenQty[1].trim();
  }
  const onlineMatch = raw.match(/^in\s+stock\s+(online\b.*)$/i);
  if (onlineMatch) {
    return onlineMatch[1].trim();
  }
  const stripped = raw.replace(/^in\s+stock[:\s-]*/i, "").trim();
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

function computeStaticInsights(games, rows) {
  const byId = Object.fromEntries(rows.map((r) => [r.game.id, r]));
  const rawById = Object.fromEntries(games.map((g) => [g.id, g]));
  const cards = [];

  for (const grp of BUNDLE_GROUPS) {
    const memberIds = grp.members.filter((id) => Boolean(byId[id]));
    if (!memberIds.length) continue;

    const inAny = Object.fromEntries(memberIds.map((id) => [id, byId[id].best_in_used || pickBestOffer(rawById[id]?.in_stock_offers, "IN")]));
    for (const [extRegion, curSym] of [["UK", "£"], ["SG", "S$"]]) {
      const extKey = extRegion === "UK" ? "best_uk_used" : "best_sg_used";
      const extItems = Object.fromEntries(memberIds.map((id) => [id, byId[id][extKey]]));
      if (memberIds.length >= 2 && memberIds.every((id) => Boolean(extItems[id]))) {
        const extLocalSum = memberIds.reduce((s, id) => s + Number(extItems[id].price_local), 0);
        const extInrSum = memberIds.reduce((s, id) => s + Number(extItems[id].price_inr), 0);
        const inComplete = memberIds.every((id) => Boolean(inAny[id]));
        const inInrSum = inComplete ? memberIds.reduce((s, id) => s + Number(inAny[id].price_inr), 0) : null;
        const partsStr = memberIds.map((id) => `${byId[id].game.title} (${formatLocal(extItems[id].price_local, extItems[id].currency)})`).join(" + ");
        const localDisp = `${curSym}${extLocalSum.toFixed(2).replace(/\.00$/, "")}`;
        const extStore = extItems[memberIds[0]].store;

        if (inInrSum !== null && inInrSum - extInrSum >= 250) {
          const savings = Math.round(inInrSum - extInrSum);
          cards.push({
            id: `bundle-${grp.id}-${extRegion.toLowerCase()}`,
            type: "regional_bundle",
            badge: `${extRegion} Bundle Savings`,
            priority: 100 + Math.min(Math.floor(savings / 100), 50),
            title: `${grp.title} — Save ₹${savings.toLocaleString("en-IN")} in ${extRegion}`,
            summary: `${partsStr} = ${localDisp} (≈₹${Math.round(extInrSum).toLocaleString("en-IN")}) at ${extStore} vs ₹${Math.round(inInrSum).toLocaleString("en-IN")} in India.`,
            links: memberIds.map((id) => ({
              label: `${byId[id].game.title} (${formatLocal(extItems[id].price_local, extItems[id].currency)})`,
              url: extItems[id].url,
              store: extItems[id].store,
            })),
          });
        } else if (!inComplete) {
          const missing = memberIds.filter((id) => !inAny[id]).map((id) => byId[id].game.title);
          cards.push({
            id: `bundle-avail-${grp.id}-${extRegion.toLowerCase()}`,
            type: "regional_bundle",
            badge: `In Stock in ${extRegion}`,
            priority: 85,
            title: `${grp.title} — Full Set Available in ${extRegion}`,
            summary: `${partsStr} = ${localDisp} (≈₹${Math.round(extInrSum).toLocaleString("en-IN")}) in ${extRegion}. In India, ${missing.join(", ")} currently out of stock.`,
            links: memberIds.map((id) => ({
              label: `${byId[id].game.title} (${formatLocal(extItems[id].price_local, extItems[id].currency)})`,
              url: extItems[id].url,
              store: extItems[id].store,
            })),
          });
        }
      }
    }

    if (grp.alt && byId[grp.alt] && memberIds.length >= 2) {
      const altBest = byId[grp.alt].best_overall_any;
      const indivBest = memberIds.map((id) => byId[id].best_overall_any);
      if (altBest && indivBest.every(Boolean)) {
        const indivSum = indivBest.reduce((s, it) => s + Number(it.price_inr), 0);
        if (altBest.price_inr + 150 < indivSum) {
          const diff = Math.round(indivSum - altBest.price_inr);
          cards.push({
            id: `collection-deal-${grp.alt}`,
            type: "collection_deal",
            badge: "Bundle Pack Smarter",
            priority: 90,
            title: `Buy ${byId[grp.alt].game.title} Instead of Separate Discs`,
            summary: `${byId[grp.alt].game.title} is ${formatCombinedPrice(altBest)} at ${altBest.store}, saving ₹${diff.toLocaleString("en-IN")} vs ₹${Math.round(indivSum).toLocaleString("en-IN")} for the separate discs.`,
            links: [{ label: `${byId[grp.alt].game.title} (${formatInr(altBest.price_inr)})`, url: altBest.url, store: altBest.store }],
          });
        }
      }
    }
  }

  for (const row of rows) {
    const g = row.game;
    if (!row.best_overall_used && row.best_new) {
      cards.push({
        id: `used-oos-new-${g.id}`,
        type: "used_oos_new_only",
        badge: "Used OOS — New Only",
        priority: 82,
        title: `${g.title} (${g.platform}) — Pre-Owned Sold Out Everywhere`,
        summary: `All tracked pre-owned stores are out of stock, but New (Sealed) is in stock at ${row.best_new.store} for ${formatCombinedPrice(row.best_new)}.`,
        links: [{ label: `Buy New (${formatInr(row.best_new.price_inr)})`, url: row.best_new.url, store: row.best_new.store }],
      });
    } else if (row.best_used_in && row.best_new && row.best_new.price_inr <= row.best_used_in.price_inr + 100) {
      const diff = Math.round(row.best_used_in.price_inr - row.best_new.price_inr);
      const tail = diff > 0 ? `₹${diff.toLocaleString("en-IN")} cheaper than used!` : "almost the exact same price as used!";
      cards.push({
        id: `new-beats-used-${g.id}`,
        type: "new_beats_used",
        badge: "Buy New Smarter",
        priority: 88,
        title: `${g.title} (${g.platform}) — Sealed Beats Pre-Owned`,
        summary: `New (Sealed) at ${row.best_new.store} is ${formatInr(row.best_new.price_inr)} vs cheapest IN used ${formatInr(row.best_used_in.price_inr)} (${row.best_used_in.store}) — ${tail}`,
        links: [
          { label: `New: ${row.best_new.store} (${formatInr(row.best_new.price_inr)})`, url: row.best_new.url, store: row.best_new.store },
          { label: `Used: ${row.best_used_in.store} (${formatInr(row.best_used_in.price_inr)})`, url: row.best_used_in.url, store: row.best_used_in.store },
        ],
      });
    }

    if (row.best_overall_any && row.all_time_low && Number(row.all_time_low.price_inr) > 0) {
      const atlVal = Number(row.all_time_low.price_inr);
      if (row.best_overall_any.price_inr <= atlVal + 1) {
        cards.push({
          id: `atl-${g.id}`,
          type: "all_time_low",
          badge: "All-Time Low · 0% vs ATL",
          priority: 75 + ((g.tags || []).includes("rare") ? 10 : 0),
          title: `${g.title} (${g.platform}) at All-Time Low — ${formatInr(row.best_overall_any.price_inr)}`,
          summary: `Matches 100% All-Time Low (+0% vs ATL) at ${row.best_overall_any.store} [${row.best_overall_any.region}] (${formatCombinedPrice(row.best_overall_any)}).`,
          links: [{ label: `${row.best_overall_any.store} (${formatInr(row.best_overall_any.price_inr)})`, url: row.best_overall_any.url, store: row.best_overall_any.store }],
        });
      } else if (row.best_in_used && row.best_in_used.price_inr <= atlVal * 1.1) {
        const inPct = Math.max(0, Math.round(((row.best_in_used.price_inr - atlVal) / atlVal) * 100));
        cards.push({
          id: `atl-${g.id}`,
          type: "all_time_low",
          badge: `Near ATL · +${inPct}% vs ATL`,
          priority: 70 + ((g.tags || []).includes("rare") ? 10 : 0),
          title: `${g.title} (${g.platform}) Within ${inPct}% of ATL — ${formatInr(row.best_in_used.price_inr)}`,
          summary: `Best India price ${formatInr(row.best_in_used.price_inr)} (${row.best_in_used.store}) is only +${inPct}% above its ${formatInr(atlVal)} All-Time Low.`,
          links: [{ label: `${row.best_in_used.store} (${formatInr(row.best_in_used.price_inr)})`, url: row.best_in_used.url, store: row.best_in_used.store }],
        });
      }
    }

    const bestInAny = row.best_in_used || pickBestOffer(rawById[g.id]?.in_stock_offers, "IN");
    if (bestInAny && bestInAny.price_inr > 0) {
      const extPick = pickBestOffer(
        [row.best_uk_used, row.best_sg_used, pickBestOffer(rawById[g.id]?.in_stock_offers, "UK"), pickBestOffer(rawById[g.id]?.in_stock_offers, "SG")].filter(Boolean)
      );
      if (extPick && extPick.price_inr < bestInAny.price_inr * 0.5) {
        const pctOff = Math.round(((bestInAny.price_inr - extPick.price_inr) / bestInAny.price_inr) * 100);
        const sav = Math.round(bestInAny.price_inr - extPick.price_inr);
        cards.push({
          id: `import-arbitrage-${g.id}`,
          type: "import_arbitrage",
          badge: `Import Arbitrage · ${pctOff}% Cheaper`,
          priority: 95 + Math.min(Math.floor(pctOff / 10), 10),
          title: `${g.title} (${g.platform}) — ${pctOff}% Cheaper in ${extPick.region}`,
          summary: `${formatCombinedPrice(extPick)} at ${extPick.store} [${extPick.region}] vs ${formatInr(bestInAny.price_inr)} at ${bestInAny.store} [IN] — save ₹${sav.toLocaleString("en-IN")}!`,
          links: [
            { label: `Import: ${extPick.store} (${formatLocal(extPick.price_local, extPick.currency)})`, url: extPick.url, store: extPick.store },
            { label: `India: ${bestInAny.store} (${formatInr(bestInAny.price_inr)})`, url: bestInAny.url, store: bestInAny.store },
          ],
        });
      }
    }

    if ((g.tags || []).includes("rare") && row.best_overall_any) {
      cards.push({
        id: `rare-${g.id}`,
        type: "rare_in_stock",
        badge: "Rare Disc In Stock",
        priority: 84,
        title: `${g.title} (${g.platform}) Available — ${formatCombinedPrice(row.best_overall_any)}`,
        summary: `Hard-to-find disc is in stock at ${row.best_overall_any.store} (${row.best_overall_any.region}) — ${row.best_overall_any.stock_detail}.`,
        links: [{ label: `Grab at ${row.best_overall_any.store}`, url: row.best_overall_any.url, store: row.best_overall_any.store }],
      });
    }
  }

  cards.sort((a, b) => b.priority - a.priority || a.title.localeCompare(b.title));
  return cards.slice(0, 40);
}

const SNAPSHOT_IDB_NAME = "discvault_cache_db";
const SNAPSHOT_IDB_STORE = "snapshots";
const SNAPSHOT_IDB_KEY = "prices_v1";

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

async function idbGetSnapshot() {
  const db = await openSnapshotCacheDb();
  if (!db) return null;
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(SNAPSHOT_IDB_STORE, "readonly");
      const req = tx.objectStore(SNAPSHOT_IDB_STORE).get(SNAPSHOT_IDB_KEY);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

async function idbSetSnapshot(record) {
  const db = await openSnapshotCacheDb();
  if (!db) return;
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(SNAPSHOT_IDB_STORE, "readwrite");
      tx.objectStore(SNAPSHOT_IDB_STORE).put(record, SNAPSHOT_IDB_KEY);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

function applyStaticSnapshotPayload(snapshot) {
  syncSnapshotTimestamp(snapshot.updated_at);
  applyStaticModeUI(snapshot.updated_at);
  if (snapshot.fx_rates) {
    state.fxRates = snapshot.fx_rates;
    renderFxBadge();
  }

  const offersMap = {};
  const rows = (snapshot.games || []).map((g) => {
    const allOffers = g.offers || [];
    const inStockOffers = g.in_stock_offers || allOffers.filter((o) => o.in_stock);
    const outOfStockOffers = g.out_of_stock_offers || allOffers.filter((o) => !o.in_stock);
    offersMap[g.id] = { in_stock: inStockOffers, out_of_stock: outOfStockOffers };

    const bestInUsed = pickBestOffer(inStockOffers, "IN", "used") || (g.best_india && g.best_india.condition === "used" ? g.best_india : null);
    const bestUkUsed = pickBestOffer(inStockOffers, "UK", "used") || (g.best_uk && g.best_uk.condition === "used" ? g.best_uk : null);
    const bestSgUsed = pickBestOffer(inStockOffers, "SG", "used") || (g.best_sg && g.best_sg.condition === "used" ? g.best_sg : null);
    const bestOverallUsed = pickBestOffer(inStockOffers, null, "used");
    const bestNew = pickBestOffer(inStockOffers, null, "new");
    const bestOverallAny = g.cheapest_overall || pickBestOffer(inStockOffers);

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
        target_price_inr: g.target_price_inr != null ? Number(g.target_price_inr) : null,
      },
      best_in_used: bestInUsed,
      best_used_in: bestInUsed,
      best_uk_used: bestUkUsed,
      best_sg_used: bestSgUsed,
      best_overall_used: bestOverallUsed,
      best_new: bestNew,
      best_overall_any: bestOverallAny,
      all_time_low: g.all_time_low,
      in_stock_count: inStockOffers.length,
      oos_count: outOfStockOffers.length,
      total_listings: inStockOffers.length + outOfStockOffers.length,
      last_scraped: snapshot.updated_at,
      has_new_deal: Boolean(bestNew && (!bestInUsed || bestNew.price_inr <= bestInUsed.price_inr + 100)),
    };
  });

  state.staticOffersById = offersMap;
  state.rawSnapshotGames = snapshot.games || [];
  state.baseWishlistRows = rows;
  state.serverPurchased = snapshot.purchased || [];
  state.baseInsights = [];

  recomputeAndRenderViews();
}

async function fetchNetworkSnapshot() {
  const cacheBust = `?t=${Date.now()}`;
  const urls = [`${GITHUB_SNAPSHOT_URL}${cacheBust}`, `./prices.json${cacheBust}`, `../public/prices.json${cacheBust}`];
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

function recomputeAndRenderViews() {
  const cfg = state.userConfig || loadUserConfig();
  const purchasedList = getActivePurchasedList();
  const purchasedIds = new Set(purchasedList.map((p) => p.id));

  // If a previously repo-seeded owned item was moved back to wishlist temporarily in static mode
  // and does not already exist in baseWishlistRows, synthesize a clean wishlist row so it shows up.
  const baseById = new Map(state.baseWishlistRows.map((r) => [r.game.id, r]));
  const unownedRows = state.baseWishlistRows.filter((r) => !purchasedIds.has(r.game.id));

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
      }
    }
  }

  state.allUnownedWishlistRows = unownedRows;
  const visibleRows = unownedRows.filter((r) => matchesActivePreset(r.game));
  const visibleIdSet = new Set(visibleRows.map((r) => r.game.id));

  state.wishlistRows = visibleRows;
  state.purchased = purchasedList;
  buildSearchAndFilterIndexes(unownedRows, purchasedList);

  if (state.staticMode) {
    state.insights = computeStaticInsights(state.rawSnapshotGames, visibleRows);
  } else {
    state.insights = (state.baseInsights || []).filter((card) => {
      const cid = String(card.id || "");
      for (const prefix of ["used-oos-new-", "new-beats-used-", "atl-", "rare-", "import-arbitrage-"]) {
        if (cid.startsWith(prefix)) {
          const wid = cid.slice(prefix.length);
          return visibleIdSet.has(wid);
        }
      }
      return true;
    });
  }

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
    renderStoreHealth(data.store_health || [], data.stores || {});
    return true;
  } catch (err) {
    console.warn("Local API unavailable, switching to static snapshot mode:", err);
    return false;
  }
}

function renderFxBadge() {
  const gbp = Number(state.fxRates.GBP || 108.5).toFixed(2);
  const sgd = Number(state.fxRates.SGD || 63.5).toFixed(2);
  const text = `FX: £1 = ₹${gbp} · S$1 = ₹${sgd}`;
  const badge = document.getElementById("fx-badge");
  if (badge) badge.textContent = text;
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
  const staticScrapeLink = document.getElementById("static-scrape-link");
  if (staticScrapeLink) staticScrapeLink.hidden = true;
  const localScrapeBtn = document.getElementById("scrape-all-btn");
  if (localScrapeBtn) localScrapeBtn.hidden = false;

  state.baseWishlistRows = wishData.items || [];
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
  for (const row of state.allUnownedWishlistRows) {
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
    const inBest = row.best_in_used || row.best_used_in;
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

    let arbInfo = null;
    if (inBest && Number(inBest.price_inr) > 0) {
      const extCandidates = [row.best_uk_used, row.best_sg_used].filter(
        (x) => x && Number(x.price_inr) < Number(inBest.price_inr) * 0.5
      );
      if (extCandidates.length) {
        extCandidates.sort((a, b) => Number(a.price_inr) - Number(b.price_inr));
        const extBest = extCandidates[0];
        const pctOff = Math.round(
          ((Number(inBest.price_inr) - Number(extBest.price_inr)) / Number(inBest.price_inr)) * 100
        );
        arbInfo = {
          pctOff,
          region: extBest.region,
          extPrice: formatCombinedPrice(extBest),
          inPrice: formatInr(inBest.price_inr),
          store: extBest.store,
        };
      }
    }

    const targetPrice = getEffectiveTargetPrice(g);
    const targetHit = Boolean(inBest && targetPrice != null && Number(inBest.price_inr) <= targetPrice);

    const normKey = normalizeSearchKey(g.title);
    const normDedupe = normalizeTitleForDedupe(g.title);
    const searchHay = `${g.title} ${g.year || ""} ${g.platform} ${g.category} ${genreTags.join(" ")}`.toLowerCase();
    rowIndex.set(g.id, {
      tagSet: new Set(genreTags),
      isNearAtl,
      atlDeltaPct,
      arbInfo,
      targetPrice,
      targetHit,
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
  const inBest = row?.best_in_used || row?.best_used_in;
  const atl = row?.all_time_low;
  if (!inBest || !atl) return false;
  const inPrice = Number(inBest.price_inr);
  const atlPrice = Number(atl.price_inr);
  if (!Number.isFinite(inPrice) || !Number.isFinite(atlPrice) || atlPrice <= 0) return false;
  return inPrice <= atlPrice * 1.1;
}

function filterRow(row) {
  const idx = state.searchIndexById.get(row?.game?.id);
  if (state.nearAtlOnly && !(idx ? idx.isNearAtl : isNearAtlRow(row))) return false;
  if (state.quickFilterQuery && !(idx ? idx.searchHay.includes(state.quickFilterQuery) : row.game.title.toLowerCase().includes(state.quickFilterQuery))) {
    return false;
  }
  if (!state.selectedTags.length) return true;
  const gameTags = idx ? idx.tagSet : new Set(getDisplayGenreTags(row.game));
  return state.selectedTags.some((t) => gameTags.has(t));
}

function rowBestPriceInr(row) {
  if (row.best_overall_used) return Number(row.best_overall_used.price_inr);
  if (row.best_overall_any) return Number(row.best_overall_any.price_inr);
  return Infinity;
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

    // Default: "relevance" -> popular AAA titles first, niche tier 30 titles lower
    const aTier = Number.isFinite(Number(a.game.relevance_tier)) ? Number(a.game.relevance_tier) : 10;
    const bTier = Number.isFinite(Number(b.game.relevance_tier)) ? Number(b.game.relevance_tier) : 10;
    if (aTier !== bTier) return aTier - bTier;
    if (aHas !== bHas) return aHas - bHas;
    if (ap !== bp) return ap - bp;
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

function buildGameCellHtml(row) {
  const g = row.game;
  const cfg = state.userConfig || loadUserConfig();
  const prefSet = new Set(cfg.preferredTags || []);
  const rowIdx = state.searchIndexById.get(g.id);
  const rareTag = (g.tags || []).includes("rare") ? `<span class="tag-chip rare">★ Rare</span>` : "";
  const arbInfo = rowIdx ? rowIdx.arbInfo : null;
  const arbBadge = arbInfo
    ? `<span class="tag-chip arb-badge" title="${escapeHtml(`Import Arbitrage: ${arbInfo.pctOff}% cheaper in ${arbInfo.region} (${arbInfo.extPrice} at ${arbInfo.store}) vs ${arbInfo.inPrice} in India`)}">-${arbInfo.pctOff}% ${escapeHtml(arbInfo.region)}</span>`
    : "";
  const upgBadge =
    g.platform === "PS4" && (g.ps5_upgrade === "free" || g.ps5_upgrade === "paid")
      ? `<span class="tag-chip upgrade-badge ${g.ps5_upgrade}" title="${g.ps5_upgrade === "free" ? "PS4 disc includes free PS5 upgrade" : "PS4 disc supports paid PS5 upgrade"}">${g.ps5_upgrade === "free" ? "Free PS5" : "Paid PS5"}</span>`
      : "";
  const buyBadge =
    rowIdx && rowIdx.targetHit
      ? `<span class="tag-chip buy-target-badge" title="${escapeHtml(`Target price hit: Best India ₹${Math.round(rowIdx.inBestInr)} ≤ Target ₹${Math.round(rowIdx.targetPrice)}`)}">BUY ≤ ₹${Math.round(rowIdx.targetPrice).toLocaleString("en-IN")}</span>`
      : "";
  const catCls = categoryClass(g.category);
  const yearStr = g.year ? `(${g.year})` : "";
  const genres = getDisplayGenreTags(g).slice(0, 3);
  const genreHtml = genres.length
    ? `<span class="row-genres">${genres
        .map((t) => (prefSet.has(t) ? `<span class="pref-hit">${escapeHtml(t)}</span>` : escapeHtml(t)))
        .join(" · ")}</span>`
    : "";
  const pendingScrape = Number(row.total_listings || 0) === 0;
  const countTxt = pendingScrape
    ? "Pending scrape"
    : state.staticMode
    ? `${row.in_stock_count} in stock`
    : `${row.in_stock_count} in stock · ${row.oos_count} OOS`;
  return `
    <div class="game-row-wrap">
      ${buildThumbHtml(g)}
      <div class="game-cell">
        <button type="button" class="game-title-btn" data-detail-id="${escapeHtml(g.id)}">
          ${escapeHtml(g.title)} ${escapeHtml(yearStr)}
        </button>
        <div class="game-meta">
          <span class="tag-chip ${catCls}">${escapeHtml(g.category)}</span>
          ${rareTag}
          ${upgBadge}
          ${buyBadge}
          ${arbBadge}
          ${genreHtml}
          <span>${countTxt}</span>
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

function buildActionsCell(gameId) {
  const scrapeBtn = state.staticMode
    ? ""
    : `<button type="button" class="btn btn-xs btn-accent" data-scrape-id="${escapeHtml(gameId)}" title="Scrape now">↻</button>`;
  return `
    <div class="row-actions">
      ${scrapeBtn}
      <button type="button" class="btn btn-xs btn-ghost" data-detail-id="${escapeHtml(gameId)}" title="All offers & history">Details</button>
    </div>
  `;
}

function buildPreOwnedTableRows(tbody, rows) {
  const sorted = sortWishlistRows(rows.filter(filterRow));
  renderChunkedTable(
    tbody,
    sorted,
    (row) => {
      const g = row.game;
      const inVal = row.best_in_used ? row.best_in_used.price_inr : 999999999;
      const ukVal = row.best_uk_used ? row.best_uk_used.price_inr : 999999999;
      const sgVal = row.best_sg_used ? row.best_sg_used.price_inr : 999999999;
      const ovVal = row.best_overall_used ? row.best_overall_used.price_inr : 999999999;
      const atlVal = row.all_time_low ? row.all_time_low.price_inr : 999999999;
      const isPending = Number(row.total_listings || 0) === 0;

      return `
        <tr data-id="${escapeHtml(g.id)}">
          <td data-value="${escapeHtml(g.title)}">${buildGameCellHtml(row)}</td>
          <td data-value="${inVal}">${renderPricePill(row.best_in_used, "", { pendingScrape: isPending })}</td>
          <td data-value="${ukVal}">${renderPricePill(row.best_uk_used, "", { pendingScrape: isPending })}</td>
          <td data-value="${sgVal}">${renderPricePill(row.best_sg_used, "", { pendingScrape: isPending })}</td>
          <td data-value="${ovVal}">${renderPricePill(row.best_overall_used, "best-overall", { pendingScrape: isPending })}</td>
          <td data-value="${atlVal}">${renderAtlCell(row.all_time_low, row)}</td>
          <td>${buildActionsCell(g.id)}</td>
        </tr>
      `;
    },
    7,
    `<tr><td colspan="7" class="muted">No matching games.</td></tr>`
  );
}

function buildNewVsUsedRows(tbody, rows) {
  const filtered = rows.filter(filterRow).filter((r) => r.best_new || r.best_overall_used || r.total_listings === 0);
  const ordered = [...filtered].sort((a, b) => {
    const aScore = a.best_new ? (a.has_new_deal ? 0 : 1) : 2;
    const bScore = b.best_new ? (b.has_new_deal ? 0 : 1) : 2;
    if (aScore !== bScore) return aScore - bScore;
    const ap = a.best_new ? a.best_new.price_inr : 999999999;
    const bp = b.best_new ? b.best_new.price_inr : 999999999;
    return ap - bp;
  });

  renderChunkedTable(
    tbody,
    ordered,
    (row) => {
      const g = row.game;
      const isPending = Number(row.total_listings || 0) === 0;
      const newVal = row.best_new ? row.best_new.price_inr : 999999999;
      const usedVal = row.best_overall_used ? row.best_overall_used.price_inr : 999999999;
      let verdictHtml = isPending
        ? `<span class="pending-scrape-badge">Pending Scrape</span>`
        : `<span class="verdict-pill used-better">Not Scraped Yet</span>`;
      let verdictSort = "z";

      if (row.best_new && !row.best_overall_used) {
        verdictHtml = `<span class="verdict-pill used-oos">★ Used OOS — New Only</span>`;
        verdictSort = "0-used-oos";
      } else if (row.best_new && row.best_overall_used) {
        const diff = Math.round(row.best_overall_used.price_inr - row.best_new.price_inr);
        if (diff > 0) {
          verdictHtml = `<span class="verdict-pill new-better">✓ Buy New (Save ₹${diff.toLocaleString("en-IN")})</span>`;
          verdictSort = "1-new-cheaper";
        } else if (diff >= -150) {
          verdictHtml = `<span class="verdict-pill new-better">✓ Sealed Nearly Same (+₹${Math.abs(diff)})</span>`;
          verdictSort = "2-new-close";
        } else {
          verdictHtml = `<span class="verdict-pill used-better">Used Cheaper by ₹${Math.abs(diff).toLocaleString("en-IN")}</span>`;
          verdictSort = "3-used-cheaper";
        }
      } else if (row.best_overall_used) {
        verdictHtml = `<span class="verdict-pill used-better">New OOS / Used Available</span>`;
        verdictSort = "4-new-oos";
      }

      const platCls = g.platform === "PS5" ? "plat-ps5" : "plat-ps4";
      return `
        <tr data-id="${escapeHtml(g.id)}">
          <td data-value="${escapeHtml(g.title)}">${buildGameCellHtml(row)}</td>
          <td data-value="${escapeHtml(g.platform)}"><span class="tag-chip ${platCls}">${escapeHtml(g.platform)}</span></td>
          <td data-value="${newVal}">${renderPricePill(row.best_new, row.has_new_deal ? "new-deal" : "", { pendingScrape: isPending })}</td>
          <td data-value="${usedVal}">${renderPricePill(row.best_overall_used, "", { pendingScrape: isPending })}</td>
          <td data-value="${verdictSort}">${verdictHtml}</td>
          <td>${buildActionsCell(g.id)}</td>
        </tr>
      `;
    },
    6,
    `<tr><td colspan="6" class="muted">No matching games found.</td></tr>`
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
      return { label: "Complete", cls: "status-complete" };
  }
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

function renderPurchasedTable() {
  const tbody = document.getElementById("tbody-purchased");
  const badge = document.getElementById("badge-purchased");
  if (!tbody || !badge) return;

  const totalCount = state.purchased.length;
  badge.textContent = String(totalCount);

  const totalSpent = state.purchased.reduce((s, p) => s + (getPaidInr(p) || 0), 0);
  const avgSpent = totalCount > 0 ? Math.round(totalSpent / totalCount) : 0;
  const completeWithValue = state.purchased.filter(
    (p) => (p.disc_status || "complete") === "complete" && Number(p.estimated_value_inr) > 0
  );
  const estTotal = completeWithValue.reduce((s, p) => s + Number(p.estimated_value_inr), 0);
  const incompleteCount = state.purchased.filter((p) => (p.disc_status || "complete") !== "complete").length;

  const spentEl = document.getElementById("pur-total-spent");
  const spentMeta = document.getElementById("pur-total-meta");
  const estEl = document.getElementById("pur-est-value");
  const estMeta = document.getElementById("pur-est-meta");
  const incEl = document.getElementById("pur-incomplete-count");
  const incBtn = document.getElementById("pur-filter-incomplete-btn");
  if (spentEl) spentEl.textContent = formatInr(totalSpent);
  if (spentMeta) spentMeta.textContent = `across ${totalCount} discs · avg ${formatInr(avgSpent)}/disc`;
  if (estEl) estEl.textContent = completeWithValue.length ? formatInr(estTotal) : "—";
  if (estMeta) {
    estMeta.textContent = `${completeWithValue.length} matched · excl. incomplete/unscraped discs`;
  }
  if (incEl) incEl.textContent = String(incompleteCount);
  if (incBtn) incBtn.setAttribute("aria-pressed", String(Boolean(state.filterIncompletePurchased)));

  populateRouletteTagOptions();

  const selectedTags = state.selectedTags || [];
  const filtered = state.purchased.filter((p) => {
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
  });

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
      const noteHtml = p.notes
        ? `<span class="pur-note-preview">${escapeHtml(p.notes)}</span>`
        : "";
      return `
        <tr data-id="${escapeHtml(p.id)}">
          <td data-value="${escapeHtml(p.title)}">
            <button type="button" class="game-title-btn" data-detail-id="${escapeHtml(p.id)}">
              ${escapeHtml(p.title)}
            </button>
            ${noteHtml}
          </td>
          <td data-value="${escapeHtml(p.platform)}"><span class="tag-chip ${platCls}">${escapeHtml(p.platform)}</span></td>
          <td data-value="${paidSort}" class="mono">${escapeHtml(paidStr)}</td>
          <td data-value="${estSort}" class="mono">${escapeHtml(estStr)}</td>
          <td data-value="${escapeHtml(stMeta.label)}"><span class="tag-chip ${stMeta.cls}">${escapeHtml(stMeta.label)}</span></td>
          <td>
            <div class="row-actions">
              <button type="button" class="btn btn-xs btn-ghost" data-detail-id="${escapeHtml(p.id)}" title="Edit status, notes & value">Details</button>
            </div>
          </td>
        </tr>
      `;
    },
    6,
    `<tr><td colspan="6" class="muted">No owned discs match the active filter.</td></tr>`
  );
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

function rollPlayNextRoulette() {
  const box = document.getElementById("pur-roulette-result");
  if (!box) return;
  const plat = document.getElementById("pur-roulette-plat")?.value || "ALL";
  const tag = document.getElementById("pur-roulette-tag")?.value || "ALL";
  const includeFaulty = Boolean(document.getElementById("pur-roulette-include-faulty")?.checked);

  let pool = state.purchased.filter((p) => {
    if (!includeFaulty && p.disc_status === "faulty_play_disc") return false;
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

  // Deep PlayStation gradient background
  const bg = ctx.createLinearGradient(0, 0, w, h);
  bg.addColorStop(0, "#080d1a");
  bg.addColorStop(0.55, "#0d172c");
  bg.addColorStop(1, "#091b3a");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);

  // Subtle radial glow
  const glow = ctx.createRadialGradient(w - 130, 110, 20, w - 130, 110, 320);
  glow.addColorStop(0, "rgba(0, 112, 209, 0.34)");
  glow.addColorStop(1, "rgba(0, 112, 209, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, w, h);

  // Outer card frame
  ctx.strokeStyle = "rgba(96, 165, 250, 0.35)";
  ctx.lineWidth = 2;
  ctx.strokeRect(18, 18, w - 36, h - 36);

  // Vector Optical Disc emblem
  const cx = 80;
  const cy = 76;
  const discGrad = ctx.createLinearGradient(cx - 28, cy - 28, cx + 28, cy + 28);
  discGrad.addColorStop(0, "#38bdf8");
  discGrad.addColorStop(0.5, "#0070d1");
  discGrad.addColorStop(1, "#003791");
  ctx.beginPath();
  ctx.arc(cx, cy, 28, 0, Math.PI * 2);
  ctx.fillStyle = discGrad;
  ctx.fill();
  ctx.strokeStyle = "#93c5fd";
  ctx.lineWidth = 2;
  ctx.stroke();

  ctx.beginPath();
  ctx.arc(cx, cy, 10, 0, Math.PI * 2);
  ctx.fillStyle = "#080c14";
  ctx.fill();
  ctx.strokeStyle = "#60a5fa";
  ctx.lineWidth = 1.5;
  ctx.stroke();

  // Header typography
  ctx.fillStyle = "#f1f5f9";
  ctx.font = "700 32px system-ui, -apple-system, Segoe UI, sans-serif";
  ctx.fillText("DiscVault Collection", 124, 72);
  ctx.fillStyle = "#94a3b8";
  ctx.font = "500 16px system-ui, -apple-system, Segoe UI, sans-serif";
  ctx.fillText("Physical PS4 & PS5 Library Snapshot · Dhruv", 124, 98);

  // 4 Stat Cards
  const cards = [
    { label: "TOTAL DISCS", value: `${s.totalCount}`, sub: `${s.ps4Count} PS4  ·  ${s.ps5Count} PS5`, color: "#38bdf8" },
    { label: "TOTAL SPENT", value: formatInr(s.totalSpent), sub: `Avg ${formatInr(s.avg)} per disc`, color: "#60a5fa" },
    { label: "EST. ONLINE VALUE", value: s.estMatchedCount ? formatInr(s.estTotal) : "N/A", sub: `${s.estMatchedCount} complete matched`, color: "#10b981" },
    { label: "DISC HEALTH", value: `${s.completeCount} / ${s.totalCount}`, sub: `${s.incompleteCount} incomplete / faulty`, color: s.incompleteCount ? "#f59e0b" : "#10b981" },
  ];

  const boxW = 210;
  const boxH = 148;
  const gap = 16;
  const startX = 48;
  const boxY = 144;

  cards.forEach((c, idx) => {
    const bx = startX + idx * (boxW + gap);
    ctx.fillStyle = "rgba(17, 24, 39, 0.88)";
    ctx.fillRect(bx, boxY, boxW, boxH);
    ctx.strokeStyle = "rgba(59, 130, 246, 0.35)";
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
  document.getElementById("badge-new").textContent = String(state.wishlistRows.length);
  document.getElementById("badge-insights").textContent = String(state.insights.length);

  buildPreOwnedTableRows(document.getElementById("tbody-ps4"), ps4Rows);
  buildPreOwnedTableRows(document.getElementById("tbody-ps5"), ps5Rows);
  buildNewVsUsedRows(document.getElementById("tbody-new"), state.wishlistRows);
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
        <p>Run "Scrape All" or Quick Search games across IN / UK / SG to automatically detect regional bundle savings, all-time lows, and New-vs-Used steals.</p>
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
      best_in: pickBestOffer(matchedOffers, "IN", "used") || pickBestOffer(matchedOffers, "IN"),
      best_uk: pickBestOffer(matchedOffers, "UK", "used") || pickBestOffer(matchedOffers, "UK"),
      best_sg: pickBestOffer(matchedOffers, "SG", "used") || pickBestOffer(matchedOffers, "SG"),
      best_new: pickBestOffer(matchedOffers, null, "new"),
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
  document.getElementById("quick-instock-body").innerHTML = `<tr><td colspan="6" class="muted">Querying CeX IN/UK, GameLoot, GameNation, Dacby, HGWorld, Console Garage, GEX, Tradezone SG, Qisahn SG, Carousell SG, Amazon.in, Flipkart, Mx2Games…</td></tr>`;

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

async function updatePurchasedMetadata(purchaseRecord, nextPaidInr, nextStatus, nextNotes) {
  const cleanNotes = String(nextNotes || "").trim();
  const validStatus = nextStatus || "complete";
  if (!state.staticMode) {
    await apiJson(`/api/purchased/${encodeURIComponent(purchaseRecord.id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        price_paid_inr: nextPaidInr,
        ...(nextPaidInr != null ? { price_paid_raw: `₹${Math.round(nextPaidInr).toLocaleString("en-IN")}` } : {}),
        disc_status: validStatus,
        notes: cleanNotes,
      }),
    });
    await loadWishlistAndInsights();
    showToast(`Updated ${purchaseRecord.title}`, "success", 3200);
    await openGameDetail(purchaseRecord.id);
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
      notes: cleanNotes,
    },
  ])[0];
  cfg.purchasedOverrides = (cfg.purchasedOverrides || []).filter((p) => p.id !== purchaseRecord.id);
  cfg.purchasedOverrides.push(updatedRec);
  saveUserConfig();
  recomputeAndRenderViews();
  showToast(`Updated ${purchaseRecord.title}`, "success", 3200);
  await openGameDetail(purchaseRecord.id);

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
          `Update ${purchaseRecord.title} disc status/notes from DiscVault web`,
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

function buildGamePriceSummaryText(ctx) {
  if (!ctx || !ctx.game) return "";
  const g = ctx.game;
  const data = ctx.data || { in_stock: [], out_of_stock: [], all_time_low: null };
  const inStock = Array.isArray(data.in_stock) ? data.in_stock : [];
  const oos = Array.isArray(data.out_of_stock) ? data.out_of_stock : [];
  const bestIn = pickBestOffer(inStock, "IN");
  const bestOverall = pickBestOffer(inStock);
  const parts = [];

  if (inStock.length === 0 && oos.length === 0) {
    parts.push("Best IN: Pending Scrape");
  } else if (bestIn) {
    parts.push(`Best IN: ${formatCombinedPrice(bestIn)} (${bestIn.store})`);
  } else {
    parts.push("Best IN: OOS");
  }

  if (bestOverall && (!bestIn || bestOverall.store !== bestIn.store || bestOverall.region !== bestIn.region || Number(bestOverall.price_inr) < Number(bestIn.price_inr))) {
    parts.push(`Cheapest Overall: ${formatCombinedPrice(bestOverall)} (${bestOverall.store} [${bestOverall.region}])`);
  }

  if (data.all_time_low) {
    parts.push(`ATL: ${formatCombinedPrice(data.all_time_low)} (${data.all_time_low.store})`);
  } else {
    parts.push("ATL: N/A");
  }

  if (ctx.isPurchased) {
    const paid = formatPaidLabel(ctx.purchaseRecord);
    parts.push(paid !== "—" ? `Owned (Paid ${paid})` : "Owned");
  }

  return `${g.title} (${g.platform}) — ${parts.join(" | ")}`;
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
  announce(ok ? "Copied price summary to clipboard" : "Failed to copy price summary");
}

async function openGameDetail(wishlistId) {
  state.activeDetailId = wishlistId;
  state.activeDetailContext = null;
  const dlg = document.getElementById("game-detail-dialog");
  const titleEl = document.getElementById("detail-modal-title");
  const subEl = document.getElementById("detail-modal-subtitle");
  const bodyEl = document.getElementById("detail-modal-body");
  const copyBtn = document.getElementById("detail-copy-summary-btn");
  const copyTip = document.getElementById("detail-copy-tip");

  if (copyBtn) copyBtn.hidden = true;
  if (copyTip) {
    copyTip.classList.remove("is-visible");
    copyTip.textContent = "";
  }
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
      history: [],
    };
  }

  const g = data.game;
  const purchaseRecord = state.purchased.find((p) => p.id === g.id) || null;
  const isPurchased = Boolean(purchaseRecord);
  state.activeDetailContext = { game: g, data, isPurchased, purchaseRecord };
  if (copyBtn) copyBtn.hidden = false;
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
              <label for="edit-pur-status">Disc Status</label>
              <select id="edit-pur-status">
                <option value="complete" ${purchaseRecord.disc_status === "complete" ? "selected" : ""}>Complete</option>
                <option value="play_disc_only" ${purchaseRecord.disc_status === "play_disc_only" ? "selected" : ""}>Play Disc Only</option>
                <option value="data_disc_only" ${purchaseRecord.disc_status === "data_disc_only" ? "selected" : ""}>Data Disc Only</option>
                <option value="faulty_play_disc" ${purchaseRecord.disc_status === "faulty_play_disc" ? "selected" : ""}>Faulty Play Disc</option>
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

  const inStockRows = data.in_stock.length
    ? data.in_stock
        .map(
          (it) => `
          <tr>
            <td>${escapeHtml(it.title)}</td>
            <td><strong>${escapeHtml(it.store)}</strong> (${escapeHtml(it.region)})</td>
            <td>${escapeHtml(it.condition.toUpperCase())}</td>
            <td><span class="stock-badge in">${escapeHtml(formatCleanInStockDetail(it.stock_detail))}</span></td>
            <td>${renderPricePill(it)}</td>
          </tr>
        `
        )
        .join("")
    : `<tr><td colspan="5" class="muted">No in-stock listings found in this snapshot.</td></tr>`;

  const oosRows = (data.out_of_stock || [])
    .map(
      (it) => `
      <tr>
        <td>${escapeHtml(it.title)}</td>
        <td>${escapeHtml(it.store)} (${escapeHtml(it.region)})</td>
        <td>${escapeHtml(it.condition.toUpperCase())}</td>
        <td><span class="stock-badge out">✕ ${escapeHtml(it.stock_detail)}</span></td>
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
      <summary>Out-of-Stock Offers (${(data.out_of_stock || []).length})</summary>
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

  bodyEl.innerHTML = `
    ${purchaseBarHtml}
    <div class="meta-chip" style="align-self:flex-start">All-Time Low (In Stock): ${escapeHtml(atlStr)}</div>
    <h3 style="margin:0">In-Stock Offers (${data.in_stock.length})</h3>
    <div tabindex="0" role="region" aria-label="In-stock offers" class="table-wrapper">
      <table class="data-table">
        <thead><tr><th>Title</th><th>Store</th><th>Cond</th><th>Stock</th><th>Price</th></tr></thead>
        <tbody>${inStockRows}</tbody>
      </table>
    </div>
    ${oosSection}
    ${historySection}
  `;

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
      const nextNotes = document.getElementById("edit-pur-notes").value;
      if (saveBtn) saveBtn.disabled = true;
      try {
        await updatePurchasedMetadata(purchaseRecord, nextPaid, nextStatus, nextNotes);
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
    if (["relevance", "price_asc", "price_desc", "alpha"].includes(rawProf.sortBy)) cfg.sortBy = rawProf.sortBy;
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
    const presetBar = document.getElementById("preset-pills-bar");
    if (presetBar) {
      presetBar.hidden = state.activeTab === "purchased";
    }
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
  document.getElementById("pur-roulette-btn")?.addEventListener("click", rollPlayNextRoulette);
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
    } else if (e.key === "a" || e.key === "A") {
      document.getElementById("near-atl-btn")?.click();
    } else if (e.key >= "1" && e.key <= "5") {
      const ids = ["tab-ps4", "tab-ps5", "tab-new", "tab-insights", "tab-purchased"];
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

  document.getElementById("near-atl-btn")?.addEventListener("click", (e) => {
    state.nearAtlOnly = !state.nearAtlOnly;
    e.currentTarget.setAttribute("aria-pressed", String(state.nearAtlOnly));
    renderAllTables();
    announce(
      state.nearAtlOnly
        ? "Showing only games within 10% of All-Time Low"
        : "Showing all price levels"
    );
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

  document.addEventListener("click", async (e) => {
    const detailBtn = e.target.closest("[data-detail-id]");
    if (detailBtn) {
      openGameDetail(detailBtn.dataset.detailId);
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
  document.getElementById("detail-copy-summary-btn")?.addEventListener("click", () => {
    const text = buildGamePriceSummaryText(state.activeDetailContext);
    const tip = document.getElementById("detail-copy-tip");
    copyTextWithFeedback(text, tip);
  });
  document.getElementById("detail-rescrape-btn").addEventListener("click", () => {
    if (state.activeDetailId && !state.staticMode) scrapeSingleGame(state.activeDetailId);
  });

  const pwDlg = document.getElementById("personal-wishlist-dialog");
  document.getElementById("personal-wishlist-btn")?.addEventListener("click", () => {
    renderPersonalWishlistModal();
    pwDlg.showModal();
  });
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
  loadUserConfig();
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
