import 'dart:io';

import 'package:material_ui/material_ui.dart';

import '../models/snapshot_models.dart';
import '../theme/discvault_theme.dart';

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
    required this.onScanModeChanged,
    required this.onScanCamera,
    required this.onPickGallery,
    required this.onSyncNow,
    required this.onOpenSettings,
  });

  final PriceSnapshot? snapshot;
  final bool isSyncing;
  final bool isScanning;
  final ScanMode scanMode;
  final bool hasGeminiKey;
  final List<String> selectedImagePaths;
  final ValueChanged<ScanMode> onScanModeChanged;
  final VoidCallback onScanCamera;
  final VoidCallback onPickGallery;
  final VoidCallback onSyncNow;
  final VoidCallback onOpenSettings;

  @override
  Widget build(BuildContext context) {
    final hasSnapshot = snapshot != null;

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        _SyncStatusBanner(
          snapshot: snapshot,
          isSyncing: isSyncing,
          onSyncNow: onSyncNow,
        ),
        const SizedBox(height: 16),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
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
                const SizedBox(height: 10),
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
                          child: const Text('Open Settings'),
                        ),
                      ],
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),
        Row(
          children: [
            Expanded(
              child: FilledButton.icon(
                onPressed: (isScanning || !hasSnapshot) ? null : onScanCamera,
                style: FilledButton.styleFrom(
                  backgroundColor: DiscVaultColors.psBlue,
                  foregroundColor: Colors.white,
                  minimumSize: const Size(0, 56),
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
                  minimumSize: const Size(0, 56),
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
            'Tap Sync Now above once to download prices.json so offline matching works inside shops.',
            style: TextStyle(fontSize: 12.5, color: DiscVaultColors.warn),
          ),
        ],
        if (isScanning) ...[
          const SizedBox(height: 20),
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
          const SizedBox(height: 20),
          Text(
            'Last Captured Photos (${selectedImagePaths.length})',
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w700,
              color: DiscVaultColors.textMuted,
            ),
          ),
          const SizedBox(height: 8),
          SizedBox(
            height: 108,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: selectedImagePaths.length,
              separatorBuilder: (ctx, idx) => const SizedBox(width: 10),
              itemBuilder: (context, idx) {
                return ClipRRect(
                  borderRadius: BorderRadius.circular(10),
                  child: Container(
                    width: 84,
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
        const SizedBox(height: 20),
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
                  '• You can pick multiple screenshots of a seller list from Gallery at once.\n'
                  '• Rare titles highlight in purple; already owned discs fade so you skip duplicates.',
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
