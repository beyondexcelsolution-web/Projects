import 'dart:io';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import '../database/db_helper.dart';

class CsvExportResult {
  final bool success;
  final int productsCount;
  final int customersCount;
  final int invoicesCount;
  final String message;

  CsvExportResult({
    required this.success,
    required this.productsCount,
    required this.customersCount,
    required this.invoicesCount,
    required this.message,
  });
}

class CsvExportService {
  /// Exports Products, Khata, and Sales into 3 universal CSV / Excel files
  static Future<CsvExportResult> exportAllToExcelCsv() async {
    try {
      final products = await DatabaseHelper.instance.getAllProducts();
      final customers = await DatabaseHelper.instance.getKhataCustomerSummaries();
      final invoices = await DatabaseHelper.instance.getAllInvoices(limit: 5000);
      final storeName = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Shri Kirana Store');
      final dateStr = DateTime.now().toLocal().toString().substring(0, 10);

      // UTF-8 BOM for Microsoft Excel compatibility
      const bom = '\uFEFF';

      // 1. PRODUCTS & STOCK CSV
      final productCsvBuffer = StringBuffer();
      productCsvBuffer.writeln('$bom"ID","Product Name","Barcode","Wholesale Cost (Rs)","Retail MRP (Rs)","Stock Qty","Unit","Category","Distributor Party"');
      for (final p in products) {
        productCsvBuffer.writeln(
          '${p.id},"${_escapeCsv(p.name)}","${p.barcode}",${p.costPrice.toStringAsFixed(2)},${p.sellingPrice.toStringAsFixed(2)},${p.stockQuantity},"${_escapeCsv(p.unit)}","${_escapeCsv(p.category)}","${_escapeCsv(p.partyName)}"',
        );
      }

      // 2. KHATA & CUSTOMERS CSV
      final khataCsvBuffer = StringBuffer();
      khataCsvBuffer.writeln('$bom"Customer Name","Mobile Phone","Total Given / Udhar (Rs)","Total Received / Jama (Rs)","Balance Due (Rs)"');
      for (final c in customers) {
        khataCsvBuffer.writeln(
          '"${_escapeCsv(c.customerName)}","${c.customerPhone}",${c.totalGiven.toStringAsFixed(2)},${c.totalReceived.toStringAsFixed(2)},${c.balance.toStringAsFixed(2)}',
        );
      }

      // 3. SALES INVOICES CSV
      final invoiceCsvBuffer = StringBuffer();
      invoiceCsvBuffer.writeln('$bom"Invoice Number","Date","Customer Name","Payment Mode","Total Amount (Rs)","Wholesale Cost (Rs)","Net Profit (Rs)"');
      for (final inv in invoices) {
        invoiceCsvBuffer.writeln(
          '"${inv.invoiceNumber}","${inv.createdAt}","${_escapeCsv(inv.customerName)}","${inv.paymentMode}",${inv.totalAmount.toStringAsFixed(2)},${inv.totalCost.toStringAsFixed(2)},${inv.totalProfit.toStringAsFixed(2)}',
        );
      }

      final dir = await getApplicationDocumentsDirectory();
      final fileProducts = File('${dir.path}/${storeName.replaceAll(" ", "_")}_Products_Stock_$dateStr.csv');
      final fileKhata = File('${dir.path}/${storeName.replaceAll(" ", "_")}_Khata_Ledger_$dateStr.csv');
      final fileInvoices = File('${dir.path}/${storeName.replaceAll(" ", "_")}_Sales_Invoices_$dateStr.csv');

      await fileProducts.writeAsString(productCsvBuffer.toString());
      await fileKhata.writeAsString(khataCsvBuffer.toString());
      await fileInvoices.writeAsString(invoiceCsvBuffer.toString());

      await Share.shareXFiles(
        [
          XFile(fileProducts.path),
          XFile(fileKhata.path),
          XFile(fileInvoices.path),
        ],
        text: '$storeName - Complete Store Data Export (Excel / CSV) - $dateStr\nOpen in MS Excel, Google Sheets, or import to Tally / Vyapar.',
        subject: '$storeName - Excel / CSV Data Export',
      );

      return CsvExportResult(
        success: true,
        productsCount: products.length,
        customersCount: customers.length,
        invoicesCount: invoices.length,
        message: '✓ Successfully exported ${products.length} Products, ${customers.length} Khata records, and ${invoices.length} Bills to Excel/CSV!',
      );
    } catch (e) {
      return CsvExportResult(
        success: false,
        productsCount: 0,
        customersCount: 0,
        invoicesCount: 0,
        message: 'Export Error: $e',
      );
    }
  }

  static String _escapeCsv(String val) {
    return val.replaceAll('"', '""');
  }
}
