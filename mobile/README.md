# DiscVault Scanner (Flutter Android)

Lightweight Android companion app for scanning PS4 and PS5 game stacks, disc spines, and seller lists inside shops using Google ML Kit offline OCR (with optional Gemini 3.5 Flash-Lite AI Vision fallback), synced against `public/prices.json`.

## Features
- **Offline Camera & Gallery Scanning:** Google ML Kit (`google_mlkit_text_recognition`) extracts spine/cover text instantaneously offline with zero API cost.
- **Optional Gemini 3.5 Flash-Lite Fallback:** Switch to AI Vision for stylized box art logos (API key stored locally on device).
- **Negotiation Cheat Sheet:** Groups scans into **Rare Titles**, **Wishlist Matches**, and **Already Owned** duplicates, with clickable store links, All-Time Lows, and a ~12%-off Target Offer rounded to the nearest ₹50.
- **Offline Browse & Settings:** Instant offline search across cached `games` + `purchased`, editable snapshot URL, and one-tap **Sync Now**.

## Build & Install Commands

From `mobile/` (requires the [Flutter SDK](https://docs.flutter.dev/get-started/install/windows) on `PATH`, plus Android SDK & JDK 17+):

```powershell
# 1. Fetch Dart/Android dependencies (and generate local.properties / gradle wrapper if needed)
flutter pub get

# 2. Verify code analysis & unit tests
flutter analyze
flutter test

# 3. Build release APK
flutter build apk --release

# 4. Sideload onto USB-connected phone via ADB (or copy APK to phone & tap to install)
C:\Users\RazorCrest\AppData\Local\Android\Sdk\platform-tools\adb.exe install -r build\app\outputs\flutter-apk\app-release.apk
```

*(Note: If Android Gradle wrapper files are not yet initialized on a fresh checkout without `gradlew`, run `flutter create . --platforms=android` inside `mobile/` or run `flutter pub get` before building — `lib/` and `android/app/src/main/` manifest/Kotlin configs remain intact.)*
