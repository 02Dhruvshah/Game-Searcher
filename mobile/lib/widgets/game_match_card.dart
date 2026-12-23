import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/snapshot_models.dart';
import '../theme/discvault_theme.dart';

class GameMatchCard extends StatelessWidget {
  const GameMatchCard({
    super.key,
    this.wishlistGame,
    this.purchasedGame,
    this.confidence,
    this.sourceLine,
    this.inPersonalWishlist,
    this.onTap,
    this.onToggleWishlist,
  }) : assert(wishlistGame != null || purchasedGame != null);

  final SnapshotGame? wishlistGame;
  final PurchasedGame? purchasedGame;
  final double? confidence;
  final String? sourceLine;
  final bool? inPersonalWishlist;
  final VoidCallback? onTap;
  final VoidCallback? onToggleWishlist;

  bool get _isOwned => purchasedGame != null;
  bool get _isRare => wishlistGame?.isRare ?? false;

  Future<void> _openUrl(BuildContext context, String rawUrl) async {
    final uri = Uri.tryParse(rawUrl);
    if (uri == null || rawUrl.isEmpty) return;
    final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!ok && context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not open $rawUrl')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final title = wishlistGame?.title ?? purchasedGame!.title;
    final platform = wishlistGame?.platform ?? purchasedGame!.platform;
    final isPs5 = platform.toUpperCase() == 'PS5';
    final inWl = inPersonalWishlist ?? wishlistGame?.inPersonalWishlist ?? false;

    final borderColor = _isOwned
        ? DiscVaultColors.border.withValues(alpha: 0.7)
        : _isRare
            ? DiscVaultColors.rareBorder
            : DiscVaultColors.borderStrong;

    final cardBg = _isOwned
        ? DiscVaultColors.surface.withValues(alpha: 0.55)
        : _isRare
            ? const Color(0xFF1A142B)
            : DiscVaultColors.surface;

    return Material(
      color: cardBg,
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Container(
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(14),
            border: Border.all(
              color: borderColor,
              width: _isRare && !_isOwned ? 1.5 : 1,
            ),
            boxShadow: _isRare && !_isOwned
                ? [
                    BoxShadow(
                      color: DiscVaultColors.rare.withValues(alpha: 0.22),
                      blurRadius: 12,
                      spreadRadius: 0,
                    ),
                  ]
                : null,
          ),
          padding: const EdgeInsets.all(12),
          child: Opacity(
            opacity: _isOwned ? 0.68 : 1.0,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _CoverBox(
                      coverUrl: wishlistGame?.coverUrl,
                      platform: platform,
                      isPs5: isPs5,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Expanded(
                                child: Text(
                                  title,
                                  style: const TextStyle(
                                    fontSize: 15.5,
                                    fontWeight: FontWeight.w700,
                                    color: DiscVaultColors.text,
                                    height: 1.25,
                                  ),
                                ),
                              ),
                              if (onToggleWishlist != null && !_isOwned)
                                IconButton(
                                  padding: EdgeInsets.zero,
                                  constraints: const BoxConstraints(
                                    minWidth: 32,
                                    minHeight: 32,
                                  ),
                                  tooltip: inWl
                                      ? 'Remove from My Wishlist'
                                      : 'Add to My Wishlist',
                                  onPressed: onToggleWishlist,
                                  icon: Icon(
                                    inWl
                                        ? Icons.bookmark_rounded
                                        : Icons.bookmark_border_rounded,
                                    size: 20,
                                    color: inWl
                                        ? DiscVaultColors.accent
                                        : DiscVaultColors.textMuted,
                                  ),
                                ),
                            ],
                          ),
                          const SizedBox(height: 6),
                          Wrap(
                            spacing: 6,
                            runSpacing: 6,
                            children: [
                              _TagPill(
                                label: platform,
                                fg: isPs5 ? Colors.white : const Color(0xFF93C5FD),
                                bg: isPs5
                                    ? Colors.white.withValues(alpha: 0.14)
                                    : DiscVaultColors.psBlue.withValues(alpha: 0.26),
                                border: isPs5
                                    ? Colors.white.withValues(alpha: 0.45)
                                    : DiscVaultColors.accent.withValues(alpha: 0.45),
                              ),
                              if (_isRare)
                                _TagPill(
                                  label: 'RARE',
                                  icon: Icons.auto_awesome,
                                  fg: const Color(0xFFF3E8FF),
                                  bg: DiscVaultColors.rare.withValues(alpha: 0.28),
                                  border: DiscVaultColors.rareBorder,
                                ),
                              if (_isOwned)
                                _TagPill(
                                  label: 'ALREADY OWNED',
                                  icon: Icons.check_circle_outline,
                                  fg: DiscVaultColors.good,
                                  bg: DiscVaultColors.good.withValues(alpha: 0.14),
                                  border: DiscVaultColors.good.withValues(alpha: 0.45),
                                ),
                              if (wishlistGame != null)
                                _categoryPill(wishlistGame!.category),
                              if (confidence != null)
                                _TagPill(
                                  label: '${(confidence! * 100).round()}% match',
                                  fg: DiscVaultColors.accent,
                                  bg: DiscVaultColors.accent.withValues(alpha: 0.12),
                                  border: DiscVaultColors.accent.withValues(alpha: 0.35),
                                ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                if (sourceLine != null && sourceLine!.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Text(
                    'Matched from: "$sourceLine"',
                    style: const TextStyle(
                      fontSize: 11.5,
                      color: DiscVaultColors.textMuted,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],
                const SizedBox(height: 10),
                if (_isOwned)
                  _buildOwnedFooter(purchasedGame!)
                else
                  _buildPricingFooter(context, wishlistGame!),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _categoryPill(String category) {
    final low = category.toLowerCase();
    if (low.contains('sony')) {
      return _TagPill(
        label: category,
        fg: const Color(0xFF93C5FD),
        bg: DiscVaultColors.psBlue.withValues(alpha: 0.2),
        border: DiscVaultColors.accent.withValues(alpha: 0.42),
      );
    }
    if (low.contains('popular') || low.contains('aaa')) {
      return _TagPill(
        label: category,
        fg: const Color(0xFF6EE7B7),
        bg: DiscVaultColors.good.withValues(alpha: 0.14),
        border: DiscVaultColors.good.withValues(alpha: 0.42),
      );
    }
    if (low.contains('collection') || low.contains('bundle')) {
      return _TagPill(
        label: category,
        fg: const Color(0xFFFDE68A),
        bg: DiscVaultColors.warn.withValues(alpha: 0.14),
        border: DiscVaultColors.warn.withValues(alpha: 0.42),
      );
    }
    return _TagPill(
      label: category,
      fg: DiscVaultColors.textMuted,
      bg: DiscVaultColors.surfaceElevated,
      border: DiscVaultColors.border,
    );
  }

  Widget _buildOwnedFooter(PurchasedGame p) {
    final details = <String>[];
    if (p.purchasePriceInr != null) details.add(formatInr(p.purchasePriceInr!));
    if (p.store != null && p.store!.isNotEmpty) details.add(p.store!);
    if (p.purchasedAt != null && p.purchasedAt!.isNotEmpty) {
      details.add(p.purchasedAt!);
    }

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: DiscVaultColors.surfaceElevated,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: DiscVaultColors.border),
      ),
      child: Row(
        children: [
          const Icon(
            Icons.inventory_2_outlined,
            size: 16,
            color: DiscVaultColors.good,
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              details.isEmpty
                  ? 'Already in your owned collection — skip duplicate'
                  : 'Owned (${details.join(' · ')}) — skip duplicate',
              style: const TextStyle(
                fontSize: 12.5,
                color: DiscVaultColors.textMuted,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildPricingFooter(BuildContext context, SnapshotGame g) {
    final cheapest = g.cheapestInStock;
    final atl = g.allTimeLow;
    final targetOffer = g.targetOfferPriceInr;
    final inCount = g.sortedInStockOffers.length;
    final outCount = g.sortedOutOfStockOffers.length;

    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        if (cheapest != null)
          InkWell(
            onTap: () => _openUrl(context, cheapest.url),
            borderRadius: BorderRadius.circular(10),
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
              decoration: BoxDecoration(
                color: DiscVaultColors.good.withValues(alpha: 0.14),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(
                  color: DiscVaultColors.good.withValues(alpha: 0.55),
                ),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(
                    Icons.storefront_outlined,
                    size: 15,
                    color: DiscVaultColors.good,
                  ),
                  const SizedBox(width: 6),
                  Text(
                    '${cheapest.store} · ${cheapest.combinedPriceLabel}',
                    style: const TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.w700,
                      color: DiscVaultColors.text,
                    ),
                  ),
                  const SizedBox(width: 4),
                  const Icon(
                    Icons.open_in_new,
                    size: 13,
                    color: DiscVaultColors.good,
                  ),
                ],
              ),
            ),
          )
        else
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
            decoration: BoxDecoration(
              color: DiscVaultColors.surfaceElevated,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: DiscVaultColors.border),
            ),
            child: Text(
              outCount > 0 ? 'OOS ($outCount ref)' : 'Awaiting scrape',
              style: const TextStyle(fontSize: 12, color: DiscVaultColors.warn),
            ),
          ),
        if (targetOffer != null)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
            decoration: BoxDecoration(
              color: DiscVaultColors.psBlue.withValues(alpha: 0.24),
              borderRadius: BorderRadius.circular(10),
              border: Border.all(
                color: DiscVaultColors.accent.withValues(alpha: 0.6),
              ),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(
                  Icons.local_offer_outlined,
                  size: 14,
                  color: DiscVaultColors.accent,
                ),
                const SizedBox(width: 5),
                Text(
                  'Target: ~${formatInr(targetOffer)}',
                  style: const TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w700,
                    color: Color(0xFFBAE6FD),
                  ),
                ),
              ],
            ),
          ),
        if (atl != null)
          InkWell(
            onTap: atl.url.isNotEmpty ? () => _openUrl(context, atl.url) : null,
            borderRadius: BorderRadius.circular(10),
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
              decoration: BoxDecoration(
                color: DiscVaultColors.surfaceElevated,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: DiscVaultColors.border),
              ),
              child: Text(
                'ATL: ${atl.combinedPriceLabel} · ${atl.store}',
                style: const TextStyle(
                  fontSize: 12,
                  color: DiscVaultColors.textMuted,
                ),
              ),
            ),
          ),
        if (onTap != null && (inCount > 1 || outCount > 0))
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 7),
            decoration: BoxDecoration(
              color: DiscVaultColors.surfaceElevated,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: DiscVaultColors.borderStrong),
            ),
            child: Text(
              'All Offers ($inCount/$outCount)',
              style: const TextStyle(
                fontSize: 11.5,
                fontWeight: FontWeight.w700,
                color: DiscVaultColors.accent,
              ),
            ),
          ),
      ],
    );
  }
}

