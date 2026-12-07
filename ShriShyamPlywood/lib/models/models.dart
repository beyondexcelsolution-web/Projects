import 'dart:convert';

/// Modules governed by Admin/Employee Role-Based Access Control.
enum AppModule {
  dashboard('dashboard', 'Dashboard & Financials'),
  inventory('inventory', 'Products & Masters'),
  stock('stock', 'Stock In / Out'),
  sales('sales', 'Sales & Billing'),
  reports('reports', 'Reports & Analytics'),
  backup('backup', 'Local Backup & Settings');

  final String key;
  final String label;
  const AppModule(this.key, this.label);
}

class ModulePermission {
  final bool view;
  final bool create;
  final bool edit;
  final bool delete;

  const ModulePermission({
    this.view = true,
    this.create = false,
    this.edit = false,
    this.delete = false,
  });

  factory ModulePermission.full() => const ModulePermission(
        view: true,
        create: true,
        edit: true,
        delete: true,
      );

  factory ModulePermission.fromMap(Map<String, dynamic>? map) {
    if (map == null) return const ModulePermission();
    return ModulePermission(
      view: map['view'] == true || map['view'] == 1,
      create: map['create'] == true || map['create'] == 1,
      edit: map['edit'] == true || map['edit'] == 1,
      delete: map['delete'] == true || map['delete'] == 1,
    );
  }

  Map<String, dynamic> toMap() => {
        'view': view,
        'create': create,
        'edit': edit,
        'delete': delete,
      };

  ModulePermission copyWith({
    bool? view,
    bool? create,
    bool? edit,
    bool? delete,
  }) {
    return ModulePermission(
      view: view ?? this.view,
      create: create ?? this.create,
      edit: edit ?? this.edit,
      delete: delete ?? this.delete,
    );
  }
}

class AppUser {
  final int? id;
  final String staffId;
  final String name;
  final String phone;
  final String role; // 'admin' or 'employee'
  final String designation;
  final String pin;
  final bool isActive;
  final bool canViewCostAndProfit;
  final Map<String, ModulePermission> permissions;
  final DateTime createdAt;

  const AppUser({
    this.id,
    this.staffId = '',
    required this.name,
    this.phone = '',
    required this.role,
    this.designation = 'Staff',
    required this.pin,
    this.isActive = true,
    this.canViewCostAndProfit = false,
    required this.permissions,
    required this.createdAt,
  });

  bool get isAdmin => role == 'admin';
  String get effectiveStaffId => staffId.trim().isNotEmpty
      ? staffId.trim()
      : (isAdmin ? 'ADMIN' : 'EMP-${(id ?? 1).toString().padLeft(2, '0')}');

  ModulePermission permissionFor(AppModule module) {
    if (isAdmin) return ModulePermission.full();
    return permissions[module.key] ?? const ModulePermission(view: false);
  }

  factory AppUser.adminDefault() {
    final perms = {
      for (final m in AppModule.values) m.key: ModulePermission.full(),
    };
    return AppUser(
      id: 1,
      staffId: 'admin',
      name: 'Owner (Admin)',
      phone: '9876543210',
      role: 'admin',
      designation: 'Client Admin',
      pin: 'admin@1234',
      isActive: true,
      canViewCostAndProfit: true,
      permissions: perms,
      createdAt: DateTime.now(),
    );
  }

  factory AppUser.fromDb(Map<String, dynamic> row) {
    final decoded = jsonDecode(row['permissions_json'] as String? ?? '{}')
        as Map<String, dynamic>;
    final perms = <String, ModulePermission>{};
    for (final m in AppModule.values) {
      perms[m.key] = ModulePermission.fromMap(
        decoded[m.key] as Map<String, dynamic>?,
      );
    }
    return AppUser(
      id: row['id'] as int?,
      staffId: row['staff_id'] as String? ?? '',
      name: row['name'] as String,
      phone: row['phone'] as String? ?? '',
      role: row['role'] as String? ?? 'employee',
      designation: row['designation'] as String? ?? 'Godown Staff',
      pin: row['pin'] as String? ?? '0000',
      isActive: (row['is_active'] as int? ?? 1) == 1,
      canViewCostAndProfit: (row['can_view_profit'] as int? ?? 0) == 1,
      permissions: perms,
      createdAt: DateTime.tryParse(row['created_at'] as String? ?? '') ??
          DateTime.now(),
    );
  }

  Map<String, dynamic> toDb() => {
        if (id != null) 'id': id,
        'staff_id': staffId,
        'name': name,
        'phone': phone,
        'role': role,
        'designation': designation,
        'pin': pin,
        'is_active': isActive ? 1 : 0,
        'can_view_profit': canViewCostAndProfit ? 1 : 0,
        'permissions_json': jsonEncode({
          for (final entry in permissions.entries) entry.key: entry.value.toMap(),
        }),
        'created_at': createdAt.toIso8601String(),
      };

