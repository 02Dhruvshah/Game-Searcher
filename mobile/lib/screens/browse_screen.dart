import 'package:material_ui/material_ui.dart';

import '../models/snapshot_models.dart';
import '../services/title_matcher.dart';
import '../theme/discvault_theme.dart';
import '../widgets/game_match_card.dart';

class BrowseScreen extends StatefulWidget {
  const BrowseScreen({
    super.key,
    required this.snapshot,
    required this.wishlistOverrides,
    required this.isSyncing,
    required this.searchSeedQuery,
    required this.searchSeedNonce,
    required this.onSyncNow,
    required this.onOpenGameDetails,
    required this.onToggleWishlist,
  });

  final PriceSnapshot? snapshot;
  final Map<String, bool> wishlistOverrides;
  final bool isSyncing;
  final String searchSeedQuery;
  final int searchSeedNonce;
  final VoidCallback onSyncNow;
  final ValueChanged<SnapshotGame> onOpenGameDetails;
  final Future<bool> Function(SnapshotGame game) onToggleWishlist;

  @override
  State<BrowseScreen> createState() => _BrowseScreenState();
}

class _BrowseScreenState extends State<BrowseScreen> {
  static const List<String> _presetPills = [
    'All',
    'My Wishlist',
    'Sony First-Party',
    'Popular Third-Party',
    'Collections & Bundles',
    'Third-Party & Rare',
    'Rare Only',
    'Purchased',
  ];

  final TextEditingController _searchCtrl = TextEditingController();

  String _selectedPreset = 'My Wishlist';
  String _platformFilter = 'ALL';
  CatalogSort _sortBy = CatalogSort.relevance;

  @override
  void initState() {
    super.initState();
    if (widget.searchSeedQuery.isNotEmpty) {
      _searchCtrl.text = widget.searchSeedQuery;
      _selectedPreset = 'All';
    }
  }

  @override
  void didUpdateWidget(covariant BrowseScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.searchSeedNonce != widget.searchSeedNonce &&
        widget.searchSeedQuery.isNotEmpty) {
      _searchCtrl.text = widget.searchSeedQuery;
      _selectedPreset = 'All';
      setState(() {});
    }
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final snap = widget.snapshot;
    final query = _searchCtrl.text.trim();
    final qLower = query.toLowerCase();
    final normQuery = TitleMatcher.normalizeTitle(query);