class _CoverBox extends StatelessWidget {
  const _CoverBox({
    required this.coverUrl,
    required this.platform,
    required this.isPs5,
  });

  final String? coverUrl;
  final String platform;
  final bool isPs5;

  @override
  Widget build(BuildContext context) {
    final placeholder = Container(
      width: 48,
      height: 60,
      decoration: BoxDecoration(
        color: DiscVaultColors.surfaceElevated,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: DiscVaultColors.border),
      ),
      alignment: Alignment.center,
      child: Text(
        platform,
        style: TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w800,
          color: isPs5 ? Colors.white : DiscVaultColors.accent,
        ),
      ),
    );

    if (coverUrl == null || coverUrl!.isEmpty) {
      return placeholder;
    }

    return ClipRRect(
      borderRadius: BorderRadius.circular(8),
      child: Container(
        width: 48,
        height: 60,
        color: DiscVaultColors.surfaceElevated,
        child: Image.network(
          coverUrl!,
          width: 48,
          height: 60,
          fit: BoxFit.cover,
          errorBuilder: (ctx, err, stack) => placeholder,
        ),
      ),
    );
  }
}

class _TagPill extends StatelessWidget {
  const _TagPill({
    required this.label,
    required this.fg,
    required this.bg,
    required this.border,
    this.icon,
  });

  final String label;
  final Color fg;
  final Color bg;
  final Color border;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: border),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 12, color: fg),
            const SizedBox(width: 4),
          ],
          Text(
            label,
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w700,
              color: fg,
            ),
          ),
        ],
      ),
    );
  }
}
