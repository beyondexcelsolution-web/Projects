import 'dart:math';
import 'package:flutter/material.dart';

class AppColors {
  static const bg = Color(0xFFF8FAFC);
  static const card = Color(0xFFFFFFFF);
  static const border = Color(0xFFCBD5E1);
  static const textDark = Color(0xFF0F172A);
  static const textMuted = Color(0xFF475569);
  static const primaryBlue = Color(0xFF2563EB);
  static const navy = Color(0xFF1E3A8A);
  static const indigo = Color(0xFF4F46E5);
  static const emerald = Color(0xFF059669);
  static const amber = Color(0xFFD97706);
  static const purple = Color(0xFF7C3AED);
  static const gridHeader = Color(0xFFE2E8F0);
  static const gridBorder = Color(0xFF94A3B8);
}

class SellingBreakdownDonut extends StatelessWidget {
  final double rawMaterialPct;
  final double conversionPct;
  final double profitPct;
  final double sellingPrice;
  final double size;

  const SellingBreakdownDonut({
    super.key,
    required this.rawMaterialPct,
    required this.conversionPct,
    required this.profitPct,
    required this.sellingPrice,
    this.size = 190,
  });

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: size,
      height: size,
      child: CustomPaint(
        painter: _DonutPainter(
          rawMaterialPct: max(0, rawMaterialPct),
          conversionPct: max(0, conversionPct),
          profitPct: max(0, profitPct),
        ),
        child: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text(
                'SELLING PRICE',
                style: TextStyle(
                  fontSize: 10,
                  fontWeight: FontWeight.w800,
                  color: AppColors.textMuted,
                  letterSpacing: 0.6,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                '₹${sellingPrice.toStringAsFixed(3)}',
                style: const TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.w900,
                  color: AppColors.textDark,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _DonutPainter extends CustomPainter {
  final double rawMaterialPct;
  final double conversionPct;
  final double profitPct;

  _DonutPainter({
    required this.rawMaterialPct,
    required this.conversionPct,
    required this.profitPct,
  });

  @override
  void paint(Canvas canvas, Size size) {
    final total = rawMaterialPct + conversionPct + profitPct;
    final stroke = size.width * 0.145;
    final rect = Rect.fromCircle(
      center: Offset(size.width / 2, size.height / 2),
      radius: (size.width - stroke) / 2,
    );

    final bgPaint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..color = const Color(0xFFE2E8F0);
    canvas.drawArc(rect, 0, 2 * pi, false, bgPaint);

    if (total <= 0) return;

    final slices = [
      (rawMaterialPct / total, const Color(0xFF2563EB)),
      (conversionPct / total, const Color(0xFFF59E0B)),
      (profitPct / total, const Color(0xFF10B981)),
    ];

    var startAngle = -pi / 2;
    for (final (fraction, color) in slices) {
      if (fraction <= 0) continue;
      final sweep = fraction * 2 * pi;
      final p = Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = stroke
        ..strokeCap = StrokeCap.butt
        ..color = color;
      canvas.drawArc(rect, startAngle, sweep - 0.025, false, p);
      startAngle += sweep;
    }
  }

  @override
  bool shouldRepaint(covariant _DonutPainter old) =>
      old.rawMaterialPct != rawMaterialPct || old.conversionPct != conversionPct || old.profitPct != profitPct;
}

Widget sectionCard({required Widget child, EdgeInsets? padding, Color? color, Color? borderColor}) {
  return Container(
    width: double.infinity,
    padding: padding ?? const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: color ?? AppColors.card,
      borderRadius: BorderRadius.circular(18),
      border: Border.all(color: borderColor ?? AppColors.border, width: 1),
      boxShadow: const [
        BoxShadow(color: Color(0x0D000000), blurRadius: 4, offset: Offset(0, 1)),
      ],
    ),
    child: child,
  );
}
