import 'dart:io';
import 'package:path_provider/path_provider.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import '../models/product.dart';
import '../models/invoice.dart';
import '../models/invoice_item.dart';
import 'bluetooth_printer_service.dart';
import 'pc_print_bridge_service.dart';

class PrinterService {
  /// Prints 50mm x 30mm barcode stickers via saved PC Bridge or Bluetooth Barcode Printer (TSPL/ESC-POS),
  /// or falls back to Android PDF / Wi-Fi print if neither printer is configured.
  static Future<BtPrintResult> printProductLabel({
    required Product product,
    required String storeName,
    int labelCopies = 1,
    String? overrideMode,
  }) async {
    final pcConfig = await PcPrintBridgeService.getSavedConfig();
    if (pcConfig.isBarcodeActive) {
      return await PcPrintBridgeService.sendBarcodeToPc(
        product: product,
        storeName: storeName,
        copies: labelCopies,
        overrideMode: overrideMode,
      );
    }

    final btPrinter = await BluetoothPrinterService.getSavedBarcodePrinter();
    if (btPrinter != null) {
      return await BluetoothPrinterService.printBarcodeLabelViaBluetooth(
        product: product,
        storeName: storeName,
        copies: labelCopies,
        overrideMode: overrideMode,
      );
    }

    await printProductLabelPdf(
      product: product,
      storeName: storeName,
      labelCopies: labelCopies,
    );
    return const BtPrintResult(
      success: true,
      printerNotConfigured: true,
      message: 'PDF / Wi-Fi Print dialog open kiya gaya.',
    );
  }

