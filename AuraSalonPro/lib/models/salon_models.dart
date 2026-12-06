class SalonConfig {
  int id;
  String name;
  String tagline;
  String ownerName;
  String phone;
  String upiId;
  String address;
  String gstNumber;
  String whatsappMode;

  SalonConfig({
    required this.id,
    required this.name,
    required this.tagline,
    required this.ownerName,
    required this.phone,
    required this.upiId,
    required this.address,
    required this.gstNumber,
    required this.whatsappMode,
  });

  factory SalonConfig.fromJson(Map<String, dynamic> j) => SalonConfig(
        id: j['id'] ?? 1,
        name: j['name'] ?? 'Aura Luxe Salon & Spa',
        tagline: j['tagline'] ?? '',
        ownerName: j['owner_name'] ?? '',
        phone: j['phone'] ?? '',
        upiId: j['upi_id'] ?? '',
        address: j['address'] ?? '',
        gstNumber: j['gst_number'] ?? '',
        whatsappMode: j['whatsapp_mode'] ?? 'semi_auto',
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'tagline': tagline,
        'owner_name': ownerName,
        'phone': phone,
        'upi_id': upiId,
        'address': address,
        'gst_number': gstNumber,
        'whatsapp_mode': whatsappMode,
      };
}

class UserAccount {
  final int id;
  final int salonId;
  String name;
  final String username;
  String phone;
  final String role; // owner | technician
  String designation;
  bool isActive;
  Map<String, bool> permissions;
  String? demoPassword;

  UserAccount({
    required this.id,
    required this.salonId,
    required this.name,
    required this.username,
    required this.phone,
    required this.role,
    required this.designation,
    required this.isActive,
    required this.permissions,
    this.demoPassword,
  });

  bool get isOwner => role == 'owner';
  bool get hideCustomerDetails => !isOwner && (permissions['hide_customer_details'] ?? true);
  bool hasPerm(String key) => isOwner || (permissions[key] ?? false);

  factory UserAccount.fromJson(Map<String, dynamic> j) => UserAccount(
        id: j['id'] ?? 0,
        salonId: j['salon_id'] ?? 1,
        name: j['name'] ?? '',
        username: j['username'] ?? '',
        phone: j['phone'] ?? '',
        role: j['role'] ?? 'technician',
        designation: j['designation'] ?? 'Technician',
        isActive: j['is_active'] ?? true,
        permissions: Map<String, bool>.from(
          (j['permissions'] as Map? ?? {}).map((k, v) => MapEntry(k.toString(), v == true)),
        ),
        demoPassword: j['demo_password'],
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'salon_id': salonId,
        'name': name,
        'username': username,
        'phone': phone,
        'role': role,
        'designation': designation,
        'is_active': isActive,
        'permissions': permissions,
        if (demoPassword != null) 'demo_password': demoPassword,
      };
}

class ServiceItem {
  int id;
  String name;
  String category;
  double price;
  int durationMins;
  bool reminderEnabled;
  int reminderDays;
  String followUpService;
  String reminderTemplate;
  bool isActive;

  ServiceItem({
    required this.id,
    required this.name,
    required this.category,
    required this.price,
    required this.durationMins,
    required this.reminderEnabled,
    required this.reminderDays,
    required this.followUpService,
    required this.reminderTemplate,
    this.isActive = true,
  });

  factory ServiceItem.fromJson(Map<String, dynamic> j) => ServiceItem(
        id: j['id'] ?? 0,
        name: j['name'] ?? '',
        category: j['category'] ?? 'Hair',
        price: (j['price'] as num? ?? 0).toDouble(),
        durationMins: j['duration_mins'] ?? 30,
        reminderEnabled: j['reminder_enabled'] ?? false,
        reminderDays: j['reminder_days'] ?? 20,
        followUpService: j['follow_up_service'] ?? '',
        reminderTemplate: j['reminder_template'] ??
            "Hi {customer_name}! It's been {days} days since your {service_name} at {salon_name}. Ready for a fresh {follow_up_service}? Reply to book!",
        isActive: j['is_active'] ?? true,
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'category': category,
        'price': price,
        'duration_mins': durationMins,
        'reminder_enabled': reminderEnabled,
        'reminder_days': reminderDays,
        'follow_up_service': followUpService,
        'reminder_template': reminderTemplate,
        'is_active': isActive,
      };
}

