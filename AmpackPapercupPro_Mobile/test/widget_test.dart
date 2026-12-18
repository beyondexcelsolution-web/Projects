import 'package:flutter_test/flutter_test.dart';
import 'package:ampack_papercup_pro/services/app_updater_service.dart';
import 'package:ampack_papercup_pro/services/costing_engine.dart';

void main() {
  test('Half-paisa round-up and presets match Desktop Python engine', () {
    expect(CostingEngine.roundUpHalfPaisa(0.270), 0.270);
    expect(CostingEngine.roundUpHalfPaisa(0.271), 0.275);
    expect(CostingEngine.roundUpHalfPaisa(0.275), 0.275);
    expect(CostingEngine.roundUpHalfPaisa(0.276), 0.280);
    expect(CostingEngine.roundUpHalfPaisa(0.279), 0.280);
    expect(CostingEngine.roundUpHalfPaisa(0.280), 0.280);

    final presets = CostingEngine.buildAllowedPricePresets(0.309, 0.010, 0.050);
    expect(presets.take(4).toList(), [0.32, 0.325, 0.33, 0.335]);
  });

  test('Full cup metrics calculation matches Desktop Python engine', () {
    final m = CostingEngine.calculateMetrics(
      cup: {
        'id': 1,
        'name': '150 ML',
        'gsm': 175.0,
        'sample_pcs': 50,
        'sample_weight_kg': 0.080,
        'finished_cup_weight_gm': 2.050,
        'bottom_gross_weight_gm': 0.420,
        'bottom_rate_kg': 96.50,
        'production_per_day': 90000,
        'working_days_month': 25,
        'conversion_cost': 0.120,
        'min_margin_paise': 1,
        'max_margin_paise': 9,
      },
      paperRow: {
        'id': 1,
        'name': 'Spectra 175 GSM',
        'gsm': 175.0,
        'paper_rate_kg': 108.0,
        'gst_rate_kg': 10.0,
        'freight_rate_kg': 2.0,
      },
    );

    expect(m.perPieceWeightGm, 1.600);
    expect(m.totalLandedRateKg, 120.0);
    expect(m.blanksRequiredMonthKg, 3600.0);
    expect(m.monthlyBlankInvestment, 432000.0);
    expect(m.monthlyBottomRequiredKg, 945.0);
    expect(m.monthlyBottomInvestment, 91192.5);
    expect(m.baseCost, 0.312);
    expect(m.roundedBaseCost, 0.315);
    expect(m.rateTiers.length, 9);
  });

  test('GSM ascending sort orders 90 < 150 < 175 < 210 regardless of name', () {
    final sorted = CostingEngine.sortPapers([
      {'id': 1, 'name': 'Alpha 210 GSM', 'gsm': 210.0},
      {'id': 2, 'name': 'Zebra 90 GSM', 'gsm': 90.0},
      {'id': 3, 'name': 'Beta 175 GSM', 'gsm': 175.0},
      {'id': 4, 'name': 'Gamma 150 GSM', 'gsm': 150.0},
    ]);
    expect(sorted.map((e) => e['gsm']).toList(), [90.0, 150.0, 175.0, 210.0]);
  });

  test('Bottom gross weight arbitrary decimal formatting preserves exact digits without trailing zeros', () {
    expect(CostingEngine.formatCleanDecimal(0.000654), '0.000654');
    expect(CostingEngine.formatCleanDecimal(0.42), '0.42');
    expect(CostingEngine.formatCleanDecimal(0.0), '0');
  });

  test('Mobile app updater semantic version comparison works accurately', () {
    expect(AppUpdaterService.isNewerVersion('1.1.7', '1.1.6'), isTrue);
    expect(AppUpdaterService.isNewerVersion('ampack-v1.2.0', '1.1.6'), isTrue);
    expect(AppUpdaterService.isNewerVersion('1.1.6', '1.1.6'), isFalse);
    expect(AppUpdaterService.isNewerVersion('1.1.5', '1.1.6'), isFalse);
  });
}
