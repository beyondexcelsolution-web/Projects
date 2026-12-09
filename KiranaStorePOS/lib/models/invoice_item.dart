class InvoiceItem {
  final int? id;
  final int? invoiceId;
  final int productId;
  final String productName;
  final String barcode;
  final double quantity;
  final String unit;
  final double costPrice;
  final double sellingPrice;
  final double mrpPrice;

  InvoiceItem({
    this.id,
    this.invoiceId,
    required this.productId,
    required this.productName,
    required this.barcode,
    required this.quantity,
    this.unit = 'Packet',
    required this.costPrice,
    required this.sellingPrice,
    double? mrpPrice,
  }) : mrpPrice = (mrpPrice != null && mrpPrice > 0) ? mrpPrice : sellingPrice;

  double get effectiveMrp => mrpPrice > sellingPrice ? mrpPrice : sellingPrice;
  double get mrpSubtotal => quantity * effectiveMrp;
  double get subtotal => quantity * sellingPrice;
  double get totalCost => quantity * costPrice;
  double get profit => subtotal - totalCost;
  double get savings => (mrpSubtotal - subtotal) > 0 ? (mrpSubtotal - subtotal) : 0.0;

  Map<String, dynamic> toMap() {
    return {
      'id': id,
      'invoice_id': invoiceId,
      'product_id': productId,
      'product_name': productName,
      'barcode': barcode,
      'quantity': quantity,
      'unit': unit,
      'cost_price': costPrice,
      'selling_price': sellingPrice,
      'mrp_price': mrpPrice,
    };
  }

  factory InvoiceItem.fromMap(Map<String, dynamic> map) {
    final sell = (map['selling_price'] as num).toDouble();
    final rawMrp = map['mrp_price'] != null ? (map['mrp_price'] as num).toDouble() : 0.0;
    return InvoiceItem(
      id: map['id'] as int?,
      invoiceId: map['invoice_id'] as int?,
      productId: map['product_id'] as int,
      productName: map['product_name'] as String,
      barcode: map['barcode'] as String? ?? '',
      quantity: (map['quantity'] as num).toDouble(),
      unit: (map['unit'] as String?) ?? 'Packet',
      costPrice: (map['cost_price'] as num).toDouble(),
      sellingPrice: sell,
      mrpPrice: rawMrp > 0 ? rawMrp : sell,
    );
  }
}
