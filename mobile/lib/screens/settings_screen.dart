import 'package:material_ui/material_ui.dart';

import '../models/snapshot_models.dart';
import '../services/snapshot_repository.dart';
import '../theme/discvault_theme.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({
    super.key,
    required this.snapshot,
    required this.snapshotUrl,
    required this.geminiApiKey,
    required this.overrideCount,
    required this.isSyncing,
    required this.onSyncNow,
    required this.onSaveSnapshotUrl,
    required this.onResetOverrides,
    required this.onSaveGeminiKey,
  });

  final PriceSnapshot? snapshot;
  final String snapshotUrl;
  final String geminiApiKey;
  final int overrideCount;
  final bool isSyncing;
  final Future<void> Function(String url) onSyncNow;
  final Future<void> Function(String url) onSaveSnapshotUrl;
  final Future<void> Function() onResetOverrides;
  final Future<void> Function(String key) onSaveGeminiKey;

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  late final TextEditingController _urlCtrl;
  late final TextEditingController _keyCtrl;
  bool _obscureKey = true;

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(text: widget.snapshotUrl);
    _keyCtrl = TextEditingController(text: widget.geminiApiKey);
  }

  @override
  void didUpdateWidget(covariant SettingsScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.snapshotUrl != widget.snapshotUrl &&
        _urlCtrl.text.trim() != widget.snapshotUrl) {
      _urlCtrl.text = widget.snapshotUrl;
    }
    if (oldWidget.geminiApiKey != widget.geminiApiKey &&
        _keyCtrl.text.trim() != widget.geminiApiKey) {
      _keyCtrl.text = widget.geminiApiKey;
    }
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    _keyCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final snap = widget.snapshot;

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Row(
                  children: [
                    Icon(
                      Icons.sync_outlined,
                      size: 20,
                      color: DiscVaultColors.accent,
                    ),
                    SizedBox(width: 8),
                    Text(
                      'Repo Snapshot Sync (Dhruv)',
                      style: TextStyle(fontSize: 15.5, fontWeight: FontWeight.w800),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Text(
                  snap == null
                      ? 'Not synced yet — tap Sync Now below.'
                      : 'Last Updated: ${_formatTimestamp(snap.updatedAt)}',
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                    color: snap != null
                        ? DiscVaultColors.good
                        : DiscVaultColors.warn,
                  ),
                ),
                if (snap != null) ...[
                  const SizedBox(height: 4),
                  Text(
                    '${snap.games.length} tracked discs · ${snap.purchased.length} owned discs · GBP=₹${snap.fxRates['GBP']?.toStringAsFixed(1) ?? '?'} · SGD=₹${snap.fxRates['SGD']?.toStringAsFixed(1) ?? '?'}',
                    style: const TextStyle(
                      fontSize: 12.5,
                      color: DiscVaultColors.textMuted,
                    ),
                  ),
                ],
                const SizedBox(height: 14),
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
                const SizedBox(height: 12),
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
                                child: CircularProgressIndicator(strokeWidth: 2),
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
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Row(
                  children: [
                    Icon(
                      Icons.bookmark_outline_rounded,
                      size: 20,
                      color: DiscVaultColors.accent,
                    ),
                    SizedBox(width: 8),
                    Text(
                      'Local Wishlist Toggles',
                      style: TextStyle(fontSize: 15.5, fontWeight: FontWeight.w800),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  widget.overrideCount == 0
                      ? 'Synced identically with repo wishlist.json defaults.'
                      : '${widget.overrideCount} temporary wishlist toggle(s) stored on device (auto-cleared when a newer repo snapshot publishes).',
                  style: const TextStyle(
                    fontSize: 12.5,
                    color: DiscVaultColors.textMuted,
                    height: 1.4,
                  ),
                ),
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: widget.overrideCount == 0
                      ? null
                      : () => widget.onResetOverrides(),
                  icon: const Icon(Icons.restart_alt_rounded, size: 18),
                  label: const Text('Reset Overrides to Repo Snapshot'),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Row(
                  children: [
                    Icon(
                      Icons.auto_awesome_outlined,
                      size: 20,
                      color: DiscVaultColors.accent,
                    ),
                    SizedBox(width: 8),
                    Text(
                      'AI Vision Scanner (Optional)',
                      style: TextStyle(fontSize: 15.5, fontWeight: FontWeight.w800),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                const Text(
                  'Stored locally on your phone for Gemini 3.5 Flash-Lite fallback when scanning stylized logos (e.g. Bloodborne, Fallout 4).',
                  style: TextStyle(
                    fontSize: 12.5,
                    color: DiscVaultColors.textMuted,
                    height: 1.4,
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _keyCtrl,
                  obscureText: _obscureKey,
                  autocorrect: false,
                  enableSuggestions: false,
                  decoration: InputDecoration(
                    labelText: 'Gemini API Key',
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
                const SizedBox(height: 12),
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
