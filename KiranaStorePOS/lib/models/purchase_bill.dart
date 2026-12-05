class PurchaseBillItem {
  final int? id;
  final int? purchaseId;
  final int? productId;
  String productName;
  String barcode;
  double quantity;
  String unit;
  double costPrice;    // Purchase rate from bill
  double sellingPrice; // Printed MRP
  double sksPrice;     // Shri Kirana Store Rate
  String billingRateType; // 'SKS' or 'MRP'
  String category;

  PurchaseBillItem({
    this.id,
    this.purchaseId,
    this.productId,
    required this.productName,
    this.barcode = '',
    required this.quantity,
    this.unit = 'Packet',
    required this.costPrice,
    required this.sellingPrice,
    double? sksPrice,
    this.billingRateType = 'SKS',
    this.category = 'General',
  }) : sksPrice = (sksPrice != null && sksPrice > 0) ? sksPrice : sellingPrice;

  double get subtotalCost => quantity * costPrice;
  double get effectiveSellingPrice => (billingRateType == 'MRP') ? sellingPrice : (sksPrice > 0 ? sksPrice : sellingPrice);
  double get subtotalSelling => quantity * effectiveSellingPrice;
  double get profitPerUnit => effectiveSellingPrice - costPrice;
  double get totalProfit => quantity * profitPerUnit;

  Map<String, dynamic> toMap() {
    return {
      'id': id,
      'purchase_id': purchaseId,
      'product_id': productId,
      'product_name': productName,
      'barcode': barcode,
      'quantity': quantity,
      'unit': unit,
      'cost_price': costPrice,
      'selling_price': sellingPrice,
      'sks_price': sksPrice,
      'billing_rate_type': billingRateType,
    };
  }

  factory PurchaseBillItem.fromMap(Map<String, dynamic> map) {
    final sell = (map['selling_price'] as num).toDouble();
    final rawSks = map['sks_price'] != null ? (map['sks_price'] as num).toDouble() : sell;
    return PurchaseBillItem(
      id: map['id'] as int?,
      purchaseId: map['purchase_id'] as int?,
      productId: map['product_id'] as int?,
      productName: map['product_name'] as String,
      barcode: (map['barcode'] ?? '') as String,
      quantity: (map['quantity'] as num).toDouble(),
      unit: (map['unit'] ?? 'Packet') as String,
      costPrice: (map['cost_price'] as num).toDouble(),
      sellingPrice: sell,
      sksPrice: rawSks > 0 ? rawSks : sell,
      billingRateType: (map['billing_rate_type'] as String?) ?? 'SKS',
    );
  }
}

class PurchaseBill {
  final int? id;
  final String partyName;    // Wholesaler / Distributor name
  final String billNumber;   // Invoice / Challan number
  final String billDate;     // Date of purchase
  final double totalAmount;  // Total wholesale bill amount
  final int totalItems;
  final String createdAt;
  final List<PurchaseBillItem> items;

  PurchaseBill({
    this.id,
    required this.partyName,
    required this.billNumber,
    required this.billDate,
    required this.totalAmount,
    required this.totalItems,
    String? createdAt,
    required this.items,
  }) : createdAt = createdAt ?? DateTime.now().toIso8601String();

  Map<String, dynamic> toMap() {
    return {
      'id': id,
      'party_name': partyName,
      'bill_number': billNumber,
      'bill_date': billDate,
      'total_amount': totalAmount,
      'total_items': totalItems,
      'created_at': createdAt,
    };
  }

  factory PurchaseBill.fromMap(Map<String, dynamic> map, {List<PurchaseBillItem> items = const []}) {
    return PurchaseBill(
      id: map['id'] as int?,
      partyName: map['party_name'] as String,
      billNumber: (map['bill_number'] ?? '') as String,
      billDate: map['bill_date'] as String,
      totalAmount: (map['total_amount'] as num).toDouble(),
      totalItems: map['total_items'] as int,
      createdAt: map['created_at'] as String,
      items: items,
    );
  }

  PurchaseBill copyWith({
    int? id,
    String? partyName,
    String? billNumber,
    String? billDate,
    double? totalAmount,
    int? totalItems,
    String? createdAt,
    List<PurchaseBillItem>? items,
  }) {
    return PurchaseBill(
      id: id ?? this.id,
      partyName: partyName ?? this.partyName,
      billNumber: billNumber ?? this.billNumber,
      billDate: billDate ?? this.billDate,
      totalAmount: totalAmount ?? this.totalAmount,
      totalItems: totalItems ?? this.totalItems,
      createdAt: createdAt ?? this.createdAt,
      items: items ?? this.items,
    );
  }
}