    if (snap == null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(
                Icons.cloud_download_outlined,
                size: 56,
                color: DiscVaultColors.accent,
              ),
              const SizedBox(height: 14),
              const Text(
                'Download Live Snapshot',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
              ),
              const SizedBox(height: 8),
              const Text(
                'Sync prices.json once to browse the full PS4/PS5 catalog, regional offers, and offline shop scanner.',
                textAlign: TextAlign.center,
                style: TextStyle(color: DiscVaultColors.textMuted),
              ),
              const SizedBox(height: 18),
              FilledButton.icon(
                onPressed: widget.isSyncing ? null : widget.onSyncNow,
                icon: widget.isSyncing
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.sync_rounded),
                label: Text(widget.isSyncing ? 'Syncing...' : 'Sync Now'),
              ),
            ],
          ),
        ),
      );
    }

    final isPurchasedMode = _selectedPreset == 'Purchased';
    final filteredPurchased = <PurchasedGame>[];
    final filteredGames = <SnapshotGame>[];

    if (isPurchasedMode || qLower.isNotEmpty) {
      for (final p in snap.purchased) {
        if (_platformFilter != 'ALL' && p.platform != _platformFilter) continue;
        if (qLower.isEmpty) {
          if (isPurchasedMode) filteredPurchased.add(p);
        } else {
          final contains = p.title.toLowerCase().contains(qLower);
          final fuzzy = normQuery.length >= 3 &&
              TitleMatcher.scoreMatch(query, p.title) >= 0.56;
          if (contains || fuzzy) filteredPurchased.add(p);
        }
      }
      if (_sortBy == CatalogSort.alphabetical) {
        filteredPurchased.sort(
          (a, b) => a.title.toLowerCase().compareTo(b.title.toLowerCase()),
        );
      }
    }

    if (!isPurchasedMode) {
      for (final g in snap.games) {
        if (_platformFilter != 'ALL' && g.platform != _platformFilter) continue;
        if (!g.matchesPreset(_selectedPreset, widget.wishlistOverrides)) continue;
        if (qLower.isEmpty) {
          filteredGames.add(g);
        } else {
          final contains = g.title.toLowerCase().contains(qLower) ||
              g.category.toLowerCase().contains(qLower);
          final fuzzy = normQuery.length >= 3 &&
              TitleMatcher.scoreMatch(query, g.title) >= 0.56;
          if (contains || fuzzy) filteredGames.add(g);
        }
      }
    }

    final sortedGames = sortSnapshotGames(filteredGames, _sortBy);

    // Combined list items when showing Wishlist/Catalog (plus any matching Purchased during search)
    final showPurchasedHeader =
        !isPurchasedMode && qLower.isNotEmpty && filteredPurchased.isNotEmpty;
    final listCount = isPurchasedMode
        ? filteredPurchased.length
        : sortedGames.length + (showPurchasedHeader ? filteredPurchased.length + 1 : 0);

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
          child: Column(
            children: [
              TextField(
                controller: _searchCtrl,
                onChanged: (_) => setState(() {}),
                decoration: InputDecoration(
                  hintText: 'Search titles, franchises, LEGO, tags...',
                  prefixIcon: const Icon(Icons.search),
                  suffixIcon: _searchCtrl.text.isNotEmpty
                      ? IconButton(
                          icon: const Icon(Icons.close),
                          onPressed: () {
                            _searchCtrl.clear();
                            setState(() {});
                          },
                        )
                      : null,
                ),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: Row(
                        children: [
                          for (final plat in const ['ALL', 'PS4', 'PS5']) ...[
                            ChoiceChip(
                              label: Text(plat),
                              selected: _platformFilter == plat,
                              onSelected: (_) =>
                                  setState(() => _platformFilter = plat),
                            ),
                            const SizedBox(width: 6),
                          ],
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  PopupMenuButton<CatalogSort>(
                    initialValue: _sortBy,
                    tooltip: 'Sort catalog',
                    onSelected: (val) => setState(() => _sortBy = val),
                    itemBuilder: (ctx) => [
                      for (final opt in CatalogSort.values)
                        PopupMenuItem<CatalogSort>(
                          value: opt,
                          child: Row(
                            children: [
                              if (_sortBy == opt)
                                const Icon(
                                  Icons.check,
                                  size: 16,
                                  color: DiscVaultColors.accent,
                                )
                              else
                                const SizedBox(width: 16),
                              const SizedBox(width: 8),
                              Text(opt.label),
                            ],
                          ),
                        ),
                    ],
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 10,
                        vertical: 7,
                      ),
                      decoration: BoxDecoration(
                        color: DiscVaultColors.surfaceElevated,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: DiscVaultColors.borderStrong),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(
                            Icons.sort_rounded,
                            size: 16,
                            color: DiscVaultColors.accent,
                          ),
                          const SizedBox(width: 5),
                          Text(
                            _shortSortLabel(_sortBy),
                            style: const TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              SizedBox(
                height: 36,
                child: ListView.separated(
                  scrollDirection: Axis.horizontal,
                  itemCount: _presetPills.length,
                  separatorBuilder: (ctx, idx) => const SizedBox(width: 6),
                  itemBuilder: (context, idx) {
                    final preset = _presetPills[idx];
                    final selected = _selectedPreset == preset;
                    final count = _presetCount(snap, preset);
                    return ChoiceChip(
                      label: Text('$preset ($count)'),
                      selected: selected,
                      onSelected: (_) => setState(() => _selectedPreset = preset),
                    );
                  },
                ),
              ),
            ],
          ),
        ),
        Expanded(
          child: listCount == 0
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Text(
                      isPurchasedMode
                          ? 'No owned discs match the current search/platform.'
                          : 'No discs found in $_selectedPreset.',
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: DiscVaultColors.textMuted),
                    ),
                  ),
                )
              : ListView.separated(
                  padding: const EdgeInsets.fromLTRB(16, 4, 16, 20),
                  itemCount: listCount,
                  separatorBuilder: (ctx, idx) => const SizedBox(height: 10),
                  itemBuilder: (context, idx) {
                    if (isPurchasedMode) {
                      return GameMatchCard(purchasedGame: filteredPurchased[idx]);
                    }
                    if (showPurchasedHeader && idx < filteredPurchased.length + 1) {
                      if (idx == 0) {
                        return Text(
                          'Already Owned Matches (${filteredPurchased.length})',
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w700,
                            color: DiscVaultColors.good,
                          ),
                        );
                      }
                      return GameMatchCard(
                        purchasedGame: filteredPurchased[idx - 1],
                      );
                    }
                    final gameIdx = showPurchasedHeader
                        ? idx - (filteredPurchased.length + 1)
                        : idx;
                    final g = sortedGames[gameIdx];
                    final inWl =
                        g.isInWishlistWithOverrides(widget.wishlistOverrides);
                    return GameMatchCard(
                      wishlistGame: g,
                      inPersonalWishlist: inWl,
                      onTap: () => widget.onOpenGameDetails(g),
                      onToggleWishlist: () => widget.onToggleWishlist(g),
                    );
                  },
                ),
        ),
      ],
    );
  }

  int _presetCount(PriceSnapshot snap, String preset) {
    if (preset == 'Purchased') {
      return snap.purchased
          .where((p) => _platformFilter == 'ALL' || p.platform == _platformFilter)
          .length;
    }
    return snap.games
        .where(
          (g) =>
              (_platformFilter == 'ALL' || g.platform == _platformFilter) &&
              g.matchesPreset(preset, widget.wishlistOverrides),
        )
        .length;
  }

  static String _shortSortLabel(CatalogSort sort) {
    return switch (sort) {
      CatalogSort.relevance => 'Relevance',
      CatalogSort.priceLowToHigh => 'Price Low-High',
      CatalogSort.priceHighToLow => 'Price High-Low',
      CatalogSort.alphabetical => 'A–Z',
    };
  }
}