class CustomerRecord {
  final int id;
  String name;
  String phone;
  String gender;
  bool whatsappOptIn;
  int totalVisits;
  double totalSpent;
  DateTime? lastVisitAt;

  CustomerRecord({
    required this.id,
    required this.name,
    required this.phone,
    this.gender = 'Other',
    this.whatsappOptIn = true,
    this.totalVisits = 0,
    this.totalSpent = 0,
    this.lastVisitAt,
  });

  factory CustomerRecord.fromJson(Map<String, dynamic> j) => CustomerRecord(
        id: j['id'] ?? 0,
        name: j['name'] ?? '',
        phone: j['phone'] ?? '',
        gender: j['gender'] ?? 'Other',
        whatsappOptIn: j['whatsapp_opt_in'] ?? true,
        totalVisits: j['total_visits'] ?? 0,
        totalSpent: (j['total_spent'] as num? ?? 0).toDouble(),
        lastVisitAt: j['last_visit_at'] != null ? DateTime.tryParse(j['last_visit_at']) : null,
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'phone': phone,
        'gender': gender,
        'whatsapp_opt_in': whatsappOptIn,
        'total_visits': totalVisits,
        'total_spent': totalSpent,
        'last_visit_at': lastVisitAt?.toIso8601String(),
      };
}

class PreBookingItem {
  final int id;
  final String customerName;
  final String customerPhone;
  final String scheduledAt;
  final List<int> serviceIds;
  final List<String> serviceNames;
  final double estimatedTotal;
  final double advancePaid;
  final String source;
  String status; // pending | confirmed | checked_in | cancelled
  final String notes;
  final String whatsappConfirmUrl;

  PreBookingItem({
    required this.id,
    required this.customerName,
    required this.customerPhone,
    required this.scheduledAt,
    required this.serviceIds,
    required this.serviceNames,
    required this.estimatedTotal,
    this.advancePaid = 0,
    this.source = 'WhatsApp',
    this.status = 'confirmed',
    this.notes = '',
    this.whatsappConfirmUrl = '',
  });

  factory PreBookingItem.fromJson(Map<String, dynamic> j) => PreBookingItem(
        id: j['id'] ?? 0,
        customerName: j['customer_name'] ?? '',
        customerPhone: j['customer_phone'] ?? '',
        scheduledAt: j['scheduled_at'] ?? '',
        serviceIds: List<int>.from(j['service_ids'] ?? []),
        serviceNames: List<String>.from(j['service_names'] ?? []),
        estimatedTotal: (j['estimated_total'] as num? ?? 0).toDouble(),
        advancePaid: (j['advance_paid'] as num? ?? 0).toDouble(),
        source: j['source'] ?? 'WhatsApp',
        status: j['status'] ?? 'confirmed',
        notes: j['notes'] ?? '',
        whatsappConfirmUrl: j['whatsapp_confirm_url'] ?? '',
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'customer_name': customerName,
        'customer_phone': customerPhone,
        'scheduled_at': scheduledAt,
        'service_ids': serviceIds,
        'service_names': serviceNames,
        'estimated_total': estimatedTotal,
        'advance_paid': advancePaid,
        'source': source,
        'status': status,
        'notes': notes,
        'whatsapp_confirm_url': whatsappConfirmUrl,
      };
}

class InventoryProduct {
  final int id;
  String name;
  String brand;
  String category;
  String unit;
  double stockQty;
  double minStockAlert;
  double? purchasePrice;
  double sellingPrice;
  String? supplierName;
  DateTime? lastRestockedAt;
  DateTime? lastReconciledAt;
  bool isRetail;

  InventoryProduct({
    required this.id,
    required this.name,
    required this.brand,
    required this.category,
    required this.unit,
    required this.stockQty,
    required this.minStockAlert,
    this.purchasePrice,
    required this.sellingPrice,
    this.supplierName,
    this.lastRestockedAt,
    this.lastReconciledAt,
    required this.isRetail,
  });

  bool get isLowStock => stockQty <= minStockAlert;

