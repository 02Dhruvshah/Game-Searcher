import 'package:material_ui/material_ui.dart';

import '../models/snapshot_models.dart';
import '../theme/discvault_theme.dart';
import '../widgets/game_match_card.dart';

class CheatSheetScreen extends StatelessWidget {
  const CheatSheetScreen({
    super.key,
    required this.matches,
    required this.rawLines,
    required this.usedVisionAi,
    required this.onGoToScan,
    required this.onRematchLines,
    required this.onSearchBrowse,
  });

  final List<ScanMatch> matches;
  final List<String> rawLines;
  final bool usedVisionAi;
  final VoidCallback onGoToScan;
  final ValueChanged<List<String>> onRematchLines;
  final ValueChanged<String> onSearchBrowse;

  @override
  Widget build(BuildContext context) {
    final rareMatches = matches
        .where((m) => m.kind == ScanMatchKind.wishlistRare)
        .toList();
    final neededMatches = matches
        .where((m) => m.kind == ScanMatchKind.wishlistNeeded)
        .toList();
    final ownedMatches = matches
        .where((m) => m.kind == ScanMatchKind.alreadyOwned)
        .toList();

    if (matches.isEmpty && rawLines.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(
                Icons.receipt_long_outlined,
                size: 56,
                color: DiscVaultColors.textMuted,
              ),
              const SizedBox(height: 14),
              const Text(
                'No Scan Results Yet',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 8),
              const Text(
                'Scan a shelf stack or seller photo to build an instant Negotiation Cheat Sheet with target offer prices and duplicate warnings.',
                textAlign: TextAlign.center,
                style: TextStyle(color: DiscVaultColors.textMuted),
              ),
              const SizedBox(height: 18),
              FilledButton.icon(
                onPressed: onGoToScan,
                icon: const Icon(Icons.photo_camera_rounded),
                label: const Text('Go to Scanner'),
              ),
            ],
          ),
        ),
      );
    }

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            _SummaryStatChip(
              label: '${rareMatches.length} Rare',
              color: DiscVaultColors.rareBorder,
              bg: DiscVaultColors.rare.withValues(alpha: 0.22),
            ),
            _SummaryStatChip(
              label: '${neededMatches.length} Wishlist Needed',
              color: DiscVaultColors.good,
              bg: DiscVaultColors.good.withValues(alpha: 0.14),
            ),
            _SummaryStatChip(
              label: '${ownedMatches.length} Already Owned',
              color: DiscVaultColors.textMuted,
              bg: DiscVaultColors.surfaceElevated,
            ),
            _SummaryStatChip(
              label: usedVisionAi ? 'Gemini 3.5 Flash-Lite' : 'Offline ML Kit',
              color: DiscVaultColors.accent,
              bg: DiscVaultColors.accent.withValues(alpha: 0.12),
            ),
          ],
        ),
        const SizedBox(height: 14),
        if (rareMatches.isNotEmpty) ...[
          _SectionHeading(
            title: 'Rare Titles (${rareMatches.length})',
            icon: Icons.auto_awesome,
            color: DiscVaultColors.rareBorder,
          ),
          const SizedBox(height: 8),
          for (final m in rareMatches) ...[
            GameMatchCard(
              wishlistGame: m.wishlistGame,
              confidence: m.confidence,
              sourceLine: m.sourceLine,
            ),
            const SizedBox(height: 10),
          ],
          const SizedBox(height: 8),
        ],
        if (neededMatches.isNotEmpty) ...[
          _SectionHeading(
            title: 'Wishlist Matches (${neededMatches.length})',
            icon: Icons.shopping_bag_outlined,
            color: DiscVaultColors.good,
          ),
          const SizedBox(height: 8),
          for (final m in neededMatches) ...[
            GameMatchCard(
              wishlistGame: m.wishlistGame,
              confidence: m.confidence,
              sourceLine: m.sourceLine,
            ),
            const SizedBox(height: 10),
          ],
          const SizedBox(height: 8),
        ],
        if (ownedMatches.isNotEmpty) ...[
          _SectionHeading(
            title: 'Already Owned (${ownedMatches.length})',
            icon: Icons.check_circle_outline,
            color: DiscVaultColors.textMuted,
          ),
          const SizedBox(height: 8),
          for (final m in ownedMatches) ...[
            GameMatchCard(
              purchasedGame: m.purchasedGame,
              confidence: m.confidence,
              sourceLine: m.sourceLine,
            ),
            const SizedBox(height: 10),
          ],
          const SizedBox(height: 8),
        ],
        if (matches.isEmpty && rawLines.isNotEmpty) ...[
          const Card(
            child: Padding(
              padding: EdgeInsets.all(14),
              child: Row(
                children: [
                  Icon(Icons.search_off_rounded, color: DiscVaultColors.warn),
                  SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      'No fuzzy matches above threshold. Expand Raw OCR Text below to edit or search manually.',
                      style: TextStyle(fontSize: 13),
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
        ],
        _RawOcrExpander(
          rawLines: rawLines,
          onEditAll: () => _showEditRawDialog(context),
          onSearchBrowse: onSearchBrowse,
        ),
      ],
    );
  }

  Future<void> _showEditRawDialog(BuildContext context) async {
    final controller = TextEditingController(text: rawLines.join('\n'));
    final updated = await showDialog<List<String>>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Fix OCR Text & Re-Match'),
        content: TextField(
          controller: controller,
          maxLines: 8,
          decoration: const InputDecoration(
            hintText: 'One game title per line...',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () {
              final lines = controller.text
                  .split('\n')
                  .map((s) => s.trim())
                  .where((s) => s.isNotEmpty)
                  .toList();
              Navigator.of(ctx).pop(lines);
            },
            child: const Text('Re-Match'),
          ),
        ],
      ),
    );
    controller.dispose();
    if (updated != null) {
      onRematchLines(updated);
    }
  }
}

