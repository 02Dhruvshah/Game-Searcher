import 'dart:convert';

String formatInr(num value) {
  final rounded = value.round();
  final neg = rounded < 0;
  final digits = rounded.abs().toString();
  if (digits.length <= 3) {
    return '${neg ? '-' : ''}₹$digits';
  }
  final lastThree = digits.substring(digits.length - 3);
  final rest = digits.substring(0, digits.length - 3);
  final formattedRest = rest.replaceAllMapped(
    RegExp(r'\B(?=(\d{2})+(?!\d))'),
    (_) => ',',
  );
  return '${neg ? '-' : ''}₹$formattedRest,$lastThree';
}

String formatLocalCurrency(num value, String currency) {
  final upper = currency.toUpperCase();
  if (upper == 'INR') return formatInr(value);
  final sym = switch (upper) {
    'GBP' => '£',
    'SGD' => 'S\$',
    'USD' => '\$',
    _ => '$upper ',
  };
  final asDouble = value.toDouble();
  final str = asDouble == asDouble.roundToDouble()
      ? asDouble.round().toString()
      : asDouble.toStringAsFixed(2).replaceFirst(RegExp(r'\.?0+$'), '');
  return '$sym$str';
}

class StoreOffer {
  const StoreOffer({
    required this.title,
    required this.platform,
    required this.condition,
    required this.region,
    required this.store,
    required this.storeId,
    required this.priceLocal,
    required this.currency,
    required this.priceInr,
    required this.inStock,
    required this.stockDetail,
    required this.url,
  });

  final String title;
  final String platform;
  final String condition;
  final String region;
  final String store;
  final String storeId;
  final double priceLocal;
  final String currency;
  final double priceInr;
  final bool inStock;
  final String stockDetail;
  final String url;

  factory StoreOffer.fromJson(Map<String, dynamic> json) {
    return StoreOffer(
      title: (json['title'] as String?) ?? '',
      platform: (json['platform'] as String?) ?? 'PS4',
      condition: (json['condition'] as String?) ?? 'used',
      region: (json['region'] as String?) ?? 'IN',
      store: (json['store'] as String?) ?? '',
      storeId: (json['store_id'] as String?) ?? '',
      priceLocal: ((json['price_local'] as num?) ?? 0).toDouble(),
      currency: (json['currency'] as String?) ?? 'INR',
      priceInr: ((json['price_inr'] as num?) ?? 0).toDouble(),
      inStock: (json['in_stock'] as bool?) ?? true,
      stockDetail: (json['stock_detail'] as String?) ?? 'In Stock',
      url: (json['url'] as String?) ?? '',
    );
  }

  String get combinedPriceLabel {
    final inr = formatInr(priceInr);
    if (currency.toUpperCase() == 'INR') return inr;
    return '$inr (${formatLocalCurrency(priceLocal, currency)})';
  }
}

class AtlOffer {
  const AtlOffer({
    required this.priceInr,
    required this.priceLocal,
    required this.currency,
    required this.store,
    required this.region,
    required this.condition,
    required this.url,
    required this.scrapedAt,
  });

  final double priceInr;
  final double priceLocal;
  final String currency;
  final String store;
  final String region;
  final String condition;
  final String url;
  final String scrapedAt;

  factory AtlOffer.fromJson(Map<String, dynamic> json) {
    return AtlOffer(
      priceInr: ((json['price_inr'] as num?) ?? 0).toDouble(),
      priceLocal: ((json['price_local'] as num?) ?? 0).toDouble(),
      currency: (json['currency'] as String?) ?? 'INR',
      store: (json['store'] as String?) ?? '',
      region: (json['region'] as String?) ?? 'IN',
      condition: (json['condition'] as String?) ?? 'used',
      url: (json['url'] as String?) ?? '',
      scrapedAt: (json['scraped_at'] as String?) ?? '',
    );
  }

  String get combinedPriceLabel {
    final inr = formatInr(priceInr);
    if (currency.toUpperCase() == 'INR') return inr;
    return '$inr (${formatLocalCurrency(priceLocal, currency)})';
  }
}

enum CatalogSort {
  relevance('Relevance'),
  priceLowToHigh('Price: Low to High'),
  priceHighToLow('Price: High to Low'),
  alphabetical('Alphabetical (A–Z)');

  const CatalogSort(this.label);
  final String label;
}

class SnapshotGame {
  const SnapshotGame({
    required this.id,
    required this.title,
    this.year,
    required this.platform,
    required this.category,
    this.presets = const [],
    this.inPersonalWishlist = true,
    this.relevanceTier = 10,
    required this.isRare,
    required this.coverUrl,
    required this.bestIndia,
    required this.bestUk,
    required this.bestSg,
    required this.cheapestOverall,
    required this.allTimeLow,
    required this.inStockOffers,
    this.outOfStockOffers = const [],
    this.offers = const [],
  });

