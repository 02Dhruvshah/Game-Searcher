import 'dart:convert';
import 'dart:io';

import 'package:google_mlkit_text_recognition/google_mlkit_text_recognition.dart';
import 'package:http/http.dart' as http;

class OcrExtractionResult {
  const OcrExtractionResult({
    required this.lines,
    required this.usedVisionAi,
  });

  final List<String> lines;
  final bool usedVisionAi;
}

class OcrService {
  OcrService()
      : _textRecognizer = TextRecognizer(script: TextRecognitionScript.latin);

  final TextRecognizer _textRecognizer;

  static const String _geminiModel = 'gemini-3.5-flash-lite';
  static const String _geminiEndpoint =
      'https://generativelanguage.googleapis.com/v1beta/interactions';

  Future<OcrExtractionResult> extractWithMlKit(List<String> imagePaths) async {
    final extracted = <String>[];
    for (final path in imagePaths) {
      final inputImage = InputImage.fromFilePath(path);
      final recognized = await _textRecognizer.processImage(inputImage);
      for (final block in recognized.blocks) {
        final blockJoined = block.lines
            .map((l) => l.text.trim())
            .where((t) => t.isNotEmpty)
            .join(' ');
        for (final line in block.lines) {
          final txt = line.text.trim();
          if (txt.isNotEmpty) extracted.add(txt);
        }
        if (block.lines.length > 1 && blockJoined.isNotEmpty) {
          extracted.add(blockJoined);
        }
      }
    }
    return OcrExtractionResult(lines: extracted, usedVisionAi: false);
  }

  Future<OcrExtractionResult> extractWithGeminiVision({
    required List<String> imagePaths,
    required String apiKey,
  }) async {
    final cleanKey = apiKey.trim();
    if (cleanKey.isEmpty) {
      throw Exception(
        'Gemini API Key missing. Add your key in Browse & Settings or switch to Offline OCR.',
      );
    }

    final inputParts = <Map<String, dynamic>>[
      const {
        'type': 'text',
        'text':
            'Inspect these photos of PS4/PS5 game cases, disc spines, or seller lists. '
            'Extract every video game title visible, normalizing stylized logo typography '
            '(e.g. Bloodborne, Fallout 4, God of War III) cleanly without prices, '
            'ratings, console labels, or store headers.',
      },
    ];

    for (final path in imagePaths) {
      final file = File(path);
      if (!await file.exists()) continue;
      final bytes = await file.readAsBytes();
      final lower = path.toLowerCase();
      final mimeType = lower.endsWith('.png') ? 'image/png' : 'image/jpeg';
      inputParts.add({
        'type': 'image',
        'data': base64Encode(bytes),
        'mime_type': mimeType,
      });
    }

    final body = {
      'model': _geminiModel,
      'input': inputParts,
      'response_format': {
        'type': 'text',
        'mime_type': 'application/json',
        'schema': {
          'type': 'object',
          'properties': {
            'titles': {
              'type': 'array',
              'items': {'type': 'string'},
            },
          },
          'required': ['titles'],
        },
      },
    };

    final response = await http
        .post(
          Uri.parse(_geminiEndpoint),
          headers: {
            'x-goog-api-key': cleanKey,
            'Content-Type': 'application/json',
            'Api-Revision': '2026-05-20',
          },
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 30));

    if (response.statusCode != 200) {
      throw Exception('Gemini API error HTTP ${response.statusCode}: ${response.body}');
    }

    final decoded = jsonDecode(response.body) as Map<String, dynamic>;
    final rawText = _extractInteractionText(decoded);
    final titles = _parseTitlesResponse(rawText);
    return OcrExtractionResult(lines: titles, usedVisionAi: true);
  }

  static String _extractInteractionText(Map<String, dynamic> interaction) {
    final steps = interaction['steps'];
    if (steps is List<dynamic>) {
      final buffer = StringBuffer();
      for (final step in steps.whereType<Map<String, dynamic>>()) {
        if (step['type'] != 'model_output') continue;
        final content = step['content'];
        if (content is List<dynamic>) {
          for (final item in content.whereType<Map<String, dynamic>>()) {
            if (item['type'] == 'text' && item['text'] is String) {
              buffer.write(item['text'] as String);
            }
          }
        }
      }
      final combined = buffer.toString().trim();
      if (combined.isNotEmpty) return combined;
    }
    final fallback = interaction['output_text'];
    return fallback is String ? fallback : '';
  }

  static List<String> _parseTitlesResponse(String text) {
    final cleaned = text
        .replaceAll(RegExp(r'^```json\s*', multiLine: true), '')
        .replaceAll(RegExp(r'^```\s*', multiLine: true), '')
        .trim();
    if (cleaned.isEmpty) return const [];
    try {
      final parsed = jsonDecode(cleaned);
      if (parsed is Map<String, dynamic> && parsed['titles'] is List<dynamic>) {
        return (parsed['titles'] as List<dynamic>)
            .map((e) => e.toString().trim())
            .where((t) => t.isNotEmpty)
            .toList();
      }
      if (parsed is List<dynamic>) {
        return parsed.map((e) => e.toString().trim()).where((t) => t.isNotEmpty).toList();
      }
    } catch (_) {
      return cleaned
          .split('\n')
          .map((l) => l.replaceFirst(RegExp(r'^[-*\d.)\s]+'), '').trim())
          .where((l) => l.isNotEmpty)
          .toList();
    }
    return const [];
  }

  Future<void> dispose() async {
    await _textRecognizer.close();
  }
}