class _SummaryStatChip extends StatelessWidget {
  const _SummaryStatChip({
    required this.label,
    required this.color,
    required this.bg,
  });

  final String label;
  final Color color;
  final Color bg;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withValues(alpha: 0.65)),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 12,
          fontWeight: FontWeight.w700,
          color: color,
        ),
      ),
    );
  }
}

class _SectionHeading extends StatelessWidget {
  const _SectionHeading({
    required this.title,
    required this.icon,
    required this.color,
  });

  final String title;
  final IconData icon;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Icon(icon, size: 18, color: color),
        const SizedBox(width: 8),
        Text(
          title,
          style: TextStyle(
            fontSize: 15,
            fontWeight: FontWeight.w800,
            color: color,
          ),
        ),
      ],
    );
  }
}

class _RawOcrExpander extends StatelessWidget {
  const _RawOcrExpander({
    required this.rawLines,
    required this.onEditAll,
    required this.onSearchBrowse,
  });

  final List<String> rawLines;
  final VoidCallback onEditAll;
  final ValueChanged<String> onSearchBrowse;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: ExpansionTile(
        leading: const Icon(Icons.text_snippet_outlined, size: 20),
        title: Text(
          'Raw OCR Text (${rawLines.length} lines)',
          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
        ),
        subtitle: const Text(
          'Tap to inspect, fix misreads, or search manually',
          style: TextStyle(fontSize: 12, color: DiscVaultColors.textMuted),
        ),
        childrenPadding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
        children: [
          Align(
            alignment: Alignment.centerRight,
            child: TextButton.icon(
              onPressed: onEditAll,
              icon: const Icon(Icons.edit_outlined, size: 16),
              label: const Text('Edit & Re-Match'),
            ),
          ),
          for (final line in rawLines.take(40))
            ListTile(
              dense: true,
              contentPadding: const EdgeInsets.symmetric(horizontal: 6),
              title: Text(
                line,
                style: const TextStyle(fontSize: 13),
              ),
              trailing: IconButton(
                tooltip: 'Search in Browse',
                icon: const Icon(Icons.search, size: 18),
                onPressed: () => onSearchBrowse(line),
              ),
            ),
        ],
      ),
    );
  }
}
