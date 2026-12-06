import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../models/salon_models.dart';
import '../theme/app_theme.dart';

class WeeklyRevenueBarChart extends StatefulWidget {
  final List<TrendPoint> points;
  const WeeklyRevenueBarChart({super.key, required this.points});

  @override
  State<WeeklyRevenueBarChart> createState() => _WeeklyRevenueBarChartState();
}

class _WeeklyRevenueBarChartState extends State<WeeklyRevenueBarChart> {
  int? _selectedIndex;

  @override
  Widget build(BuildContext context) {
    final maxRev = widget.points.fold<double>(1000, (m, p) => math.max(m, p.revenue));
    final selected = (_selectedIndex != null && _selectedIndex! < widget.points.length)
        ? widget.points[_selectedIndex!]
        : null;

    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: AppColors.border),
        boxShadow: [
          BoxShadow(
            color: AppColors.primary.withOpacity(0.06),
            blurRadius: 18,
            offset: const Offset(0, 8),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Text(
                '7-Day Revenue Pulse',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: AppColors.textDark),
              ),
              const Spacer(),
              if (selected != null)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: AppColors.primaryLight,
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    '${selected.label}: ${formatRupee(selected.revenue)} (${selected.bills} bills)',
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.primary),
                  ),
                )
              else
                const Text(
                  'Tap bar to inspect',
                  style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                ),
            ],
          ),
          const SizedBox(height: 18),
          SizedBox(
            height: 150,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: List.generate(widget.points.length, (i) {
                final p = widget.points[i];
                final ratio = (p.revenue / maxRev).clamp(0.06, 1.0);
                final isSelected = _selectedIndex == i || (_selectedIndex == null && i == widget.points.length - 1);
                return Expanded(
                  child: GestureDetector(
                    onTap: () => setState(() => _selectedIndex = i),
                    behavior: HitTestBehavior.opaque,
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        if (p.revenue > 0)
                          Text(
                            p.revenue >= 1000 ? '${(p.revenue / 1000).toStringAsFixed(1)}k' : '${p.revenue.round()}',
                            style: TextStyle(
                              fontSize: 10,
                              fontWeight: FontWeight.w700,
                              color: isSelected ? AppColors.primary : AppColors.textMuted,
                            ),
                          ),
                        const SizedBox(height: 4),
                        AnimatedContainer(
                          duration: const Duration(milliseconds: 260),
                          width: 24,
                          height: 100 * ratio,
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(10),
                            gradient: isSelected
                                ? AppColors.heroGradient
                                : LinearGradient(
                                    colors: [
                                      AppColors.primary.withOpacity(0.28),
                                      AppColors.accentPink.withOpacity(0.28),
                                    ],
                                    begin: Alignment.topCenter,
                                    end: Alignment.bottomCenter,
                                  ),
                          ),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          p.label,
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: isSelected ? FontWeight.w800 : FontWeight.w600,
                            color: isSelected ? AppColors.textDark : AppColors.textMuted,
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              }),
            ),
          ),
        ],
      ),
    );
  }
}

class PaymentSplitDonut extends StatelessWidget {
  final double cashTotal;
  final double upiTotal;

  const PaymentSplitDonut({super.key, required this.cashTotal, required this.upiTotal});

  @override
  Widget build(BuildContext context) {
    final total = cashTotal + upiTotal;
    final cashPct = total <= 0 ? 0.5 : (cashTotal / total);
    final upiPct = total <= 0 ? 0.5 : (upiTotal / total);

    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        children: [
          SizedBox(
            width: 96,
            height: 96,
            child: CustomPaint(
              painter: _DonutPainter(cashRatio: cashPct, upiRatio: upiPct),
              child: Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      '${(upiPct * 100).round()}%',
                      style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900, color: AppColors.sky),
                    ),
                    const Text('UPI', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.textMuted)),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(width: 18),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Cash vs UPI Collection',
                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: AppColors.textDark),
                ),
                const SizedBox(height: 10),
                _LegendRow(
                  color: AppColors.emerald,
                  label: 'Cash Received',
                  value: '${formatRupee(cashTotal)} (${(cashPct * 100).round()}%)',
                ),
                const SizedBox(height: 8),
                _LegendRow(
                  color: AppColors.sky,
                  label: 'UPI QR Paid',
                  value: '${formatRupee(upiTotal)} (${(upiPct * 100).round()}%)',
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _LegendRow extends StatelessWidget {
  final Color color;
  final String label;
  final String value;

  const _LegendRow({required this.color, required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Container(width: 12, height: 12, decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(4))),
        const SizedBox(width: 8),
        Expanded(
          child: Text(label, style: const TextStyle(fontSize: 12, color: AppColors.textMuted, fontWeight: FontWeight.w600)),
        ),
        Text(value, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.textDark)),
      ],
    );
  }
}

class _DonutPainter extends CustomPainter {
  final double cashRatio;
  final double upiRatio;

  _DonutPainter({required this.cashRatio, required this.upiRatio});

  @override
  void paint(Canvas canvas, Size size) {
    const stroke = 14.0;
    final rect = Offset(stroke / 2, stroke / 2) & Size(size.width - stroke, size.height - stroke);
    final cashPaint = Paint()
      ..color = AppColors.emerald
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.round;
    final upiPaint = Paint()
      ..color = AppColors.sky
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.round;

    const startAngle = -math.pi / 2;
    final upiSweep = (2 * math.pi) * upiRatio;
    final cashSweep = (2 * math.pi) * cashRatio;

    canvas.drawArc(rect, startAngle, upiSweep, false, upiPaint);
    canvas.drawArc(rect, startAngle + upiSweep, cashSweep, false, cashPaint);
  }

  @override
  bool shouldRepaint(covariant _DonutPainter oldDelegate) =>
      oldDelegate.cashRatio != cashRatio || oldDelegate.upiRatio != upiRatio;
}