  AppUser copyWith({
    int? id,
    String? staffId,
    String? name,
    String? phone,
    String? role,
    String? designation,
    String? pin,
    bool? isActive,
    bool? canViewCostAndProfit,
    Map<String, ModulePermission>? permissions,
    DateTime? createdAt,
  }) {
    return AppUser(
      id: id ?? this.id,
      staffId: staffId ?? this.staffId,
      name: name ?? this.name,
      phone: phone ?? this.phone,
      role: role ?? this.role,
      designation: designation ?? this.designation,
      pin: pin ?? this.pin,
      isActive: isActive ?? this.isActive,
      canViewCostAndProfit: canViewCostAndProfit ?? this.canViewCostAndProfit,
      permissions: permissions ?? this.permissions,
      createdAt: createdAt ?? this.createdAt,
    );
  }
}

class PlywoodProduct {
  final int? id;
  final String name;
  final String sku; // Code / Code No
  final String category;
  final String subCategory;
  final String brand;
  final String hsnCode;
  final String colour;
  final String design;
  final String materialName;
  final String thickness;
  final String sheetSize;
  final double lengthFt;
  final double widthFt;
  final String grade;
  final String godownLocation;
  final String rackBay;
  final String unitLabel;
  final int stockQty;
  final int minStockAlert;
  final double purchaseRate;
  final double sellingRate;
  final Map<String, String> customFields;
  final String notes;
  final DateTime updatedAt;

  const PlywoodProduct({
    this.id,
    required this.name,
    this.sku = '',
    required this.category,
    this.subCategory = '',
    required this.brand,
    this.hsnCode = '',
    this.colour = '',
    this.design = '',
    this.materialName = '',
    this.thickness = '',
    this.sheetSize = '',
    this.lengthFt = 0,
    this.widthFt = 0,
    this.grade = '',
    required this.godownLocation,
    this.rackBay = '',
    this.unitLabel = 'Sheets',
    required this.stockQty,
    this.minStockAlert = 15,
    required this.purchaseRate,
    required this.sellingRate,
    this.customFields = const {},
    this.notes = '',
    required this.updatedAt,
  });

  double get sqFtPerSheet => lengthFt * widthFt;
  double get totalSqFt => stockQty * sqFtPerSheet;
  double get sellingRatePerSqFt =>
      sqFtPerSheet > 0 ? sellingRate / sqFtPerSheet : 0;
  double get purchaseRatePerSqFt =>
      sqFtPerSheet > 0 ? purchaseRate / sqFtPerSheet : 0;
  double get stockCostValue => stockQty * purchaseRate;
  double get stockRetailValue => stockQty * sellingRate;
  bool get isLowStock => stockQty <= minStockAlert;
  bool get isOutOfStock => stockQty <= 0;

  static String buildDisplayName({
    required String category,
    required String brand,
    String subCategory = '',
    String colour = '',
    String materialName = '',
    String design = '',
    String grade = '',
    String thickness = '',
    String sheetSize = '',
    String code = '',
  }) {
    final head = [brand.trim(), category.trim(), subCategory.trim()]
        .where((e) => e.isNotEmpty)
        .join(' • ');
    final specs = [
      materialName.trim(),
      design.trim(),
      colour.trim(),
      grade.trim(),
      thickness.trim(),
      sheetSize.trim(),
      code.trim(),
    ].where((e) => e.isNotEmpty).join(' • ');
    if (head.isEmpty) return specs.isEmpty ? 'Item' : specs;
    return specs.isEmpty ? head : '$head ($specs)';
  }

  factory PlywoodProduct.fromDb(Map<String, dynamic> row) {
    Map<String, String> custom = {};
    try {
      final rawCustom =
          jsonDecode(row['custom_fields_json'] as String? ?? '{}')
              as Map<String, dynamic>;
      custom = rawCustom.map((k, v) => MapEntry(k, v.toString()));
    } catch (_) {}

    return PlywoodProduct(
      id: row['id'] as int?,
      name: row['name'] as String,
      sku: row['sku'] as String? ?? '',
      category: row['category'] as String? ?? 'PLY WOOD',
      subCategory: row['sub_category'] as String? ?? '',
      brand: row['brand'] as String? ?? '',
      hsnCode: row['hsn_code'] as String? ?? '',
      colour: row['colour'] as String? ?? '',
      design: row['design'] as String? ?? '',
      materialName: row['material_name'] as String? ?? '',
      thickness: row['thickness'] as String? ?? '',
      sheetSize: row['sheet_size'] as String? ?? '',
      lengthFt: (row['length_ft'] as num? ?? 0).toDouble(),
      widthFt: (row['width_ft'] as num? ?? 0).toDouble(),
      grade: row['grade'] as String? ?? '',
      godownLocation: row['godown_location'] as String? ?? 'Main Godown',
      rackBay: row['rack_bay'] as String? ?? '',
      unitLabel: row['unit_label'] as String? ?? 'Sheets',
      stockQty: row['stock_qty'] as int? ?? 0,
      minStockAlert: row['min_stock_alert'] as int? ?? 15,
      purchaseRate: (row['purchase_rate'] as num? ?? 0).toDouble(),
      sellingRate: (row['selling_rate'] as num? ?? 0).toDouble(),
      customFields: custom,
      notes: row['notes'] as String? ?? '',
      updatedAt: DateTime.tryParse(row['updated_at'] as String? ?? '') ??
          DateTime.now(),
    );
  }

