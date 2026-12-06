import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

class AppColors {
  // Bright, colorful, cheerful daylight salon palette (Zero black/dark theme)
  static const Color background = Color(0xFFFBF9FF);
  static const Color surface = Color(0xFFFFFFFF);
  static const Color surfaceSoft = Color(0xFFF4EEFF);

  static const Color primary = Color(0xFF7C3AED); // Royal Violet
  static const Color primaryLight = Color(0xFFEDE9FE);
  static const Color accentPink = Color(0xFFEC4899); // Rose Magenta
  static const Color accentPinkSoft = Color(0xFFFCE7F3);

  static const Color emerald = Color(0xFF10B981); // Paid / Cash / WhatsApp
  static const Color emeraldSoft = Color(0xFFD1FAE5);
  static const Color whatsapp = Color(0xFF16A34A);

  static const Color sky = Color(0xFF0EA5E9); // UPI / Analytics
  static const Color skySoft = Color(0xFFE0F2FE);

  static const Color amber = Color(0xFFF59E0B); // Reminders / Low Stock
  static const Color amberSoft = Color(0xFFFEF3C7);

  static const Color coral = Color(0xFFF97316); // Offers
  static const Color coralSoft = Color(0xFFFFEDD5);

  static const Color rose = Color(0xFFF43F5E);
  static const Color roseSoft = Color(0xFFFFE4E6);

  static const Color textDark = Color(0xFF1E1B4B); // Deep Indigo-Ink (not harsh black)
  static const Color textMuted = Color(0xFF6B7280);
  static const Color border = Color(0xFFE9E4F5);

  static const LinearGradient heroGradient = LinearGradient(
    colors: [Color(0xFF7C3AED), Color(0xFFEC4899)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const LinearGradient skyVioletGradient = LinearGradient(
    colors: [Color(0xFF0EA5E9), Color(0xFF7C3AED)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const LinearGradient mintGradient = LinearGradient(
    colors: [Color(0xFF10B981), Color(0xFF059669)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const LinearGradient warmOfferGradient = LinearGradient(
    colors: [Color(0xFFF97316), Color(0xFFEC4899)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static Color categoryColor(String category) {
    switch (category.toLowerCase()) {
      case 'hair':
        return primary;
      case 'spa':
        return emerald;
      case 'facial':
        return accentPink;
      case 'nails':
        return coral;
      case 'grooming':
        return sky;
      case 'makeup':
        return const Color(0xFFA855F7);
      default:
        return primary;
    }
  }

  static Color categorySoftColor(String category) {
    switch (category.toLowerCase()) {
      case 'hair':
        return primaryLight;
      case 'spa':
        return emeraldSoft;
      case 'facial':
        return accentPinkSoft;
      case 'nails':
        return coralSoft;
      case 'grooming':
        return skySoft;
      case 'makeup':
        return const Color(0xFFF3E8FF);
      default:
        return surfaceSoft;
    }
  }
}

ThemeData buildSalonTheme() {
  final base = ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    colorScheme: ColorScheme.fromSeed(
      seedColor: AppColors.primary,
      primary: AppColors.primary,
      secondary: AppColors.accentPink,
      surface: AppColors.surface,
      brightness: Brightness.light,
    ),
    scaffoldBackgroundColor: AppColors.background,
  );

  return base.copyWith(
    appBarTheme: const AppBarTheme(
      backgroundColor: AppColors.background,
      foregroundColor: AppColors.textDark,
      elevation: 0,
      centerTitle: false,
      titleTextStyle: TextStyle(
        color: AppColors.textDark,
        fontSize: 20,
        fontWeight: FontWeight.w800,
        letterSpacing: -0.3,
      ),
    ),
    cardTheme: CardTheme(
      color: AppColors.surface,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: const BorderSide(color: AppColors.border, width: 1),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: AppColors.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: AppColors.border),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: AppColors.primary, width: 1.8),
      ),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: AppColors.primary,
        foregroundColor: Colors.white,
        elevation: 0,
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        textStyle: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15),
      ),
    ),
  );
}

String formatRupee(num amount) {
  final fmt = NumberFormat('#,##,##0', 'en_IN');
  return '₹${fmt.format(amount.round())}';
}

String maskPhoneNumber(String phone) {
  final digits = phone.replaceAll(RegExp(r'\D'), '');
  if (digits.length <= 4) return '****';
  return '${'*' * (digits.length - 4)}${digits.substring(digits.length - 4)}';
}