  final String id;
  final String title;
  final int? year;
  final String platform;
  final String category;
  final List<String> presets;
  final bool inPersonalWishlist;
  final int relevanceTier;
  final bool isRare;
  final String? coverUrl;
  final StoreOffer? bestIndia;
  final StoreOffer? bestUk;
  final StoreOffer? bestSg;
  final StoreOffer? cheapestOverall;
  final AtlOffer? allTimeLow;
  final List<StoreOffer> inStockOffers;
  final List<StoreOffer> outOfStockOffers;
  final List<StoreOffer> offers;

  factory SnapshotGame.fromJson(Map<String, dynamic> json) {
    StoreOffer? optOffer(String key) {
      final raw = json[key];
      if (raw is Map<String, dynamic>) return StoreOffer.fromJson(raw);
      return null;
    }

    List<StoreOffer> parseOffers(dynamic raw) {
      if (raw is! List<dynamic>) return const [];
      return raw
          .whereType<Map<String, dynamic>>()
          .map(StoreOffer.fromJson)
          .toList();
    }

    final atlRaw = json['all_time_low'];
    final inStock = parseOffers(json['in_stock_offers']);
    final outStock = parseOffers(json['out_of_stock_offers']);
    final allOffersRaw = parseOffers(json['offers']);
    final allOffers = allOffersRaw.isNotEmpty
        ? allOffersRaw
        : [...inStock, ...outStock];

    final category = (json['category'] as String?) ?? 'General';
    final presetsRaw = json['presets'];
    final parsedPresets = presetsRaw is List<dynamic>
        ? presetsRaw.whereType<String>().toList()
        : <String>[category];

    return SnapshotGame(
      id: (json['id'] as String?) ?? '',
      title: (json['title'] as String?) ?? '',
      year: (json['year'] as num?)?.toInt(),
      platform: (json['platform'] as String?) ?? 'PS4',
      category: category,
      presets: parsedPresets.isNotEmpty ? parsedPresets : [category],
      inPersonalWishlist: (json['in_personal_wishlist'] as bool?) ?? true,
      relevanceTier: (json['relevance_tier'] as num?)?.toInt() ?? 10,
      isRare: (json['is_rare'] as bool?) ?? false,
      coverUrl: json['cover_url'] as String?,
      bestIndia: optOffer('best_india'),
      bestUk: optOffer('best_uk'),
      bestSg: optOffer('best_sg'),
      cheapestOverall: optOffer('cheapest_overall'),
      allTimeLow:
          atlRaw is Map<String, dynamic> ? AtlOffer.fromJson(atlRaw) : null,
      inStockOffers: inStock,
      outOfStockOffers: outStock,
      offers: allOffers,
    );
  }

  /// Target haggling price (~12% below cheapest online in-stock, rounded to nearest ₹50).
  int? get targetOfferPriceInr {
    final anchor = cheapestOverall?.priceInr;
    if (anchor == null || anchor <= 0) return null;
    final discounted = anchor * 0.88;
    final rounded = ((discounted / 50.0).round()) * 50;
    return rounded < 50 ? 50 : rounded;
  }

  StoreOffer? get cheapestInStock =>
      inStockOffers.isNotEmpty ? inStockOffers.first : cheapestOverall;

  List<StoreOffer> get sortedInStockOffers {
    final list = inStockOffers.isNotEmpty
        ? [...inStockOffers]
        : offers.where((o) => o.inStock).toList();
    list.sort((a, b) => a.priceInr.compareTo(b.priceInr));
    return list;
  }

  List<StoreOffer> get sortedOutOfStockOffers {
    final list = outOfStockOffers.isNotEmpty
        ? [...outOfStockOffers]
        : offers.where((o) => !o.inStock).toList();
    list.sort((a, b) => a.priceInr.compareTo(b.priceInr));
    return list;
  }

  bool isInWishlistWithOverrides(Map<String, bool> overrides) {
    return overrides[id] ?? inPersonalWishlist;
  }

  bool matchesPreset(String preset, Map<String, bool> wishlistOverrides) {
    if (preset == 'All') return true;
    if (preset == 'My Wishlist') {
      return isInWishlistWithOverrides(wishlistOverrides);
    }
    if (preset == 'Rare Only') return isRare;
    if (preset == 'Popular Third-Party') {
      return category == 'Popular Third-Party (AAA)' ||
          presets.contains('Popular Third-Party (AAA)') ||
          presets.contains('Popular Third-Party');
    }
    return category == preset || presets.contains(preset);
  }
}

