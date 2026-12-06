/// Represents an application user account with role and granular module access.
class AppUser {
  const AppUser({
    this.id,
    required this.username,
    required this.fullName,
    this.mobile = '',
    this.designation = '',
    required this.role,
    required this.passwordHash,
    required this.salt,
    this.isActive = true,
    this.canEntryNew = true,
    this.canUpdateEmployee = false,
    this.canDownloadBiodata = false,
    this.canViewReports = false,
    this.canUpdateLeft = false,
    this.canAdminSettings = false,
    this.canBackupRestore = false,
    this.canManageUsers = false,
    required this.createdAt,
  });

  final int? id;
  final String username;
  final String fullName;
  final String mobile;
  final String designation;
  final String role; // 'admin' | 'user'
  final String passwordHash;
  final String salt;
  final bool isActive;
  final bool canEntryNew;
  final bool canUpdateEmployee;
  final bool canDownloadBiodata;
  final bool canViewReports;
  final bool canUpdateLeft;
  final bool canAdminSettings;
  final bool canBackupRestore;
  final bool canManageUsers;
  final String createdAt;

  bool get isAdmin => role.toLowerCase() == 'admin';

  AppUser copyWith({
    int? id,
    String? username,
    String? fullName,
    String? mobile,
    String? designation,
    String? role,
    String? passwordHash,
    String? salt,
    bool? isActive,
    bool? canEntryNew,
    bool? canUpdateEmployee,
    bool? canDownloadBiodata,
    bool? canViewReports,
    bool? canUpdateLeft,
    bool? canAdminSettings,
    bool? canBackupRestore,
    bool? canManageUsers,
    String? createdAt,
  }) {
    return AppUser(
      id: id ?? this.id,
      username: username ?? this.username,
      fullName: fullName ?? this.fullName,
      mobile: mobile ?? this.mobile,
      designation: designation ?? this.designation,
      role: role ?? this.role,
      passwordHash: passwordHash ?? this.passwordHash,
      salt: salt ?? this.salt,
      isActive: isActive ?? this.isActive,
      canEntryNew: canEntryNew ?? this.canEntryNew,
      canUpdateEmployee: canUpdateEmployee ?? this.canUpdateEmployee,
      canDownloadBiodata: canDownloadBiodata ?? this.canDownloadBiodata,
      canViewReports: canViewReports ?? this.canViewReports,
      canUpdateLeft: canUpdateLeft ?? this.canUpdateLeft,
      canAdminSettings: canAdminSettings ?? this.canAdminSettings,
      canBackupRestore: canBackupRestore ?? this.canBackupRestore,
      canManageUsers: canManageUsers ?? this.canManageUsers,
      createdAt: createdAt ?? this.createdAt,
    );
  }

  Map<String, dynamic> toMap() {
    return {
      if (id != null) 'id': id,
      'username': username,
      'full_name': fullName,
      'mobile': mobile,
      'designation': designation,
      'role': role,
      'password_hash': passwordHash,
      'salt': salt,
      'is_active': isActive ? 1 : 0,
      'can_entry_new': canEntryNew ? 1 : 0,
      'can_update_employee': canUpdateEmployee ? 1 : 0,
      'can_download_biodata': canDownloadBiodata ? 1 : 0,
      'can_view_reports': canViewReports ? 1 : 0,
      'can_update_left': canUpdateLeft ? 1 : 0,
      'can_admin_settings': canAdminSettings ? 1 : 0,
      'can_backup_restore': canBackupRestore ? 1 : 0,
      'can_manage_users': canManageUsers ? 1 : 0,
      'created_at': createdAt,
    };
  }

  factory AppUser.fromMap(Map<String, dynamic> map) {
    return AppUser(
      id: map['id'] as int?,
      username: (map['username'] ?? '') as String,
      fullName: (map['full_name'] ?? '') as String,
      mobile: (map['mobile'] ?? '') as String,
      designation: (map['designation'] ?? '') as String,
      role: (map['role'] ?? 'user') as String,
      passwordHash: (map['password_hash'] ?? '') as String,
      salt: (map['salt'] ?? '') as String,
      isActive: (map['is_active'] ?? 1) == 1,
      canEntryNew: (map['can_entry_new'] ?? 1) == 1,
      canUpdateEmployee: (map['can_update_employee'] ?? 0) == 1,
      canDownloadBiodata: (map['can_download_biodata'] ?? 0) == 1,
      canViewReports: (map['can_view_reports'] ?? 0) == 1,
      canUpdateLeft: (map['can_update_left'] ?? 0) == 1,
      canAdminSettings: (map['can_admin_settings'] ?? 0) == 1,
      canBackupRestore: (map['can_backup_restore'] ?? 0) == 1,
      canManageUsers: (map['can_manage_users'] ?? 0) == 1,
      createdAt: (map['created_at'] ?? '') as String,
    );
  }
}