  /// Explicit PDF / Wi-Fi printing for thermal retail packet sticker (any W x H mm)
  static Future<void> printProductLabelPdf({
    required Product product,
    required String storeName,
    int labelCopies = 1,
    double? widthMm,
    double? heightMm,
  }) async {
    final pcCfg = await PcPrintBridgeService.getSavedConfig();
    final wMm = (widthMm ?? pcCfg.barcodeWidthMm).clamp(20.0, 120.0);
    final hMm = (heightMm ?? pcCfg.barcodeHeightMm).clamp(12.0, 120.0);
    final margin = hMm <= 26 ? 1.5 * PdfPageFormat.mm : 2.0 * PdfPageFormat.mm;
    final compact = hMm <= 26;
    final pdf = pw.Document();

    for (int i = 0; i < labelCopies; i++) {
      pdf.addPage(
        pw.Page(
          pageFormat: PdfPageFormat(wMm * PdfPageFormat.mm, hMm * PdfPageFormat.mm, marginAll: margin),
          build: (pw.Context context) {
            return pw.Container(
              decoration: pw.BoxDecoration(
                border: pw.Border.all(color: PdfColors.black, width: 0.5),
                borderRadius: const pw.BorderRadius.all(pw.Radius.circular(2)),
              ),
              padding: const pw.EdgeInsets.all(2),
              child: pw.Column(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                crossAxisAlignment: pw.CrossAxisAlignment.center,
                children: [
                  pw.Text(
                    storeName.toUpperCase(),
                    style: pw.TextStyle(fontSize: compact ? 6.2 : 7, fontWeight: pw.FontWeight.bold),
                    maxLines: 1,
                  ),
                  pw.Text(
                    '${product.name} (${product.unit})',
                    style: pw.TextStyle(fontSize: compact ? 7 : 8, fontWeight: pw.FontWeight.bold),
                    maxLines: 1,
                  ),
                  pw.SizedBox(height: 1),
                  pw.Center(
                    child: pw.SizedBox(
                      width: (wMm * 0.68) * PdfPageFormat.mm,
                      height: (hMm * 0.34).clamp(6.0, 18.0) * PdfPageFormat.mm,
                      child: pw.BarcodeWidget(
                        barcode: pw.Barcode.code128(),
                        data: product.barcode,
                        drawText: true,
                        textStyle: pw.TextStyle(fontSize: compact ? 5.5 : 6),
                      ),
                    ),
                  ),
                  pw.SizedBox(height: 1),
                  pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    crossAxisAlignment: pw.CrossAxisAlignment.center,
                    children: [
                      pw.Text(
                        'MRP: Rs. ${product.sellingPrice.toStringAsFixed(0)}',
                        style: pw.TextStyle(
                          fontSize: compact ? 6.8 : 7.5,
                          color: PdfColors.grey800,
                          decoration: pw.TextDecoration.lineThrough,
                        ),
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 3, vertical: 1),
                        decoration: pw.BoxDecoration(
                          border: pw.Border.all(color: PdfColors.black, width: 0.8),
                          borderRadius: const pw.BorderRadius.all(pw.Radius.circular(2)),
                        ),
                        child: pw.Text(
                          'SP\'S: Rs. ${product.sksPrice.toStringAsFixed(2)}',
                          style: pw.TextStyle(fontSize: compact ? 7.5 : 8.5, fontWeight: pw.FontWeight.bold),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            );
          },
        ),
      );
    }

    await Printing.layoutPdf(
      onLayout: (PdfPageFormat format) async => pdf.save(),
      name: 'Label_${product.barcode}',
    );
  }

  /// Generates the PDF Document for Customer Receipt
  static pw.Document generateReceiptDocument({
    required Invoice invoice,
    required List<InvoiceItem> items,
    required String storeName,
    required String storePhone,
    required String storeAddress,
  }) {
    final pdf = pw.Document();
    final mrpTotal = items.fold<double>(0.0, (sum, item) => sum + item.mrpSubtotal);
    final finalTotal = invoice.totalAmount;
    final youSave = (mrpTotal - finalTotal) > 0 ? (mrpTotal - finalTotal) : 0.0;

    pdf.addPage(
      pw.Page(
        pageFormat: const PdfPageFormat(58 * PdfPageFormat.mm, double.infinity, marginAll: 3 * PdfPageFormat.mm),
        build: (pw.Context context) {
          return pw.Column(
            crossAxisAlignment: pw.CrossAxisAlignment.center,
            children: [
              pw.Text(
                storeName.toUpperCase(),
                style: pw.TextStyle(fontSize: 13.5, fontWeight: pw.FontWeight.bold),
                textAlign: pw.TextAlign.center,
              ),
              if (storeAddress.isNotEmpty)
                pw.Text(storeAddress, style: const pw.TextStyle(fontSize: 7), textAlign: pw.TextAlign.center),
              if (storePhone.isNotEmpty)
                pw.Text('Phone: $storePhone', style: const pw.TextStyle(fontSize: 7), textAlign: pw.TextAlign.center),
              pw.Divider(thickness: 0.5),

              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text('Invoice: ${invoice.invoiceNumber}', style: const pw.TextStyle(fontSize: 7)),
                  pw.Text(invoice.createdAt.substring(0, 10), style: const pw.TextStyle(fontSize: 7)),
                ],
              ),
              if (invoice.customerName.isNotEmpty)
                pw.Align(
                  alignment: pw.Alignment.centerLeft,
                  child: pw.Text('Customer: ${invoice.customerName}', style: const pw.TextStyle(fontSize: 7)),
                ),
              pw.Divider(thickness: 0.5),

              pw.Row(
                children: [
                  pw.Expanded(flex: 3, child: pw.Text('Item', style: pw.TextStyle(fontSize: 6.5, fontWeight: pw.FontWeight.bold))),
                  pw.Expanded(flex: 1, child: pw.Text('Qty', style: pw.TextStyle(fontSize: 6.5, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.center)),
                  pw.Expanded(flex: 2, child: pw.Text('MRP', style: pw.TextStyle(fontSize: 6.5, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                  pw.Expanded(flex: 2, child: pw.Text('Sale', style: pw.TextStyle(fontSize: 6.5, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                  pw.Expanded(flex: 2, child: pw.Text('Amt', style: pw.TextStyle(fontSize: 6.5, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                ],
              ),
              pw.Divider(thickness: 0.3),

              ...items.map((item) {
                return pw.Padding(
                  padding: const pw.EdgeInsets.symmetric(vertical: 1.5),
                  child: pw.Row(
                    children: [
                      pw.Expanded(flex: 3, child: pw.Text(item.productName, style: const pw.TextStyle(fontSize: 6.5), maxLines: 2)),
                      pw.Expanded(flex: 1, child: pw.Text('${item.quantity % 1 == 0 ? item.quantity.toInt() : item.quantity}', style: const pw.TextStyle(fontSize: 6.5), textAlign: pw.TextAlign.center)),
                      pw.Expanded(flex: 2, child: pw.Text(item.effectiveMrp.toStringAsFixed(2), style: const pw.TextStyle(fontSize: 6.5), textAlign: pw.TextAlign.right)),
                      pw.Expanded(flex: 2, child: pw.Text(item.sellingPrice.toStringAsFixed(2), style: const pw.TextStyle(fontSize: 6.5), textAlign: pw.TextAlign.right)),
                      pw.Expanded(flex: 2, child: pw.Text(item.subtotal.toStringAsFixed(2), style: pw.TextStyle(fontSize: 6.5, fontWeight: pw.FontWeight.bold), textAlign: pw.TextAlign.right)),
                    ],
                  ),
                );
              }),
              pw.Divider(thickness: 0.5),

              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text('MRP TOTAL:', style: const pw.TextStyle(fontSize: 8)),
                  pw.Text('Rs. ${mrpTotal.toStringAsFixed(2)}', style: const pw.TextStyle(fontSize: 8)),
                ],
              ),
              if (invoice.discount > 0)
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text('Discount:', style: const pw.TextStyle(fontSize: 7.5)),
                    pw.Text('-Rs. ${invoice.discount.toStringAsFixed(2)}', style: const pw.TextStyle(fontSize: 7.5)),
                  ],
                ),
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text('GRAND TOTAL:', style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold)),
                  pw.Text('Rs. ${finalTotal.toStringAsFixed(2)}', style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold)),
                ],
              ),
              pw.SizedBox(height: 3),
              pw.Container(
                width: double.infinity,
                padding: const pw.EdgeInsets.symmetric(vertical: 2.5, horizontal: 4),
                decoration: pw.BoxDecoration(
                  border: pw.Border.all(color: PdfColors.black, width: 0.6),
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(2)),
                ),
                child: pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text('YOU SAVE:', style: pw.TextStyle(fontSize: 8.5, fontWeight: pw.FontWeight.bold)),
                    pw.Text('Rs. ${youSave.toStringAsFixed(2)}', style: pw.TextStyle(fontSize: 8.5, fontWeight: pw.FontWeight.bold)),
                  ],
                ),
              ),
              pw.SizedBox(height: 3),
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text('Payment Mode:', style: const pw.TextStyle(fontSize: 7)),
                  pw.Text(invoice.paymentMode.toUpperCase(), style: pw.TextStyle(fontSize: 7, fontWeight: pw.FontWeight.bold)),
                ],
              ),
              pw.SizedBox(height: 6),

              pw.Text('Thank you for shopping with us! Visit again.', style: pw.TextStyle(fontSize: 7, fontStyle: pw.FontStyle.italic), textAlign: pw.TextAlign.center),
              pw.SizedBox(height: 10),
            ],
          );
        },
      ),
    );

