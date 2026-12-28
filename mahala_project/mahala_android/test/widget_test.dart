import 'package:flutter_test/flutter_test.dart';
import 'package:mahala_enterprises/db/database_helper.dart';
import 'package:mahala_enterprises/models/entities.dart';
import 'package:mahala_enterprises/screens/report_screen.dart';
import 'package:mahala_enterprises/services/trial_service.dart';
import 'package:mahala_enterprises/services/update_service.dart';

void main() {
  test('Primary List + Masters, Work Types & Item Units configured', () {
    expect(kMasters.keys.length, 6);
    expect(kMasters.containsKey('people'), true);
    expect(WorkTypes.all.length, 6);
    expect(kItemUnits.toSet().containsAll(['Qtl', 'Kg', 'Bags', 'Packet', 'Liter']), true);
    for (final m in kMasters.values) {
      expect(m.allCols.contains('remarks'), true, reason: '${m.key} must have remarks');
    }
  });

  test('Bidirectional Rate <-> Lumpsum auto-calculation & balance math', () {
    final r1 = DatabaseHelper.computeWorkMath(qty: 25, rate: 100, lumpsum: 0, paid: 2500);
    expect(r1.rate, 100);
    expect(r1.lumpsum, 2500);
    expect(r1.total, 2500);
    expect(r1.balance, 0);
    expect(r1.status, 'Paid');

    final r2 = DatabaseHelper.computeWorkMath(qty: 35, rate: 0, lumpsum: 1750, paid: 1750);
    expect(r2.rate, 50);
    expect(r2.lumpsum, 1750);
    expect(r2.total, 1750);
    expect(r2.balance, 0);
    expect(r2.status, 'Paid');

    final r3 = DatabaseHelper.computeWorkMath(qty: 70, rate: 350, lumpsum: 0, paid: 15000);
    expect(r3.lumpsum, 24500);
    expect(r3.total, 24500);
    expect(r3.balance, 9500);
    expect(r3.status, 'Partial');
  });

  test('UpdateManifest parses pushed changes JSON cleanly', () {
    final m = UpdateManifest.fromJson({
      'version_name': '3.0.0',
      'version_code': 4,
      'released_at': '2026-12-28',
      'apk_url': 'https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/mahala_project/app_updates/Mahala_Enterprises_Latest.apk',
      'changes': ['Primary List added', 'Worker Advances added'],
    });
    expect(m.versionName, '3.0.0');
    expect(m.versionCode, 4);
    expect(m.changes.length, 2);
  });

  test('Report column checklist filters headers, rows & totals cleanly', () {
    const rep = ReportResult(
      title: 'Team Report',
      heads: ['Date', 'Farmer', 'Item', 'Qty', 'Total'],
      rows: [
        ['2026-12-05', 'Ram', 'Kuti', 25, 2500],
      ],
      sums: ['Total', '', '', 25, 2500],
    );
    final filtered = filterReportByColumns(rep, [0, 2, 4]);
    expect(filtered.heads, ['Date', 'Item', 'Total']);
    expect(filtered.rows.first, ['2026-12-05', 'Kuti', 2500]);
    expect(filtered.sums, ['Total', '', 2500]);
  });

  test('15-day demo trial signing, countdown, expiry & anti-rollback', () {
    const dayMs = 86400 * 1000;
    final t0 = DateTime(2026, 12, 4, 10, 0).millisecondsSinceEpoch;

    final tok = TrialService.signPayload(t0, t0);
    expect(TrialService.verifyToken(tok)?.s, t0);
    expect(TrialService.verifyToken('${tok}x'), isNull);

    final d1 = TrialService.evaluateRecords([], t0);
    expect(d1.expired, false);
    expect(d1.daysLeft, 15);

    final d16 = TrialService.evaluateRecords([(s: t0, l: t0)], t0 + (15.05 * dayMs).round());
    expect(d16.expired, true);
    expect(d16.reason, 'expired');

    final last = t0 + (5 * dayMs);
    final rolled = TrialService.evaluateRecords([(s: t0, l: last)], last - (2 * 3600 * 1000));
    expect(rolled.expired, true);
    expect(rolled.reason, 'clock_tampered');
  });
}
