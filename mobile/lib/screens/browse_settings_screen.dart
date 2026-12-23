import 'package:material_ui/material_ui.dart';

import '../models/snapshot_models.dart';
import '../services/snapshot_repository.dart';
import '../services/title_matcher.dart';
import '../theme/discvault_theme.dart';
import '../widgets/game_match_card.dart';

class BrowseSettingsScreen extends StatefulWidget {
  const BrowseSettingsScreen({
    super.key,
    required this.snapshot,
    required this.snapshotUrl,
    required this.geminiApiKey,
    required this.isSyncing,
    required this.searchSeedQuery,
    required this.searchSeedNonce,
    required this.onSyncNow,
    required this.onSaveSnapshotUrl,
    required this.onSaveGeminiKey,
  });

  final PriceSnapshot? snapshot;
  final String snapshotUrl;
  final String geminiApiKey;
  final bool isSyncing;
  final String searchSeedQuery;
  final int searchSeedNonce;
  final Future<void> Function(String url) onSyncNow;
  final Future<void> Function(String url) onSaveSnapshotUrl;
  final Future<void> Function(String key) onSaveGeminiKey;

  @override
  State<BrowseSettingsScreen> createState() => _BrowseSettingsScreenState();
}

class _BrowseSettingsScreenState extends State<BrowseSettingsScreen> {
  final TextEditingController _searchCtrl = TextEditingController();
  late final TextEditingController _urlCtrl;
  late final TextEditingController _keyCtrl;

