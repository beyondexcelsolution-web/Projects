import 'dart:math';

class BarcodeService {
  /// Generates a unique barcode starting with 'KIR' followed by a timestamp + random 3-digit suffix
  /// e.g. KIR261113001
  static String generateBarcode() {
    final now = DateTime.now();
    final year = now.year.toString().substring(2); // 26
    final month = now.month.toString().padLeft(2, '0');
    final day = now.day.toString().padLeft(2, '0');
    final hour = now.hour.toString().padLeft(2, '0');
    final minute = now.minute.toString().padLeft(2, '0');
    final randomSuffix = (Random().nextInt(900) + 100).toString(); // 100-999

    return 'KIR$year$month$day$hour$minute$randomSuffix';
  }

  /// Generates invoice number e.g. INV-20261113-0001
  static String generateInvoiceNumber(int count) {
    final now = DateTime.now();
    final dateStr = '${now.year}${now.month.toString().padLeft(2, '0')}${now.day.toString().padLeft(2, '0')}';
    final sequence = (count + 1).toString().padLeft(4, '0');
    return 'INV-$dateStr-$sequence';
  }
}
