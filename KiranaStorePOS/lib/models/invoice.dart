import 'invoice_item.dart';

class Invoice {
  final int? id;
  final String invoiceNumber;
  final String customerName;
  final String customerPhone;
  final double totalAmount;
  final double totalCost;
  final double totalProfit;
  final double discount;
  final String paymentMode; // CASH, UPI, UDHAR
  final String createdAt;
  final List<InvoiceItem> items;

  Invoice({
    this.id,
    required this.invoiceNumber,
    this.customerName = 'Cash Customer',
    this.customerPhone = '',
    required this.totalAmount,
    required this.totalCost,
    required this.totalProfit,
    this.discount = 0.0,
    required this.paymentMode,
    String? createdAt,
    this.items = const [],
  }) : createdAt = createdAt ?? DateTime.now().toIso8601String();

  Map<String, dynamic> toMap() {
    return {
      'id': id,
      'invoice_number': invoiceNumber,
      'customer_name': customerName,
      'customer_phone': customerPhone,
      'total_amount': totalAmount,
      'total_cost': totalCost,
      'total_profit': totalProfit,
      'discount': discount,
      'payment_mode': paymentMode,
      'created_at': createdAt,
    };
  }

  factory Invoice.fromMap(Map<String, dynamic> map, {List<InvoiceItem> items = const []}) {
    return Invoice(
      id: map['id'] as int?,
      invoiceNumber: map['invoice_number'] as String,
      customerName: (map['customer_name'] as String?) ?? 'Cash Customer',
      customerPhone: (map['customer_phone'] as String?) ?? '',
      totalAmount: (map['total_amount'] as num).toDouble(),
      totalCost: (map['total_cost'] as num).toDouble(),
      totalProfit: (map['total_profit'] as num).toDouble(),
      discount: (map['discount'] as num?)?.toDouble() ?? 0.0,
      paymentMode: (map['payment_mode'] as String?) ?? 'CASH',
      createdAt: map['created_at'] as String?,
      items: items,
    );
  }
}