  Map<String, dynamic> toDb() => {
        if (id != null) 'id': id,
        'name': name,
        'sku': sku,
        'category': category,
        'sub_category': subCategory,
        'brand': brand,
        'hsn_code': hsnCode,
        'colour': colour,
        'design': design,
        'material_name': materialName,
        'thickness': thickness,
        'sheet_size': sheetSize,
        'length_ft': lengthFt,
        'width_ft': widthFt,
        'grade': grade,
        'godown_location': godownLocation,
        'rack_bay': rackBay,
        'unit_label': unitLabel,
        'stock_qty': stockQty,
        'min_stock_alert': minStockAlert,
        'purchase_rate': purchaseRate,
        'selling_rate': sellingRate,
        'custom_fields_json': jsonEncode(customFields),
        'notes': notes,
        'updated_at': updatedAt.toIso8601String(),
      };

  PlywoodProduct copyWith({
    int? id,
    String? name,
    String? sku,
    String? category,
    String? subCategory,
    String? brand,
    String? hsnCode,
    String? colour,
    String? design,
    String? materialName,
    String? thickness,
    String? sheetSize,
    double? lengthFt,
    double? widthFt,
    String? grade,
    String? godownLocation,
    String? rackBay,
    String? unitLabel,
    int? stockQty,
    int? minStockAlert,
    double? purchaseRate,
    double? sellingRate,
    Map<String, String>? customFields,
    String? notes,
    DateTime? updatedAt,
  }) {
    return PlywoodProduct(
      id: id ?? this.id,
      name: name ?? this.name,
      sku: sku ?? this.sku,
      category: category ?? this.category,
      subCategory: subCategory ?? this.subCategory,
      brand: brand ?? this.brand,
      hsnCode: hsnCode ?? this.hsnCode,
      colour: colour ?? this.colour,
      design: design ?? this.design,
      materialName: materialName ?? this.materialName,
      thickness: thickness ?? this.thickness,
      sheetSize: sheetSize ?? this.sheetSize,
      lengthFt: lengthFt ?? this.lengthFt,
      widthFt: widthFt ?? this.widthFt,
      grade: grade ?? this.grade,
      godownLocation: godownLocation ?? this.godownLocation,
      rackBay: rackBay ?? this.rackBay,
      unitLabel: unitLabel ?? this.unitLabel,
      stockQty: stockQty ?? this.stockQty,
      minStockAlert: minStockAlert ?? this.minStockAlert,
      purchaseRate: purchaseRate ?? this.purchaseRate,
      sellingRate: sellingRate ?? this.sellingRate,
      customFields: customFields ?? this.customFields,
      notes: notes ?? this.notes,
      updatedAt: updatedAt ?? this.updatedAt,
    );
  }
}

class StockMovement {
  final int? id;
  final int productId;
  final String productName;
  final String type; // 'IN', 'OUT', 'DAMAGE', 'TRANSFER', 'ADJUSTMENT'
  final int quantity;
  final double sqFtTotal;
  final String godownLocation;
  final String referenceType; // 'MANUAL', 'SALE', 'PURCHASE', 'DAMAGE'
  final int? referenceId;
  final String referenceCode;
  final String partyName;
  final String notes;
  final String createdBy;
  final DateTime createdAt;

  const StockMovement({
    this.id,
    required this.productId,
    required this.productName,
    required this.type,
    required this.quantity,
    required this.sqFtTotal,
    required this.godownLocation,
    this.referenceType = 'MANUAL',
    this.referenceId,
    this.referenceCode = '',
    this.partyName = '',
    this.notes = '',
    required this.createdBy,
    required this.createdAt,
  });

  bool get isIncoming => type == 'IN';

