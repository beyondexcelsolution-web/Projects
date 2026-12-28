import 'dart:io';
import 'dart:typed_data';
import 'package:excel/excel.dart';
import 'package:intl/intl.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:share_plus/share_plus.dart';

import '../models/entities.dart';

class ExportService {
  static String _safeName(String title) {
    final clean = title.replaceAll(RegExp(r'[^a-zA-Z0-9_-]+'), '_');
    final ts = DateFormat('yyyyMMdd_HHmm').format(DateTime.now());
    return '${clean}_$ts';
  }

  static Future<void> exportExcel({
    required String title,
    required List<String> headers,
    required List<List<dynamic>> rows,
  }) async {
    final excel = Excel.createExcel();
    final sheetName = title.length > 30 ? title.substring(0, 30) : title;
    final defaultSheet = excel.getDefaultSheet();
    if (defaultSheet != null && defaultSheet != sheetName) {
      excel.rename(defaultSheet, sheetName);
    }
    final sheet = excel[sheetName];

    final headerStyle = CellStyle(
      bold: true,
      fontColorHex: ExcelColor.fromHexString('#FFFFFF'),
      backgroundColorHex: ExcelColor.fromHexString('#16386B'),
      horizontalAlign: HorizontalAlign.Left,
    );

    for (int col = 0; col < headers.length; col++) {
      final cell = sheet.cell(CellIndex.indexByColumnRow(columnIndex: col, rowIndex: 0));
      cell.value = TextCellValue(headers[col]);
      cell.cellStyle = headerStyle;
      sheet.setColumnWidth(col, (headers[col].length + 6).clamp(14, 30).toDouble());
    }

    for (int r = 0; r < rows.length; r++) {
      for (int c = 0; c < rows[r].length; c++) {
        final val = rows[r][c];
        final cell = sheet.cell(CellIndex.indexByColumnRow(columnIndex: c, rowIndex: r + 1));
        if (val == null) {
          cell.value = TextCellValue('');
        } else if (val is int) {
          cell.value = IntCellValue(val);
        } else if (val is double) {
          cell.value = DoubleCellValue(val);
        } else {
          cell.value = TextCellValue(val.toString());
        }
      }
    }

    final bytes = excel.encode();
    if (bytes == null) throw Exception('Excel generate nahi ho paya.');

    final tmp = await getTemporaryDirectory();
    final filePath = p.join(tmp.path, '${_safeName(title)}.xlsx');
    await File(filePath).writeAsBytes(bytes, flush: true);

    await Share.shareXFiles(
      [XFile(filePath)],
      subject: 'Mahala Enterprises — $title (Excel)',
    );
  }

  static String _pdfSafe(String s) {
    return s
        .replaceAll('₹', 'Rs.')
        .replaceAll('—', '-')
        .replaceAll('–', '-')
        .replaceAll('•', '|')
        .replaceAll('✔', 'OK')
        .replaceAll('✓', 'OK');
  }

  static Future<Uint8List> _buildPdfBytes({
    required String title,
    required List<String> headers,
    required List<List<dynamic>> rows,
    List<dynamic>? totalsRow,
  }) async {
    final doc = pw.Document();
    final isWide = headers.length > 6;
    final pageFormat = isWide ? PdfPageFormat.a4.landscape : PdfPageFormat.a4;
    final printedAt = DateFormat('dd-MM-yyyy HH:mm').format(DateTime.now());

    final safeTitle = _pdfSafe(title);
    final safeHeaders = headers.map(_pdfSafe).toList();

    final tableData = <List<String>>[
      ...rows.map((r) => r.map((x) => _pdfSafe(x == null ? '' : (x is num ? fmtNum(x) : x.toString()))).toList()),
    ];
    if (totalsRow != null && totalsRow.isNotEmpty) {
      tableData.add(
        totalsRow.map((x) => _pdfSafe(x == null ? '' : (x is num ? fmtNum(x) : x.toString()))).toList(),
      );
    }

    doc.addPage(
      pw.MultiPage(
        pageFormat: pageFormat,
        margin: const pw.EdgeInsets.all(24),
        header: (ctx) => pw.Container(
          margin: const pw.EdgeInsets.only(bottom: 12),
          padding: const pw.EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          decoration: pw.BoxDecoration(
            color: PdfColor.fromHex('#0F284E'),
            borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
          ),
          child: pw.Row(
            mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
            children: [
              pw.Expanded(
                child: pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    pw.Text(
                      'Mahala Enterprises - $safeTitle',
                      style: pw.TextStyle(
                        color: PdfColors.white,
                        fontSize: 13,
                        fontWeight: pw.FontWeight.bold,
                      ),
                    ),
                    pw.SizedBox(height: 2),
                    pw.Text(
                      'Printed: $printedAt',
                      style: pw.TextStyle(color: PdfColor.fromHex('#C5DAF6'), fontSize: 8.5),
                    ),
                  ],
                ),
              ),
              pw.SizedBox(width: 8),
              pw.Text(
                'Page ${ctx.pageNumber} / ${ctx.pagesCount}',
                style: pw.TextStyle(color: PdfColor.fromHex('#FBBF24'), fontSize: 9, fontWeight: pw.FontWeight.bold),
              ),
            ],
          ),
        ),
        build: (ctx) => [
          pw.TableHelper.fromTextArray(
            headers: safeHeaders,
            data: tableData,
            headerStyle: pw.TextStyle(
              color: PdfColors.white,
              fontWeight: pw.FontWeight.bold,
              fontSize: 8.5,
            ),
            headerDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#16386B')),
            cellStyle: const pw.TextStyle(fontSize: 8),
            cellPadding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 5),
            oddRowDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#EEF4FC')),
            border: pw.TableBorder.all(color: PdfColor.fromHex('#CBD5E1'), width: 0.5),
          ),
        ],
      ),
    );

    return doc.save();
  }

  static Future<void> exportPdf({
    required String title,
    required List<String> headers,
    required List<List<dynamic>> rows,
    List<dynamic>? totalsRow,
    bool printA4 = false,
  }) async {
    final bytes = await _buildPdfBytes(
      title: title,
      headers: headers,
      rows: rows,
      totalsRow: totalsRow,
    );

    if (printA4) {
      await Printing.layoutPdf(
        name: '${_safeName(title)}.pdf',
        onLayout: (_) async => bytes,
      );
      return;
    }

    final tmp = await getTemporaryDirectory();
    final filePath = p.join(tmp.path, '${_safeName(title)}.pdf');
    await File(filePath).writeAsBytes(bytes, flush: true);

    await Share.shareXFiles(
      [XFile(filePath)],
      subject: 'Mahala Enterprises — $title (PDF)',
    );
  }
}
