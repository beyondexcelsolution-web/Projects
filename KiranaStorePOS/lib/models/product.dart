class Product {
  final int? id;
  final String name;
  final String barcode;
  final double costPrice;    // Kharid Bhav (e.g. 100)
  final double sellingPrice; // Printed MRP (e.g. 200)
  final double sksPrice;     // Shri Kirana Store Selling Rate (e.g. 180)
  final String billingRateType; // 'SKS' or 'MRP' (Selected selling rate for billing)
  final double stockQuantity;
  final String unit;         // Packet, Kg, Gm, Pcs, Liter
  final String category;
  final double minStockAlert;
  final String partyName;    // Wholesaler / Distributor Party
  final String createdAt;

  Product({
    this.id,
    required this.name,
    required this.barcode,
    required this.costPrice,
    required this.sellingPrice,
    double? sksPrice,
    this.billingRateType = 'SKS',
    required this.stockQuantity,
    this.unit = 'Packet',
    this.category = 'General',
    this.minStockAlert = 5.0,
    this.partyName = '',
    String? createdAt,
  })  : sksPrice = (sksPrice != null && sksPrice > 0) ? sksPrice : sellingPrice,
        createdAt = createdAt ?? DateTime.now().toIso8601String();

  double get effectiveSellingPrice {
    if (billingRateType == 'MRP') {
      return sellingPrice > 0 ? sellingPrice : (sksPrice > 0 ? sksPrice : 0.0);
    }
    // 'SKS' Mode: Prioritize store discounted rate
    if (sksPrice > 0) {
      return sksPrice;
    }
    return sellingPrice;
  }
  double get profitPerUnit => effectiveSellingPrice - costPrice;
  double get profitMarginPercent => costPrice > 0 ? ((effectiveSellingPrice - costPrice) / costPrice) * 100 : 0.0;
  bool get isLowStock => stockQuantity <= minStockAlert;

  Map<String, dynamic> toMap() {
    return {
      'id': id,
      'name': name,
      'barcode': barcode,
      'cost_price': costPrice,
      'selling_price': sellingPrice,
      'sks_price': sksPrice,
      'billing_rate_type': billingRateType,
      'stock_quantity': stockQuantity,
      'unit': unit,
      'category': category,
      'min_stock_alert': minStockAlert,
      'party_name': partyName,
      'created_at': createdAt,
    };
  }

  factory Product.fromMap(Map<String, dynamic> map) {
    final sellPrice = (map['selling_price'] as num).toDouble();
    final rawSks = map['sks_price'] != null ? (map['sks_price'] as num).toDouble() : sellPrice;
    return Product(
      id: map['id'] as int?,
      name: map['name'] as String,
      barcode: map['barcode'] as String,
      costPrice: (map['cost_price'] as num).toDouble(),
      sellingPrice: sellPrice,
      sksPrice: rawSks > 0 ? rawSks : sellPrice,
      billingRateType: (map['billing_rate_type'] as String?) ?? 'SKS',
      stockQuantity: (map['stock_quantity'] as num).toDouble(),
      unit: (map['unit'] as String?) ?? 'Packet',
      category: (map['category'] as String?) ?? 'General',
      minStockAlert: (map['min_stock_alert'] as num?)?.toDouble() ?? 5.0,
      partyName: (map['party_name'] as String?) ?? '',
      createdAt: map['created_at'] as String?,
    );
  }

  Product copyWith({
    int? id,
    String? name,
    String? barcode,
    double? costPrice,
    double? sellingPrice,
    double? sksPrice,
    String? billingRateType,
    double? stockQuantity,
    String? unit,
    String? category,
    double? minStockAlert,
    String? partyName,
    String? createdAt,
  }) {
    return Product(
      id: id ?? this.id,
      name: name ?? this.name,
      barcode: barcode ?? this.barcode,
      costPrice: costPrice ?? this.costPrice,
      sellingPrice: sellingPrice ?? this.sellingPrice,
      sksPrice: sksPrice ?? this.sksPrice,
      billingRateType: billingRateType ?? this.billingRateType,
      stockQuantity: stockQuantity ?? this.stockQuantity,
      unit: unit ?? this.unit,
      category: category ?? this.category,
      minStockAlert: minStockAlert ?? this.minStockAlert,
      partyName: partyName ?? this.partyName,
      createdAt: createdAt ?? this.createdAt,
    );
  }
}