  factory StockMovement.fromDb(Map<String, dynamic> row) {
    return StockMovement(
      id: row['id'] as int?,
      productId: row['product_id'] as int,
      productName: row['product_name'] as String? ?? 'Item',
      type: row['type'] as String? ?? 'IN',
      quantity: row['quantity'] as int? ?? 0,
      sqFtTotal: (row['sqft_total'] as num? ?? 0).toDouble(),
      godownLocation: row['godown_location'] as String? ?? 'Main Godown',
      referenceType: row['reference_type'] as String? ?? 'MANUAL',
      referenceId: row['reference_id'] as int?,
      referenceCode: row['reference_code'] as String? ?? '',
      partyName: row['party_name'] as String? ?? '',
      notes: row['notes'] as String? ?? '',
      createdBy: row['created_by'] as String? ?? 'Admin',
      createdAt: DateTime.tryParse(row['created_at'] as String? ?? '') ??
          DateTime.now(),
    );
  }

  Map<String, dynamic> toDb() => {
        if (id != null) 'id': id,
        'product_id': productId,
        'product_name': productName,
        'type': type,
        'quantity': quantity,
        'sqft_total': sqFtTotal,
        'godown_location': godownLocation,
        'reference_type': referenceType,
        'reference_id': referenceId,
        'reference_code': referenceCode,
        'party_name': partyName,
        'notes': notes,
        'created_by': createdBy,
        'created_at': createdAt.toIso8601String(),
      };
}

class ClientParty {
  final int? id;
  final String name;
  final String businessName;
  final String phone;
  final String email;
  final String gstin;
  final String address;
  final String clientType;
  final double creditLimit;
  final double outstandingBalance;
  final String notes;
  final DateTime createdAt;

  const ClientParty({
    this.id,
    required this.name,
    this.businessName = '',
    required this.phone,
    this.email = '',
    this.gstin = '',
    this.address = '',
    this.clientType = 'Contractor',
    this.creditLimit = 100000,
    this.outstandingBalance = 0,
    this.notes = '',
    required this.createdAt,
  });

  factory ClientParty.fromDb(Map<String, dynamic> row) {
    return ClientParty(
      id: row['id'] as int?,
      name: row['name'] as String,
      businessName: row['business_name'] as String? ?? '',
      phone: row['phone'] as String? ?? '',
      email: row['email'] as String? ?? '',
      gstin: row['gstin'] as String? ?? '',
      address: row['address'] as String? ?? '',
      clientType: row['client_type'] as String? ?? 'Contractor',
      creditLimit: (row['credit_limit'] as num? ?? 100000).toDouble(),
      outstandingBalance: (row['outstanding_balance'] as num? ?? 0).toDouble(),
      notes: row['notes'] as String? ?? '',
      createdAt: DateTime.tryParse(row['created_at'] as String? ?? '') ??
          DateTime.now(),
    );
  }

  Map<String, dynamic> toDb() => {
        if (id != null) 'id': id,
        'name': name,
        'business_name': businessName,
        'phone': phone,
        'email': email,
        'gstin': gstin,
        'address': address,
        'client_type': clientType,
        'credit_limit': creditLimit,
        'outstanding_balance': outstandingBalance,
        'notes': notes,
        'created_at': createdAt.toIso8601String(),
      };

  ClientParty copyWith({
    int? id,
    String? name,
    String? businessName,
    String? phone,
    String? email,
    String? gstin,
    String? address,
    String? clientType,
    double? creditLimit,
    double? outstandingBalance,
    String? notes,
    DateTime? createdAt,
  }) {
    return ClientParty(
      id: id ?? this.id,
      name: name ?? this.name,
      businessName: businessName ?? this.businessName,
      phone: phone ?? this.phone,
      email: email ?? this.email,
      gstin: gstin ?? this.gstin,
      address: address ?? this.address,
      clientType: clientType ?? this.clientType,
      creditLimit: creditLimit ?? this.creditLimit,
      outstandingBalance: outstandingBalance ?? this.outstandingBalance,
      notes: notes ?? this.notes,
      createdAt: createdAt ?? this.createdAt,
    );
  }
}

class VendorParty {
  final int? id;
  final String companyName;
  final String contactPerson;
  final String phone;
  final String gstin;
  final String address;
  final String brandsSupplied;
  final double payableBalance;
  final String notes;
  final DateTime createdAt;

  const VendorParty({
    this.id,
    required this.companyName,
    this.contactPerson = '',
    required this.phone,
    this.gstin = '',
    this.address = '',
    this.brandsSupplied = '',
    this.payableBalance = 0,
    this.notes = '',
    required this.createdAt,
  });

  factory VendorParty.fromDb(Map<String, dynamic> row) {
    return VendorParty(
      id: row['id'] as int?,
      companyName: row['company_name'] as String,
      contactPerson: row['contact_person'] as String? ?? '',
      phone: row['phone'] as String? ?? '',
      gstin: row['gstin'] as String? ?? '',
      address: row['address'] as String? ?? '',
      brandsSupplied: row['brands_supplied'] as String? ?? '',
      payableBalance: (row['payable_balance'] as num? ?? 0).toDouble(),
      notes: row['notes'] as String? ?? '',
      createdAt: DateTime.tryParse(row['created_at'] as String? ?? '') ??
          DateTime.now(),
    );
  }

