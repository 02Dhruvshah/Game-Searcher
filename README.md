# DiscVault

Availability-first price and stock tracker for physical **PS4** and **PS5** game discs across **India**, the **United Kingdom**, **Ireland**, and **Singapore**, paired with **PlayStation Store India** digital pricing, **HowLongToBeat** runtimes, and a **34-disc** owned collection valuation tracker.

- **Live Dashboard:** https://02dhruvshah.github.io/Game-Searcher/
- **Automated Cloud Refresh:** Daily at `09:00 AM IST` (`30 3 * * *` UTC) via GitHub Actions

---

## Key Features

### Web Dashboard (`frontend/`)
- **PlayStation Dark UI:** Neutral matte `#0A0A0D` / `#131418` surfaces with `#0070D1` PlayStation Blue accents, responsive desktop + mobile (`390x844`) layout, and inline optical disc SVG logo/favicon.
- **Decluttered 4-Column Catalog Tables (`PS4 Games`, `PS5 Games`):** `Game`, `Best Price in India`, `Cheapest Overall`, and `New`, backed by `176` wishlist titles and strict availability-first sorting (`in_stock` before `out_of_stock`).
- **Preset Collections & Genre Tags:** Switch across `All Catalog`, `My Wishlist`, `Sony First-Party`, `Popular Third-Party (AAA)`, `Collections & Bundles`, `Third-Party & Rare`, `Rare Only`, plus a multi-select `Tags` popover and relevance/pinned priority sorting (`#1`–`#4` pinned, then Category, then Year descending).
- **Rich Game Details Modal:**
  - **HowLongToBeat Card:** Displays strictly **Main Story** and **Main + Extras** hours, proportional duration bars, and cost-per-hour (`~₹/hr`) computed from `price_paid_inr` on owned discs or best India in-stock physical price on unowned discs.
  - **Quick Links Bar:** One-click links to `PlayStation Store` (when `psn_in_url` is set), `Steam` (when `steam_url` is set), `YouTube Gameplay`, `eBay Search`, and `Carousell SG` (P2P outbound search only, never mixed into retail totals).
  - **Price Trend Sparklines:** Lazy-loaded inline SVG chart (`public/history.json`) tracking India Physical, Cheapest Overall, and PSN India trajectories (`180`-point capped history).
  - **Digital (PSN India):** Tracks PlayStation Store India base/sale prices and PS Plus inclusion (with strict `₹0` subscription guards so included games show `Included with PS Plus` instead of `Free` or false `Digital Cheaper` alerts).
  - **Store & Branch Polish:** Highlights Mumbai-area CeX India branches, collapses extra `Cash Converters UK` copies beyond the cheapest 3, and displays PS5 backwards-compatibility/upgrade badges (`Free PS5`, `Paid PS5 · ₹X`, `PS4 Only`, `BC 60`, `BC 30`, `PS5 Issues`).
  - **Footer:** Live `£1`, `S$1`, and `€1` → INR reference rates and per-store scraper status.
- **Smart Insights:** Highlights regional bundle/import savings, All-Time Lows, New-vs-Used value traps, and standalone PSN India deals.
- **Collection / Purchased (`34` Discs):** Tracks paid vs. estimated India online value, `Incomplete / Faulty` disc flags, Play Status, Franchise Progress cards, Backlog Clock, **"What Should I Play Next?"** roulette, Virtual Shelf view, and one-click CSV export (`#pur-export-csv-btn`).

---

## Store Coverage (`data/store_prefs.json`)

- **Cloud-Scraped Daily via GitHub Actions (`13` physical stores + `psn_india`):**
  - **India:** CeX India (`cex_in`), Dacby (`dacby`), HGWorld (`hgworld`), Console Garage (`consolegarage`), plus `psn_india` (`ENABLE_PSN_INDIA=1` using cached Playwright Chromium).
  - **UK:** CeX UK (`cex_uk`), Rarewaves (`rarewaves_uk`), The Game Collection (`thegamecollection_uk`), Cash Converters UK (`cashconverters_uk`).
  - **Ireland:** CeX Ireland (`cex_ie`, EUR).
  - **Singapore:** Tradezone SG (`tradezone_sg`), Toy Or Game (`toyorgame_sg`), Shopitree (`shopitree_sg`), Qisahn SG (`qisahn_sg`).
  - *(Also enabled in `store_prefs.json` alongside `psn_india`: `gameloot` and `gamenation`, protected by the anti-wipe stale guard if Cloudflare blocks datacenter IPs.)*
- **Home-IP Refresh via `DiscVault.exe` (`4` India stores):** `gameloot`, `gamenation`, `amazon_in`, `flipkart` (`amazon_in` and `flipkart` have `enabled_in_scrape: false, enabled_in_ui: true` so CI avoids datacenter IP blocks while local/home scrapes keep them fresh).
- **Disabled / Link-Only:** `gex` and `mx2games` have both `enabled_in_scrape` and `enabled_in_ui` set to `false` (hidden from Store Preferences `8/8` India view); `carousell_sg` is exposed purely as an outbound search link in Quick Links.

---

## Operating Guide & Fresh-Clone Setup

