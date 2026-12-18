import 'dart:io';
import 'package:excel/excel.dart';
import 'package:intl/intl.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:share_plus/share_plus.dart';
import 'costing_engine.dart';
import 'db_helper.dart';

class ExportService {
  static Future<void> _shareFile(File file, String subject) async {
    await Share.shareXFiles([XFile(file.path)], subject: subject, text: subject);
  }

  static Future<File> _saveBytes(List<int> bytes, String filename) async {
    final dir = await getTemporaryDirectory();
    final file = File(p.join(dir.path, filename));
    await file.writeAsBytes(bytes, flush: true);
    return file;
  }

  // ----------------- SHARED TABLE EXCEL & PDF BUILDERS -----------------
  static Future<void> exportTableExcel({
    required String title,
    required String sheetName,
    required List<String> headers,
    required List<List<dynamic>> rows,
    required String filename,
  }) async {
    final excel = Excel.createExcel();
    final safeSheet = sheetName.length > 31 ? sheetName.substring(0, 31) : sheetName;
    final defaultSheet = excel.getDefaultSheet();
    if (defaultSheet != null && defaultSheet != safeSheet) {
      excel.rename(defaultSheet, safeSheet);
    }
    final sheet = excel[safeSheet];

    final hdrStyle = CellStyle(
      backgroundColorHex: ExcelColor.fromHexString('#1E3A8A'),
      fontColorHex: ExcelColor.fromHexString('#FFFFFF'),
      bold: true,
      horizontalAlign: HorizontalAlign.Center,
    );
    final titleStyle = CellStyle(
      fontColorHex: ExcelColor.fromHexString('#1E3A8A'),
      bold: true,
      fontSize: 13,
    );

    final titleCell = sheet.cell(CellIndex.indexByColumnRow(columnIndex: 0, rowIndex: 0));
    titleCell.value = TextCellValue(title);
    titleCell.cellStyle = titleStyle;

    final subCell = sheet.cell(CellIndex.indexByColumnRow(columnIndex: 0, rowIndex: 1));
    subCell.value = TextCellValue(
      'Generated on: ${DateFormat('dd-MMM-yyyy hh:mm a').format(DateTime.now())}  |  Total Records: ${rows.length}',
    );

    for (var c = 0; c < headers.length; c++) {
      final cell = sheet.cell(CellIndex.indexByColumnRow(columnIndex: c, rowIndex: 3));
      cell.value = TextCellValue(headers[c]);
      cell.cellStyle = hdrStyle;
    }

    for (var r = 0; r < rows.length; r++) {
      final rowVals = rows[r];
      for (var c = 0; c < rowVals.length; c++) {
        final cell = sheet.cell(CellIndex.indexByColumnRow(columnIndex: c, rowIndex: 4 + r));
        final v = rowVals[c];
        if (v is int) {
          cell.value = IntCellValue(v);
        } else if (v is double) {
          cell.value = DoubleCellValue(v);
        } else {
          cell.value = TextCellValue((v ?? '').toString());
        }
      }
    }

    final bytes = excel.save();
    if (bytes == null) return;
    final file = await _saveBytes(bytes, filename);
    await _shareFile(file, title);
  }

