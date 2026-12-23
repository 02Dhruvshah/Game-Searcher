import 'dart:io';

import 'package:material_ui/material_ui.dart';

import '../models/snapshot_models.dart';
import '../theme/discvault_theme.dart';
import 'cheat_sheet_screen.dart';

enum ScanMode { offlineMlKit, geminiVision }

class ScanScreen extends StatelessWidget {
  const ScanScreen({
    super.key,
    required this.snapshot,
    required this.isSyncing,
    required this.isScanning,
    required this.scanMode,
    required this.hasGeminiKey,
    required this.selectedImagePaths,
    required this.matches,
    required this.rawLines,
    required this.usedVisionAi,
    required this.wishlistOverrides,
    required this.onScanModeChanged,
    required this.onScanCamera,
    required this.onPickGallery,
    required this.onSyncNow,
    required this.onOpenSettings,
    required this.onRematchLines,
    required this.onSearchBrowse,
    required this.onOpenGameDetails,
    required this.onToggleWishlist,
    required this.onClearScan,
  });

  final PriceSnapshot? snapshot;
  final bool isSyncing;
  final bool isScanning;
  final ScanMode scanMode;
  final bool hasGeminiKey;
  final List<String> selectedImagePaths;
  final List<ScanMatch> matches;
  final List<String> rawLines;
  final bool usedVisionAi;
  final Map<String, bool> wishlistOverrides;
  final ValueChanged<ScanMode> onScanModeChanged;
  final VoidCallback onScanCamera;
  final VoidCallback onPickGallery;
  final VoidCallback onSyncNow;
  final VoidCallback onOpenSettings;
  final ValueChanged<List<String>> onRematchLines;
  final ValueChanged<String> onSearchBrowse;
  final ValueChanged<SnapshotGame> onOpenGameDetails;
  final Future<bool> Function(SnapshotGame game) onToggleWishlist;
  final VoidCallback onClearScan;