  Map<String, dynamic> toDb() => {
        if (id != null) 'id': id,
        'company_name': companyName,
        'contact_person': contactPerson,
        'phone': phone,
        'gstin': gstin,
        'address': address,
        'brands_supplied': brandsSupplied,
        'payable_balance': payableBalance,
        'notes': notes,
        'created_at': createdAt.toIso8601String(),
      };

  VendorParty copyWith({
    int? id,
    String? companyName,
    String? contactPerson,
    String? phone,
    String? gstin,
    String? address,
    String? brandsSupplied,
    double? payableBalance,
    String? notes,
    DateTime? createdAt,
  }) {
    return VendorParty(
      id: id ?? this.id,
      companyName: companyName ?? this.companyName,
      contactPerson: contactPerson ?? this.contactPerson,
      phone: phone ?? this.phone,
      gstin: gstin ?? this.gstin,
      address: address ?? this.address,
      brandsSupplied: brandsSupplied ?? this.brandsSupplied,
      payableBalance: payableBalance ?? this.payableBalance,
      notes: notes ?? this.notes,
      createdAt: createdAt ?? this.createdAt,
    );
  }
}

class BrandItem {
  final int? id;
  final String name;
  final String notes;
  final DateTime createdAt;

  const BrandItem({
    this.id,
    required this.name,
    this.notes = '',
    required this.createdAt,
  });

  factory BrandItem.fromDb(Map<String, dynamic> row) {
    return BrandItem(
      id: row['id'] as int?,
      name: row['name'] as String,
      notes: row['notes'] as String? ?? '',
      createdAt: DateTime.tryParse(row['created_at'] as String? ?? '') ??
          DateTime.now(),
    );
  }

  Map<String, dynamic> toDb() => {
        if (id != null) 'id': id,
        'name': name,
        'notes': notes,
        'created_at': createdAt.toIso8601String(),
      };

  BrandItem copyWith({
    int? id,
    String? name,
    String? notes,
    DateTime? createdAt,
  }) {
    return BrandItem(
      id: id ?? this.id,
      name: name ?? this.name,
      notes: notes ?? this.notes,
      createdAt: createdAt ?? this.createdAt,
    );
  }
}

class OrderLineItem {
  final int? id;
  final int productId;
  final String productName;
  final String thickness;
  final String sheetSize;
  final int quantity;
  final double sqFtPerSheet;
  final double unitRate;
  final double costRate;

  const OrderLineItem({
    this.id,
    required this.productId,
    required this.productName,
    required this.thickness,
    required this.sheetSize,
    required this.quantity,
    required this.sqFtPerSheet,
    required this.unitRate,
    this.costRate = 0,
  });

  double get totalSqFt => quantity * sqFtPerSheet;
  double get lineTotal => quantity * unitRate;
  double get lineCost => quantity * costRate;

  factory OrderLineItem.fromMap(Map<String, dynamic> map) {
    return OrderLineItem(
      id: map['id'] as int?,
      productId: map['product_id'] as int,
      productName: map['product_name'] as String,
      thickness: map['thickness'] as String? ?? '',
      sheetSize: map['sheet_size'] as String? ?? '',
      quantity: map['quantity'] as int? ?? 1,
      sqFtPerSheet: (map['sqft_per_sheet'] as num? ?? 0).toDouble(),
      unitRate: (map['unit_rate'] as num? ?? 0).toDouble(),
      costRate: (map['cost_rate'] as num? ?? 0).toDouble(),
    );
  }

  Map<String, dynamic> toMap() => {
        if (id != null) 'id': id,
        'product_id': productId,
        'product_name': productName,
        'thickness': thickness,
        'sheet_size': sheetSize,
        'quantity': quantity,
        'sqft_per_sheet': sqFtPerSheet,
        'unit_rate': unitRate,
        'cost_rate': costRate,
      };
}

class SaleOrder {
  final int? id;
  final String invoiceNo;
  final int? clientId;
  final String clientName;
  final DateTime saleDate;
  final double subtotal;
  final double discount;
  final double gstPercent;
  final double gstAmount;
  final double transportCharges;
  final double totalAmount;
  final double paidAmount;
  final String paymentMode;
  final String paymentStatus;
  final String vehicleNo;
  final String notes;
  final String createdBy;
  final List<OrderLineItem> items;

  const SaleOrder({
    this.id,
    required this.invoiceNo,
    this.clientId,
    required this.clientName,
    required this.saleDate,
    required this.subtotal,
    this.discount = 0,
    this.gstPercent = 0,
    this.gstAmount = 0,
    this.transportCharges = 0,
    required this.totalAmount,
    required this.paidAmount,
    this.paymentMode = 'Cash',
    required this.paymentStatus,
    this.vehicleNo = '',
    this.notes = '',
    required this.createdBy,
    this.items = const [],
  });