  factory InventoryProduct.fromJson(Map<String, dynamic> j) => InventoryProduct(
        id: j['id'] ?? 0,
        name: j['name'] ?? '',
        brand: j['brand'] ?? '',
        category: j['category'] ?? 'Hair Care',
        unit: j['unit'] ?? 'pcs',
        stockQty: (j['stock_qty'] as num? ?? 0).toDouble(),
        minStockAlert: (j['min_stock_alert'] as num? ?? 5).toDouble(),
        purchasePrice: j['purchase_price'] != null ? (j['purchase_price'] as num).toDouble() : null,
        sellingPrice: (j['selling_price'] as num? ?? 0).toDouble(),
        supplierName: j['supplier_name'],
        lastRestockedAt: j['last_restocked_at'] != null ? DateTime.tryParse(j['last_restocked_at']) : null,
        lastReconciledAt: j['last_reconciled_at'] != null ? DateTime.tryParse(j['last_reconciled_at']) : null,
        isRetail: j['is_retail'] ?? true,
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'brand': brand,
        'category': category,
        'unit': unit,
        'stock_qty': stockQty,
        'min_stock_alert': minStockAlert,
        if (purchasePrice != null) 'purchase_price': purchasePrice,
        'selling_price': sellingPrice,
        if (supplierName != null) 'supplier_name': supplierName,
        'last_restocked_at': lastRestockedAt?.toIso8601String(),
        'last_reconciled_at': lastReconciledAt?.toIso8601String(),
        'is_retail': isRetail,
      };
}

class InventoryLogEntry {
  final int id;
  final int itemId;
  final String itemName;
  final String actorName;
  final String actionType; // stock_in | reissue | retail_sale | reconcile
  final double changeQty;
  final double balanceAfter;
  final String issuedTo;
  final String referenceNo;
  final String note;
  final DateTime createdAt;

  InventoryLogEntry({
    required this.id,
    required this.itemId,
    required this.itemName,
    required this.actorName,
    required this.actionType,
    required this.changeQty,
    required this.balanceAfter,
    required this.issuedTo,
    required this.referenceNo,
    required this.note,
    required this.createdAt,
  });

  factory InventoryLogEntry.fromJson(Map<String, dynamic> j) => InventoryLogEntry(
        id: j['id'] ?? 0,
        itemId: j['item_id'] ?? 0,
        itemName: j['item_name'] ?? '',
        actorName: j['actor_name'] ?? 'Owner',
        actionType: j['action_type'] ?? 'stock_in',
        changeQty: (j['change_qty'] as num? ?? 0).toDouble(),
        balanceAfter: (j['balance_after'] as num? ?? 0).toDouble(),
        issuedTo: j['issued_to'] ?? '',
        referenceNo: j['reference_no'] ?? '',
        note: j['note'] ?? '',
        createdAt: DateTime.tryParse(j['created_at'] ?? '') ?? DateTime.now(),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'item_id': itemId,
        'item_name': itemName,
        'actor_name': actorName,
        'action_type': actionType,
        'change_qty': changeQty,
        'balance_after': balanceAfter,
        'issued_to': issuedTo,
        'reference_no': referenceNo,
        'note': note,
        'created_at': createdAt.toIso8601String(),
      };
}

class StockRequisitionItem {
  final int id;
  final int? inventoryItemId;
  final String itemName;
  final double requestedQty;
  final String unit;
  final String urgency;
  final String requestedByName;
  final int requestedById;
  final String note;
  String status; // pending | approved_restocked | ordered | rejected
  final DateTime createdAt;

  StockRequisitionItem({
    required this.id,
    this.inventoryItemId,
    required this.itemName,
    required this.requestedQty,
    required this.unit,
    required this.urgency,
    required this.requestedByName,
    this.requestedById = 0,
    required this.note,
    required this.status,
    required this.createdAt,
  });

  factory StockRequisitionItem.fromJson(Map<String, dynamic> j) => StockRequisitionItem(
        id: j['id'] ?? 0,
        inventoryItemId: j['inventory_item_id'],
        itemName: j['item_name'] ?? '',
        requestedQty: (j['requested_qty'] as num? ?? 1).toDouble(),
        unit: j['unit'] ?? 'pcs',
        urgency: j['urgency'] ?? 'normal',
        requestedByName: j['requested_by_name'] ?? '',
        requestedById: j['requested_by_id'] ?? 0,
        note: j['note'] ?? '',
        status: j['status'] ?? 'pending',
        createdAt: DateTime.tryParse(j['created_at'] ?? '') ?? DateTime.now(),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'inventory_item_id': inventoryItemId,
        'item_name': itemName,
        'requested_qty': requestedQty,
        'unit': unit,
        'urgency': urgency,
        'requested_by_name': requestedByName,
        'requested_by_id': requestedById,
        'note': note,
        'status': status,
        'created_at': createdAt.toIso8601String(),
      };
}