### Fresh-Clone Requirements & Behavior
1. Ensure **Python 3.12+** (and optionally **Git**) are installed on `PATH`.
2. Double-click **`run.bat`** (or **`DiscVault.exe` → Launch Local Dashboard**):
   - Runs `git pull --rebase --autostash` when `.git` and `git` are present (continues locally if offline).
   - Auto-creates `.venv` (`python -m venv .venv`), installs dependencies from `requirements.txt`, and installs Playwright `chromium` if not cached.
   - Creates `data/prices.db` with an empty SQLite schema automatically via `PriceDatabase()` if missing on a fresh clone.
   - Starts FastAPI on `http://127.0.0.1:8000` and opens your default browser.
   - *Note on missing `data/prices.db`:* FastAPI starts cleanly without errors, and PSN India metadata hydrates from `public/prices.json`, while local physical store cells show `Pending Scrape` until you run a local scrape (`Refresh Now` or `export_snapshot.py`). Running `export_snapshot.py --skip-scrape` with a missing DB carries forward clean prior physical offers from `public/prices.json` marked `stale: true`.

### GitHub Actions vs. `DiscVault.exe` Home-IP Refresh
- **Automatic Daily Snapshot (`.github/workflows/scrape_snapshot.yml`):** Runs once per day at `09:00 AM IST` (`30 3 * * *` on `ubuntu-24.04`, `timeout-minutes: 60`) and commits updated `public/prices.json` and `public/history.json`. Pages deploys `.github/workflows/pages.yml` (`frontend/` + `public/prices.json` + `public/history.json` staged into `_site/`), while the live site fetches raw GitHub URLs first for immediate daily updates without waiting on a Pages rebuild.
- **`DiscVault.exe` (Windows Desktop Launcher):**
  - **Home-IP Refresh:** Scrapes `gameloot,gamenation,amazon_in,flipkart` via `backend/export_snapshot.py --only-stores ...`, stages `public/prices.json` and `public/history.json`, and prompts `y/N` before `git push`.
  - **Important:** `DiscVaultLauncher.cs` does **not** run `git pull` automatically before pushing `Home-IP Refresh` — run `git pull` (or open **Launch Local Dashboard**, which runs `git pull --rebase --autostash`) before pressing `y` to push if the `09:00 AM IST` CI job committed earlier that day.

### One-Time Local Metadata Enrichment (`scripts/enrich_wave2.py`)
Never triggered by CI. Run manually on your PC with cached responses stored locally under `.cache/wave2/`:
```powershell
# Interactive dry-run preview (default)
.\.venv\Scripts\python.exe scripts/enrich_wave2.py --hltb

# Apply HowLongToBeat Main / Main + Extras runtimes
.\.venv\Scripts\python.exe scripts/enrich_wave2.py --hltb --apply

# Optional targeted refresh or zero-key Steam links / DoesItPlay offline checks
.\.venv\Scripts\python.exe scripts/enrich_wave2.py --hltb --force --apply --only-ids lego-ninjago-movie-video-game-ps4
.\.venv\Scripts\python.exe scripts/enrich_wave2.py --steam --doesitplay --apply
```

### Verification & Offline Commands
```powershell
# Offline snapshot export (no network scraping)
.\.venv\Scripts\python.exe backend\export_snapshot.py --skip-scrape

# Full test suite (mutating API tests are isolated with tmp_path/monkeypatch)
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Project Structure

```text
Game Searcher/
├── .github/workflows/
│   ├── scrape_snapshot.yml      # Daily 09:00 AM IST scrape -> public/prices.json & history.json
│   └── pages.yml                # Stages frontend/ + prices.json + history.json into _site/
├── backend/
│   ├── main.py                  # FastAPI dashboard server & CRUD/CSV/details APIs
│   ├── db.py                    # SQLite latest_listings, price_snapshots & ATL pruning
│   ├── export_snapshot.py       # Static snapshot + 180-pt history builder & anti-wipe guard
│   ├── matcher.py               # Title normalization, edition guards & book/buyback filters
│   ├── insights.py              # Smart Insights rules
│   └── scrapers/                # Store plugins + psn_india.py + carousell.py (P2P helper)
├── data/
│   ├── wishlist.json            # 176 physical PS4/PS5 catalog entries (166 with HLTB)
│   ├── purchased.json           # 34 owned discs (34 with HLTB)
│   ├── store_prefs.json         # Store scrape/UI registry
│   └── prices.db                # Local SQLite database (auto-created, gitignored)
├── frontend/                    # PlayStation dark SPA (index.html, app.js, styles.css)
├── mobile/                      # Flutter Android companion app (DiscVault Scanner)
├── public/
│   ├── prices.json              # Daily snapshot payload
│   └── history.json             # Lightweight 180-point price trend history
├── scripts/
│   ├── enrich_metadata.py       # Backwards-compatible & PSN URL metadata helper
│   ├── enrich_wave2.py          # One-time local HLTB / Steam / DoesItPlay enrichment CLI
│   └── launcher/                # C# WinForms source & build script for DiscVault.exe
├── tests/                       # Pytest suite (35 isolated unit & API tests)
├── DiscVault.exe                # Native Windows desktop launcher
└── run.bat                      # Fresh-clone venv/Playwright bootstrap + Uvicorn server
```

---

## Roadmap
- [x] **Web Dashboard & CI Pipeline Complete:** PlayStation dark theme, decluttered 4-column tables, HLTB `Main Story` / `Main + Extras` cards (`₹/hr` + Backlog Clock), Quick Links, inline `Price Trend` sparklines, PSN India `₹0` PS Plus guard, Mumbai CeX radar, `8/8` Store Preferences, `34`-disc Collection valuation + Virtual Shelf + CSV export, `DiscVault.exe` launcher, and daily `09:00 AM IST` GitHub Actions workflow.
- [x] **Android APK Scanner (`mobile/`):** Flutter on-device ML Kit OCR + Gemini Vision fallback synced to `public/prices.json`.
- [ ] **Optional Future Enhancement:** Android APK (`Wave 3`) theme & genre-tag UI parity with the PlayStation dark web dashboard.