  double get dueAmount => (totalAmount - paidAmount).clamp(0, double.infinity);
  int get totalSheets => items.fold(0, (s, e) => s + e.quantity);
  double get totalSqFt => items.fold(0.0, (s, e) => s + e.totalSqFt);
  double get estimatedCost => items.fold(0.0, (s, e) => s + e.lineCost);
  double get estimatedProfit => (subtotal - discount) - estimatedCost;

  factory SaleOrder.fromDb(Map<String, dynamic> row) {
    final rawItems = jsonDecode(row['items_json'] as String? ?? '[]')
        as List<dynamic>;
    return SaleOrder(
      id: row['id'] as int?,
      invoiceNo: row['invoice_no'] as String,
      clientId: row['client_id'] as int?,
      clientName: row['client_name'] as String,
      saleDate: DateTime.tryParse(row['sale_date'] as String? ?? '') ??
          DateTime.now(),
      subtotal: (row['subtotal'] as num? ?? 0).toDouble(),
      discount: (row['discount'] as num? ?? 0).toDouble(),
      gstPercent: (row['gst_percent'] as num? ?? 0).toDouble(),
      gstAmount: (row['gst_amount'] as num? ?? 0).toDouble(),
      transportCharges: (row['transport_charges'] as num? ?? 0).toDouble(),
      totalAmount: (row['total_amount'] as num? ?? 0).toDouble(),
      paidAmount: (row['paid_amount'] as num? ?? 0).toDouble(),
      paymentMode: row['payment_mode'] as String? ?? 'Cash',
      paymentStatus: row['payment_status'] as String? ?? 'Paid',
      vehicleNo: row['vehicle_no'] as String? ?? '',
      notes: row['notes'] as String? ?? '',
      createdBy: row['created_by'] as String? ?? 'Admin',
      items: rawItems
          .map((e) => OrderLineItem.fromMap(e as Map<String, dynamic>))
          .toList(),
    );
  }

  Map<String, dynamic> toDb() => {
        if (id != null) 'id': id,
        'invoice_no': invoiceNo,
        'client_id': clientId,
        'client_name': clientName,
        'sale_date': saleDate.toIso8601String(),
        'subtotal': subtotal,
        'discount': discount,
        'gst_percent': gstPercent,
        'gst_amount': gstAmount,
        'transport_charges': transportCharges,
        'total_amount': totalAmount,
        'paid_amount': paidAmount,
        'payment_mode': paymentMode,
        'payment_status': paymentStatus,
        'vehicle_no': vehicleNo,
        'notes': notes,
        'created_by': createdBy,
        'items_json': jsonEncode(items.map((e) => e.toMap()).toList()),
      };
}

class PurchaseOrder {
  final int? id;
  final String billNo;
  final int? vendorId;
  final String vendorName;
  final DateTime purchaseDate;
  final double subtotal;
  final double gstAmount;
  final double freightCharges;
  final double totalAmount;
  final double paidAmount;
  final String paymentStatus;
  final String godownLocation;
  final String notes;
  final String createdBy;
  final List<OrderLineItem> items;

  const PurchaseOrder({
    this.id,
    required this.billNo,
    this.vendorId,
    required this.vendorName,
    required this.purchaseDate,
    required this.subtotal,
    this.gstAmount = 0,
    this.freightCharges = 0,
    required this.totalAmount,
    required this.paidAmount,
    required this.paymentStatus,
    this.godownLocation = 'Main Godown',
    this.notes = '',
    required this.createdBy,
    this.items = const [],
  });

  double get dueAmount => (totalAmount - paidAmount).clamp(0, double.infinity);
  int get totalSheets => items.fold(0, (s, e) => s + e.quantity);
  double get totalSqFt => items.fold(0.0, (s, e) => s + e.totalSqFt);

  factory PurchaseOrder.fromDb(Map<String, dynamic> row) {
    final rawItems = jsonDecode(row['items_json'] as String? ?? '[]')
        as List<dynamic>;
    return PurchaseOrder(
      id: row['id'] as int?,
      billNo: row['bill_no'] as String,
      vendorId: row['vendor_id'] as int?,
      vendorName: row['vendor_name'] as String,
      purchaseDate: DateTime.tryParse(row['purchase_date'] as String? ?? '') ??
          DateTime.now(),
      subtotal: (row['subtotal'] as num? ?? 0).toDouble(),
      gstAmount: (row['gst_amount'] as num? ?? 0).toDouble(),
      freightCharges: (row['freight_charges'] as num? ?? 0).toDouble(),
      totalAmount: (row['total_amount'] as num? ?? 0).toDouble(),
      paidAmount: (row['paid_amount'] as num? ?? 0).toDouble(),
      paymentStatus: row['payment_status'] as String? ?? 'Paid',
      godownLocation: row['godown_location'] as String? ?? 'Main Godown',
      notes: row['notes'] as String? ?? '',
      createdBy: row['created_by'] as String? ?? 'Admin',
      items: rawItems
          .map((e) => OrderLineItem.fromMap(e as Map<String, dynamic>))
          .toList(),
    );
  }

