"use strict";

const GITHUB_SNAPSHOT_URL =
  "https://raw.githubusercontent.com/02Dhruvshah/Game-Searcher/main/public/prices.json";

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
  wishlistRows: [],
  staticOffersById: {},
  purchased: [],
  insights: [],
  lastQuickSearch: null,
  filterText: "",
  wlModalFilter: "",
  activeTab: "ps4",
  pollTimer: null,
  activeDetailId: null,
  autodetectTimer: null,
};

const CURRENCY_SYMBOLS = { INR: "₹", GBP: "£", SGD: "S$" };

function announce(msg) {
  const el = document.getElementById("live-announcer");
  if (el) el.textContent = msg;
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
  if (c.includes("collection") || c.includes("bundle")) return "cat-bundle";
  return "cat-third";
}

function renderPricePill(item, extraClass = "") {
  if (!item) {
    return `<span class="oos-badge" aria-label="Out of stock or not scraped"><span aria-hidden="true">—</span> OOS / N/A</span>`;
  }
  const combined = formatCombinedPrice(item);
  const stockTag = item.stock_detail && item.stock_detail.includes("In Store") ? " · Store" : "";
  return `
    <a class="price-pill ${extraClass}"
       href="${escapeHtml(item.url)}"
       target="_blank"
       rel="noopener noreferrer"
       title="${escapeHtml(`${item.title} — ${item.store} (${item.stock_detail})`)}">
      <span class="price-pill-amount">${escapeHtml(combined)}</span>
      <span class="price-pill-store">${escapeHtml(item.store)}${escapeHtml(stockTag)}</span>
    </a>
  `;
}

