import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../models/snapshot_models.dart';

class SnapshotRepository {
  static const String defaultSnapshotUrl =
      'https://raw.githubusercontent.com/02Dhruvshah/Game-Searcher/main/public/prices.json';

  static const String _keySnapshotJson = 'discvault_snapshot_json';
  static const String _keySnapshotUrl = 'discvault_snapshot_url';
  static const String _keyGeminiApiKey = 'discvault_gemini_api_key';

  Future<String> getSnapshotUrl() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_keySnapshotUrl)?.trim();
    return (saved != null && saved.isNotEmpty) ? saved : defaultSnapshotUrl;
  }

  Future<void> setSnapshotUrl(String url) async {
    final prefs = await SharedPreferences.getInstance();
    final clean = url.trim();
    await prefs.setString(
      _keySnapshotUrl,
      clean.isEmpty ? defaultSnapshotUrl : clean,
    );
  }

  Future<String> getGeminiApiKey() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_keyGeminiApiKey)?.trim() ?? '';
  }

  Future<void> setGeminiApiKey(String key) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_keyGeminiApiKey, key.trim());
  }

  Future<PriceSnapshot?> loadCached() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_keySnapshotJson);
    if (raw == null || raw.isEmpty) return null;
    try {
      return PriceSnapshot.fromRawJson(raw);
    } catch (_) {
      return null;
    }
  }

  Future<PriceSnapshot> syncNow({String? overrideUrl}) async {
    final targetUrl =
        (overrideUrl != null && overrideUrl.trim().isNotEmpty)
            ? overrideUrl.trim()
            : await getSnapshotUrl();
    final uri = Uri.parse(targetUrl);
    final bustedUri = uri.replace(
      queryParameters: {
        ...uri.queryParameters,
        't': DateTime.now().millisecondsSinceEpoch.toString(),
      },
    );

    final response = await http
        .get(bustedUri, headers: const {'Accept': 'application/json'})
        .timeout(const Duration(seconds: 20));

    if (response.statusCode != 200) {
      throw Exception('Sync failed: HTTP ${response.statusCode}');
    }

    final snapshot = PriceSnapshot.fromRawJson(response.body);
    if (snapshot.games.isEmpty) {
      throw Exception('Snapshot contained 0 games');
    }

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_keySnapshotJson, response.body);
    if (overrideUrl != null && overrideUrl.trim().isNotEmpty) {
      await prefs.setString(_keySnapshotUrl, targetUrl);
    }
    return snapshot;
  }
}
