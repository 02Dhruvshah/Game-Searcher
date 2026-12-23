import 'package:string_similarity/string_similarity.dart';

import '../models/snapshot_models.dart';

class TitleMatcher {
  static const Map<String, String> _romanToArabic = {
    'i': '1',
    'ii': '2',
    'iii': '3',
    'iv': '4',
    'v': '5',
    'vi': '6',
    'vii': '7',
    'viii': '8',
    'ix': '9',
    'x': '10',
    'xv': '15',
  };

  static const Map<String, String> _accentMap = {
    'á': 'a',
    'à': 'a',
    'â': 'a',
    'ä': 'a',
    'é': 'e',
    'è': 'e',
    'ê': 'e',
    'ë': 'e',
    'í': 'i',
    'ì': 'i',
    'î': 'i',
    'ï': 'i',
    'ó': 'o',
    'ò': 'o',
    'ô': 'o',
    'ö': 'o',
    'ú': 'u',
    'ù': 'u',
    'û': 'u',
    'ü': 'u',
    'ñ': 'n',
    'ç': 'c',
  };

  static const Set<String> _platformAndBoilerplateTokens = {
    'ps4',
    'ps5',
    'ps',
    'playstation',
    'sony',
    'interactive',
    'entertainment',
    'disc',
    'disk',
    'cd',
    'blu',
    'ray',
    'game',
    'games',
    'only',
    'on',
    'for',
    'pal',
    'ntsc',
    'usa',
    'eur',
    'eu',
    'uk',
    'in',
    'sg',
    'pegi',
    'esrb',
    'rated',
    'mature',
    'rs',
    'inr',
    'sgd',
    'gbp',
    'hits',
    'standard',
    'brand',
    'new',
    'sealed',
    'used',
    'pre',
    'owned',
    'preowned',
  };

  static const Set<String> _editionTokens = {
    'remastered',
    'remake',
    'complete',
    'edition',
    'definitive',
    'directors',
    'director',
    'cut',
    'goty',
    'year',
    'celebration',
    'special',
    'deluxe',
    'ultimate',
    'hd',
    'launch',
    'day',
    'one',
    'steelbook',
    'package',
    'collection',
    'trilogy',
  };

  static const Set<String> _stopWords = {
    'the',
    'a',
    'an',
    'of',
    'and',
    'in',
    'to',
    'with',
  };

  static String _foldAccents(String input) {
    final buf = StringBuffer();
    for (final rune in input.toLowerCase().runes) {
      final ch = String.fromCharCode(rune);
      buf.write(_accentMap[ch] ?? ch);
    }
    return buf.toString();
  }

  /// Normalize title for matching: fold accents, unify punctuation, strip platform/price noise,
  /// convert Roman numerals I/II/III/IV/V/X/XV, and optionally strip edition subtitles.
  static String normalizeTitle(String raw, {bool stripEditions = false}) {
    var s = _foldAccents(raw);
    // Remove PlayStation disc serial codes (CUSA-12345, PPSA01234, BLES12345)
    s = s.replaceAll(RegExp(r'\b(?:cusa|ppsa|bles|blus|bcus|bces)[-\s]?\d{4,6}\b'), ' ');
    // Strip prices like ₹1,199 or Rs. 950 or £15
    s = s.replaceAll(RegExp(r'(?:₹|rs\.?|£|s\$)\s*[\d,]+(?:\.\d+)?'), ' ');
    // Replace PlayStation 4 / 5 variations
    s = s.replaceAll(RegExp(r'\bplaystation\s*[1-5]\b'), ' ');
    s = s.replaceAll(RegExp(r'\bps\s*[1-5]\b'), ' ');
    s = s.replaceAll('&', ' and ');
    s = s.replaceAll(RegExp(r"['’`]+"), '');
    s = s.replaceAll(RegExp(r'[^a-z0-9\s]'), ' ');

    final tokens = s.split(RegExp(r'\s+')).where((t) => t.isNotEmpty).toList();
    final cleaned = <String>[];

    for (final tok in tokens) {
      final mapped = _romanToArabic[tok] ?? tok;
      if (_platformAndBoilerplateTokens.contains(mapped)) continue;
      if (stripEditions && _editionTokens.contains(mapped)) continue;
      // Ignore pure barcode-length numbers (>= 4 digits) and PEGI age numbers
      if (RegExp(r'^\d{4,}$').hasMatch(mapped)) continue;
      if (const {'12', '16', '18'}.contains(mapped) && tokens.length <= 3) continue;
      cleaned.add(mapped);
    }

    return cleaned.join(' ');
  }

  static Set<String> _coreTokens(String normalized) {
    return normalized
        .split(' ')
        .where((t) => t.isNotEmpty && !_stopWords.contains(t))
        .toSet();
  }

  static Set<String> _numeralTokens(String normalized) {
    return normalized
        .split(' ')
        .where((t) => RegExp(r'^\d+$').hasMatch(t) && int.tryParse(t) != null && int.parse(t) <= 30)
        .toSet();
  }