function renderAtlCell(atl) {
  if (!atl) {
    return `<span class="oos-badge">—</span>`;
  }
  const combined = formatCombinedPrice(atl);
  return `
    <a class="price-pill"
       href="${escapeHtml(atl.url)}"
       target="_blank"
       rel="noopener noreferrer"
       title="${escapeHtml(`All-time low at ${atl.store} (${atl.condition})`)}">
      <span class="price-pill-amount">${escapeHtml(combined)}</span>
      <span class="price-pill-store">${escapeHtml(atl.store)} · ATL</span>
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

function applyStaticModeUI(updatedAt) {
  state.staticMode = true;
  state.snapshotUpdatedAt = updatedAt;

  // Hide local-only server actions cleanly
  document.getElementById("scrape-all-btn").hidden = true;
  document.getElementById("stop-scrape-btn").hidden = true;
  document.getElementById("quit-app-btn").hidden = true;
  document.getElementById("manage-list-btn").hidden = true;
  document.getElementById("detail-rescrape-btn").hidden = true;
  document.getElementById("refresh-insights-btn").hidden = true;
  document.getElementById("store-health-strip").hidden = true;

  const qInput = document.getElementById("quick-search-input");
  const qBtn = document.getElementById("quick-search-btn");
  qInput.placeholder = "Search snapshot PS4/PS5 games & owned collection…";
  qBtn.innerHTML = `<span aria-hidden="true">🔍</span> Search Snapshot`;

  const pill = document.getElementById("snapshot-pill");
  if (pill) {
    let formatted = updatedAt || "Unknown";
    try {
      const dt = new Date(updatedAt);
      if (!Number.isNaN(dt.getTime())) {
        formatted = dt.toLocaleString("en-IN", {
          dateStyle: "medium",
          timeStyle: "short",
        });
      }
    } catch {
      // keep raw string
    }
    pill.hidden = false;
    pill.textContent = `Snapshot: ${formatted}`;
    pill.title = `Static snapshot synced from GitHub Actions (${updatedAt || ""})`;
  }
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

    if (row.best_overall_any && row.all_time_low && row.best_overall_any.price_inr <= Number(row.all_time_low.price_inr) + 1) {
      cards.push({
        id: `atl-${g.id}`,
        type: "all_time_low",
        badge: "All-Time Low",
        priority: 75 + ((g.tags || []).includes("rare") ? 10 : 0),
        title: `${g.title} (${g.platform}) at All-Time Low — ${formatInr(row.best_overall_any.price_inr)}`,
        summary: `Currently matching its lowest tracked in-stock price (${formatCombinedPrice(row.best_overall_any)} at ${row.best_overall_any.store} [${row.best_overall_any.region}]).`,
        links: [{ label: `${row.best_overall_any.store} (${formatInr(row.best_overall_any.price_inr)})`, url: row.best_overall_any.url, store: row.best_overall_any.store }],
      });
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

async function fetchStaticSnapshot() {
  const cacheBust = `?t=${Date.now()}`;
  const urls = [`${GITHUB_SNAPSHOT_URL}${cacheBust}`, `./prices.json${cacheBust}`, `../public/prices.json${cacheBust}`];
  let snapshot = null;
  let lastErr = null;
  for (const u of urls) {
    try {
      const resp = await fetch(u, { cache: "no-store" });
      if (resp.ok) {
        snapshot = await resp.json();
        break;
      }
    } catch (err) {
      lastErr = err;
    }
  }
  if (!snapshot) {
    throw lastErr || new Error("Could not load public/prices.json snapshot");
  }

  applyStaticModeUI(snapshot.updated_at);
  if (snapshot.fx_rates) {
    state.fxRates = snapshot.fx_rates;
    renderFxBadge();
  }

  const offersMap = {};
  const rows = (snapshot.games || []).map((g) => {
    const offers = g.in_stock_offers || [];
    offersMap[g.id] = offers;

    const bestInUsed = pickBestOffer(offers, "IN", "used") || (g.best_india && g.best_india.condition === "used" ? g.best_india : null);
    const bestUkUsed = pickBestOffer(offers, "UK", "used") || (g.best_uk && g.best_uk.condition === "used" ? g.best_uk : null);
    const bestSgUsed = pickBestOffer(offers, "SG", "used") || (g.best_sg && g.best_sg.condition === "used" ? g.best_sg : null);
    const bestOverallUsed = pickBestOffer(offers, null, "used");
    const bestNew = pickBestOffer(offers, null, "new");
    const bestOverallAny = g.cheapest_overall || pickBestOffer(offers);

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
        tags: g.is_rare ? ["rare"] : [],
        cover_url: sanitizeStaticCover(g.cover_url),
        year: null,
      },
      best_in_used: bestInUsed,
      best_used_in: bestInUsed,
      best_uk_used: bestUkUsed,
      best_sg_used: bestSgUsed,
      best_overall_used: bestOverallUsed,
      best_new: bestNew,
      best_overall_any: bestOverallAny,
      all_time_low: g.all_time_low,
      in_stock_count: offers.length,
      oos_count: 0,
      total_listings: offers.length,
      last_scraped: snapshot.updated_at,
      has_new_deal: Boolean(bestNew && (!bestInUsed || bestNew.price_inr <= bestInUsed.price_inr + 100)),
    };
  });

  state.staticOffersById = offersMap;
  state.wishlistRows = rows;
  state.purchased = snapshot.purchased || [];
  state.insights = computeStaticInsights(snapshot.games || [], rows);

  renderAllTables();
  renderInsights();
  renderPurchasedTable();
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
  const badge = document.getElementById("fx-badge");
  if (!badge) return;
  const gbp = Number(state.fxRates.GBP || 108.5).toFixed(2);
  const sgd = Number(state.fxRates.SGD || 63.5).toFixed(2);
  badge.textContent = `FX: £1 = ₹${gbp} · S$1 = ₹${sgd}`;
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
  state.wishlistRows = wishData.items || [];
  state.insights = insightData.cards || [];
  state.purchased = purchasedData.items || [];
  updateProgressUI(wishData.scrape_progress);
  renderAllTables();
  renderInsights();
  renderPurchasedTable();
  if (document.getElementById("wishlist-manager-dialog").open) {
    renderWishlistManagerRows();
  }
}

function filterRow(row) {
  const q = state.filterText.trim().toLowerCase();
  if (!q) return true;
  const hay = `${row.game.title} ${row.game.category} ${(row.game.tags || []).join(" ")}`.toLowerCase();
  return hay.includes(q);
}

function sortWishlistRows(rows) {
  return [...rows].sort((a, b) => {
    const aHas = a.in_stock_count > 0 ? 0 : 1;
    const bHas = b.in_stock_count > 0 ? 0 : 1;
    if (aHas !== bHas) return aHas - bHas;
    const ap = a.best_overall_used ? a.best_overall_used.price_inr : (a.best_overall_any ? a.best_overall_any.price_inr : Infinity);
    const bp = b.best_overall_used ? b.best_overall_used.price_inr : (b.best_overall_any ? b.best_overall_any.price_inr : Infinity);
    if (ap !== bp) return ap - bp;
    return a.game.title.localeCompare(b.game.title);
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
  const rareTag = (g.tags || []).includes("rare") ? `<span class="tag-chip rare">★ Rare</span>` : "";
  const catCls = categoryClass(g.category);
  const yearStr = g.year ? `(${g.year})` : "";
  const countTxt = state.staticMode ? `${row.in_stock_count} in stock` : `${row.in_stock_count} in stock · ${row.oos_count} OOS`;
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
          <span>${countTxt}</span>
        </div>
      </div>
    </div>
  `;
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
  if (!sorted.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="muted">No matching games.</td></tr>`;
    return;
  }
  tbody.innerHTML = sorted
    .map((row) => {
      const g = row.game;
      const inVal = row.best_in_used ? row.best_in_used.price_inr : 999999999;
      const ukVal = row.best_uk_used ? row.best_uk_used.price_inr : 999999999;
      const sgVal = row.best_sg_used ? row.best_sg_used.price_inr : 999999999;
      const ovVal = row.best_overall_used ? row.best_overall_used.price_inr : 999999999;
      const atlVal = row.all_time_low ? row.all_time_low.price_inr : 999999999;

      return `
        <tr data-id="${escapeHtml(g.id)}">
          <td data-value="${escapeHtml(g.title)}">${buildGameCellHtml(row)}</td>
          <td data-value="${inVal}">${renderPricePill(row.best_in_used)}</td>
          <td data-value="${ukVal}">${renderPricePill(row.best_uk_used)}</td>
          <td data-value="${sgVal}">${renderPricePill(row.best_sg_used)}</td>
          <td data-value="${ovVal}">${renderPricePill(row.best_overall_used, "best-overall")}</td>
          <td data-value="${atlVal}">${renderAtlCell(row.all_time_low)}</td>
          <td>${buildActionsCell(g.id)}</td>
        </tr>
      `;
    })
    .join("");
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

  if (!ordered.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="muted">No matching games found.</td></tr>`;
    return;
  }

  tbody.innerHTML = ordered
    .map((row) => {
      const g = row.game;
      const newVal = row.best_new ? row.best_new.price_inr : 999999999;
      const usedVal = row.best_overall_used ? row.best_overall_used.price_inr : 999999999;
      let verdictHtml = `<span class="verdict-pill used-better">Not Scraped Yet</span>`;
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
          <td data-value="${newVal}">${renderPricePill(row.best_new, row.has_new_deal ? "new-deal" : "")}</td>
          <td data-value="${usedVal}">${renderPricePill(row.best_overall_used)}</td>
          <td data-value="${verdictSort}">${verdictHtml}</td>
          <td>${buildActionsCell(g.id)}</td>
        </tr>
      `;
    })
    .join("");
}

function renderPurchasedTable() {
  const tbody = document.getElementById("tbody-purchased");
  const badge = document.getElementById("badge-purchased");
  if (!tbody || !badge) return;

  badge.textContent = String(state.purchased.length);
  const q = state.filterText.trim().toLowerCase();
  const filtered = state.purchased.filter((p) => {
    if (!q) return true;
    return `${p.title} ${p.platform} ${p.id}`.toLowerCase().includes(q);
  });

  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="3" class="muted">No matching owned games in collection.</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered
    .map((p) => {
      const platCls = p.platform === "PS5" ? "plat-ps5" : "plat-ps4";
      return `
        <tr>
          <td data-value="${escapeHtml(p.title)}"><strong>${escapeHtml(p.title)}</strong></td>
          <td data-value="${escapeHtml(p.platform)}"><span class="tag-chip ${platCls}">${escapeHtml(p.platform)}</span></td>
          <td><span class="tag-chip owned-badge">✓ Owned / Purchased</span></td>
        </tr>
      `;
    })
    .join("");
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

/* Quick Live Search (Local API or Static Snapshot) */
async function handleQuickSearch(event) {
  event.preventDefault();
  const input = document.getElementById("quick-search-input");
  const q = input.value.trim();
  if (!q) return;

  const btn = document.getElementById("quick-search-btn");
  const section = document.getElementById("quick-search-section");
  const meta = document.getElementById("quick-results-meta");

  if (state.staticMode) {
    const qLow = q.toLowerCase();
    const matchedOffers = [];
    for (const row of state.wishlistRows) {
      const g = row.game;
      const gameMatches = g.title.toLowerCase().includes(qLow);
      for (const off of state.staticOffersById[g.id] || []) {
        if (gameMatches || off.title.toLowerCase().includes(qLow)) {
          matchedOffers.push(off);
        }
      }
    }
    matchedOffers.sort((a, b) => a.price_inr - b.price_inr);
    const ownedMatches = state.purchased.filter((p) => p.title.toLowerCase().includes(qLow));
    const ownedNote = ownedMatches.length
      ? ` · ⚠️ Already owned: ${ownedMatches.map((p) => `${p.title} (${p.platform})`).join(", ")}`
      : "";

    section.hidden = false;
    renderQuickSearchResults({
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
    announce(`Found ${matchedOffers.length} snapshot offers for ${q}`);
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
    if (res.fx_rates) {
      state.fxRates = res.fx_rates;
      renderFxBadge();
    }
    renderQuickSearchResults(res);
    announce(`Found ${res.in_stock_items.length} in-stock listings for ${q}`);
    loadHealth();
    loadWishlistAndInsights();
  } catch (err) {
    meta.textContent = `Search failed: ${err.message}`;
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<span aria-hidden="true">⚡</span> Live Search`;
  }
}

function renderQuickSearchResults(res) {
  state.lastQuickSearch = res;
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
    stopBtn.hidden = false;
    txt.textContent = prog.status_text || "Scraping wishlist…";
    cnt.textContent = `${prog.completed_games} / ${prog.total_games} (${prog.in_stock_saved} in-stock found)`;
    bar.max = Math.max(prog.total_games, 1);
    bar.value = prog.completed_games;
    startPollingScrape();
  } else {
    startBtn.disabled = false;
    stopBtn.hidden = true;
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
        announce("Scrape All completed");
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
  const res = await apiJson("/api/scrape/all", { method: "POST" });
  updateProgressUI(res.progress);
  announce("Started scraping all wishlist games");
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

async function openGameDetail(wishlistId) {
  state.activeDetailId = wishlistId;
  const dlg = document.getElementById("game-detail-dialog");
  const titleEl = document.getElementById("detail-modal-title");
  const subEl = document.getElementById("detail-modal-subtitle");
  const bodyEl = document.getElementById("detail-modal-body");

  titleEl.textContent = "Loading…";
  subEl.textContent = "";
  bodyEl.innerHTML = `<p class="muted">Loading latest prices…</p>`;
  if (!dlg.open) dlg.showModal();

  let data;
  if (state.staticMode) {
    const row = state.wishlistRows.find((r) => r.game.id === wishlistId);
    if (!row) return;
    data = {
      game: row.game,
      in_stock: state.staticOffersById[wishlistId] || [],
      out_of_stock: [],
      all_time_low: row.all_time_low,
      history: [],
    };
  } else {
    data = await apiJson(`/api/wishlist/${encodeURIComponent(wishlistId)}/details`);
  }

  const g = data.game;
  titleEl.textContent = `${g.title} (${g.platform})`;
  subEl.textContent = `${g.category}${g.year ? ` · ${g.year}` : ""}`;

  const atlStr = data.all_time_low
    ? `${formatCombinedPrice(data.all_time_low)} at ${data.all_time_low.store}`
    : "No historical ATL yet";

  const inStockRows = data.in_stock.length
    ? data.in_stock
        .map(
          (it) => `
          <tr>
            <td><strong>${escapeHtml(it.store)}</strong> (${escapeHtml(it.region)})</td>
            <td>${escapeHtml(it.title)}</td>
            <td>${escapeHtml(it.condition.toUpperCase())}</td>
            <td><span class="stock-badge in">✓ ${escapeHtml(it.stock_detail)}</span></td>
            <td>${renderPricePill(it)}</td>
          </tr>
        `
        )
        .join("")
    : `<tr><td colspan="5" class="muted">No in-stock listings found in this snapshot.</td></tr>`;

  const oosRows = data.out_of_stock
    .map(
      (it) => `
      <tr>
        <td>${escapeHtml(it.store)} (${escapeHtml(it.region)})</td>
        <td>${escapeHtml(it.title)}</td>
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

  const extraSections = state.staticMode
    ? ""
    : `
      <details class="oos-collapse">
        <summary>Out-of-Stock Offers (${data.out_of_stock.length})</summary>
        <div tabindex="0" role="region" aria-label="Out-of-stock offers" class="table-wrapper">
          <table class="data-table data-table-muted">
            <thead><tr><th>Store</th><th>Title</th><th>Cond</th><th>Stock</th><th>Price</th></tr></thead>
            <tbody>${oosRows || '<tr><td colspan="5" class="muted">None</td></tr>'}</tbody>
          </table>
        </div>
      </details>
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
    <div class="meta-chip" style="align-self:flex-start">All-Time Low (In Stock): ${escapeHtml(atlStr)}</div>
    <h3 style="margin:0">In-Stock Offers (${data.in_stock.length})</h3>
    <div tabindex="0" role="region" aria-label="In-stock offers" class="table-wrapper">
      <table class="data-table">
        <thead><tr><th>Store</th><th>Title</th><th>Cond</th><th>Stock</th><th>Price</th></tr></thead>
        <tbody>${inStockRows}</tbody>
      </table>
    </div>
    ${extraSections}
  `;
}

/* View / Edit Wishlist Modal + Auto-Detect (Local Mode) */
function renderWishlistManagerRows() {
  const container = document.getElementById("wl-modal-items");
  const countEl = document.getElementById("wl-manager-count");
  countEl.textContent = String(state.wishlistRows.length);

  const q = state.wlModalFilter.trim().toLowerCase();
  const filtered = state.wishlistRows.filter((r) => {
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
        ? `<img class="wl-item-thumb" src="${escapeHtml(g.cover_url)}" width="28" height="36" loading="lazy" alt="">`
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
          <button type="button" class="btn btn-xs btn-danger" data-delete-wl-id="${escapeHtml(g.id)}" title="Remove from wishlist">🗑️ Delete</button>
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
          ? `<img src="${escapeHtml(s.cover_url)}" width="24" height="30" style="object-fit:cover;border-radius:3px" alt="">`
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
    btn.innerHTML = `<span aria-hidden="true">✨</span> Auto-Detect`;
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
    if (focusTab) selectedTab.focus();
  }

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

const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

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
      const rows = [...tbody.rows];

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

function wireEvents() {
  document.getElementById("quick-search-form").addEventListener("submit", handleQuickSearch);
  document.getElementById("close-quick-search").addEventListener("click", () => {
    document.getElementById("quick-search-section").hidden = true;
  });

  document.getElementById("scrape-all-btn").addEventListener("click", startScrapeAll);
  document.getElementById("stop-scrape-btn").addEventListener("click", stopScrapeAll);
  document.getElementById("quit-app-btn").addEventListener("click", quitApp);
  document.getElementById("refresh-insights-btn").addEventListener("click", loadWishlistAndInsights);

  document.getElementById("wishlist-filter-input").addEventListener("input", (e) => {
    state.filterText = e.target.value;
    renderAllTables();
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
      document.getElementById("add-category").value = fillBtn.dataset.fillCat || "Third-Party & Rare";
      document.getElementById("add-cover-url").value = fillBtn.dataset.fillCover || "";
      announce(`Selected ${fillBtn.dataset.fillTitle} (${fillBtn.dataset.fillPlat})`);
    }
  });

  document.getElementById("detail-close-btn").addEventListener("click", () => {
    document.getElementById("game-detail-dialog").close();
    state.activeDetailId = null;
  });
  document.getElementById("detail-rescrape-btn").addEventListener("click", () => {
    if (state.activeDetailId && !state.staticMode) scrapeSingleGame(state.activeDetailId);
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