List<SnapshotGame> sortSnapshotGames(
  List<SnapshotGame> games,
  CatalogSort sortBy,
) {
  final copy = [...games];
  copy.sort((a, b) {
    if (sortBy == CatalogSort.alphabetical) {
      return a.title.toLowerCase().compareTo(b.title.toLowerCase());
    }

    final aHas = a.cheapestInStock != null ? 0 : 1;
    final bHas = b.cheapestInStock != null ? 0 : 1;
    final ap = a.cheapestInStock?.priceInr;
    final bp = b.cheapestInStock?.priceInr;

    if (sortBy == CatalogSort.priceLowToHigh) {
      if (aHas != bHas) return aHas.compareTo(bHas);
      final cmp = (ap ?? double.infinity).compareTo(bp ?? double.infinity);
      if (cmp != 0) return cmp;
      return a.title.toLowerCase().compareTo(b.title.toLowerCase());
    }

    if (sortBy == CatalogSort.priceHighToLow) {
      if (aHas != bHas) return aHas.compareTo(bHas);
      final cmp = (bp ?? -1.0).compareTo(ap ?? -1.0);
      if (cmp != 0) return cmp;
      return a.title.toLowerCase().compareTo(b.title.toLowerCase());
    }

    // Default: Relevance (popular AAA tier 1-10 first, niche tier 30 lower)
    final tierCmp = a.relevanceTier.compareTo(b.relevanceTier);
    if (tierCmp != 0) return tierCmp;
    if (aHas != bHas) return aHas.compareTo(bHas);
    final priceCmp = (ap ?? double.infinity).compareTo(bp ?? double.infinity);
    if (priceCmp != 0) return priceCmp;
    return a.title.toLowerCase().compareTo(b.title.toLowerCase());
  });
  return copy;
}

class PurchasedGame {
  const PurchasedGame({
    required this.id,
    required this.title,
    required this.platform,
    this.purchasePriceInr,
    this.store,
    this.purchasedAt,
    this.year,
    this.category,
  });

  final String id;
  final String title;
  final String platform;
  final double? purchasePriceInr;
  final String? store;
  final String? purchasedAt;
  final int? year;
  final String? category;

  factory PurchasedGame.fromJson(Map<String, dynamic> json) {
    return PurchasedGame(
      id: (json['id'] as String?) ?? '',
      title: (json['title'] as String?) ?? '',
      platform: (json['platform'] as String?) ?? 'PS4',
      purchasePriceInr: (json['purchase_price_inr'] as num?)?.toDouble(),
      store: json['store'] as String?,
      purchasedAt: json['purchased_at'] as String?,
      year: (json['year'] as num?)?.toInt(),
      category: json['category'] as String?,
    );
  }
}

class PriceSnapshot {
  const PriceSnapshot({
    required this.updatedAt,
    required this.fxRates,
    required this.games,
    required this.purchased,
  });

  final String updatedAt;
  final Map<String, double> fxRates;
  final List<SnapshotGame> games;
  final List<PurchasedGame> purchased;

  factory PriceSnapshot.fromRawJson(String raw) {
    final decoded = jsonDecode(raw) as Map<String, dynamic>;
    final fxRaw = decoded['fx_rates'];
    final fx = <String, double>{};
    if (fxRaw is Map<dynamic, dynamic>) {
      for (final entry in fxRaw.entries) {
        final v = entry.value;
        if (v is num) fx[entry.key.toString()] = v.toDouble();
      }
    }

    final gamesRaw = decoded['games'];
    final purRaw = decoded['purchased'];

    return PriceSnapshot(
      updatedAt: (decoded['updated_at'] as String?) ?? '',
      fxRates: fx,
      games: gamesRaw is List<dynamic>
          ? gamesRaw
              .whereType<Map<String, dynamic>>()
              .map(SnapshotGame.fromJson)
              .toList()
          : const [],
      purchased: purRaw is List<dynamic>
          ? purRaw
              .whereType<Map<String, dynamic>>()
              .map(PurchasedGame.fromJson)
              .toList()
          : const [],
    );
  }
}

enum ScanMatchKind {
  wishlistRare,
  wishlistNeeded,
  alreadyOwned,
}

class ScanMatch {
  const ScanMatch({
    required this.kind,
    required this.sourceLine,
    required this.confidence,
    this.wishlistGame,
    this.purchasedGame,
  });

  final ScanMatchKind kind;
  final String sourceLine;
  final double confidence;
  final SnapshotGame? wishlistGame;
  final PurchasedGame? purchasedGame;

  String get displayTitle =>
      wishlistGame?.title ?? purchasedGame?.title ?? sourceLine;

  String get displayPlatform =>
      wishlistGame?.platform ?? purchasedGame?.platform ?? 'PS4';

  String get uniqueKey =>
      wishlistGame != null ? 'w:${wishlistGame!.id}' : 'p:${purchasedGame!.id}';
}