  static Future<void> exportTablePdf({
    required String title,
    required String subtitle,
    required List<String> headers,
    required List<List<String>> rows,
    required String filename,
    bool landscape = true,
  }) async {
    final doc = pw.Document();
    final pageFormat = landscape ? PdfPageFormat.a4.landscape : PdfPageFormat.a4;

    doc.addPage(
      pw.MultiPage(
        pageFormat: pageFormat,
        margin: const pw.EdgeInsets.all(20),
        build: (context) => [
          pw.Center(
            child: pw.Text(
              title,
              style: pw.TextStyle(fontSize: 15, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#1E3A8A')),
            ),
          ),
          pw.SizedBox(height: 3),
          pw.Center(
            child: pw.Text(
              '$subtitle  •  Generated: ${DateFormat('dd-MMM-yyyy hh:mm a').format(DateTime.now())}',
              style: pw.TextStyle(fontSize: 8.5, color: PdfColor.fromHex('#64748B')),
            ),
          ),
          pw.Divider(color: PdfColor.fromHex('#CBD5E1')),
          pw.SizedBox(height: 6),
          pw.TableHelper.fromTextArray(
            headers: headers,
            data: rows.isEmpty ? [List.filled(headers.length, '-')] : rows,
            headerStyle: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: PdfColors.white),
            headerDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#1E3A8A')),
            cellStyle: pw.TextStyle(fontSize: 7.5, color: PdfColor.fromHex('#1E293B')),
            cellPadding: const pw.EdgeInsets.symmetric(horizontal: 4, vertical: 4),
            border: pw.TableBorder.all(color: PdfColor.fromHex('#CBD5E1'), width: 0.5),
            oddRowDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#F8FAFC')),
          ),
        ],
      ),
    );

    final bytes = await doc.save();
    final file = await _saveBytes(bytes, filename);
    await _shareFile(file, title);
  }

  // ----------------- 1. COSTING DASHBOARD / SAVED COSTING EXPORTS -----------------
  static Future<void> exportCostingExcel(CupMetrics m) async {
    final excel = Excel.createExcel();
    final sName = '${m.name.replaceAll(RegExp(r'[^a-zA-Z0-9 ]'), '')} Costing'.trim();
    final sheetName = sName.length > 31 ? sName.substring(0, 31) : sName;
    final def = excel.getDefaultSheet();
    if (def != null && def != sheetName) excel.rename(def, sheetName);
    final ws = excel[sheetName];

    final hdrStyle = CellStyle(
      backgroundColorHex: ExcelColor.fromHexString('#1E3A8A'),
      fontColorHex: ExcelColor.fromHexString('#FFFFFF'),
      bold: true,
    );

    ws.cell(CellIndex.indexByColumnRow(columnIndex: 0, rowIndex: 0)).value = TextCellValue(
      'AMPACK PAPERCUP PRO — COSTING AUDIT — ${m.name.toUpperCase()} (${m.gsm.toInt()} GSM)',
    );

    final sec1Hdr = [
      'CUP SIZE',
      'PAPER MASTER',
      'GSM',
      'BLANK WT/PC (GM)',
      'PAPER CUP WT/PC (GM)',
      'BOTTOM GROSS WT (GM)',
      'DAILY PROD',
      'MONTHLY PROD',
    ];
    for (var i = 0; i < sec1Hdr.length; i++) {
      final c = ws.cell(CellIndex.indexByColumnRow(columnIndex: i, rowIndex: 2));
      c.value = TextCellValue(sec1Hdr[i]);
      c.cellStyle = hdrStyle;
    }
    final sec1Row = [
      m.name,
      m.paperName,
      m.gsm,
      m.perPieceWeightGm.toStringAsFixed(3),
      m.finishedCupWeightGm.toStringAsFixed(3),
      CostingEngine.formatCleanDecimal(m.bottomGrossWeightGm),
      CostingEngine.formatIndianInt(m.productionPerDay),
      CostingEngine.formatIndianInt(m.monthlyProduction),
    ];
    for (var i = 0; i < sec1Row.length; i++) {
      ws.cell(CellIndex.indexByColumnRow(columnIndex: i, rowIndex: 3)).value = TextCellValue(sec1Row[i].toString());
    }

    final sec2Hdr = [
      'PAPER RATE/KG',
      'GST/KG',
      'FREIGHT/KG',
      'LANDED/KG',
      'BLANK COST/CUP',
      'CONVERSION/CUP',
      'BASE COST (TO US)',
      'SELLING RATE',
      'MONTHLY PROFIT',
    ];
    for (var i = 0; i < sec2Hdr.length; i++) {
      final c = ws.cell(CellIndex.indexByColumnRow(columnIndex: i, rowIndex: 5));
      c.value = TextCellValue(sec2Hdr[i]);
      c.cellStyle = hdrStyle;
    }
    final sec2Row = [
      'Rs ${m.paperRateKg.toStringAsFixed(2)}',
      'Rs ${m.gstRateKg.toStringAsFixed(2)}',
      'Rs ${m.freightRateKg.toStringAsFixed(2)}',
      'Rs ${m.totalLandedRateKg.toStringAsFixed(2)}',
      'Rs ${m.blankCost.toStringAsFixed(3)}',
      'Rs ${m.conversionCost.toStringAsFixed(3)}',
      'Rs ${m.baseCost.toStringAsFixed(3)}',
      'Rs ${m.sellingRate.toStringAsFixed(3)}',
      'Rs ${CostingEngine.formatIndianNumber(m.monthlyProfit)}',
    ];
    for (var i = 0; i < sec2Row.length; i++) {
      ws.cell(CellIndex.indexByColumnRow(columnIndex: i, rowIndex: 6)).value = TextCellValue(sec2Row[i]);
    }

    final sec3Hdr = ['REQUIRED PROFIT / MACHINE', 'SELLING RATE', 'NET PROFIT MARGIN (%)', 'MONTHLY PROFIT', 'STATUS'];
    for (var i = 0; i < sec3Hdr.length; i++) {
      final c = ws.cell(CellIndex.indexByColumnRow(columnIndex: i, rowIndex: 8));
      c.value = TextCellValue(sec3Hdr[i]);
      c.cellStyle = hdrStyle;
    }
    for (var r = 0; r < m.rateTiers.length; r++) {
      final t = m.rateTiers[r];
      final vals = [
        '${t.paise}p - (Rs ${t.margin.toStringAsFixed(3)}/cup)',
        'Rs ${t.rate.toStringAsFixed(3)}',
        '${t.profitPct.toStringAsFixed(2)}%',
        'Rs ${CostingEngine.formatIndianNumber(t.monthlyProfit)}',
        t.isHidden ? 'Hidden' : 'Allowed',
      ];
      for (var c = 0; c < vals.length; c++) {
        ws.cell(CellIndex.indexByColumnRow(columnIndex: c, rowIndex: 9 + r)).value = TextCellValue(vals[c]);
      }
    }

    final bytes = excel.save();
    if (bytes == null) return;
    final cleanName = m.name.replaceAll(' ', '_');
    final file = await _saveBytes(bytes, 'Ampack_${cleanName}_Costing.xlsx');
    await _shareFile(file, 'Ampack Papercup Pro — ${m.name} Costing Excel');
  }

