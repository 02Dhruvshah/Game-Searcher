import 'package:material_ui/material_ui.dart';

class DiscVaultColors {
  static const Color bg = Color(0xFF080C14);
  static const Color surface = Color(0xFF111827);
  static const Color surfaceElevated = Color(0xFF172133);
  static const Color border = Color(0xFF283650);
  static const Color borderStrong = Color(0xFF3D5278);

  static const Color psBlue = Color(0xFF0070D1);
  static const Color accent = Color(0xFF38BDF8);
  static const Color good = Color(0xFF34D399);
  static const Color warn = Color(0xFFFBBF24);
  static const Color rare = Color(0xFFA855F7);
  static const Color rareBorder = Color(0xFFC084FC);
  static const Color bad = Color(0xFFF87171);

  static const Color text = Color(0xFFF0F4FC);
  static const Color textMuted = Color(0xFF9EB1CF);
}

ThemeData buildDiscVaultTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: DiscVaultColors.psBlue,
    brightness: Brightness.dark,
  ).copyWith(
    primary: DiscVaultColors.accent,
    onPrimary: const Color(0xFF061321),
    secondary: DiscVaultColors.psBlue,
    onSecondary: Colors.white,
    surface: DiscVaultColors.surface,
    onSurface: DiscVaultColors.text,
    surfaceContainerHighest: DiscVaultColors.surfaceElevated,
    outline: DiscVaultColors.borderStrong,
    error: DiscVaultColors.bad,
  );

  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    colorScheme: scheme,
    scaffoldBackgroundColor: DiscVaultColors.bg,
    appBarTheme: const AppBarTheme(
      backgroundColor: DiscVaultColors.bg,
      foregroundColor: DiscVaultColors.text,
      elevation: 0,
      centerTitle: false,
      surfaceTintColor: Colors.transparent,
    ),
    cardTheme: CardThemeData(
      color: DiscVaultColors.surface,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: DiscVaultColors.border),
      ),
      margin: EdgeInsets.zero,
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: DiscVaultColors.surface,
      hintStyle: const TextStyle(color: DiscVaultColors.textMuted),
      labelStyle: const TextStyle(color: DiscVaultColors.textMuted),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: DiscVaultColors.borderStrong),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: DiscVaultColors.borderStrong),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: DiscVaultColors.accent, width: 1.5),
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: DiscVaultColors.surface,
      indicatorColor: DiscVaultColors.psBlue.withValues(alpha: 0.35),
      surfaceTintColor: Colors.transparent,
      labelTextStyle: WidgetStateProperty.resolveWith((states) {
        final selected = states.contains(WidgetState.selected);
        return TextStyle(
          fontSize: 12,
          fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
          color: selected ? DiscVaultColors.accent : DiscVaultColors.textMuted,
        );
      }),
    ),
    dividerTheme: const DividerThemeData(
      color: DiscVaultColors.border,
      thickness: 1,
    ),
  );
}