class BillCartItem {
  final String itemType;
  final ServiceItem? service;
  final InventoryProduct? product;
  int quantity;

  BillCartItem({
    required this.itemType,
    this.service,
    this.product,
    this.quantity = 1,
  });

  String get name => service?.name ?? product?.name ?? '';
  String get category => service?.category ?? product?.category ?? 'Retail';
  double get unitPrice => service?.price ?? product?.sellingPrice ?? 0;
  double get lineTotal => unitPrice * quantity;
}

class BillSummaryRecord {
  final int id;
  final String billNumber;
  final String tokenLabel;
  final int customerId;
  final String customerName;
  final String customerPhone;
  final int staffId;
  final String staffName;
  final int? technicianId;
  final String technicianName;
  double subtotal;
  double discountAmount;
  double totalAmount;
  double cashPaid;
  double upiPaid;
  String paymentMode;
  String paymentStatus; // pending | partial | paid
  String visitStatus; // checked_in | in_service | service_done | completed
  String paymentTiming; // before_service | after_service
  String upiQrUri;
  final List<String> itemNames;
  final List<Map<String, dynamic>> lineDetails;
  String thankYouMessage;
  String thankYouWhatsappUrl;
  final DateTime createdAt;

  BillSummaryRecord({
    required this.id,
    required this.billNumber,
    required this.tokenLabel,
    this.customerId = 0,
    required this.customerName,
    required this.customerPhone,
    this.staffId = 0,
    required this.staffName,
    this.technicianId,
    this.technicianName = 'Unassigned',
    this.subtotal = 0,
    this.discountAmount = 0,
    required this.totalAmount,
    required this.cashPaid,
    required this.upiPaid,
    required this.paymentMode,
    this.paymentStatus = 'paid',
    this.visitStatus = 'completed',
    this.paymentTiming = 'after_service',
    this.upiQrUri = '',
    required this.itemNames,
    this.lineDetails = const [],
    this.thankYouMessage = '',
    this.thankYouWhatsappUrl = '',
    required this.createdAt,
  });

  double get balanceDue => (totalAmount - cashPaid - upiPaid).clamp(0.0, totalAmount);
  bool get isPaid => paymentStatus == 'paid';
  bool get isCompleted => visitStatus == 'completed';

  factory BillSummaryRecord.fromJson(Map<String, dynamic> j) => BillSummaryRecord(
        id: j['id'] ?? 0,
        billNumber: j['bill_number'] ?? '',
        tokenLabel: j['token_label'] ?? 'Token #01',
        customerId: j['customer_id'] ?? 0,
        customerName: j['customer_name'] ?? 'Guest',
        customerPhone: j['customer_phone'] ?? '',
        staffId: j['staff_id'] ?? 0,
        staffName: j['staff_name'] ?? 'Staff',
        technicianId: j['technician_id'],
        technicianName: j['technician_name'] ?? 'Unassigned',
        subtotal: (j['subtotal'] as num? ?? j['total_amount'] ?? 0).toDouble(),
        discountAmount: (j['discount_amount'] as num? ?? 0).toDouble(),
        totalAmount: (j['total_amount'] as num? ?? 0).toDouble(),
        cashPaid: (j['cash_paid'] as num? ?? 0).toDouble(),
        upiPaid: (j['upi_paid'] as num? ?? 0).toDouble(),
        paymentMode: j['payment_mode'] ?? 'pending',
        paymentStatus: j['payment_status'] ?? 'paid',
        visitStatus: j['visit_status'] ?? 'completed',
        paymentTiming: j['payment_timing'] ?? 'after_service',
        upiQrUri: j['upi_qr_uri'] ?? '',
        itemNames: List<String>.from(j['items'] ?? []),
        lineDetails: List<Map<String, dynamic>>.from(j['line_details'] ?? []),
        thankYouMessage: j['thank_you_message'] ?? '',
        thankYouWhatsappUrl: j['thank_you_whatsapp_url'] ?? '',
        createdAt: DateTime.tryParse(j['created_at'] ?? '') ?? DateTime.now(),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'bill_number': billNumber,
        'token_label': tokenLabel,
        'customer_id': customerId,
        'customer_name': customerName,
        'customer_phone': customerPhone,
        'staff_id': staffId,
        'staff_name': staffName,
        'technician_id': technicianId,
        'technician_name': technicianName,
        'subtotal': subtotal,
        'discount_amount': discountAmount,
        'total_amount': totalAmount,
        'cash_paid': cashPaid,
        'upi_paid': upiPaid,
        'payment_mode': paymentMode,
        'payment_status': paymentStatus,
        'visit_status': visitStatus,
        'payment_timing': paymentTiming,
        'upi_qr_uri': upiQrUri,
        'items': itemNames,
        'line_details': lineDetails,
        'thank_you_message': thankYouMessage,
        'thank_you_whatsapp_url': thankYouWhatsappUrl,
        'created_at': createdAt.toIso8601String(),
      };
}

