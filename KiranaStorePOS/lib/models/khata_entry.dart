class KhataEntry {
  final int? id;
  final String customerName;
  final String customerPhone;
  final double amount;
  final String type; // 'GIVE' (Udhar diya / Debit), 'GOT' (Paise mile / Credit)
  final String note;
  final String date;

  KhataEntry({
    this.id,
    required this.customerName,
    required this.customerPhone,
    required this.amount,
    required this.type,
    this.note = '',
    String? date,
  }) : date = date ?? DateTime.now().toIso8601String();

  Map<String, dynamic> toMap() {
    return {
      'id': id,
      'customer_name': customerName,
      'customer_phone': customerPhone,
      'amount': amount,
      'type': type,
      'note': note,
      'date': date,
    };
  }

  factory KhataEntry.fromMap(Map<String, dynamic> map) {
    return KhataEntry(
      id: map['id'] as int?,
      customerName: map['customer_name'] as String,
      customerPhone: (map['customer_phone'] as String?) ?? '',
      amount: (map['amount'] as num).toDouble(),
      type: map['type'] as String,
      note: (map['note'] as String?) ?? '',
      date: map['date'] as String?,
    );
  }
}

class KhataCustomerSummary {
  final String customerName;
  final String customerPhone;
  final double totalGiven;
  final double totalReceived;
  final double balance; // Positive = Customer owes shopkeeper, Negative = Advance paid
  final int entryCount;
  final String lastDate;

  KhataCustomerSummary({
    required this.customerName,
    required this.customerPhone,
    required this.totalGiven,
    required this.totalReceived,
    required this.balance,
    required this.entryCount,
    required this.lastDate,
  });

  factory KhataCustomerSummary.fromMap(Map<String, dynamic> map) {
    return KhataCustomerSummary(
      customerName: (map['customer_name'] as String?) ?? '',
      customerPhone: (map['customer_phone'] as String?) ?? '',
      totalGiven: (map['total_given'] as num?)?.toDouble() ?? 0.0,
      totalReceived: (map['total_received'] as num?)?.toDouble() ?? 0.0,
      balance: (map['balance'] as num?)?.toDouble() ?? 0.0,
      entryCount: (map['entry_count'] as int?) ?? 0,
      lastDate: (map['last_date'] as String?) ?? '',
    );
  }
}
