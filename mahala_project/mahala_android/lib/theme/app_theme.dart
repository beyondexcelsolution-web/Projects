import 'package:flutter/material.dart';

class AppColors {
  static const navy950 = Color(0xFF0A1C38);
  static const navy900 = Color(0xFF0F284E);
  static const navy800 = Color(0xFF16386B);
  static const navy700 = Color(0xFF1E4B8F);
  static const navy600 = Color(0xFF2563C2);
  static const navy500 = Color(0xFF3B82F6);
  static const navy100 = Color(0xFFE4EDF8);
  static const navy50 = Color(0xFFF2F6FC);

  static const gold = Color(0xFFD97706);
  static const goldLight = Color(0xFFFBBF24);
  static const goldSoft = Color(0xFFFEF3C7);

  static const emerald = Color(0xFF059669);
  static const emeraldSoft = Color(0xFFD1FAE5);
  static const emeraldDark = Color(0xFF065F46);

  static const amber = Color(0xFFD97706);
  static const amberSoft = Color(0xFFFEF3C7);
  static const amberDark = Color(0xFF92400E);

  static const rose = Color(0xFFDC2626);
  static const roseSoft = Color(0xFFFEE2E2);
  static const roseDark = Color(0xFF991B1B);

  static const bg = Color(0xFFE8EEF6);
  static const card = Color(0xFFFFFFFF);
  static const border = Color(0xFFD2DDEC);
  static const borderSoft = Color(0xFFE3EBF5);
  static const tx = Color(0xFF0F223D);
  static const tx2 = Color(0xFF334B6B);
  static const mut = Color(0xFF5C7291);
}

class AppTheme {
  static ThemeData get light {
    final base = ThemeData(
      useMaterial3: true,
      brightness: Brightness.light,
      colorScheme: const ColorScheme.light(
        primary: AppColors.navy800,
        onPrimary: Colors.white,
        secondary: AppColors.navy600,
        onSecondary: Colors.white,
        surface: AppColors.card,
        onSurface: AppColors.tx,
        error: AppColors.rose,
        onError: Colors.white,
      ),
      scaffoldBackgroundColor: AppColors.bg,
    );

    return base.copyWith(
      appBarTheme: const AppBarTheme(
        backgroundColor: AppColors.navy900,
        foregroundColor: Colors.white,
        elevation: 2,
        centerTitle: false,
        titleTextStyle: TextStyle(
          color: Colors.white,
          fontSize: 18,
          fontWeight: FontWeight.w700,
          letterSpacing: 0.2,
        ),
      ),
      cardTheme: CardTheme(
        color: AppColors.card,
        elevation: 2,
        shadowColor: AppColors.navy900.withOpacity(0.10),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: AppColors.border, width: 1),
        ),
        margin: EdgeInsets.zero,
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: AppColors.navy800,
          foregroundColor: Colors.white,
          elevation: 2,
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: AppColors.navy800,
          backgroundColor: Colors.white,
          side: const BorderSide(color: AppColors.border, width: 1.3),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          textStyle: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: Colors.white,
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
        labelStyle: const TextStyle(color: AppColors.tx2, fontWeight: FontWeight.w600, fontSize: 13.5),
        hintStyle: const TextStyle(color: Color(0xFF8AA0BD), fontSize: 13.5),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: const BorderSide(color: AppColors.border, width: 1.4),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: const BorderSide(color: AppColors.border, width: 1.4),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: const BorderSide(color: AppColors.navy600, width: 2),
        ),
      ),
      dividerTheme: const DividerThemeData(color: AppColors.borderSoft, thickness: 1),
      floatingActionButtonTheme: const FloatingActionButtonThemeData(
        backgroundColor: AppColors.emerald,
        foregroundColor: Colors.white,
        elevation: 4,
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: Colors.white,
        indicatorColor: AppColors.navy100,
        elevation: 8,
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return TextStyle(
            fontSize: 11.5,
            fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
            color: selected ? AppColors.navy900 : AppColors.mut,
          );
        }),
        iconTheme: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return IconThemeData(
            color: selected ? AppColors.navy800 : AppColors.mut,
            size: 23,
          );
        }),
      ),
    );
  }
}