  /// Score candidate OCR text against a target game title (0.0 .. 1.0).
  static double scoreMatch(String candidateRaw, String targetRaw) {
    final candStrict = normalizeTitle(candidateRaw, stripEditions: false);
    final targStrict = normalizeTitle(targetRaw, stripEditions: false);
    final candRelaxed = normalizeTitle(candidateRaw, stripEditions: true);
    final targRelaxed = normalizeTitle(targetRaw, stripEditions: true);

    if (candStrict.isEmpty && candRelaxed.isEmpty) return 0.0;
    if (targStrict.isEmpty && targRelaxed.isEmpty) return 0.0;

    if (candStrict == targStrict && candStrict.isNotEmpty) return 1.0;

    final strictScore = _pairScore(candStrict, targStrict, penalty: 0.0);
    final relaxedScore = (candRelaxed.isNotEmpty && targRelaxed.isNotEmpty)
        ? _pairScore(candRelaxed, targRelaxed, penalty: 0.06)
        : 0.0;

    return strictScore > relaxedScore ? strictScore : relaxedScore;
  }

  static double _pairScore(String cand, String targ, {required double penalty}) {
    if (cand.length < 3 || targ.length < 3) return 0.0;

    final candNums = _numeralTokens(cand);
    final targNums = _numeralTokens(targ);
    // Guard against sequels colliding ("Watch Dogs" vs "Watch Dogs 2", "RE 2" vs "RE 3")
    if (targNums.isNotEmpty || candNums.isNotEmpty) {
      if (candNums.isNotEmpty && targNums.isNotEmpty && candNums.intersection(targNums).isEmpty) {
        return 0.0;
      }
      if (candNums.isNotEmpty && targNums.isEmpty && candNums.any((n) => n != '1')) {
        return 0.0;
      }
      if (candNums.isEmpty && targNums.isNotEmpty && targNums.any((n) => n != '1')) {
        return 0.0;
      }
    }

    final dice = StringSimilarity.compareTwoStrings(cand, targ);
    final candTokens = _coreTokens(cand);
    final targTokens = _coreTokens(targ);

    if (candTokens.isEmpty || targTokens.isEmpty) return 0.0;

    final overlap = candTokens.intersection(targTokens).length;
    final recall = overlap / targTokens.length;
    final precision = overlap / candTokens.length;
    final tokenScore = (recall * 0.7) + (precision * 0.3);

    var combined = (dice * 0.55) + (tokenScore * 0.45) - penalty;
    if (cand == targ) {
      combined = 1.0 - penalty;
    } else if (recall == 1.0 && targTokens.length >= 2) {
      combined = combined < (0.86 - penalty) ? (0.86 - penalty) : combined;
    }

    return combined.clamp(0.0, 1.0);
  }

  /// Build clean candidate OCR query strings from raw extracted lines plus sliding 2-line joins.
  static List<String> buildCandidateQueries(List<String> rawLines) {
    final seen = <String>{};
    final out = <String>[];

    void addIfValid(String line) {
      final trimmed = line.trim();
      final norm = normalizeTitle(trimmed, stripEditions: false);
      if (norm.length < 3) return;
      if (RegExp(r'^\d+$').hasMatch(norm)) return;
      if (seen.add(trimmed)) out.add(trimmed);
    }

    for (var i = 0; i < rawLines.length; i++) {
      addIfValid(rawLines[i]);
      if (i + 1 < rawLines.length) {
        final merged = '${rawLines[i].trim()} ${rawLines[i + 1].trim()}'.trim();
        addIfValid(merged);
      }
    }
    return out;
  }

  /// Match OCR lines against cached wishlist games and already-purchased discs.
  static List<ScanMatch> matchLines({
    required List<String> rawLines,
    required PriceSnapshot snapshot,
    double threshold = 0.62,
  }) {
    final candidates = buildCandidateQueries(rawLines);
    final bestByUniqueKey = <String, ScanMatch>{};

    for (final line in candidates) {
      ScanMatch? bestForLine;

      for (final g in snapshot.games) {
        final s = scoreMatch(line, g.title);
        if (s >= threshold && (bestForLine == null || s > bestForLine.confidence)) {
          bestForLine = ScanMatch(
            kind: g.isRare ? ScanMatchKind.wishlistRare : ScanMatchKind.wishlistNeeded,
            sourceLine: line,
            confidence: s,
            wishlistGame: g,
          );
        }
      }

      for (final p in snapshot.purchased) {
        final s = scoreMatch(line, p.title);
        if (s >= threshold && (bestForLine == null || s > bestForLine.confidence)) {
          bestForLine = ScanMatch(
            kind: ScanMatchKind.alreadyOwned,
            sourceLine: line,
            confidence: s,
            purchasedGame: p,
          );
        }
      }

      if (bestForLine != null) {
        final existing = bestByUniqueKey[bestForLine.uniqueKey];
        if (existing == null || bestForLine.confidence > existing.confidence) {
          bestByUniqueKey[bestForLine.uniqueKey] = bestForLine;
        }
      }
    }

    final results = bestByUniqueKey.values.toList();
    results.sort((a, b) {
      final kindOrder = _kindPriority(a.kind).compareTo(_kindPriority(b.kind));
      if (kindOrder != 0) return kindOrder;
      return b.confidence.compareTo(a.confidence);
    });
    return results;
  }

  static int _kindPriority(ScanMatchKind kind) {
    return switch (kind) {
      ScanMatchKind.wishlistRare => 0,
      ScanMatchKind.wishlistNeeded => 1,
      ScanMatchKind.alreadyOwned => 2,
    };
  }
}
