import 'package:material_ui/material_ui.dart';
import 'package:image_picker/image_picker.dart';

import 'models/snapshot_models.dart';
import 'screens/browse_settings_screen.dart';
import 'screens/cheat_sheet_screen.dart';
import 'screens/scan_screen.dart';
import 'services/ocr_service.dart';
import 'services/snapshot_repository.dart';
import 'services/title_matcher.dart';
import 'theme/discvault_theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const DiscVaultScannerApp());
}

class DiscVaultScannerApp extends StatelessWidget {
  const DiscVaultScannerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'DiscVault Scanner',
      debugShowCheckedModeBanner: false,
      theme: buildDiscVaultTheme(),
      home: const DiscVaultShell(),
    );
  }
}

class DiscVaultShell extends StatefulWidget {
  const DiscVaultShell({super.key});

  @override
  State<DiscVaultShell> createState() => _DiscVaultShellState();
}

class _DiscVaultShellState extends State<DiscVaultShell> {
  final SnapshotRepository _repo = SnapshotRepository();
  final OcrService _ocr = OcrService();
  final ImagePicker _picker = ImagePicker();

  int _tabIndex = 0;
  ScanMode _scanMode = ScanMode.offlineMlKit;
  PriceSnapshot? _snapshot;
  String _snapshotUrl = SnapshotRepository.defaultSnapshotUrl;
  String _geminiKey = '';

  bool _isSyncing = false;
  bool _isScanning = false;

  List<String> _imagePaths = const [];
  List<String> _rawLines = const [];
  List<ScanMatch> _matches = const [];
  bool _lastUsedVision = false;

  String _browseSeedQuery = '';
  int _browseSeedNonce = 0;

  @override
  void initState() {
    super.initState();
    _bootstrap();
  }

  @override
  void dispose() {
    _ocr.dispose();
    super.dispose();
  }

  Future<void> _bootstrap() async {
    final cached = await _repo.loadCached();
    final savedUrl = await _repo.getSnapshotUrl();
    final savedKey = await _repo.getGeminiApiKey();

    if (!mounted) return;
    setState(() {
      _snapshot = cached;
      _snapshotUrl = savedUrl;
      _geminiKey = savedKey;
    });

    if (cached == null) {
      await _syncSnapshot(silentIfOffline: true);
    }
  }

  Future<void> _syncSnapshot({
    String? overrideUrl,
    bool silentIfOffline = false,
  }) async {
    setState(() => _isSyncing = true);
    try {
      final fresh = await _repo.syncNow(overrideUrl: overrideUrl);
      if (!mounted) return;
      setState(() {
        _snapshot = fresh;
        if (overrideUrl != null && overrideUrl.trim().isNotEmpty) {
          _snapshotUrl = overrideUrl.trim();
        }
      });
      _showToast('Synced ${fresh.games.length} wishlist + ${fresh.purchased.length} owned discs');
    } catch (e) {
      if (!silentIfOffline && mounted) {
        _showToast('Sync failed: $e');
      }
    } finally {
      if (mounted) setState(() => _isSyncing = false);
    }
  }

  Future<void> _scanFromCamera() async {
    final XFile? photo = await _picker.pickImage(
      source: ImageSource.camera,
      imageQuality: 90,
      maxWidth: 2048,
    );
    if (photo == null) return;
    await _runOcrAndMatch([photo.path]);
  }

  Future<void> _scanFromGallery() async {
    final List<XFile> photos = await _picker.pickMultiImage(
      imageQuality: 90,
      maxWidth: 2048,
    );
    if (photos.isEmpty) return;
    await _runOcrAndMatch(photos.map((x) => x.path).toList());
  }

  Future<void> _runOcrAndMatch(List<String> paths) async {
    final snap = _snapshot;
    if (snap == null) {
      _showToast('Please sync prices.json once first.');
      return;
    }

    setState(() {
      _imagePaths = paths;
      _isScanning = true;
    });

    try {
      final extraction = _scanMode == ScanMode.geminiVision
          ? await _ocr.extractWithGeminiVision(
              imagePaths: paths,
              apiKey: _geminiKey,
            )
          : await _ocr.extractWithMlKit(paths);

      final matches = TitleMatcher.matchLines(
        rawLines: extraction.lines,
        snapshot: snap,
      );

      if (!mounted) return;
      setState(() {
        _rawLines = extraction.lines;
        _matches = matches;
        _lastUsedVision = extraction.usedVisionAi;
        _tabIndex = 1;
      });
    } catch (e) {
      if (mounted) {
        _showToast('Scan failed: $e');
      }
    } finally {
      if (mounted) setState(() => _isScanning = false);
    }
  }