  @override
  Widget build(BuildContext context) {
    final hasSnapshot = snapshot != null;
    final hasResults = matches.isNotEmpty || rawLines.isNotEmpty;

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        _SyncStatusBanner(
          snapshot: snapshot,
          isSyncing: isSyncing,
          onSyncNow: onSyncNow,
        ),
        const SizedBox(height: 14),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Recognition Mode',
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                    color: DiscVaultColors.textMuted,
                  ),
                ),
                const SizedBox(height: 10),
                SizedBox(
                  width: double.infinity,
                  child: SegmentedButton<ScanMode>(
                    segments: const [
                      ButtonSegment<ScanMode>(
                        value: ScanMode.offlineMlKit,
                        icon: Icon(Icons.document_scanner_outlined, size: 18),
                        label: Text('Offline OCR (ML Kit)'),
                      ),
                      ButtonSegment<ScanMode>(
                        value: ScanMode.geminiVision,
                        icon: Icon(Icons.auto_awesome_outlined, size: 18),
                        label: Text('AI Vision (Flash-Lite)'),
                      ),
                    ],
                    selected: {scanMode},
                    onSelectionChanged: isScanning
                        ? null
                        : (selection) => onScanModeChanged(selection.first),
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  scanMode == ScanMode.offlineMlKit
                      ? 'Instant on-device text recognition — works 100% offline inside shops (Rs 0 cost).'
                      : 'Uses Gemini 3.5 Flash-Lite vision API to read stylized logos like Bloodborne or Fallout 4.',
                  style: const TextStyle(
                    fontSize: 12.5,
                    color: DiscVaultColors.textMuted,
                  ),
                ),
                if (scanMode == ScanMode.geminiVision && !hasGeminiKey) ...[
                  const SizedBox(height: 10),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: DiscVaultColors.warn.withValues(alpha: 0.14),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(
                        color: DiscVaultColors.warn.withValues(alpha: 0.55),
                      ),
                    ),
                    child: Row(
                      children: [
                        const Icon(
                          Icons.key_off_outlined,
                          size: 18,
                          color: DiscVaultColors.warn,
                        ),
                        const SizedBox(width: 8),
                        const Expanded(
                          child: Text(
                            'Add your Gemini API Key in Settings before using AI Vision.',
                            style: TextStyle(fontSize: 12.5),
                          ),
                        ),
                        TextButton(
                          onPressed: onOpenSettings,
                          child: const Text('Settings'),
                        ),
                      ],
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),
        Row(
          children: [
            Expanded(
              child: FilledButton.icon(
                onPressed: (isScanning || !hasSnapshot) ? null : onScanCamera,
                style: FilledButton.styleFrom(
                  backgroundColor: DiscVaultColors.psBlue,
                  foregroundColor: Colors.white,
                  minimumSize: const Size(0, 54),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(14),
                  ),
                ),
                icon: const Icon(Icons.photo_camera_rounded),
                label: const Text(
                  'Scan with Camera',
                  style: TextStyle(fontWeight: FontWeight.w700),
                ),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: FilledButton.tonalIcon(
                onPressed: (isScanning || !hasSnapshot) ? null : onPickGallery,
                style: FilledButton.styleFrom(
                  minimumSize: const Size(0, 54),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(14),
                  ),
                ),
                icon: const Icon(Icons.photo_library_rounded),
                label: const Text(
                  'Pick from Gallery',
                  style: TextStyle(fontWeight: FontWeight.w700),
                ),
              ),
            ),
          ],
        ),
        if (!hasSnapshot) ...[
          const SizedBox(height: 12),
          const Text(
            'Tap Sync above once to download prices.json so offline matching works inside shops.',
            style: TextStyle(fontSize: 12.5, color: DiscVaultColors.warn),
          ),
        ],
        if (isScanning) ...[
          const SizedBox(height: 18),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(
                children: [
                  const SizedBox(
                    width: 22,
                    height: 22,
                    child: CircularProgressIndicator(strokeWidth: 2.5),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Text(
                      scanMode == ScanMode.offlineMlKit
                          ? 'Running offline ML Kit OCR & fuzzy matching...'
                          : 'Sending image(s) to Gemini 3.5 Flash-Lite...',
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
        if (selectedImagePaths.isNotEmpty) ...[
          const SizedBox(height: 18),
          Text(
            'Captured Photos (${selectedImagePaths.length})',
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w700,
              color: DiscVaultColors.textMuted,
            ),
          ),
          const SizedBox(height: 8),
          SizedBox(
            height: 92,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: selectedImagePaths.length,
              separatorBuilder: (ctx, idx) => const SizedBox(width: 10),
              itemBuilder: (context, idx) {
                return ClipRRect(
                  borderRadius: BorderRadius.circular(10),
                  child: Container(
                    width: 74,
                    color: DiscVaultColors.surfaceElevated,
                    child: Image.file(
                      File(selectedImagePaths[idx]),
                      fit: BoxFit.cover,
                    ),
                  ),
                );
              },
            ),
          ),
        ],
        if (hasResults) ...[
          const SizedBox(height: 20),
          CheatSheetSection(
            matches: matches,
            rawLines: rawLines,
            usedVisionAi: usedVisionAi,
            wishlistOverrides: wishlistOverrides,
            onRematchLines: onRematchLines,
            onSearchBrowse: onSearchBrowse,
            onOpenGameDetails: onOpenGameDetails,
            onToggleWishlist: onToggleWishlist,
            onClearScan: onClearScan,
          ),
        ] else ...[
          const SizedBox(height: 18),
          const Card(
            child: Padding(
              padding: EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(
                        Icons.tips_and_updates_outlined,
                        size: 18,
                        color: DiscVaultColors.accent,
                      ),
                      SizedBox(width: 8),
                      Text(
                        'Shop Scanning Tips',
                        style: TextStyle(fontWeight: FontWeight.w700),
                      ),
                    ],
                  ),
                  SizedBox(height: 8),
                  Text(
                    '• Frame 5–8 PS4/PS5 disc spines horizontally or vertically in bright light.\n'
                    '• Pick multiple screenshots of a seller list from Gallery at once.\n'
                    '• Tap any matched disc card below after scanning to inspect all India, UK & SG store offers.',
                    style: TextStyle(
                      fontSize: 12.5,
                      color: DiscVaultColors.textMuted,
                      height: 1.45,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ],
    );
  }
}

class _SyncStatusBanner extends StatelessWidget {
  const _SyncStatusBanner({
    required this.snapshot,
    required this.isSyncing,
    required this.onSyncNow,
  });

  final PriceSnapshot? snapshot;
  final bool isSyncing;
  final VoidCallback onSyncNow;

  @override
  Widget build(BuildContext context) {
    final hasData = snapshot != null;
    final subtitle = hasData
        ? '${snapshot!.games.length} tracked · ${snapshot!.purchased.length} owned · Synced ${_shortDate(snapshot!.updatedAt)}'
        : 'No cached prices.json yet';

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: DiscVaultColors.surfaceElevated,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(
          color: hasData
              ? DiscVaultColors.accent.withValues(alpha: 0.4)
              : DiscVaultColors.warn.withValues(alpha: 0.55),
        ),
      ),
      child: Row(
        children: [
          Icon(
            hasData ? Icons.offline_pin_outlined : Icons.cloud_download_outlined,
            color: hasData ? DiscVaultColors.good : DiscVaultColors.warn,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  hasData ? 'Offline Cache Ready' : 'Initial Sync Needed',
                  style: const TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 13.5,
                  ),
                ),
                Text(
                  subtitle,
                  style: const TextStyle(
                    fontSize: 12,
                    color: DiscVaultColors.textMuted,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          OutlinedButton.icon(
            onPressed: isSyncing ? null : onSyncNow,
            icon: isSyncing
                ? const SizedBox(
                    width: 14,
                    height: 14,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.sync_rounded, size: 16),
            label: Text(isSyncing ? 'Syncing' : 'Sync'),
          ),
        ],
      ),
    );
  }

  static String _shortDate(String iso) {
    if (iso.isEmpty) return 'unknown';
    final parsed = DateTime.tryParse(iso)?.toLocal();
    if (parsed == null) return iso;
    final hh = parsed.hour.toString().padLeft(2, '0');
    final mm = parsed.minute.toString().padLeft(2, '0');
    return '${parsed.day}/${parsed.month} $hh:$mm';
  }
}