    return pdf;
  }

  /// Prints 58mm / 80mm thermal receipt via saved Bluetooth Printer (ESC/POS),
  /// or falls back to Android PDF / Wi-Fi print if no Bluetooth printer is configured.
  static Future<BtPrintResult> printReceipt({
    required Invoice invoice,
    required List<InvoiceItem> items,
    required String storeName,
    required String storePhone,
    required String storeAddress,
  }) async {
    final pcConfig = await PcPrintBridgeService.getSavedConfig();
    if (pcConfig.isBillActive) {
      return await PcPrintBridgeService.sendBillToPc(
        invoice: invoice,
        items: items,
        storeName: storeName,
        storePhone: storePhone,
        storeAddress: storeAddress,
      );
    }

    final btPrinter = await BluetoothPrinterService.getSavedBillPrinter();
    if (btPrinter != null) {
      return await BluetoothPrinterService.printReceiptViaBluetooth(
        invoice: invoice,
        items: items,
        storeName: storeName,
        storePhone: storePhone,
        storeAddress: storeAddress,
      );
    }

    await printReceiptPdf(
      invoice: invoice,
      items: items,
      storeName: storeName,
      storePhone: storePhone,
      storeAddress: storeAddress,
    );
    return const BtPrintResult(
      success: true,
      printerNotConfigured: true,
      message: 'PDF / Wi-Fi Print dialog open kiya gaya.',
    );
  }

  /// Explicit PDF / Wi-Fi print for 58mm / 80mm thermal receipt
  static Future<void> printReceiptPdf({
    required Invoice invoice,
    required List<InvoiceItem> items,
    required String storeName,
    required String storePhone,
    required String storeAddress,
  }) async {
    final pdf = generateReceiptDocument(
      invoice: invoice,
      items: items,
      storeName: storeName,
      storePhone: storePhone,
      storeAddress: storeAddress,
    );

    await Printing.layoutPdf(
      onLayout: (PdfPageFormat format) async => pdf.save(),
      name: 'Invoice_${invoice.invoiceNumber}',
    );
  }

  /// Saves receipt as a PDF file and returns its path for WhatsApp attachment
  static Future<File> saveReceiptPdfFile({
    required Invoice invoice,
    required List<InvoiceItem> items,
    required String storeName,
    required String storePhone,
    required String storeAddress,
  }) async {
    final pdf = generateReceiptDocument(
      invoice: invoice,
      items: items,
      storeName: storeName,
      storePhone: storePhone,
      storeAddress: storeAddress,
    );

    final bytes = await pdf.save();
    final tempDir = await getTemporaryDirectory();
    final file = File('${tempDir.path}/Invoice_${invoice.invoiceNumber}.pdf');
    await file.writeAsBytes(bytes);
    return file;
  }
}
