# DiscVault (Flutter Android)

Android companion app for **DiscVault** — browse tracked PS4 & PS5 physical game prices across India, UK, and Singapore, filter by curated presets, view every store's in-stock and out-of-stock offers, and scan shop stacks offline with Google ML Kit OCR (with optional Gemini 3.5 Flash-Lite AI Vision fallback).

## Features (3 Tabs)
- **Browse:** Search across the full cached catalog & owned collection, filter by presets (`All`, `My Wishlist`, `Sony First-Party`, `Popular Third-Party`, `Collections & Bundles`, `Third-Party & Rare`, `Rare Only`, `Purchased`) and platform (`ALL`, `PS4`, `PS5`), sort by `Relevance` (popular AAA first), `Price: Low to High`, `Price: High to Low`, or `Alphabetical (A-Z)`, toggle personal wishlist items, and tap any game to open **Game Details** with all IN / UK / SG offers.
- **Scan:** Offline camera & multi-photo gallery spine/list scanning powered by Google ML Kit (`google_mlkit_text_recognition`) plus optional Gemini 3.5 Flash-Lite vision fallback, building an instant Negotiation Cheat Sheet (Rare / Wishlist / Already Owned) where tapping matches opens full store offers.
- **Settings:** Snapshot `prices.json` URL configuration, **Sync Now**, last `updated_at` timestamp, Option 2 local override reset, and optional Gemini API key storage.

## Build & Install Commands

From `mobile/` (requires Flutter SDK on `PATH`, plus Android SDK & JDK 17+):

```powershell
# 1. Fetch Dart/Android dependencies
flutter pub get

# 2. Verify code analysis & unit tests
flutter analyze
flutter test

# 3. Build release APK
flutter build apk --release

# 4. Sideload onto USB-connected phone via ADB
C:\Users\RazorCrest\AppData\Local\Android\Sdk\platform-tools\adb.exe install -r build\app\outputs\flutter-apk\app-release.apk
```
