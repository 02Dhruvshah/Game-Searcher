import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/snapshot_models.dart';
import '../theme/discvault_theme.dart';

class GameDetailsScreen extends StatefulWidget {
  const GameDetailsScreen({
    super.key,
    required this.game,
    required this.initialInWishlist,
    this.onToggleWishlist,
  });

  final SnapshotGame game;
  final bool initialInWishlist;
  final Future<bool> Function(SnapshotGame game)? onToggleWishlist;

  @override
  State<GameDetailsScreen> createState() => _GameDetailsScreenState();
}

class _GameDetailsScreenState extends State<GameDetailsScreen> {
  late bool _inWishlist;
  bool _toggling = false;

  @override
  void initState() {
    super.initState();
    _inWishlist = widget.initialInWishlist;
  }

  Future<void> _openUrl(String rawUrl) async {
    final uri = Uri.tryParse(rawUrl);
    if (uri == null || rawUrl.isEmpty) return;
    final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!ok && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not open $rawUrl')),
      );
    }
  }

  Future<void> _handleWishlistToggle() async {
    final cb = widget.onToggleWishlist;
    if (cb == null || _toggling) return;
    setState(() => _toggling = true);
    try {
      final updated = await cb(widget.game);
      if (mounted) setState(() => _inWishlist = updated);
    } finally {
      if (mounted) setState(() => _toggling = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final g = widget.game;
    final inStock = g.sortedInStockOffers;
    final outStock = g.sortedOutOfStockOffers;
    final targetOffer = g.targetOfferPriceInr;
    final isPs5 = g.platform.toUpperCase() == 'PS5';

    return Scaffold(
      appBar: AppBar(
        title: Text(
          g.title,
          overflow: TextOverflow.ellipsis,
        ),
        actions: [
          if (widget.onToggleWishlist != null)
            IconButton(
              tooltip: _inWishlist ? 'Remove from My Wishlist' : 'Add to My Wishlist',
              onPressed: _toggling ? null : _handleWishlistToggle,
              icon: Icon(
                _inWishlist ? Icons.bookmark_rounded : Icons.bookmark_border_rounded,
                color: _inWishlist ? DiscVaultColors.accent : DiscVaultColors.textMuted,
              ),
            ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _DetailCover(
                          coverUrl: g.coverUrl,
                          platform: g.platform,
                          isPs5: isPs5,
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                g.year != null ? '${g.title} (${g.year})' : g.title,
                                style: const TextStyle(
                                  fontSize: 17.5,
                                  fontWeight: FontWeight.w800,
                                  height: 1.25,
                                ),
                              ),
                              const SizedBox(height: 8),
                              Wrap(
                                spacing: 6,
                                runSpacing: 6,
                                children: [
                                  _DetailBadge(
                                    label: g.platform,
                                    fg: isPs5 ? Colors.white : const Color(0xFF93C5FD),
                                    bg: isPs5
                                        ? Colors.white.withValues(alpha: 0.14)
                                        : DiscVaultColors.psBlue.withValues(alpha: 0.28),
                                    border: isPs5
                                        ? Colors.white.withValues(alpha: 0.45)
                                        : DiscVaultColors.accent.withValues(alpha: 0.5),
                                  ),
                                  _DetailBadge(
                                    label: g.category,
                                    fg: DiscVaultColors.textMuted,
                                    bg: DiscVaultColors.surfaceElevated,
                                    border: DiscVaultColors.border,
                                  ),
                                  if (g.isRare)
                                    _DetailBadge(
                                      label: 'RARE',
                                      fg: const Color(0xFFF3E8FF),
                                      bg: DiscVaultColors.rare.withValues(alpha: 0.28),
                                      border: DiscVaultColors.rareBorder,
                                    ),
                                ],
                              ),
                              const SizedBox(height: 10),
                              if (widget.onToggleWishlist != null)
                                FilledButton.tonalIcon(
                                  onPressed: _toggling ? null : _handleWishlistToggle,
                                  icon: Icon(
                                    _inWishlist
                                        ? Icons.bookmark_added_rounded
                                        : Icons.bookmark_add_outlined,
                                    size: 18,
                                  ),
                                  label: Text(
                                    _inWishlist
                                        ? 'In My Wishlist'
                                        : 'Add to My Wishlist',
                                  ),
                                ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),
                    const Divider(),
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 10,
                      runSpacing: 10,
                      children: [
                        _MetricTile(
                          label: 'Cheapest In Stock',
                          value: g.cheapestInStock?.combinedPriceLabel ?? 'Out of stock',
                          sub: g.cheapestInStock != null
                              ? '${g.cheapestInStock!.store} (${g.cheapestInStock!.region})'
                              : null,
                          accent: g.cheapestInStock != null
                              ? DiscVaultColors.good
                              : DiscVaultColors.warn,
                        ),
                        _MetricTile(
                          label: 'All-Time Low',
                          value: g.allTimeLow?.combinedPriceLabel ?? 'No ATL yet',
                          sub: g.allTimeLow?.store,
                          accent: DiscVaultColors.accent,
                        ),
                        if (targetOffer != null)
                          _MetricTile(
                            label: 'Target Shop Offer',
                            value: '~${formatInr(targetOffer)}',
                            sub: '12% below online best',
                            accent: const Color(0xFFBAE6FD),
                          ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: _RegionSummaryCard(
                    regionLabel: 'India',
                    offer: g.bestIndia,
                    onTap: g.bestIndia != null ? () => _openUrl(g.bestIndia!.url) : null,
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: _RegionSummaryCard(
                    regionLabel: 'UK',
                    offer: g.bestUk,
                    onTap: g.bestUk != null ? () => _openUrl(g.bestUk!.url) : null,
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: _RegionSummaryCard(
                    regionLabel: 'SG',
                    offer: g.bestSg,
                    onTap: g.bestSg != null ? () => _openUrl(g.bestSg!.url) : null,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 18),
            Text(
              'In-Stock Offers (${inStock.length})',
              style: const TextStyle(
                fontSize: 14.5,
                fontWeight: FontWeight.w800,
                color: DiscVaultColors.good,
              ),
            ),
            const SizedBox(height: 8),
            if (inStock.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(14),
                  child: Text(
                    'No in-stock listings in this snapshot yet. Run a live scrape on PC or wait for the next GitHub Actions update.',
                    style: TextStyle(
                      fontSize: 13,
                      color: DiscVaultColors.textMuted,
                    ),
                  ),
                ),
              )
            else
              for (final offer in inStock) ...[
                _OfferRowCard(
                  offer: offer,
                  onTap: () => _openUrl(offer.url),
                ),
                const SizedBox(height: 8),
              ],
            const SizedBox(height: 12),
            Card(
              clipBehavior: Clip.antiAlias,
              child: ExpansionTile(
                initiallyExpanded: inStock.isEmpty && outStock.isNotEmpty,
                title: Text(
                  'Out-of-Stock Offers (${outStock.length})',
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w700,
                    color: DiscVaultColors.textMuted,
                  ),
                ),
                subtitle: Text(
                  outStock.isEmpty
                      ? 'None recorded'
                      : 'Listed for reference only — sorted after in-stock offers',
                  style: const TextStyle(
                    fontSize: 12,
                    color: DiscVaultColors.textMuted,
                  ),
                ),
                childrenPadding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
                children: [
                  if (outStock.isEmpty)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 8),
                      child: Text(
                        'No out-of-stock listings saved.',
                        style: TextStyle(color: DiscVaultColors.textMuted),
                      ),
                    )
                  else
                    for (final offer in outStock) ...[
                      _OfferRowCard(
                        offer: offer,
                        onTap: () => _openUrl(offer.url),
                      ),
                      const SizedBox(height: 8),
                    ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _DetailCover extends StatelessWidget {
  const _DetailCover({
    required this.coverUrl,
    required this.platform,
    required this.isPs5,
  });

  final String? coverUrl;
  final String platform;
  final bool isPs5;

  @override
  Widget build(BuildContext context) {
    final fallback = Container(
      width: 68,
      height: 86,
      decoration: BoxDecoration(
        color: DiscVaultColors.surfaceElevated,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: DiscVaultColors.borderStrong),
      ),
      alignment: Alignment.center,
      child: Text(
        platform,
        style: TextStyle(
          fontSize: 13,
          fontWeight: FontWeight.w800,
          color: isPs5 ? Colors.white : DiscVaultColors.accent,
        ),
      ),
    );

    if (coverUrl == null || coverUrl!.isEmpty) return fallback;
    return ClipRRect(
      borderRadius: BorderRadius.circular(10),
      child: Image.network(
        coverUrl!,
        width: 68,
        height: 86,
        fit: BoxFit.cover,
        errorBuilder: (ctx, err, stack) => fallback,
      ),
    );
  }
}

class _DetailBadge extends StatelessWidget {
  const _DetailBadge({
    required this.label,
    required this.fg,
    required this.bg,
    required this.border,
  });

  final String label;
  final Color fg;
  final Color bg;
  final Color border;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: border),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w700,
          color: fg,
        ),
      ),
    );
  }
}

class _MetricTile extends StatelessWidget {
  const _MetricTile({
    required this.label,
    required this.value,
    required this.accent,
    this.sub,
  });

  final String label;
  final String value;
  final Color accent;
  final String? sub;

  @override
  Widget build(BuildContext context) {
    return Container(
      constraints: const BoxConstraints(minWidth: 112),
      padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 8),
      decoration: BoxDecoration(
        color: DiscVaultColors.surfaceElevated,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: DiscVaultColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: const TextStyle(
              fontSize: 11,
              color: DiscVaultColors.textMuted,
              fontWeight: FontWeight.w600,
            ),
          ),
          const SizedBox(height: 3),
          Text(
            value,
            style: TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w800,
              color: accent,
            ),
          ),
          if (sub != null && sub!.isNotEmpty) ...[
            const SizedBox(height: 2),
            Text(
              sub!,
              style: const TextStyle(
                fontSize: 11,
                color: DiscVaultColors.textMuted,
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _RegionSummaryCard extends StatelessWidget {
  const _RegionSummaryCard({
    required this.regionLabel,
    required this.offer,
    this.onTap,
  });

  final String regionLabel;
  final StoreOffer? offer;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: DiscVaultColors.surface,
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            border: Border.all(
              color: offer != null
                  ? DiscVaultColors.good.withValues(alpha: 0.45)
                  : DiscVaultColors.border,
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                regionLabel,
                style: const TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                  color: DiscVaultColors.textMuted,
                ),
              ),
              const SizedBox(height: 3),
              Text(
                offer != null ? offer!.combinedPriceLabel : 'N/A',
                style: TextStyle(
                  fontSize: 12.5,
                  fontWeight: FontWeight.w800,
                  color: offer != null
                      ? DiscVaultColors.text
                      : DiscVaultColors.textMuted,
                ),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
              const SizedBox(height: 2),
              Text(
                offer?.store ?? 'No IN/stock',
                style: const TextStyle(
                  fontSize: 10.5,
                  color: DiscVaultColors.textMuted,
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _OfferRowCard extends StatelessWidget {
  const _OfferRowCard({
    required this.offer,
    required this.onTap,
  });

  final StoreOffer offer;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final isUsed = offer.condition.toLowerCase() == 'used';
    final inStock = offer.inStock;

    return Card(
      color: inStock
          ? DiscVaultColors.surface
          : DiscVaultColors.surface.withValues(alpha: 0.65),
      child: InkWell(
        onTap: offer.url.isNotEmpty ? onTap : null,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Text(
                          '${offer.store} (${offer.region})',
                          style: const TextStyle(
                            fontSize: 13.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(width: 8),
                        _DetailBadge(
                          label: isUsed ? 'USED' : 'NEW',
                          fg: isUsed ? const Color(0xFF93C5FD) : const Color(0xFF6EE7B7),
                          bg: isUsed
                              ? DiscVaultColors.psBlue.withValues(alpha: 0.2)
                              : DiscVaultColors.good.withValues(alpha: 0.16),
                          border: isUsed
                              ? DiscVaultColors.accent.withValues(alpha: 0.4)
                              : DiscVaultColors.good.withValues(alpha: 0.45),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      offer.title,
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: DiscVaultColors.textMuted,
                      ),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 5),
                    Row(
                      children: [
                        Icon(
                          inStock
                              ? Icons.check_circle_outline
                              : Icons.cancel_outlined,
                          size: 13.5,
                          color: inStock ? DiscVaultColors.good : DiscVaultColors.bad,
                        ),
                        const SizedBox(width: 4),
                        Expanded(
                          child: Text(
                            offer.stockDetail,
                            style: TextStyle(
                              fontSize: 11.5,
                              fontWeight: FontWeight.w600,
                              color: inStock
                                  ? DiscVaultColors.good
                                  : DiscVaultColors.bad,
                            ),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    formatInr(offer.priceInr),
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w800,
                      color: inStock
                          ? DiscVaultColors.text
                          : DiscVaultColors.textMuted,
                    ),
                  ),
                  if (offer.currency.toUpperCase() != 'INR') ...[
                    const SizedBox(height: 2),
                    Text(
                      formatLocalCurrency(offer.priceLocal, offer.currency),
                      style: const TextStyle(
                        fontSize: 11.5,
                        color: DiscVaultColors.textMuted,
                      ),
                    ),
                  ],
                  if (offer.url.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Icon(
                      Icons.open_in_new,
                      size: 14,
                      color: inStock
                          ? DiscVaultColors.accent
                          : DiscVaultColors.textMuted,
                    ),
                  ],
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