  Map<String, dynamic> toDb() => {
        if (id != null) 'id': id,
        'bill_no': billNo,
        'vendor_id': vendorId,
        'vendor_name': vendorName,
        'purchase_date': purchaseDate.toIso8601String(),
        'subtotal': subtotal,
        'gst_amount': gstAmount,
        'freight_charges': freightCharges,
        'total_amount': totalAmount,
        'paid_amount': paidAmount,
        'payment_status': paymentStatus,
        'godown_location': godownLocation,
        'notes': notes,
        'created_by': createdBy,
        'items_json': jsonEncode(items.map((e) => e.toMap()).toList()),
      };
}

class ProductCategory {
  final int? id;
  final String name;
  final String description;
  final double defaultGstPercent;
  final List<String> subCategories;
  final List<String> fieldKeys;
  final DateTime createdAt;

  const ProductCategory({
    this.id,
    required this.name,
    this.description = '',
    this.defaultGstPercent = 18,
    this.subCategories = const [],
    this.fieldKeys = const [
      'brand',
      'code',
      'hsn',
      'thickness',
      'size',
      'grade',
      'godown',
      'rack',
    ],
    required this.createdAt,
  });

  factory ProductCategory.fromDb(Map<String, dynamic> row) {
    List<String> subs = [];
    List<String> fields = const [
      'brand',
      'code',
      'hsn',
      'thickness',
      'size',
      'grade',
      'godown',
      'rack',
    ];
    try {
      final rawSubs = jsonDecode(row['sub_categories_json'] as String? ?? '[]')
          as List<dynamic>;
      subs = rawSubs.map((e) => e.toString()).toList();
    } catch (_) {}
    try {
      final rawFields = jsonDecode(row['field_keys_json'] as String? ?? '[]')
          as List<dynamic>;
      if (rawFields.isNotEmpty) {
        fields = rawFields.map((e) => e.toString()).toList();
      }
    } catch (_) {}

    return ProductCategory(
      id: row['id'] as int?,
      name: row['name'] as String,
      description: row['description'] as String? ?? '',
      defaultGstPercent: (row['default_gst'] as num? ?? 18).toDouble(),
      subCategories: subs,
      fieldKeys: fields,
      createdAt: DateTime.tryParse(row['created_at'] as String? ?? '') ??
          DateTime.now(),
    );
  }

  Map<String, dynamic> toDb() => {
        if (id != null) 'id': id,
        'name': name,
        'description': description,
        'default_gst': defaultGstPercent,
        'sub_categories_json': jsonEncode(subCategories),
        'field_keys_json': jsonEncode(fieldKeys),
        'created_at': createdAt.toIso8601String(),
      };

  ProductCategory copyWith({
    int? id,
    String? name,
    String? description,
    double? defaultGstPercent,
    List<String>? subCategories,
    List<String>? fieldKeys,
    DateTime? createdAt,
  }) {
    return ProductCategory(
      id: id ?? this.id,
      name: name ?? this.name,
      description: description ?? this.description,
      defaultGstPercent: defaultGstPercent ?? this.defaultGstPercent,
      subCategories: subCategories ?? this.subCategories,
      fieldKeys: fieldKeys ?? this.fieldKeys,
      createdAt: createdAt ?? this.createdAt,
    );
  }
}

/// Standard field key metadata + client's category schemas & quick suggestions.
class PlywoodConstants {
  static const Map<String, String> standardFieldLabels = {
    'subCategory': 'Sub Category',
    'brand': 'Brand Name',
    'colour': 'Colour',
    'materialName': 'Material Name',
    'design': 'Design',
    'code': 'Code No.',
    'hsn': 'HSN Code',
    'thickness': 'Thickness',
    'size': 'Size',
    'grade': 'Grade',
    'godown': 'Godown',
    'rack': 'Rack No.',
    'pRate': 'P Rate (₹)',
    'sRate': 'S Rate (₹)',
  };

