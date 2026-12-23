# DiscVault

Availability-first price and stock tracker for physical **PS4** and **PS5** game discs across **India**, the **United Kingdom**, and **Singapore**.

**Live Dashboard (auto-updated every 12 hours):** https://02dhruvshah.github.io/Game-Searcher/

---

## Features

- **Availability-First Sorting:** Every offer verifies real stock state (`Add to Cart` / `Buy Now` / online `ecomQuantity > 0` / physical store stock) before ranking by price. Out-of-stock listings never appear as the best price or pollute All-Time Lows.
- **Multi-Region Coverage (14 modular scrapers):**
  - **India (Pre-owned):** CeX India, GameLoot, GameNation, Dacby, HGWorld, Console Garage, GEX
  - **UK (Pre-owned):** CeX UK (auto-converted to INR with local GBP displayed, e.g., `₹1,771 (£15)`)
  - **Singapore (Pre-owned):** Tradezone SG, Qisahn SG *(Carousell SG skipped gracefully when Cloudflare-gated)*
  - **India (New / Sealed):** Amazon.in (Video Games category only, books/Kindle filtered), Flipkart *(Mx2Games skipped gracefully when blocked)*
- **Dual-Mode Frontend:**
  - **Local FastAPI Mode (`run.bat`):** Full live scraping, SQLite historical tracking (`data/prices.db`), `View / Edit List` with Auto-Detect, and clean `Quit App` shutdown.
  - **Static GitHub Pages Mode:** Zero-server mobile-friendly dashboard hydrated directly from `public/prices.json` updated via GitHub Actions.
- **Smart Insights:** Surfaces regional bundle savings (e.g., buying two titles together in the UK vs. India), historical All-Time Lows, and New-vs-Used traps.
- **Collection / Purchased Tracker:** Mark any game as purchased with price, store, and date directly from the Game Details modal, or move it back to your wishlist.
- **Password-Free Profiles:** Client-side profile switcher (Netflix-style) to save preset category filters and collected discs, with Export/Import JSON to move config between PC and mobile.

---

## Quick Start (Local PC)

```bat
run.bat
```
Creates/activates `.venv`, installs dependencies from `requirements.txt`, starts the FastAPI server, and opens `http://127.0.0.1:8000` in your default browser.

### Run Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

### Generate Static Snapshot Manually
```powershell
.\.venv\Scripts\python.exe backend/export_snapshot.py
```

---

## Project Structure

```text
Game Searcher/
├── .github/workflows/
│   ├── scrape_snapshot.yml   # 12-hour scheduled scrape -> commits public/prices.json
│   └── pages.yml             # Deploys frontend/ to GitHub Pages
├── backend/
│   ├── main.py               # FastAPI server & API routes
│   ├── db.py                 # SQLite price history & purchased table
│   ├── matcher.py            # Platform matching, non-game/book filter, price guards
│   ├── export_snapshot.py    # Static JSON snapshot builder for mobile/Pages
│   ├── insights.py           # Regional bundle & pricing insight rules
│   └── scrapers/             # Modular per-store plugins inheriting BaseScraper
├── data/
│   ├── wishlist.json         # Tracked PS4 & PS5 titles
│   ├── purchased.json        # Owned discs
│   └── prices.db             # Local SQLite database (auto-created)
├── frontend/                 # Dual-mode dark UI (index.html, styles.css, app.js)
├── public/prices.json        # Latest automated snapshot for static hosting
├── tests/                    # Unit & API pytest suite
└── run.bat                   # One-click Windows launcher
```

---

## Roadmap
- [x] Core FastAPI tracker & 14 modular store scrapers
- [x] Automated 12-hour GitHub Actions snapshot (`public/prices.json`)
- [x] GitHub Pages static dashboard with local profiles & Purchased tracking
- [ ] **Next:** Flutter Android APK camera scanner (on-device ML Kit OCR + Gemini Flash-Lite fallback) synced with `public/prices.json` for in-store price checks
- [ ] **Later:** eBay Global scraper (filtered for shipping to India `400016` <= ₹500)