class ReminderItem {
  final int id;
  final int customerId;
  final int serviceId;
  final String customerName;
  final String customerPhone;
  final String serviceName;
  final String followUpService;
  final int reminderDays;
  final String serviceDate;
  final String dueDate;
  final int daysOverdue;
  String messageText;
  final String whatsappUrl;
  String status;
  DateTime? sentAt;

  ReminderItem({
    required this.id,
    this.customerId = 0,
    this.serviceId = 0,
    required this.customerName,
    required this.customerPhone,
    required this.serviceName,
    required this.followUpService,
    required this.reminderDays,
    required this.serviceDate,
    required this.dueDate,
    required this.daysOverdue,
    required this.messageText,
    required this.whatsappUrl,
    required this.status,
    this.sentAt,
  });

  factory ReminderItem.fromJson(Map<String, dynamic> j) => ReminderItem(
        id: j['id'] ?? 0,
        customerId: j['customer_id'] ?? 0,
        serviceId: j['service_id'] ?? 0,
        customerName: j['customer_name'] ?? '',
        customerPhone: j['customer_phone'] ?? '',
        serviceName: j['service_name'] ?? '',
        followUpService: j['follow_up_service'] ?? '',
        reminderDays: j['reminder_days'] ?? 20,
        serviceDate: j['service_date'] ?? '',
        dueDate: j['due_date'] ?? '',
        daysOverdue: j['days_overdue'] ?? 0,
        messageText: j['message_text'] ?? '',
        whatsappUrl: j['whatsapp_url'] ?? '',
        status: j['status'] ?? 'pending',
        sentAt: j['sent_at'] != null ? DateTime.tryParse(j['sent_at']) : null,
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'customer_id': customerId,
        'service_id': serviceId,
        'customer_name': customerName,
        'customer_phone': customerPhone,
        'service_name': serviceName,
        'follow_up_service': followUpService,
        'reminder_days': reminderDays,
        'service_date': serviceDate,
        'due_date': dueDate,
        'days_overdue': daysOverdue,
        'message_text': messageText,
        'whatsapp_url': whatsappUrl,
        'status': status,
        'sent_at': sentAt?.toIso8601String(),
      };
}

class OfferCampaignModel {
  final int id;
  final String title;
  final String discountLabel;
  final String messageText;
  final String targetAudience;
  final int totalTargets;
  int sentCount;
  final DateTime createdAt;

  OfferCampaignModel({
    required this.id,
    required this.title,
    required this.discountLabel,
    required this.messageText,
    required this.targetAudience,
    required this.totalTargets,
    required this.sentCount,
    required this.createdAt,
  });

  factory OfferCampaignModel.fromJson(Map<String, dynamic> j) => OfferCampaignModel(
        id: j['id'] ?? 0,
        title: j['title'] ?? '',
        discountLabel: j['discount_label'] ?? '',
        messageText: j['message_text'] ?? '',
        targetAudience: j['target_audience'] ?? 'all',
        totalTargets: j['total_targets'] ?? 0,
        sentCount: j['sent_count'] ?? 0,
        createdAt: DateTime.tryParse(j['created_at'] ?? '') ?? DateTime.now(),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'title': title,
        'discount_label': discountLabel,
        'message_text': messageText,
        'target_audience': targetAudience,
        'total_targets': totalTargets,
        'sent_count': sentCount,
        'created_at': createdAt.toIso8601String(),
      };
}

class OfferTarget {
  final int customerId;
  final String customerName;
  final String customerPhone;
  final String messageText;
  final String whatsappUrl;
  bool sent;

  OfferTarget({
    required this.customerId,
    required this.customerName,
    required this.customerPhone,
    required this.messageText,
    required this.whatsappUrl,
    this.sent = false,
  });