  void _rematchEditedLines(List<String> editedLines) {
    final snap = _snapshot;
    if (snap == null) return;
    final matches = TitleMatcher.matchLines(
      rawLines: editedLines,
      snapshot: snap,
    );
    setState(() {
      _rawLines = editedLines;
      _matches = matches;
    });
  }

  void _jumpToBrowseSearch(String query) {
    setState(() {
      _browseSeedQuery = query;
      _browseSeedNonce++;
      _tabIndex = 2;
    });
  }

  void _showToast(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(msg)),
    );
  }

  @override
  Widget build(BuildContext context) {
    final screens = [
      ScanScreen(
        snapshot: _snapshot,
        isSyncing: _isSyncing,
        isScanning: _isScanning,
        scanMode: _scanMode,
        hasGeminiKey: _geminiKey.isNotEmpty,
        selectedImagePaths: _imagePaths,
        onScanModeChanged: (m) => setState(() => _scanMode = m),
        onScanCamera: _scanFromCamera,
        onPickGallery: _scanFromGallery,
        onSyncNow: () => _syncSnapshot(),
        onOpenSettings: () => setState(() => _tabIndex = 2),
      ),
      CheatSheetScreen(
        matches: _matches,
        rawLines: _rawLines,
        usedVisionAi: _lastUsedVision,
        onGoToScan: () => setState(() => _tabIndex = 0),
        onRematchLines: _rematchEditedLines,
        onSearchBrowse: _jumpToBrowseSearch,
      ),
      BrowseSettingsScreen(
        snapshot: _snapshot,
        snapshotUrl: _snapshotUrl,
        geminiApiKey: _geminiKey,
        isSyncing: _isSyncing,
        searchSeedQuery: _browseSeedQuery,
        searchSeedNonce: _browseSeedNonce,
        onSyncNow: (url) => _syncSnapshot(overrideUrl: url),
        onSaveSnapshotUrl: (url) async {
          await _repo.setSnapshotUrl(url);
          final resolved = await _repo.getSnapshotUrl();
          setState(() => _snapshotUrl = resolved);
          _showToast('Saved snapshot URL');
        },
        onSaveGeminiKey: (key) async {
          await _repo.setGeminiApiKey(key);
          setState(() => _geminiKey = key.trim());
          _showToast(key.trim().isEmpty ? 'Cleared Gemini API key' : 'Saved Gemini API key on device');
        },
      ),
    ];

    return Scaffold(
      appBar: AppBar(
        title: const Row(
          children: [
            _OpticalDiscIcon(),
            SizedBox(width: 10),
            Text(
              'DiscVault Scanner',
              style: TextStyle(fontWeight: FontWeight.w800, fontSize: 18),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Sync Snapshot',
            onPressed: _isSyncing ? null : () => _syncSnapshot(),
            icon: _isSyncing
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.sync_rounded),
          ),
        ],
      ),
      body: SafeArea(
        child: IndexedStack(
          index: _tabIndex,
          children: screens,
        ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (idx) => setState(() => _tabIndex = idx),
        destinations: [
          const NavigationDestination(
            icon: Icon(Icons.photo_camera_outlined),
            selectedIcon: Icon(Icons.photo_camera),
            label: 'Scan',
          ),
          NavigationDestination(
            icon: Badge(
              isLabelVisible: _matches.isNotEmpty,
              label: Text('${_matches.length}'),
              child: const Icon(Icons.receipt_long_outlined),
            ),
            selectedIcon: Badge(
              isLabelVisible: _matches.isNotEmpty,
              label: Text('${_matches.length}'),
              child: const Icon(Icons.receipt_long),
            ),
            label: 'Cheat Sheet',
          ),
          const NavigationDestination(
            icon: Icon(Icons.manage_search_outlined),
            selectedIcon: Icon(Icons.manage_search),
            label: 'Browse & Settings',
          ),
        ],
      ),
    );
  }
}

class _OpticalDiscIcon extends StatelessWidget {
  const _OpticalDiscIcon();

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 28,
      height: 28,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [DiscVaultColors.accent, DiscVaultColors.psBlue, Color(0xFF003791)],
        ),
        border: Border.all(color: const Color(0xFF93C5FD), width: 1.5),
      ),
      alignment: Alignment.center,
      child: Container(
        width: 9,
        height: 9,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          color: DiscVaultColors.bg,
          border: Border.all(color: const Color(0xFF60A5FA), width: 1),
        ),
      ),
    );
  }
}
