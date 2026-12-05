class StaffUser {
  final int? id;
  final String name;
  final String username;
  final String password;
  final String phone;
  final String role; // 'STAFF'
  final bool isActive;
  final bool canBill;
  final bool canViewInventory;
  final bool canGiveCredit;
  final bool canViewReports;
  final bool canInwardStock;
  final String createdAt;

  StaffUser({
    this.id,
    required this.name,
    required this.username,
    required this.password,
    this.phone = '',
    this.role = 'STAFF',
    this.isActive = true,
    this.canBill = true,
    this.canViewInventory = false,
    this.canGiveCredit = false,
    this.canViewReports = false,
    this.canInwardStock = false,
    required this.createdAt,
  });

  Map<String, dynamic> toMap() {
    return {
      if (id != null) 'id': id,
      'name': name,
      'username': username,
      'password': password,
      'phone': phone,
      'role': role,
      'is_active': isActive ? 1 : 0,
      'can_bill': canBill ? 1 : 0,
      'can_inventory': canViewInventory ? 1 : 0,
      'can_credit': canGiveCredit ? 1 : 0,
      'can_reports': canViewReports ? 1 : 0,
      'can_inward': canInwardStock ? 1 : 0,
      'created_at': createdAt,
    };
  }

  factory StaffUser.fromMap(Map<String, dynamic> map) {
    return StaffUser(
      id: map['id'] as int?,
      name: map['name'] as String? ?? '',
      username: map['username'] as String? ?? '',
      password: map['password'] as String? ?? '',
      phone: map['phone'] as String? ?? '',
      role: map['role'] as String? ?? 'STAFF',
      isActive: (map['is_active'] as int? ?? 1) == 1,
      canBill: (map['can_bill'] as int? ?? 1) == 1,
      canViewInventory: (map['can_inventory'] as int? ?? 0) == 1,
      canGiveCredit: (map['can_credit'] as int? ?? 0) == 1,
      canViewReports: (map['can_reports'] as int? ?? 0) == 1,
      canInwardStock: (map['can_inward'] as int? ?? 0) == 1,
      createdAt: map['created_at'] as String? ?? '',
    );
  }

  StaffUser copyWith({
    int? id,
    String? name,
    String? username,
    String? password,
    String? phone,
    String? role,
    bool? isActive,
    bool? canBill,
    bool? canViewInventory,
    bool? canGiveCredit,
    bool? canViewReports,
    bool? canInwardStock,
    String? createdAt,
  }) {
    return StaffUser(
      id: id ?? this.id,
      name: name ?? this.name,
      username: username ?? this.username,
      password: password ?? this.password,
      phone: phone ?? this.phone,
      role: role ?? this.role,
      isActive: isActive ?? this.isActive,
      canBill: canBill ?? this.canBill,
      canViewInventory: canViewInventory ?? this.canViewInventory,
      canGiveCredit: canGiveCredit ?? this.canGiveCredit,
      canViewReports: canViewReports ?? this.canViewReports,
      canInwardStock: canInwardStock ?? this.canInwardStock,
      createdAt: createdAt ?? this.createdAt,
    );
  }
}
