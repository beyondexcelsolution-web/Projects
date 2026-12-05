import 'dart:io';
import 'package:path_provider/path_provider.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:share_plus/share_plus.dart';

class PdfReportService {
  /// Builds professional A4 PDF for Kirana Store Profit & Loss Report
  static pw.Document buildProfitLossDocument({
    required String storeName,
    required String storePhone,
    required String storeAddress,
    required String periodTitle,
    required Map<String, dynamic> summaryStats,
    required List<Map<String, dynamic>> topProducts,
    required List<Map<String, dynamic>> itemSales,
  }) {
    final pdf = pw.Document();

    final sales = (summaryStats['sales'] as num?)?.toDouble() ?? 0.0;
    final cost = (summaryStats['cost'] as num?)?.toDouble() ?? 0.0;
    final profit = (summaryStats['profit'] as num?)?.toDouble() ?? 0.0;
    final bills = (summaryStats['billCount'] as int?) ?? 0;
    final margin = cost > 0 ? (profit / cost) * 100 : 0.0;
    final generatedAt = DateTime.now().toLocal().toString().substring(0, 19);

    final PdfColor summaryProfitColor = profit >= 0 ? PdfColors.green800 : PdfColors.red800;
    final PdfColor summaryMarginColor = profit >= 0 ? PdfColors.green900 : PdfColors.red900;

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4,
        margin: const pw.EdgeInsets.all(24),
        header: (pw.Context ctx) => pw.Column(
          crossAxisAlignment: pw.CrossAxisAlignment.start,
          children: [
            pw.Row(
              mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
              children: [
                pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    pw.Text(
                      storeName.toUpperCase(),
                      style: pw.TextStyle(fontSize: 16, fontWeight: pw.FontWeight.bold, color: PdfColors.teal900),
                    ),
                    if (storeAddress.isNotEmpty)
                      pw.Text(storeAddress, style: pw.TextStyle(fontSize: 9, color: PdfColors.grey700)),
                    if (storePhone.isNotEmpty)
                      pw.Text('Phone: $storePhone', style: pw.TextStyle(fontSize: 9, color: PdfColors.grey700)),
                  ],
                ),
                pw.Container(
                  padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  decoration: pw.BoxDecoration(
                    color: PdfColors.teal50,
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                    border: pw.Border.all(color: PdfColors.teal700, width: 1),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.end,
                    children: [
                      pw.Text('PROFIT & LOSS REPORT', style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold, color: PdfColors.teal900)),
                      pw.Text(periodTitle, style: pw.TextStyle(fontSize: 9, fontWeight: pw.FontWeight.bold, color: PdfColors.teal800)),
                    ],
                  ),
                ),
              ],
            ),
            pw.SizedBox(height: 8),
            pw.Divider(thickness: 1, color: PdfColors.teal700),
            pw.SizedBox(height: 8),
          ],
        ),
        footer: (pw.Context ctx) => pw.Row(
          mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
          children: [
            pw.Text('Generated: $generatedAt • Kirana Store POS', style: pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
            pw.Text('Page ${ctx.pageNumber} of ${ctx.pagesCount}', style: pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
          ],
        ),
        build: (pw.Context ctx) => [
          // 1. FINANCIAL SUMMARY BOX
          pw.Container(
            padding: const pw.EdgeInsets.all(12),
            decoration: pw.BoxDecoration(
              color: PdfColors.grey100,
              borderRadius: const pw.BorderRadius.all(pw.Radius.circular(8)),
              border: pw.Border.all(color: PdfColors.grey300),
            ),
            child: pw.Row(
              mainAxisAlignment: pw.MainAxisAlignment.spaceAround,
              children: [
                pw.Column(
                  children: [
                    pw.Text('TOTAL SALES (BIKRI)', style: pw.TextStyle(fontSize: 8, color: PdfColors.grey700)),
                    pw.SizedBox(height: 2),
                    pw.Text('Rs. ${sales.toStringAsFixed(2)}', style: pw.TextStyle(fontSize: 14, fontWeight: pw.FontWeight.bold, color: PdfColors.teal900)),
                    pw.Text('$bills Bills', style: pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                  ],
                ),
                pw.Container(height: 35, width: 1, color: PdfColors.grey400),
                pw.Column(
                  children: [
                    pw.Text('WHOLESALE COST (LAAGAT)', style: pw.TextStyle(fontSize: 8, color: PdfColors.grey700)),
                    pw.SizedBox(height: 2),
                    pw.Text('Rs. ${cost.toStringAsFixed(2)}', style: pw.TextStyle(fontSize: 14, fontWeight: pw.FontWeight.bold, color: PdfColors.blueGrey800)),
                    pw.Text('Purchase cost of goods', style: pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                  ],
                ),
                pw.Container(height: 35, width: 1, color: PdfColors.grey400),
                pw.Column(
                  children: [
                    pw.Text('NET PROFIT (MUNAAFA)', style: pw.TextStyle(fontSize: 8, color: PdfColors.grey700)),
                    pw.SizedBox(height: 2),
                    pw.Text(
                      'Rs. ${profit.toStringAsFixed(2)}',
                      style: pw.TextStyle(
                        fontSize: 14,
                        fontWeight: pw.FontWeight.bold,
                        color: summaryProfitColor,
                      ),
                    ),
                    pw.Text('${margin.toStringAsFixed(1)}% Profit Margin', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: summaryMarginColor)),
                  ],
                ),
              ],
            ),
          ),
          pw.SizedBox(height: 16),

          // 2. TOP SELLING PRODUCTS TABLE ("Kaunse Product Zyada Bika Hai")
          pw.Text('TOP SELLING PRODUCTS (Sabse Zyada Bikne Wale Items)', style: pw.TextStyle(fontSize: 11, fontWeight: pw.FontWeight.bold, color: PdfColors.teal900)),
          pw.SizedBox(height: 6),
          if (topProducts.isEmpty)
            pw.Text('No product sales recorded in this period.', style: pw.TextStyle(fontSize: 9, color: PdfColors.grey600))
          else
            pw.Table(
              border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
              children: [
                pw.TableRow(
                  decoration: const pw.BoxDecoration(color: PdfColors.teal100),
                  children: [
                    pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('Rank', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold))),
                    pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('Product Name', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold))),
                    pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('Units Sold', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.center)),
                    pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('Total Sales (Rs.)', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                    pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('Net Profit (Rs.)', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                  ],
                ),
                ...topProducts.take(8).toList().asMap().entries.map((entry) {
                  final idx = entry.key + 1;
                  final p = entry.value;
                  final qty = (p['total_qty'] as num?)?.toDouble() ?? 0.0;
                  final rev = (p['total_revenue'] as num?)?.toDouble() ?? 0.0;
                  final pProfit = (p['item_profit'] as num?)?.toDouble() ?? 0.0;

                  return pw.TableRow(
                    decoration: pw.BoxDecoration(color: idx.isEven ? PdfColors.grey50 : PdfColors.white),
                    children: [
                      pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text('#$idx', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold))),
                      pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text(p['product_name'] as String? ?? 'Product', style: pw.TextStyle(fontSize: 8))),
                      pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text('${qty % 1 == 0 ? qty.toInt() : qty}', style: pw.TextStyle(fontSize: 8), textAlign: pw.TextAlign.center)),
                      pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text(rev.toStringAsFixed(2), style: pw.TextStyle(fontSize: 8), textAlign: pw.TextAlign.right)),
                      pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text('+${pProfit.toStringAsFixed(2)}', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: PdfColors.green800), textAlign: pw.TextAlign.right)),
                    ],
                  );
                }),
              ],
            ),
          pw.SizedBox(height: 18),

          // 3. ITEM-WISE SALES BREAKDOWN ("Kya Kya Bika Hai")
          pw.Text('ITEM-WISE SALES BREAKDOWN (Kya-Kya Bika Hai)', style: pw.TextStyle(fontSize: 11, fontWeight: pw.FontWeight.bold, color: PdfColors.teal900)),
          pw.SizedBox(height: 6),
          if (itemSales.isEmpty)
            pw.Text('No items recorded.', style: pw.TextStyle(fontSize: 9, color: PdfColors.grey600))
          else
            pw.Table(
              border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
              children: [
                pw.TableRow(
                  decoration: const pw.BoxDecoration(color: PdfColors.grey200),
                  children: [
                    pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text('#', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold))),
                    pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text('Item Name', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold))),
                    pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text('Qty', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.center)),
                    pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text('Cost (Rs.)', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                    pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text('MRP (Rs.)', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                    pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text('Total Sales', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                    pw.Padding(padding: const pw.EdgeInsets.all(4), child: pw.Text('Profit / Loss', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                  ],
                ),
                ...itemSales.asMap().entries.map((entry) {
                  final idx = entry.key + 1;
                  final it = entry.value;
                  final qty = (it['total_qty'] as num?)?.toDouble() ?? 0.0;
                  final costPrice = (it['avg_cost'] as num?)?.toDouble() ?? 0.0;
                  final sellingPrice = (it['avg_price'] as num?)?.toDouble() ?? 0.0;
                  final rev = (it['total_revenue'] as num?)?.toDouble() ?? 0.0;
                  final itProfit = (it['item_profit'] as num?)?.toDouble() ?? 0.0;
                  final PdfColor itProfitColor = itProfit >= 0 ? PdfColors.green800 : PdfColors.red800;

                  return pw.TableRow(
                    decoration: pw.BoxDecoration(color: idx.isEven ? PdfColors.grey50 : PdfColors.white),
                    children: [
                      pw.Padding(padding: const pw.EdgeInsets.all(3.5), child: pw.Text('$idx', style: pw.TextStyle(fontSize: 7.5))),
                      pw.Padding(padding: const pw.EdgeInsets.all(3.5), child: pw.Text(it['product_name'] as String? ?? 'Item', style: pw.TextStyle(fontSize: 7.5))),
                      pw.Padding(padding: const pw.EdgeInsets.all(3.5), child: pw.Text('${qty % 1 == 0 ? qty.toInt() : qty}', style: pw.TextStyle(fontSize: 7.5), textAlign: pw.TextAlign.center)),
                      pw.Padding(padding: const pw.EdgeInsets.all(3.5), child: pw.Text(costPrice.toStringAsFixed(2), style: pw.TextStyle(fontSize: 7.5), textAlign: pw.TextAlign.right)),
                      pw.Padding(padding: const pw.EdgeInsets.all(3.5), child: pw.Text(sellingPrice.toStringAsFixed(2), style: pw.TextStyle(fontSize: 7.5), textAlign: pw.TextAlign.right)),
                      pw.Padding(padding: const pw.EdgeInsets.all(3.5), child: pw.Text(rev.toStringAsFixed(2), style: pw.TextStyle(fontSize: 7.5, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                      pw.Padding(
                        padding: const pw.EdgeInsets.all(3.5),
                        child: pw.Text(
                          '${itProfit >= 0 ? "+" : ""}${itProfit.toStringAsFixed(2)}',
                          style: pw.TextStyle(
                            fontSize: 7.5,
                            fontWeight: pw.FontWeight.bold,
                            color: itProfitColor,
                          ),
                          textAlign: pw.TextAlign.right,
                        ),
                      ),
                    ],
                  );
                }),
              ],
            ),
        ],
      ),
    );

    return pdf;
  }

  /// Print or Save PDF
  static Future<void> printProfitLossReport({
    required String storeName,
    required String storePhone,
    required String storeAddress,
    required String periodTitle,
    required Map<String, dynamic> summaryStats,
    required List<Map<String, dynamic>> topProducts,
    required List<Map<String, dynamic>> itemSales,
  }) async {
    final pdf = buildProfitLossDocument(
      storeName: storeName,
      storePhone: storePhone,
      storeAddress: storeAddress,
      periodTitle: periodTitle,
      summaryStats: summaryStats,
      topProducts: topProducts,
      itemSales: itemSales,
    );

    await Printing.layoutPdf(
      onLayout: (PdfPageFormat format) async => pdf.save(),
      name: 'Profit_Loss_Report_${DateTime.now().toLocal().toString().substring(0, 10)}',
    );
  }

  /// Share PDF directly (e.g. via WhatsApp)
  static Future<void> shareProfitLossPdf({
    required String storeName,
    required String storePhone,
    required String storeAddress,
    required String periodTitle,
    required Map<String, dynamic> summaryStats,
    required List<Map<String, dynamic>> topProducts,
    required List<Map<String, dynamic>> itemSales,
  }) async {
    final pdf = buildProfitLossDocument(
      storeName: storeName,
      storePhone: storePhone,
      storeAddress: storeAddress,
      periodTitle: periodTitle,
      summaryStats: summaryStats,
      topProducts: topProducts,
      itemSales: itemSales,
    );

    final bytes = await pdf.save();
    final tempDir = await getTemporaryDirectory();
    final dateStr = DateTime.now().toLocal().toString().substring(0, 10);
    final file = File('${tempDir.path}/Kirana_Store_PL_Report_$dateStr.pdf');
    await file.writeAsBytes(bytes);

    final sales = (summaryStats['sales'] as num?)?.toDouble() ?? 0.0;
    final profit = (summaryStats['profit'] as num?)?.toDouble() ?? 0.0;

    await Share.shareXFiles(
      [XFile(file.path)],
      text: '$storeName Profit & Loss Report ($periodTitle)\nTotal Sales: Rs. ${sales.toStringAsFixed(2)}\nNet Profit: Rs. ${profit.toStringAsFixed(2)}',
      subject: 'Kirana Store Profit & Loss Report',
    );
  }
}