  static final List<ProductCategory> defaultCategorySchemas = [
    ProductCategory(
      name: 'HDHMR',
      description: 'Brand, Colour, HSN, Thickness, Size, Godown, Rack, P/S Rate, Grade',
      defaultGstPercent: 18,
      fieldKeys: const [
        'brand',
        'colour',
        'hsn',
        'thickness',
        'size',
        'godown',
        'rack',
        'pRate',
        'sRate',
        'grade',
      ],
      createdAt: DateTime(2026, 1, 1),
    ),
    ProductCategory(
      name: 'PLY WOOD',
      description: 'Brand, Code, Grade, Size, Thickness, Godown, Rack No.',
      defaultGstPercent: 18,
      fieldKeys: const [
        'brand',
        'code',
        'grade',
        'size',
        'thickness',
        'godown',
        'rack',
      ],
      createdAt: DateTime(2026, 1, 1),
    ),
    ProductCategory(
      name: 'LAMINATE',
      description: 'Brand, Code No., Thickness, HSN Code, P Rate, S Rate',
      defaultGstPercent: 18,
      fieldKeys: const ['brand', 'code', 'thickness', 'hsn', 'pRate', 'sRate'],
      createdAt: DateTime(2026, 1, 1),
    ),
    ProductCategory(
      name: 'MOLDING',
      description: 'Brand, Material Name, Size, Design, HSN Code, P Rate, S Rate',
      defaultGstPercent: 18,
      fieldKeys: const [
        'brand',
        'materialName',
        'size',
        'design',
        'hsn',
        'pRate',
        'sRate',
      ],
      createdAt: DateTime(2026, 1, 1),
    ),
    ProductCategory(
      name: 'LAUBER',
      description: 'Brand, Code No., Size, HSN Code, P Rate, S Rate, Thickness',
      defaultGstPercent: 18,
      fieldKeys: const [
        'brand',
        'code',
        'size',
        'hsn',
        'pRate',
        'sRate',
        'thickness',
      ],
      createdAt: DateTime(2026, 1, 1),
    ),
    ProductCategory(
      name: 'ACP',
      description: 'Brand, Size, Thickness, HSN Code, P Rate, S Rate',
      defaultGstPercent: 18,
      fieldKeys: const ['brand', 'size', 'thickness', 'hsn', 'pRate', 'sRate'],
      createdAt: DateTime(2026, 1, 1),
    ),
    ProductCategory(
      name: 'HPL',
      description: 'Brand, Size, Thickness, HSN Code, Grade, P Rate, S Rate',
      defaultGstPercent: 18,
      fieldKeys: const [
        'brand',
        'size',
        'thickness',
        'hsn',
        'grade',
        'pRate',
        'sRate',
      ],
      createdAt: DateTime(2026, 1, 1),
    ),
    ProductCategory(
      name: 'Hardware',
      description: 'Intech, 3D Kabja, Channel, Quadro • Brand, Size, HSN, P/S Rate',
      defaultGstPercent: 18,
      subCategories: const ['Intech', '3D Kabja', 'Channel', 'Quadro'],
      fieldKeys: const [
        'subCategory',
        'brand',
        'size',
        'hsn',
        'pRate',
        'sRate',
      ],
      createdAt: DateTime(2026, 1, 1),
    ),
  ];

  static List<String> get categories =>
      defaultCategorySchemas.map((c) => c.name).toList();

  static const List<String> thicknesses = [
    '0.8mm',
    '1mm',
    '3mm',
    '4mm',
    '6mm',
    '8mm',
    '9mm',
    '12mm',
    '16mm',
    '18mm',
    '19mm',
    '25mm',
    '30mm',
  ];

  static const Map<String, List<double>> sheetSizes = {
    '8x4 ft': [8.0, 4.0],
    '7x4 ft': [7.0, 4.0],
    '7x3 ft': [7.0, 3.0],
    '6x4 ft': [6.0, 4.0],
    '8x2 ft': [8.0, 2.0],
    '10 ft': [0.0, 0.0],
    '12 inch': [0.0, 0.0],
    '18 inch': [0.0, 0.0],
    '20 inch': [0.0, 0.0],
  };

  static const List<String> grades = [
    'MR (IS:303)',
    'BWR (IS:303)',
    'BWP Marine (IS:710)',
    'HDHMR',
    'Exterior Grade',
    'Interior Grade',
    'Standard',
  ];

  static const List<String> brands = [
    'CenturyPly',
    'Greenply',
    'Action Tesa',
    'Merino',
    'Greenlam',
    'Hettich',
    'Ebco',
    'Intech',
    'Austin Ply',
    'Local / Custom',
  ];

  static const List<String> unitLabels = [
    'Sheets',
    'Pieces',
    'Sets',
    'Lengths',
    'Boxes',
    'Pairs',
  ];

  static const List<String> godowns = [
    'Main Godown',
    'Godown B (Shed)',
    'Showroom Front',
    'Hardware Rack',
  ];

  static const List<String> clientTypes = [
    'Contractor',
    'Carpenter',
    'Interior Designer',
    'Retailer',
    'Builder',
    'Walk-in Customer',
  ];
}