  static Future<void> exportCostingPdf(CupMetrics m) async {
    final doc = pw.Document();
    doc.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4,
        margin: const pw.EdgeInsets.all(22),
        build: (context) => [
          pw.Center(
            child: pw.Text(
              'AMPACK PAPERCUP PRO — COSTING & MARGIN AUDIT',
              style: pw.TextStyle(fontSize: 15, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#1E3A8A')),
            ),
          ),
          pw.SizedBox(height: 3),
          pw.Center(
            child: pw.Text(
              'Product: ${m.name}  •  Paper: ${m.paperName} (${m.gsm.toInt()} GSM)  •  Landed Paper: Rs ${m.totalLandedRateKg.toStringAsFixed(2)}/kg',
              style: pw.TextStyle(fontSize: 9, color: PdfColor.fromHex('#475569')),
            ),
          ),
          pw.Divider(color: PdfColor.fromHex('#CBD5E1')),
          pw.SizedBox(height: 6),
          pw.Text('1. Executive Base Costing Summary', style: pw.TextStyle(fontSize: 11, fontWeight: pw.FontWeight.bold)),
          pw.SizedBox(height: 4),
          pw.TableHelper.fromTextArray(
            data: [
              ['Blank Weight / Pcs', '${m.perPieceWeightGm.toStringAsFixed(3)} gm', 'Cup Weight / Pcs', '${m.finishedCupWeightGm.toStringAsFixed(3)} gm'],
              ['Bottom Gross Weight', '${CostingEngine.formatCleanDecimal(m.bottomGrossWeightGm)} gm', 'Monthly Output', '${CostingEngine.formatIndianInt(m.monthlyProduction)} pcs'],
              ['Monthly Blank Required', '${CostingEngine.formatIndianNumber(m.blanksRequiredMonthKg)} kg', 'Monthly Blank Inv.', 'Rs ${CostingEngine.formatIndianNumber(m.monthlyBlankInvestment)}'],
              ['Blank+GST+Freight/Cup', 'Rs ${m.blankCost.toStringAsFixed(3)}', 'Conversion Cost', 'Rs ${m.conversionCost.toStringAsFixed(3)}'],
              ['BASE COST (Cost to Us)', 'Rs ${m.baseCost.toStringAsFixed(3)}', 'Selected Selling Rate', 'Rs ${m.sellingRate.toStringAsFixed(3)}'],
            ],
            cellStyle: const pw.TextStyle(fontSize: 8.5),
            border: pw.TableBorder.all(color: PdfColor.fromHex('#CBD5E1'), width: 0.5),
            oddRowDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#F8FAFC')),
          ),
          pw.SizedBox(height: 10),
          pw.Text('2. Selling Price Percentage Breakdown', style: pw.TextStyle(fontSize: 11, fontWeight: pw.FontWeight.bold)),
          pw.SizedBox(height: 4),
          pw.TableHelper.fromTextArray(
            headers: ['Component', 'Amount / Cup', 'Share (%)'],
            data: [
              ['Raw Material (Paper Blank)', 'Rs ${m.blankCost.toStringAsFixed(3)}', '${m.rawMaterialPct}%'],
              ['Conversion Cost', 'Rs ${m.conversionCost.toStringAsFixed(3)}', '${m.conversionPct}%'],
              ['Net Profit Margin', 'Rs ${m.profitPerPiece.toStringAsFixed(3)}', '${m.profitPct}%'],
              ['SELLING PRICE', 'Rs ${m.sellingRate.toStringAsFixed(3)}', '100.0% (Monthly: Rs ${CostingEngine.formatIndianNumber(m.monthlyProfit)})'],
            ],
            headerDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#1E3A8A')),
            headerStyle: pw.TextStyle(color: PdfColors.white, fontSize: 8.5, fontWeight: pw.FontWeight.bold),
            cellStyle: const pw.TextStyle(fontSize: 8.5),
            border: pw.TableBorder.all(color: PdfColor.fromHex('#CBD5E1'), width: 0.5),
          ),
          pw.SizedBox(height: 10),
          pw.Text('3. Profit Margin Simulation Matrix', style: pw.TextStyle(fontSize: 11, fontWeight: pw.FontWeight.bold)),
          pw.SizedBox(height: 4),
          pw.TableHelper.fromTextArray(
            headers: ['Required Profit / Machine', 'Selling Price', 'Net Profit %', 'Monthly Profit', 'Status'],
            data: m.rateTiers
                .map((t) => [
                      '${t.paise}p - (Rs ${t.margin.toStringAsFixed(3)})',
                      'Rs ${t.rate.toStringAsFixed(3)}',
                      '${t.profitPct.toStringAsFixed(2)}%',
                      'Rs ${CostingEngine.formatIndianNumber(t.monthlyProfit)}',
                      t.isHidden ? 'Hidden' : 'Allowed',
                    ])
                .toList(),
            headerDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#0F172A')),
            headerStyle: pw.TextStyle(color: PdfColors.white, fontSize: 8, fontWeight: pw.FontWeight.bold),
            cellStyle: const pw.TextStyle(fontSize: 8),
            border: pw.TableBorder.all(color: PdfColor.fromHex('#CBD5E1'), width: 0.5),
          ),
        ],
      ),
    );
    final bytes = await doc.save();
    final cleanName = m.name.replaceAll(' ', '_');
    final file = await _saveBytes(bytes, 'Ampack_${cleanName}_Costing.pdf');
    await _shareFile(file, 'Ampack Papercup Pro — ${m.name} Costing PDF');
  }

  // ----------------- MASTER & REGISTER EXPORTS -----------------
  static Future<void> exportPapers({required bool asPdf}) async {
    final rows = await DbHelper.instance.getPapers();
    final headers = ['ID', 'Paper Stock Name', 'GSM', 'Basic Rate (Rs/kg)', 'GST (Rs/kg)', 'Freight (Rs/kg)', 'Total Landed (Rs/kg)'];
    final data = rows.map((r) {
      final b = (r['paper_rate_kg'] as num).toDouble();
      final g = (r['gst_rate_kg'] as num).toDouble();
      final f = (r['freight_rate_kg'] as num).toDouble();
      return [
        '#${r['id']}',
        r['name'].toString(),
        '${r['gsm']} GSM',
        'Rs ${b.toStringAsFixed(2)}',
        'Rs ${g.toStringAsFixed(2)}',
        'Rs ${f.toStringAsFixed(2)}',
        'Rs ${(b + g + f).toStringAsFixed(2)}',
      ];
    }).toList();
    if (asPdf) {
      await exportTablePdf(
        title: 'AMPACK PAPERCUP PRO — PAPER MASTER',
        subtitle: 'Total Paper Grades: ${data.length}',
        headers: headers,
        rows: data,
        filename: 'Ampack_Paper_Master.pdf',
        landscape: false,
      );
    } else {
      await exportTableExcel(
        title: 'AMPACK PAPERCUP PRO — PAPER MASTER',
        sheetName: 'Paper Master',
        headers: headers,
        rows: data,
        filename: 'Ampack_Paper_Master.xlsx',
      );
    }
  }

  static Future<void> exportCups({required bool asPdf}) async {
    final rows = await DbHelper.instance.getCups();
    final headers = ['ID', 'Cup Name', 'GSM', 'Linked Paper', 'Blank Wt/pc', 'Cup Wt/pc', 'Bottom Gross Wt', 'Bottom Rate', 'Conversion', 'Margin Range'];
    final data = rows.map((r) {
      final pcs = (r['sample_pcs'] as num?)?.toInt() ?? 50;
      final wtKg = (r['sample_weight_kg'] as num?)?.toDouble() ?? 0.088;
      final perPc = (wtKg / (pcs > 0 ? pcs : 50)) * 1000.0;
      final finWt = (r['finished_cup_weight_gm'] as num?)?.toDouble() ?? 1.85;
      final btmWt = (r['bottom_gross_weight_gm'] as num?)?.toDouble() ?? 0.0;
      final btmRt = (r['bottom_rate_kg'] as num?)?.toDouble() ?? 0.0;
      final conv = (r['conversion_cost'] as num?)?.toDouble() ?? 0.12;
      final minP = (r['min_margin_paise'] as num?)?.toInt() ?? 1;
      final maxP = (r['max_margin_paise'] as num?)?.toInt() ?? 9;
      return [
        '#${r['id']}',
        r['name'].toString(),
        '${r['gsm']} GSM',
        (r['paper_name'] ?? 'Not Linked').toString(),
        '${perPc.toStringAsFixed(3)} gm',
        '${finWt.toStringAsFixed(3)} gm',
        '${CostingEngine.formatCleanDecimal(btmWt)} gm',
        'Rs ${btmRt.toStringAsFixed(2)}/kg',
        'Rs ${conv.toStringAsFixed(3)}',
        '${minP}p - ${maxP}p',
      ];
    }).toList();

    if (asPdf) {
      await exportTablePdf(
        title: 'AMPACK PAPERCUP PRO — CUP MASTER',
        subtitle: 'Total Cup Profiles: ${data.length}',
        headers: headers,
        rows: data,
        filename: 'Ampack_Cup_Master.pdf',
      );
    } else {
      await exportTableExcel(
        title: 'AMPACK PAPERCUP PRO — CUP MASTER',
        sheetName: 'Cup Master',
        headers: headers,
        rows: data,
        filename: 'Ampack_Cup_Master.xlsx',
      );
    }
  }

  static Future<void> exportPolybags({required bool asPdf}) async {
    final rows = await DbHelper.instance.getPolybags();
    final headers = ['ID', 'Polybag Spec', 'Target Cup', 'Length (in)', 'Width (in)', 'Line Type', 'Packing Count'];
    final data = rows.map((r) {
      final pcs = (r['packing_qty'] as num?)?.toInt() ?? 50;
      final pkt = (r['packet_qty'] as num?)?.toInt() ?? 100;
      return [
        '#${r['id']}',
        r['name'].toString(),
        (r['cup_name'] ?? 'General').toString(),
        r['length'].toString(),
        r['width'].toString(),
        (r['line_type'] ?? 'Single Line').toString(),
        '$pcs X $pkt ( ${pcs * pkt} PCS )',
      ];
    }).toList();
    if (asPdf) {
      await exportTablePdf(
        title: 'AMPACK PAPERCUP PRO — POLYBAG MASTER',
        subtitle: 'Total Polybags: ${data.length}',
        headers: headers,
        rows: data,
        filename: 'Ampack_Polybag_Master.pdf',
        landscape: false,
      );
    } else {
      await exportTableExcel(
        title: 'AMPACK PAPERCUP PRO — POLYBAG MASTER',
        sheetName: 'Polybag Master',
        headers: headers,
        rows: data,
        filename: 'Ampack_Polybag_Master.xlsx',
      );
    }
  }

  static Future<void> exportCartons({required bool asPdf}) async {
    final rows = await DbHelper.instance.getCartons();
    final headers = ['ID', 'Carton Name', 'Target Cup', 'Size (LxBxH)', 'Volume', 'Box Capacity', 'Rate (Rs)', 'Notes'];
    final data = rows.map((r) {
      final l = (r['length'] as num).toDouble();
      final b = (r['breadth'] as num).toDouble();
      final h = (r['height'] as num).toDouble();
      final cap = (r['capacity_pieces'] as num?)?.toInt() ?? 4000;
      final pkt = (r['cups_per_packet'] as num?)?.toInt() ?? 50;
      final slv = (r['polybag_sleeves'] as num?)?.toInt() ?? (cap ~/ (pkt > 0 ? pkt : 50));
      final rate = (r['rate'] as num?)?.toDouble() ?? 25.0;
      return [
        '#${r['id']}',
        r['name'].toString(),
        (r['cup_name'] ?? 'General').toString(),
        '${l}x${b}x$h inch',
        '${(l * b * h).toStringAsFixed(1)} cu.in',
        '$slv X $pkt ( $cap PCS )',
        'Rs ${rate.toStringAsFixed(3)}',
        (r['extra_space_note'] ?? 'Standard').toString(),
      ];
    }).toList();
    if (asPdf) {
      await exportTablePdf(
        title: 'AMPACK PAPERCUP PRO — CARTON MASTER',
        subtitle: 'Total Cartons: ${data.length}',
        headers: headers,
        rows: data,
        filename: 'Ampack_Carton_Master.pdf',
      );
    } else {
      await exportTableExcel(
        title: 'AMPACK PAPERCUP PRO — CARTON MASTER',
        sheetName: 'Carton Master',
        headers: headers,
        rows: data,
        filename: 'Ampack_Carton_Master.xlsx',
      );
    }
  }

  static Future<void> exportSavedCostings({required bool asPdf}) async {
    final rows = await DbHelper.instance.getSavedCostings();
    final headers = ['ID', 'Saved Date', 'Cup Profile', 'Paper & GSM', 'Base Cost', 'Selling Rate', 'Margin/Cup', 'Profit %', 'Monthly Profit', 'Notes'];
    final data = rows.map((r) {
      return [
        '#${r['id']}',
        (r['saved_date'] ?? '').toString(),
        (r['cup_name'] ?? '').toString(),
        '${r['paper_name'] ?? ''} (${r['gsm']} GSM)',
        'Rs ${(r['base_cost'] as num).toDouble().toStringAsFixed(3)}',
        'Rs ${(r['selling_rate'] as num).toDouble().toStringAsFixed(3)}',
        'Rs ${(r['profit_per_piece'] as num).toDouble().toStringAsFixed(3)}',
        '${r['profit_pct']}%',
        'Rs ${CostingEngine.formatIndianNumber((r['monthly_profit'] as num).toDouble())}',
        (r['notes'] ?? '-').toString(),
      ];
    }).toList();
    if (asPdf) {
      await exportTablePdf(
        title: 'AMPACK PAPERCUP PRO — SAVED COSTINGS REGISTER',
        subtitle: 'Total Saved Records: ${data.length}',
        headers: headers,
        rows: data,
        filename: 'Ampack_Saved_Costings.pdf',
      );
    } else {
      await exportTableExcel(
        title: 'AMPACK PAPERCUP PRO — SAVED COSTINGS REGISTER',
        sheetName: 'Saved Costings',
        headers: headers,
        rows: data,
        filename: 'Ampack_Saved_Costings.xlsx',
      );
    }
  }

  static Future<void> exportPriceList({
    required bool asPdf,
    int? overrideMinP,
    int? overrideMaxP,
    int? overrideStepP,
  }) async {
    final cups = await DbHelper.instance.getCups();
    final items = <Map<String, dynamic>>[];
    for (final c in cups) {
      final m = await DbHelper.instance.getCupMetrics(c['id'] as int);
      if (m == null) continue;
      List<RateTier> tiers;
      int minP, maxP, stepP;
      if (overrideMinP != null && overrideMaxP != null) {
        minP = overrideMinP < 1 ? 1 : overrideMinP;
        maxP = overrideMaxP < minP ? minP : overrideMaxP;
        stepP = (overrideStepP ?? 1) < 1 ? 1 : (overrideStepP ?? 1);
        tiers = CostingEngine.buildRateTiers(
          baseCost: m.baseCost,
          monthlyProduction: m.monthlyProduction,
          minP: minP,
          maxP: maxP,
          stepP: stepP,
          minSellingMargin: CostingEngine.roundTo(minP * 0.010, 3),
        );
      } else {
        minP = m.minMarginPaise;
        maxP = m.maxMarginPaise;
        stepP = m.marginStepPaise;
        tiers = m.rateTiers;
      }
      items.add({
        'name': m.name,
        'paper': '${m.paperName} (${m.gsm.toInt()}G)',
        'base': m.baseCost,
        'tiers': tiers,
      });
    }

    // Collect union of paise columns for unified sheet
    final colSet = <int>{};
    for (final it in items) {
      for (final t in (it['tiers'] as List<RateTier>)) {
        if (!t.isHidden) colSet.add(t.paise);
      }
    }
    final pCols = colSet.toList()..sort();
    final headers = ['Cup Item', 'Paper / GSM', 'Base Cost', ...pCols.map((p) => '+${p}p')];
    final data = items.map((it) {
      final tMap = {for (final t in (it['tiers'] as List<RateTier>)) t.paise: t};
      return [
        it['name'].toString(),
        it['paper'].toString(),
        'Rs ${(it['base'] as double).toStringAsFixed(3)}',
        ...pCols.map((p) {
          final t = tMap[p];
          if (t == null || t.isHidden) return '-';
          return 'Rs ${t.rate.toStringAsFixed(3)}';
        }),
      ];
    }).toList();

    if (asPdf) {
      await exportTablePdf(
        title: 'AMPACK PAPERCUP PRO — ALL ITEMS PRICE LIST',
        subtitle: 'Total Items: ${data.length}',
        headers: headers,
        rows: data,
        filename: 'Ampack_All_Items_Price_List.pdf',
      );
    } else {
      await exportTableExcel(
        title: 'AMPACK PAPERCUP PRO — ALL ITEMS PRICE LIST',
        sheetName: 'Price List',
        headers: headers,
        rows: data,
        filename: 'Ampack_All_Items_Price_List.xlsx',
      );
    }
  }
}