  factory OfferTarget.fromJson(Map<String, dynamic> j) => OfferTarget(
        customerId: j['customer_id'] ?? 0,
        customerName: j['customer_name'] ?? '',
        customerPhone: j['customer_phone'] ?? '',
        messageText: j['message_text'] ?? '',
        whatsappUrl: j['whatsapp_url'] ?? '',
      );
}

class TrendPoint {
  final String label;
  final double revenue;
  final int bills;

  TrendPoint({required this.label, required this.revenue, required this.bills});

  factory TrendPoint.fromJson(Map<String, dynamic> j) => TrendPoint(
        label: j['label'] ?? '',
        revenue: (j['revenue'] as num? ?? 0).toDouble(),
        bills: j['bills'] ?? 0,
      );
}

class DashboardStats {
  final double todayRevenue;
  final double todayCash;
  final double todayUpi;
  final int todayBillsCount;
  final int activeVisitsCount;
  final int preBookingsCount;
  final int pendingStockRequestsCount;
  final int dueRemindersCount;
  final int lowStockCount;
  final int totalCustomers;
  final List<TrendPoint> weeklyTrend;

  DashboardStats({
    required this.todayRevenue,
    required this.todayCash,
    required this.todayUpi,
    required this.todayBillsCount,
    required this.activeVisitsCount,
    required this.preBookingsCount,
    required this.pendingStockRequestsCount,
    required this.dueRemindersCount,
    required this.lowStockCount,
    required this.totalCustomers,
    required this.weeklyTrend,
  });

  factory DashboardStats.fromJson(Map<String, dynamic> j) => DashboardStats(
        todayRevenue: (j['today_revenue'] as num? ?? 0).toDouble(),
        todayCash: (j['today_cash'] as num? ?? 0).toDouble(),
        todayUpi: (j['today_upi'] as num? ?? 0).toDouble(),
        todayBillsCount: j['today_bills_count'] ?? 0,
        activeVisitsCount: j['active_visits_count'] ?? 0,
        preBookingsCount: j['pre_bookings_count'] ?? 0,
        pendingStockRequestsCount: j['pending_stock_requests_count'] ?? 0,
        dueRemindersCount: j['due_reminders_count'] ?? 0,
        lowStockCount: j['low_stock_count'] ?? 0,
        totalCustomers: j['total_customers'] ?? 0,
        weeklyTrend: (j['weekly_trend'] as List? ?? []).map((e) => TrendPoint.fromJson(e)).toList(),
      );
}

class DetailedReportData {
  final String period;
  final double totalRevenue;
  final int billsCount;
  final double averageBillValue;
  final double cashTotal;
  final double upiTotal;
  final double discountTotal;
  final List<Map<String, dynamic>> categoryBreakdown;
  final List<Map<String, dynamic>> topServices;
  final List<Map<String, dynamic>> staffPerformance;
  final double inventoryValuation;
  final List<Map<String, dynamic>> lowStockItems;
  final Map<String, dynamic> reminderSummary;

  DetailedReportData({
    required this.period,
    required this.totalRevenue,
    required this.billsCount,
    required this.averageBillValue,
    required this.cashTotal,
    required this.upiTotal,
    required this.discountTotal,
    required this.categoryBreakdown,
    required this.topServices,
    required this.staffPerformance,
    required this.inventoryValuation,
    required this.lowStockItems,
    required this.reminderSummary,
  });

  factory DetailedReportData.fromJson(Map<String, dynamic> j) => DetailedReportData(
        period: j['period'] ?? '30d',
        totalRevenue: (j['total_revenue'] as num? ?? 0).toDouble(),
        billsCount: j['bills_count'] ?? 0,
        averageBillValue: (j['average_bill_value'] as num? ?? 0).toDouble(),
        cashTotal: (j['cash_total'] as num? ?? 0).toDouble(),
        upiTotal: (j['upi_total'] as num? ?? 0).toDouble(),
        discountTotal: (j['discount_total'] as num? ?? 0).toDouble(),
        categoryBreakdown: List<Map<String, dynamic>>.from(j['category_breakdown'] ?? []),
        topServices: List<Map<String, dynamic>>.from(j['top_services'] ?? []),
        staffPerformance: List<Map<String, dynamic>>.from(j['staff_performance'] ?? []),
        inventoryValuation: (j['inventory_valuation'] as num? ?? 0).toDouble(),
        lowStockItems: List<Map<String, dynamic>>.from(j['low_stock_items'] ?? []),
        reminderSummary: Map<String, dynamic>.from(j['reminder_summary'] ?? {}),
      );
}
