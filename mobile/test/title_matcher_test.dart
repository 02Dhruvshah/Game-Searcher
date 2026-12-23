import 'package:flutter_test/flutter_test.dart';

import 'package:discvault_scanner/models/snapshot_models.dart';
import 'package:discvault_scanner/services/title_matcher.dart';

void main() {
  PriceSnapshot sampleSnapshot() {
    return PriceSnapshot.fromRawJson('''
{
  "updated_at": "2026-12-22T12:00:00Z",
  "fx_rates": {"INR": 1.0, "GBP": 118.0, "SGD": 71.0},
  "games": [
    {
      "id": "god-of-war-iii-remastered-ps4",
      "title": "God of War III Remastered",
      "year": 2015,
      "platform": "PS4",
      "category": "Sony First-Party",
      "presets": ["Sony First-Party"],
      "in_personal_wishlist": true,
      "relevance_tier": 10,
      "is_rare": false,
      "cheapest_overall": {
        "title": "God of War 3 Remastered PS4",
        "platform": "PS4",
        "condition": "used",
        "region": "IN",
        "store": "GameNation",
        "store_id": "gamenation",
        "price_local": 1049,
        "currency": "INR",
        "price_inr": 1049,
        "in_stock": true,
        "stock_detail": "In Stock",
        "url": "https://gamenation.in/example"
      },
      "in_stock_offers": [
        {
          "title": "God of War 3 Remastered PS4",
          "platform": "PS4",
          "condition": "used",
          "region": "IN",
          "store": "GameNation",
          "store_id": "gamenation",
          "price_local": 1049,
          "currency": "INR",
          "price_inr": 1049,
          "in_stock": true,
          "stock_detail": "In Stock",
          "url": "https://gamenation.in/example"
        }
      ],
      "out_of_stock_offers": [
        {
          "title": "God of War 3 Remastered PS4",
          "platform": "PS4",
          "condition": "used",
          "region": "UK",
          "store": "CeX UK",
          "store_id": "cex_uk",
          "price_local": 6,
          "currency": "GBP",
          "price_inr": 708,
          "in_stock": false,
          "stock_detail": "Out of Stock",
          "url": "https://uk.webuy.com/example"
        }
      ]
    },
    {
      "id": "gravity-rush-2-ps4",
      "title": "Gravity Rush 2",
      "year": 2017,
      "platform": "PS4",
      "category": "Sony First-Party",
      "presets": ["Sony First-Party", "Rare Only"],
      "in_personal_wishlist": true,
      "relevance_tier": 30,
      "is_rare": true,
      "cheapest_overall": {
        "title": "Gravity Rush 2",
        "platform": "PS4",
        "condition": "used",
        "region": "IN",
        "store": "CeX India",
        "store_id": "cex_in",
        "price_local": 3500,
        "currency": "INR",
        "price_inr": 3500,
        "in_stock": true,
        "stock_detail": "In Stock",
        "url": "https://in.webuy.com/example"
      },
      "in_stock_offers": []
    },
    {
      "id": "watch-dogs-2-ps4",
      "title": "Watch Dogs 2",
      "platform": "PS4",
      "category": "Third-Party & Rare",
      "is_rare": false,
      "cheapest_overall": null,
      "in_stock_offers": []
    }
  ],
  "purchased": [
    {
      "id": "bloodborne-ps4",
      "title": "Bloodborne",
      "platform": "PS4"
    }
  ]
}
''');
  }

  test('normalizes Roman numerals and strips PS4/PS5/edition noise', () {
    expect(
      TitleMatcher.normalizeTitle('God of War III Remastered [PS4]'),
      'god of war 3 remastered',
    );
    expect(
      TitleMatcher.normalizeTitle(
        'Horizon Zero Dawn: Complete Edition - PS4 CUSA-10237',
        stripEditions: true,
      ),
      'horizon zero dawn',
    );
  });

  test('computes target offer ~12% below cheapest rounded to nearest 50 INR', () {
    final snap = sampleSnapshot();
    // 1049 * 0.88 = 923.12 -> nearest 50 = 900
    expect(snap.games[0].targetOfferPriceInr, 900);
    // 3500 * 0.88 = 3080 -> nearest 50 = 3100
    expect(snap.games[1].targetOfferPriceInr, 3100);
  });

  test('matches OCR spine lines into Rare, Wishlist Needed, and Already Owned', () {
    final snap = sampleSnapshot();
    final matches = TitleMatcher.matchLines(
      rawLines: const [
        'GOD OF WAR 3',
        'Gravity Rush 2 PS4',
        'BLOODBORNE',
        'Watch Dogs 2 - Rs 750',
      ],
      snapshot: snap,
    );

    expect(matches.map((m) => m.uniqueKey).toList(), [
      'w:gravity-rush-2-ps4',
      'w:watch-dogs-2-ps4',
      'w:god-of-war-iii-remastered-ps4',
      'p:bloodborne-ps4',
    ]);
    expect(matches.first.kind, ScanMatchKind.wishlistRare);
    expect(matches.last.kind, ScanMatchKind.alreadyOwned);
  });

  test('does not match different sequel numbers cleanly', () {
    final score = TitleMatcher.scoreMatch('Watch Dogs', 'Watch Dogs 2');
    expect(score, lessThan(0.5));
  });

  test('parses presets, OOS offers, and sorts Relevance vs Price', () {
    final snap = sampleSnapshot();
    expect(snap.games[0].sortedOutOfStockOffers.length, 1);
    expect(snap.games[1].relevanceTier, 30);

    final byRel = sortSnapshotGames(snap.games, CatalogSort.relevance);
    expect(byRel.first.id, 'god-of-war-iii-remastered-ps4');
    expect(byRel.last.id, 'gravity-rush-2-ps4');

    final byHigh = sortSnapshotGames(snap.games, CatalogSort.priceHighToLow);
    expect(byHigh.first.id, 'gravity-rush-2-ps4');

    final byAlpha = sortSnapshotGames(snap.games, CatalogSort.alphabetical);
    expect(byAlpha.first.id, 'god-of-war-iii-remastered-ps4');
  });
}