  String _platformFilter = 'ALL';
  bool _rareOnly = false;
  bool _obscureKey = true;

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(text: widget.snapshotUrl);
    _keyCtrl = TextEditingController(text: widget.geminiApiKey);
    if (widget.searchSeedQuery.isNotEmpty) {
      _searchCtrl.text = widget.searchSeedQuery;
    }
  }

  @override
  void didUpdateWidget(covariant BrowseSettingsScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.snapshotUrl != widget.snapshotUrl &&
        _urlCtrl.text.trim() != widget.snapshotUrl) {
      _urlCtrl.text = widget.snapshotUrl;
    }
    if (oldWidget.geminiApiKey != widget.geminiApiKey &&
        _keyCtrl.text.trim() != widget.geminiApiKey) {
      _keyCtrl.text = widget.geminiApiKey;
    }
    if (oldWidget.searchSeedNonce != widget.searchSeedNonce &&
        widget.searchSeedQuery.isNotEmpty) {
      _searchCtrl.text = widget.searchSeedQuery;
      setState(() {});
    }
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    _urlCtrl.dispose();
    _keyCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final snap = widget.snapshot;
    final query = _searchCtrl.text.trim();
    final qLower = query.toLowerCase();
    final normQuery = TitleMatcher.normalizeTitle(query);

    final matchedGames = <SnapshotGame>[];
    final matchedPurchased = <PurchasedGame>[];

    if (snap != null) {
      for (final g in snap.games) {
        if (_platformFilter != 'ALL' && g.platform != _platformFilter) continue;
        if (_rareOnly && !g.isRare) continue;
        if (qLower.isEmpty) {
          matchedGames.add(g);
        } else {
          final contains = g.title.toLowerCase().contains(qLower) ||
              g.category.toLowerCase().contains(qLower);
          final fuzzy = normQuery.length >= 3 &&
              TitleMatcher.scoreMatch(query, g.title) >= 0.56;
          if (contains || fuzzy) matchedGames.add(g);
        }
      }

      if (qLower.isNotEmpty && !_rareOnly) {
        for (final p in snap.purchased) {
          if (_platformFilter != 'ALL' && p.platform != _platformFilter) continue;
          final contains = p.title.toLowerCase().contains(qLower);
          final fuzzy = normQuery.length >= 3 &&
              TitleMatcher.scoreMatch(query, p.title) >= 0.56;
          if (contains || fuzzy) matchedPurchased.add(p);
        }
      }
    }

    final displayedGames = matchedGames.take(35).toList();

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Snapshot & AI Settings',
                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 6),
                Text(
                  snap == null
                      ? 'Not synced yet'
                      : 'Updated: ${_formatTimestamp(snap.updatedAt)} · ${snap.games.length} wishlist · ${snap.purchased.length} owned',
                  style: const TextStyle(
                    fontSize: 12.5,
                    color: DiscVaultColors.textMuted,
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _urlCtrl,
                  keyboardType: TextInputType.url,
                  autocorrect: false,
                  decoration: InputDecoration(
                    labelText: 'Snapshot prices.json URL',
                    suffixIcon: IconButton(
                      tooltip: 'Reset to default GitHub URL',
                      icon: const Icon(Icons.restore_outlined),
                      onPressed: () {
                        _urlCtrl.text = SnapshotRepository.defaultSnapshotUrl;
                        widget.onSaveSnapshotUrl(_urlCtrl.text);
                      },
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: widget.isSyncing
                            ? null
                            : () => widget.onSyncNow(_urlCtrl.text),
                        icon: widget.isSyncing
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : const Icon(Icons.sync_rounded),
                        label: Text(widget.isSyncing ? 'Syncing...' : 'Sync Now'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    OutlinedButton(
                      onPressed: () => widget.onSaveSnapshotUrl(_urlCtrl.text),
                      child: const Text('Save URL'),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                const Divider(),
                const SizedBox(height: 12),
                TextField(
                  controller: _keyCtrl,
                  obscureText: _obscureKey,
                  autocorrect: false,
                  enableSuggestions: false,
                  decoration: InputDecoration(
                    labelText: 'Gemini API Key (Optional AI Vision Fallback)',
                    hintText: 'AIza...',
                    suffixIcon: IconButton(
                      tooltip: _obscureKey ? 'Show key' : 'Hide key',
                      icon: Icon(
                        _obscureKey
                            ? Icons.visibility_outlined
                            : Icons.visibility_off_outlined,
                      ),
                      onPressed: () => setState(() => _obscureKey = !_obscureKey),
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    FilledButton.tonalIcon(
                      onPressed: () => widget.onSaveGeminiKey(_keyCtrl.text),
                      icon: const Icon(Icons.save_outlined, size: 18),
                      label: const Text('Save API Key'),
                    ),
                    const SizedBox(width: 10),
                    if (_keyCtrl.text.trim().isNotEmpty)
                      TextButton(
                        onPressed: () {
                          _keyCtrl.clear();
                          widget.onSaveGeminiKey('');
                        },
                        child: const Text('Clear'),
                      ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),
        TextField(
          controller: _searchCtrl,
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            labelText: 'Instant Offline Search (Wishlist & Owned)',
            hintText: 'Type game title or seller text...',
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
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              for (final plat in const ['ALL', 'PS4', 'PS5']) ...[
                ChoiceChip(
                  label: Text(plat),
                  selected: _platformFilter == plat,
                  onSelected: (_) => setState(() => _platformFilter = plat),
                ),
                const SizedBox(width: 8),
              ],
              FilterChip(
                label: const Text('Rare Only'),
                selected: _rareOnly,
                onSelected: (v) => setState(() => _rareOnly = v),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        if (snap == null)
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 24),
            child: Center(
              child: Text(
                'Tap Sync Now above to load prices.json into offline storage.',
                style: TextStyle(color: DiscVaultColors.textMuted),
              ),
            ),
          )
        else ...[
          if (matchedPurchased.isNotEmpty) ...[
            Text(
              'Owned Matches (${matchedPurchased.length})',
              style: const TextStyle(
                fontSize: 13.5,
                fontWeight: FontWeight.w700,
                color: DiscVaultColors.good,
              ),
            ),
            const SizedBox(height: 8),
            for (final p in matchedPurchased) ...[
              GameMatchCard(purchasedGame: p),
              const SizedBox(height: 10),
            ],
            const SizedBox(height: 8),
          ],
          Text(
            'Wishlist Catalog (${matchedGames.length}${matchedGames.length > displayedGames.length ? ', showing top ${displayedGames.length}' : ''})',
            style: const TextStyle(
              fontSize: 13.5,
              fontWeight: FontWeight.w700,
              color: DiscVaultColors.textMuted,
            ),
          ),
          const SizedBox(height: 8),
          if (displayedGames.isEmpty && matchedPurchased.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 24),
              child: Center(
                child: Text(
                  'No matching titles in cached snapshot.',
                  style: TextStyle(color: DiscVaultColors.textMuted),
                ),
              ),
            )
          else
            for (final g in displayedGames) ...[
              GameMatchCard(wishlistGame: g),
              const SizedBox(height: 10),
            ],
        ],
      ],
    );
  }

  static String _formatTimestamp(String iso) {
    if (iso.isEmpty) return 'unknown';
    final parsed = DateTime.tryParse(iso)?.toLocal();
    if (parsed == null) return iso;
    final hh = parsed.hour.toString().padLeft(2, '0');
    final mm = parsed.minute.toString().padLeft(2, '0');
    return '${parsed.year}-${parsed.month.toString().padLeft(2, '0')}-${parsed.day.toString().padLeft(2, '0')} $hh:$mm';
  }
}
