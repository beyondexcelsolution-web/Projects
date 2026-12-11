import 'dart:io';

import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:sqflite/sqflite.dart';

import '../../core/utils/security_utils.dart';
import '../models/app_user.dart';
import '../models/client_site.dart';
import '../models/company_profile.dart';
import '../models/company_settings.dart';
import '../models/employee.dart';
import '../models/master_option.dart';

/// Aggregated HR KPI counts shown on the corporate dashboard.
class DashboardStats {
  const DashboardStats({
    this.totalEmployees = 0,
    this.activeEmployees = 0,
    this.leftEmployees = 0,
    this.pendingFnf = 0,
    this.expiringOrInvalidCerts = 0,
    this.joinedThisMonth = 0,
    this.activeUsers = 0,
    this.pendingApprovals = 0,
    this.rejectedApprovals = 0,
  });

  final int totalEmployees;
  final int activeEmployees;
  final int leftEmployees;
  final int pendingFnf;
  final int expiringOrInvalidCerts;
  final int joinedThisMonth;
  final int activeUsers;
  final int pendingApprovals;
  final int rejectedApprovals;
}

/// Exception thrown when Admin attempts to approve a duplicate Aadhaar record.
class DuplicateAadhaarException implements Exception {
  DuplicateAadhaarException(this.message);
  final String message;
  @override
  String toString() => message;
}

/// Audit trail entry for governance & tracking who added/updated records.
class AuditLogEntry {
  const AuditLogEntry({
    this.id,
    required this.action,
    required this.targetId,
    required this.performedBy,
    required this.details,
    required this.createdAt,
  });

  final int? id;
  final String action;
  final String targetId;
  final String performedBy;
  final String details;
  final String createdAt;

  factory AuditLogEntry.fromMap(Map<String, dynamic> map) {
    return AuditLogEntry(
      id: map['id'] as int?,
      action: (map['action'] ?? '') as String,
      targetId: (map['target_id'] ?? '') as String,
      performedBy: (map['performed_by'] ?? '') as String,
      details: (map['details'] ?? '') as String,
      createdAt: (map['created_at'] ?? '') as String,
    );
  }
}

/// Singleton SQLite repository powering employees, companies, clients, sites, users & audits.
class AppDatabase {
  AppDatabase._();

  static final AppDatabase instance = AppDatabase._();
  static const String dbFileName = 'hr_onboarding.db';
  static const int dbVersion = 3;

  Database? _db;
  String? _overrideDbPath;

  /// Allows unit tests to point SQLite to an isolated temp path.
  void configureForTesting(String dbPath) {
    _overrideDbPath = dbPath;
  }

  Future<String> getDatabasePath() async {
    if (_overrideDbPath != null) {
      return _overrideDbPath!;
    }
    final docsDir = await getApplicationDocumentsDirectory();
    return p.join(docsDir.path, dbFileName);
  }

  Future<Database> get database async {
    if (_db != null && _db!.isOpen) {
      return _db!;
    }
    final path = await getDatabasePath();
    final parent = Directory(p.dirname(path));
    if (!await parent.exists()) {
      await parent.create(recursive: true);
    }
    _db = await openDatabase(
      path,
      version: dbVersion,
      onConfigure: (db) async {
        await db.execute('PRAGMA foreign_keys = ON');
      },
      onCreate: _onCreate,
      onUpgrade: _onUpgrade,
    );
    return _db!;
  }

  Future<void> close() async {
    if (_db != null && _db!.isOpen) {
      await _db!.close();
    }
    _db = null;
  }

  Future<void> _onCreate(Database db, int version) async {
    await db.execute('''
      CREATE TABLE app_users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        full_name TEXT NOT NULL,
        mobile TEXT DEFAULT '',
        designation TEXT DEFAULT '',
        role TEXT NOT NULL DEFAULT 'user',
        password_hash TEXT NOT NULL,
        salt TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        can_entry_new INTEGER NOT NULL DEFAULT 1,
        can_update_employee INTEGER NOT NULL DEFAULT 0,
        can_download_biodata INTEGER NOT NULL DEFAULT 0,
        can_view_reports INTEGER NOT NULL DEFAULT 0,
        can_update_left INTEGER NOT NULL DEFAULT 0,
        can_admin_settings INTEGER NOT NULL DEFAULT 0,
        can_backup_restore INTEGER NOT NULL DEFAULT 0,
        can_manage_users INTEGER NOT NULL DEFAULT 0,
        can_approve_employees INTEGER NOT NULL DEFAULT 0,
        can_manage_clients INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE company_settings (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        company_name TEXT NOT NULL,
        id_prefix TEXT NOT NULL DEFAULT 'PG',
        id_padding INTEGER NOT NULL DEFAULT 6,
        next_sequence INTEGER NOT NULL DEFAULT 1,
        company_address TEXT DEFAULT '',
        company_phone TEXT DEFAULT '',
        company_email TEXT DEFAULT '',
        logo_path TEXT DEFAULT '',
        updated_at TEXT NOT NULL
      )
    ''');

    await _createMultiCompanyAndClientTables(db);

    await db.execute('''
      CREATE TABLE master_options (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT NOT NULL,
        label TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        sort_order INTEGER NOT NULL DEFAULT 0,
        UNIQUE(category, label)
      )
    ''');

    await db.execute('''
      CREATE TABLE employees (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_id TEXT NOT NULL UNIQUE,
        full_name TEXT NOT NULL,
        gender TEXT NOT NULL,
        marital_status TEXT NOT NULL,
        father_name TEXT NOT NULL,
        husband_name TEXT DEFAULT '',
        aadhar_number TEXT NOT NULL,
        mobile_number TEXT NOT NULL,
        email TEXT DEFAULT '',
        dob TEXT NOT NULL,
        age INTEGER NOT NULL DEFAULT 0,
        mother_name TEXT DEFAULT '',
        educational_qualification TEXT DEFAULT '',
        mother_tongue TEXT NOT NULL,
        religion TEXT DEFAULT '',
        height TEXT DEFAULT '',
        weight TEXT DEFAULT '',
        blood_group TEXT DEFAULT '',
        identification_mark_1 TEXT DEFAULT '',
        identification_mark_2 TEXT DEFAULT '',
        same_present_address INTEGER NOT NULL DEFAULT 0,
        perm_house_no TEXT DEFAULT '',
        perm_building TEXT DEFAULT '',
        perm_street TEXT DEFAULT '',
        perm_area TEXT DEFAULT '',
        perm_state TEXT DEFAULT '',
        perm_district TEXT DEFAULT '',
        perm_mandal TEXT DEFAULT '',
        perm_village TEXT DEFAULT '',
        perm_pin_code TEXT DEFAULT '',
        perm_police_station TEXT DEFAULT '',
        perm_stay_from TEXT DEFAULT '',
        perm_stay_to TEXT DEFAULT '',
        pres_house_no TEXT DEFAULT '',
        pres_building TEXT DEFAULT '',
        pres_street TEXT DEFAULT '',
        pres_area TEXT DEFAULT '',
        pres_state TEXT DEFAULT '',
        pres_district TEXT DEFAULT '',
        pres_mandal TEXT DEFAULT '',
        pres_village TEXT DEFAULT '',
        pres_pin_code TEXT DEFAULT '',
        pres_police_station TEXT DEFAULT '',
        pres_stay_from TEXT DEFAULT '',
        pres_stay_to TEXT DEFAULT '',
        nominee_name TEXT NOT NULL,
        nominee_relation TEXT NOT NULL,
        nominee_aadhar TEXT NOT NULL,
        nominee_dob TEXT NOT NULL,
        nominee_mobile TEXT NOT NULL,
        family1_name TEXT DEFAULT '',
        family1_relation TEXT DEFAULT '',
        family1_mobile TEXT DEFAULT '',
        family2_name TEXT DEFAULT '',
        family2_relation TEXT DEFAULT '',
        family2_mobile TEXT DEFAULT '',
        neighbour_name TEXT DEFAULT '',
        neighbour_mobile TEXT DEFAULT '',
        neighbour_address TEXT DEFAULT '',
        friend_name TEXT DEFAULT '',
        friend_mobile TEXT DEFAULT '',
        friend_address TEXT DEFAULT '',
        epf_uan TEXT DEFAULT '',
        epf_no TEXT DEFAULT '',
        esi_number TEXT DEFAULT '',
        insurance_company TEXT DEFAULT '',
        insurance_number TEXT DEFAULT '',
        insurance_expiry TEXT DEFAULT '',
        bank_name TEXT DEFAULT '',
        bank_account_no TEXT DEFAULT '',
        bank_holder_name TEXT DEFAULT '',
        bank_ifsc TEXT DEFAULT '',
        bank_branch TEXT DEFAULT '',
        upi_id TEXT DEFAULT '',
        medical_issued_date TEXT DEFAULT '',
        bgv_issued_date TEXT DEFAULT '',
        company_id INTEGER,
        company_name TEXT DEFAULT '',
        client_id INTEGER,
        client_name TEXT DEFAULT '',
        site_id INTEGER,
        site_name TEXT DEFAULT '',
        designation TEXT DEFAULT '',
        joining_date TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active',
        approval_status TEXT NOT NULL DEFAULT 'approved',
        submission_ref TEXT DEFAULT '',
        approved_by TEXT DEFAULT '',
        approved_at TEXT DEFAULT '',
        rejected_reason TEXT DEFAULT '',
        left_date TEXT DEFAULT '',
        left_reason TEXT DEFAULT '',
        fnf_status TEXT DEFAULT 'Pending',
        fnf_amount TEXT DEFAULT '',
        fnf_notes TEXT DEFAULT '',
        created_by TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_by TEXT DEFAULT '',
        updated_at TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE employee_work_experiences (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_id TEXT NOT NULL,
        slot_index INTEGER NOT NULL,
        organisation_name TEXT DEFAULT '',
        from_date TEXT DEFAULT '',
        to_date TEXT DEFAULT '',
        designation TEXT DEFAULT '',
        take_home_salary TEXT DEFAULT '',
        reason_for_leaving TEXT DEFAULT '',
        FOREIGN KEY (employee_id) REFERENCES employees(employee_id) ON DELETE CASCADE
      )
    ''');

    await db.execute('''
      CREATE TABLE employee_attachments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_id TEXT NOT NULL,
        doc_key TEXT NOT NULL,
        relative_path TEXT NOT NULL,
        original_name TEXT DEFAULT '',
        uploaded_at TEXT NOT NULL,
        UNIQUE(employee_id, doc_key),
        FOREIGN KEY (employee_id) REFERENCES employees(employee_id) ON DELETE CASCADE
      )
    ''');

    await db.execute('''
      CREATE TABLE audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action TEXT NOT NULL,
        target_id TEXT NOT NULL,
        performed_by TEXT NOT NULL,
        details TEXT DEFAULT '',
        created_at TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS app_meta (
        meta_key TEXT PRIMARY KEY,
        meta_value TEXT NOT NULL
      )
    ''');

    await db.execute(
        'CREATE INDEX idx_employees_emp_id ON employees(employee_id)');
    await db.execute(
        'CREATE INDEX idx_employees_status ON employees(status)');
    await db.execute(
        'CREATE INDEX idx_employees_aadhar ON employees(aadhar_number)');
    await db.execute(
        'CREATE INDEX idx_employees_approval ON employees(approval_status)');

    await _seedInitialData(db);
  }

  Future<void> _createMultiCompanyAndClientTables(DatabaseExecutor db) async {
    await db.execute('''
      CREATE TABLE IF NOT EXISTS company_profiles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_name TEXT NOT NULL,
        logo_path TEXT DEFAULT '',
        office_address TEXT DEFAULT '',
        mobile_number TEXT DEFAULT '',
        email TEXT DEFAULT '',
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS company_branches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_id INTEGER NOT NULL,
        nickname TEXT DEFAULT '',
        branch_name TEXT DEFAULT '',
        office_address TEXT DEFAULT '',
        mobile_number TEXT DEFAULT '',
        email TEXT DEFAULT '',
        gstin TEXT DEFAULT '',
        state_code TEXT DEFAULT '',
        FOREIGN KEY (company_id) REFERENCES company_profiles(id) ON DELETE CASCADE
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS company_banks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_id INTEGER NOT NULL,
        nickname TEXT DEFAULT '',
        bank_name TEXT DEFAULT '',
        account_holder_name TEXT DEFAULT '',
        account_number TEXT DEFAULT '',
        ifsc_code TEXT DEFAULT '',
        branch_name TEXT DEFAULT '',
        FOREIGN KEY (company_id) REFERENCES company_profiles(id) ON DELETE CASCADE
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS clients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_id INTEGER NOT NULL,
        client_name TEXT NOT NULL,
        billing_address TEXT DEFAULT '',
        gst_no TEXT DEFAULT '',
        gst_state TEXT DEFAULT '',
        agreement_no TEXT DEFAULT '',
        agreement_date TEXT DEFAULT '',
        company_bank_id INTEGER,
        company_bank_label TEXT DEFAULT '',
        client_segment TEXT DEFAULT '',
        services TEXT DEFAULT '',
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        FOREIGN KEY (company_id) REFERENCES company_profiles(id) ON DELETE CASCADE
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS client_contacts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client_id INTEGER NOT NULL,
        person_name TEXT DEFAULT '',
        designation TEXT DEFAULT '',
        mobile_number TEXT DEFAULT '',
        email TEXT DEFAULT '',
        FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS client_sites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client_id INTEGER NOT NULL,
        unit_name TEXT NOT NULL,
        place_of_service TEXT DEFAULT '',
        gst_no TEXT DEFAULT '',
        gst_state TEXT DEFAULT '',
        client_segment TEXT DEFAULT '',
        services TEXT DEFAULT '',
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS site_contacts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        site_id INTEGER NOT NULL,
        person_name TEXT DEFAULT '',
        designation TEXT DEFAULT '',
        mobile_number TEXT DEFAULT '',
        email TEXT DEFAULT '',
        FOREIGN KEY (site_id) REFERENCES client_sites(id) ON DELETE CASCADE
      )
    ''');
  }

  Future<void> _onUpgrade(Database db, int oldVersion, int newVersion) async {
    if (oldVersion < 2) {
      await db.execute('''
        CREATE TABLE IF NOT EXISTS app_meta (
          meta_key TEXT PRIMARY KEY,
          meta_value TEXT NOT NULL
        )
      ''');
    }

    if (oldVersion < 3) {
      await _createMultiCompanyAndClientTables(db);

      await _addColumnIfMissing(
          db, 'app_users', 'can_approve_employees INTEGER NOT NULL DEFAULT 0');
      await _addColumnIfMissing(
          db, 'app_users', 'can_manage_clients INTEGER NOT NULL DEFAULT 0');
      await db.execute(
          "UPDATE app_users SET can_approve_employees = 1, can_manage_clients = 1 WHERE LOWER(role) = 'admin'");

      await _addColumnIfMissing(db, 'employees', "epf_no TEXT DEFAULT ''");
      await _addColumnIfMissing(db, 'employees', "upi_id TEXT DEFAULT ''");
      await _addColumnIfMissing(db, 'employees', 'company_id INTEGER');
      await _addColumnIfMissing(
          db, 'employees', "company_name TEXT DEFAULT ''");
      await _addColumnIfMissing(db, 'employees', 'client_id INTEGER');
      await _addColumnIfMissing(
          db, 'employees', "client_name TEXT DEFAULT ''");
      await _addColumnIfMissing(db, 'employees', 'site_id INTEGER');
      await _addColumnIfMissing(db, 'employees', "site_name TEXT DEFAULT ''");
      await _addColumnIfMissing(db, 'employees',
          "approval_status TEXT NOT NULL DEFAULT 'approved'");
      await _addColumnIfMissing(
          db, 'employees', "submission_ref TEXT DEFAULT ''");
      await _addColumnIfMissing(
          db, 'employees', "approved_by TEXT DEFAULT ''");
      await _addColumnIfMissing(
          db, 'employees', "approved_at TEXT DEFAULT ''");
      await _addColumnIfMissing(
          db, 'employees', "rejected_reason TEXT DEFAULT ''");

      await db.execute(
          'CREATE INDEX IF NOT EXISTS idx_employees_aadhar ON employees(aadhar_number)');
      await db.execute(
          'CREATE INDEX IF NOT EXISTS idx_employees_approval ON employees(approval_status)');

      // Migrate existing primary company_settings into company_profiles if empty
      final existingCompanies = await db.query('company_profiles');
      if (existingCompanies.isEmpty) {
        final settingsRows =
            await db.query('company_settings', where: 'id = 1', limit: 1);
        final now = DateTime.now().toIso8601String();
        if (settingsRows.isNotEmpty) {
          final s = settingsRows.first;
          await db.insert('company_profiles', {
            'company_name': (s['company_name'] ?? 'PROBITY GROUP') as String,
            'logo_path': (s['logo_path'] ?? '') as String,
            'office_address': (s['company_address'] ?? '') as String,
            'mobile_number': (s['company_phone'] ?? '') as String,
            'email': (s['company_email'] ?? '') as String,
            'is_active': 1,
            'created_at': now,
          });
        } else {
          await db.insert('company_profiles', {
            'company_name': 'PROBITY GROUP',
            'logo_path': '',
            'office_address': 'Corporate Head Office',
            'mobile_number': '',
            'email': 'hr@probitygroup.com',
            'is_active': 1,
            'created_at': now,
          });
        }
      }

      // Seed new master options for Client Segments & Services
      final newSeeds = <String, List<String>>{
        MasterCategories.clientSegment: [
          'Industrial',
          'Corporate Office',
          'Manufacturing',
          'Logistics & Warehousing',
          'Healthcare',
          'Retail',
        ],
        MasterCategories.serviceType: [
          'Manpower Supply',
          'Security Services',
          'Facility Management',
          'Housekeeping',
          'Technical Operations',
        ],
      };
      for (final entry in newSeeds.entries) {
        int order = 1;
        for (final label in entry.value) {
          await db.insert(
            'master_options',
            {
              'category': entry.key,
              'label': label,
              'is_active': 1,
              'sort_order': order++,
            },
            conflictAlgorithm: ConflictAlgorithm.ignore,
          );
        }
      }
    }
  }

  Future<void> _addColumnIfMissing(
    Database db,
    String table,
    String columnDef,
  ) async {
    final colName = columnDef.trim().split(RegExp(r'\s+')).first;
    final info = await db.rawQuery('PRAGMA table_info($table)');
    final exists = info.any((r) => (r['name'] ?? '') == colName);
    if (!exists) {
      await db.execute('ALTER TABLE $table ADD COLUMN $columnDef');
    }
  }

  Future<void> _seedInitialData(Database db) async {
    final now = DateTime.now().toIso8601String();

    await db.insert('company_settings', {
      'id': 1,
      'company_name': 'PROBITY GROUP',
      'id_prefix': 'PG',
      'id_padding': 6,
      'next_sequence': 1,
      'company_address': 'Corporate Head Office',
      'company_phone': '',
      'company_email': 'operations@probitygroup.com',
      'logo_path': '',
      'updated_at': now,
    });

    await db.insert('company_profiles', {
      'company_name': 'PROBITY GROUP',
      'logo_path': '',
      'office_address': 'Corporate Head Office',
      'mobile_number': '',
      'email': 'operations@probitygroup.com',
      'is_active': 1,
      'created_at': now,
    });

    // Seed Default Super Admin
    final adminSalt = SecurityUtils.generateSalt();
    await db.insert('app_users', {
      'username': 'admin',
      'full_name': 'HR Administrator',
      'mobile': '9000000001',
      'designation': 'Operations Admin',
      'role': 'admin',
      'password_hash': SecurityUtils.hashPassword('admin123', adminSalt),
      'salt': adminSalt,
      'is_active': 1,
      'can_entry_new': 1,
      'can_update_employee': 1,
      'can_download_biodata': 1,
      'can_view_reports': 1,
      'can_update_left': 1,
      'can_admin_settings': 1,
      'can_backup_restore': 1,
      'can_manage_users': 1,
      'can_approve_employees': 1,
      'can_manage_clients': 1,
      'created_at': now,
    });

    // Seed Default Standard Operations User
    final userSalt = SecurityUtils.generateSalt();
    await db.insert('app_users', {
      'username': 'hruser',
      'full_name': 'Operations Executive',
      'mobile': '9000000002',
      'designation': 'Field Executive',
      'role': 'user',
      'password_hash': SecurityUtils.hashPassword('user123', userSalt),
      'salt': userSalt,
      'is_active': 1,
      'can_entry_new': 1,
      'can_update_employee': 0,
      'can_download_biodata': 0,
      'can_view_reports': 0,
      'can_update_left': 0,
      'can_admin_settings': 0,
      'can_backup_restore': 0,
      'can_manage_users': 0,
      'can_approve_employees': 0,
      'can_manage_clients': 0,
      'created_at': now,
    });

    final seedOptions = <String, List<String>>{
      MasterCategories.religion: [
        'Hindu',
        'Muslim',
        'Christian',
        'Sikh',
        'Buddhist',
        'Jain',
        'Other Religion',
      ],
      MasterCategories.bloodGroup: [
        'A+',
        'A-',
        'B+',
        'B-',
        'AB+',
        'AB-',
        'O+',
        'O-',
      ],
      MasterCategories.motherTongue: [
        'Hindi',
        'Telugu',
        'English',
        'Tamil',
        'Kannada',
        'Marathi',
        'Bengali',
        'Gujarati',
        'Odia',
        'Malayalam',
        'Punjabi',
        'Urdu',
      ],
      MasterCategories.education: [
        'Below 10th',
        '10th / SSC',
        '12th / Intermediate',
        'ITI / Diploma',
        'Graduate (BA / BSc / BCom / BTech)',
        'Post Graduate (MA / MSc / MBA / MTech)',
        'Other',
      ],
      MasterCategories.relation: [
        'Father',
        'Mother',
        'Spouse',
        'Son',
        'Daughter',
        'Brother',
        'Sister',
        'Other',
      ],
      MasterCategories.designation: [
        'Executive',
        'Senior Executive',
        'Supervisor',
        'Technician',
        'Operator',
        'Field Officer',
        'Security Guard',
        'Driver',
        'Team Lead',
        'Manager',
      ],
      MasterCategories.leavingReason: [
        'Better Opportunity',
        'Personal / Family Reasons',
        'Relocation',
        'Health Issues',
        'Contract Completed',
        'Absconding',
        'Termination',
      ],
      MasterCategories.clientSegment: [
        'Industrial',
        'Corporate Office',
        'Manufacturing',
        'Logistics & Warehousing',
        'Healthcare',
        'Retail',
      ],
      MasterCategories.serviceType: [
        'Manpower Supply',
        'Security Services',
        'Facility Management',
        'Housekeeping',
        'Technical Operations',
      ],
    };

    for (final entry in seedOptions.entries) {
      int order = 1;
      for (final label in entry.value) {
        await db.insert('master_options', {
          'category': entry.key,
          'label': label,
          'is_active': 1,
          'sort_order': order++,
        });
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Authentication & User Management
  // ---------------------------------------------------------------------------

  Future<AppUser?> authenticate(String username, String password) async {
    final db = await database;
    final rows = await db.query(
      'app_users',
      where: 'LOWER(username) = LOWER(?)',
      whereArgs: [username.trim()],
      limit: 1,
    );
    if (rows.isEmpty) return null;
    final user = AppUser.fromMap(rows.first);
    if (!user.isActive) return null;
    if (!SecurityUtils.verifyPassword(password, user.salt, user.passwordHash)) {
      return null;
    }
    return user;
  }

  Future<AppUser?> getUserById(int id) async {
    final db = await database;
    final rows =
        await db.query('app_users', where: 'id = ?', whereArgs: [id], limit: 1);
    if (rows.isEmpty) return null;
    return AppUser.fromMap(rows.first);
  }

  Future<List<AppUser>> getAllUsers() async {
    final db = await database;
    final rows =
        await db.query('app_users', orderBy: 'role ASC, full_name ASC');
    return rows.map(AppUser.fromMap).toList();
  }

  Future<int> createUser({
    required String username,
    required String fullName,
    required String password,
    required String role,
    String mobile = '',
    String designation = '',
    bool canEntryNew = true,
    bool canUpdateEmployee = false,
    bool canDownloadBiodata = false,
    bool canViewReports = false,
    bool canUpdateLeft = false,
    bool canAdminSettings = false,
    bool canBackupRestore = false,
    bool canManageUsers = false,
    bool canApproveEmployees = false,
    bool canManageClients = false,
    required String performedBy,
  }) async {
    final db = await database;
    final salt = SecurityUtils.generateSalt();
    final hash = SecurityUtils.hashPassword(password, salt);
    final now = DateTime.now().toIso8601String();
    final isAdmin = role.toLowerCase() == 'admin';

    final user = AppUser(
      username: username.trim(),
      fullName: fullName.trim(),
      mobile: mobile.trim(),
      designation: designation.trim(),
      role: isAdmin ? 'admin' : 'user',
      passwordHash: hash,
      salt: salt,
      isActive: true,
      canEntryNew: isAdmin ? true : canEntryNew,
      canUpdateEmployee: isAdmin ? true : canUpdateEmployee,
      canDownloadBiodata: isAdmin ? true : canDownloadBiodata,
      canViewReports: isAdmin ? true : canViewReports,
      canUpdateLeft: isAdmin ? true : canUpdateLeft,
      canAdminSettings: isAdmin ? true : canAdminSettings,
      canBackupRestore: isAdmin ? true : canBackupRestore,
      canManageUsers: isAdmin ? true : canManageUsers,
      canApproveEmployees: isAdmin ? true : canApproveEmployees,
      canManageClients: isAdmin ? true : canManageClients,
      createdAt: now,
    );

    final id = await db.insert('app_users', user.toMap());
    await _insertAudit(
      db,
      action: 'CREATE_USER',
      targetId: user.username,
      performedBy: performedBy,
      details: 'Created ${user.role} account for ${user.fullName}',
    );
    return id;
  }

  Future<void> updateUser(
    AppUser user, {
    String? newPassword,
    required String performedBy,
  }) async {
    final db = await database;
    var updated = user;
    if (newPassword != null && newPassword.trim().isNotEmpty) {
      final salt = SecurityUtils.generateSalt();
      final hash = SecurityUtils.hashPassword(newPassword.trim(), salt);
      updated = user.copyWith(salt: salt, passwordHash: hash);
    }
    await db.update(
      'app_users',
      updated.toMap(),
      where: 'id = ?',
      whereArgs: [user.id],
    );
    await _insertAudit(
      db,
      action: 'UPDATE_USER',
      targetId: user.username,
      performedBy: performedBy,
      details: 'Updated role/permissions for ${user.fullName}',
    );
  }

  // ---------------------------------------------------------------------------
  // Global ID Settings, Multi-Company Profiles, Branches & Banks
  // ---------------------------------------------------------------------------

  Future<CompanySettings> getCompanySettings() async {
    final db = await database;
    final rows = await db.query('company_settings', where: 'id = 1', limit: 1);
    if (rows.isEmpty) {
      return const CompanySettings();
    }
    return CompanySettings.fromMap(rows.first);
  }

  Future<void> updateCompanySettings(
    CompanySettings settings, {
    required String performedBy,
  }) async {
    final db = await database;
    final updated = settings.copyWith(
      updatedAt: DateTime.now().toIso8601String(),
    );
    await db.update(
      'company_settings',
      updated.toMap(),
      where: 'id = 1',
    );
    await _insertAudit(
      db,
      action: 'UPDATE_SETTINGS',
      targetId: 'company_settings',
      performedBy: performedBy,
      details: 'Updated shared ID prefix (${updated.idPrefix}) & settings',
    );
  }

  Future<List<CompanyProfile>> getAllCompanyProfiles({
    bool activeOnly = true,
  }) async {
    final db = await database;
    final rows = await db.query(
      'company_profiles',
      where: activeOnly ? 'is_active = 1' : null,
      orderBy: 'id ASC',
    );
    final list = <CompanyProfile>[];
    for (final row in rows) {
      final compId = row['id'] as int;
      final branchRows = await db.query(
        'company_branches',
        where: 'company_id = ?',
        whereArgs: [compId],
        orderBy: 'id ASC',
      );
      final bankRows = await db.query(
        'company_banks',
        where: 'company_id = ?',
        whereArgs: [compId],
        orderBy: 'id ASC',
      );
      list.add(
        CompanyProfile.fromMap(
          row,
          branches: branchRows.map(CompanyBranch.fromMap).toList(),
          banks: bankRows.map(CompanyBank.fromMap).toList(),
        ),
      );
    }
    return list;
  }

  Future<CompanyProfile?> getCompanyProfileById(int id) async {
    final list = await getAllCompanyProfiles(activeOnly: false);
    for (final c in list) {
      if (c.id == id) return c;
    }
    return null;
  }

  Future<int> saveCompanyProfile(
    CompanyProfile profile, {
    required String performedBy,
  }) async {
    final db = await database;
    final now = DateTime.now().toIso8601String();

    return db.transaction<int>((txn) async {
      late int companyId;
      if (profile.id == null) {
        final insertMap = profile.copyWith(createdAt: now).toMap()..remove('id');
        companyId = await txn.insert('company_profiles', insertMap);
      } else {
        companyId = profile.id!;
        await txn.update(
          'company_profiles',
          profile.toMap(),
          where: 'id = ?',
          whereArgs: [companyId],
        );
        await txn.delete(
          'company_branches',
          where: 'company_id = ?',
          whereArgs: [companyId],
        );
        await txn.delete(
          'company_banks',
          where: 'company_id = ?',
          whereArgs: [companyId],
        );
      }

      for (final br in profile.branches) {
        if (br.branchName.trim().isEmpty && br.nickname.trim().isEmpty) continue;
        final m = br.toMap(companyId)..remove('id');
        await txn.insert('company_branches', m);
      }

      for (final bk in profile.banks) {
        if (bk.bankName.trim().isEmpty && bk.nickname.trim().isEmpty) continue;
        final m = bk.toMap(companyId)..remove('id');
        await txn.insert('company_banks', m);
      }

      await _insertAudit(
        txn,
        action: profile.id == null ? 'CREATE_COMPANY' : 'UPDATE_COMPANY',
        targetId: '$companyId',
        performedBy: performedBy,
        details: 'Saved company profile: ${profile.companyName}',
      );
      return companyId;
    });
  }

  Future<void> deleteCompanyProfile(
    int id, {
    required String performedBy,
  }) async {
    final db = await database;
    await db.delete('company_profiles', where: 'id = ?', whereArgs: [id]);
    await _insertAudit(
      db,
      action: 'DELETE_COMPANY',
      targetId: '$id',
      performedBy: performedBy,
      details: 'Deleted company profile #$id',
    );
  }

  // ---------------------------------------------------------------------------
  // Company-wise Clients & Client-wise Sites (Admin Portal #7, #8, #9)
  // ---------------------------------------------------------------------------

  Future<List<ClientRecord>> getClients({
    int? companyId,
    bool activeOnly = true,
  }) async {
    final db = await database;
    final where = <String>[];
    final args = <dynamic>[];
    if (companyId != null) {
      where.add('c.company_id = ?');
      args.add(companyId);
    }
    if (activeOnly) {
      where.add('c.is_active = 1');
    }

    final rows = await db.rawQuery('''
      SELECT c.*, cp.company_name
      FROM clients c
      LEFT JOIN company_profiles cp ON cp.id = c.company_id
      ${where.isEmpty ? '' : 'WHERE ${where.join(' AND ')}'}
      ORDER BY c.client_name ASC
    ''', args);

    final list = <ClientRecord>[];
    for (final row in rows) {
      final clientId = row['id'] as int;
      final contactRows = await db.query(
        'client_contacts',
        where: 'client_id = ?',
        whereArgs: [clientId],
        orderBy: 'id ASC',
      );
      list.add(
        ClientRecord.fromMap(
          row,
          authorisedPersons: contactRows.map(ContactPerson.fromMap).toList(),
        ),
      );
    }
    return list;
  }

  Future<int> saveClient(
    ClientRecord client, {
    required String performedBy,
  }) async {
    final db = await database;
    final now = DateTime.now().toIso8601String();

    return db.transaction<int>((txn) async {
      late int clientId;
      if (client.id == null) {
        final insertMap = client.copyWith(createdAt: now).toMap()..remove('id');
        clientId = await txn.insert('clients', insertMap);
      } else {
        clientId = client.id!;
        await txn.update(
          'clients',
          client.toMap(),
          where: 'id = ?',
          whereArgs: [clientId],
        );
        await txn.delete(
          'client_contacts',
          where: 'client_id = ?',
          whereArgs: [clientId],
        );
      }

      for (final p in client.authorisedPersons.where((e) => e.hasAnyValue)) {
        final m = p.toMap('client_id', clientId)..remove('id');
        await txn.insert('client_contacts', m);
      }

      await _insertAudit(
        txn,
        action: client.id == null ? 'CREATE_CLIENT' : 'UPDATE_CLIENT',
        targetId: '$clientId',
        performedBy: performedBy,
        details: 'Saved client: ${client.clientName}',
      );
      return clientId;
    });
  }

  Future<void> deleteClient(int id, {required String performedBy}) async {
    final db = await database;
    await db.delete('clients', where: 'id = ?', whereArgs: [id]);
    await _insertAudit(
      db,
      action: 'DELETE_CLIENT',
      targetId: '$id',
      performedBy: performedBy,
      details: 'Deleted client #$id',
    );
  }

  Future<List<ClientSite>> getSites({
    int? clientId,
    bool activeOnly = true,
  }) async {
    final db = await database;
    final where = <String>[];
    final args = <dynamic>[];
    if (clientId != null) {
      where.add('s.client_id = ?');
      args.add(clientId);
    }
    if (activeOnly) {
      where.add('s.is_active = 1');
    }

    final rows = await db.rawQuery('''
      SELECT s.*, c.client_name, c.company_id
      FROM client_sites s
      LEFT JOIN clients c ON c.id = s.client_id
      ${where.isEmpty ? '' : 'WHERE ${where.join(' AND ')}'}
      ORDER BY s.unit_name ASC
    ''', args);

    final list = <ClientSite>[];
    for (final row in rows) {
      final siteId = row['id'] as int;
      final contactRows = await db.query(
        'site_contacts',
        where: 'site_id = ?',
        whereArgs: [siteId],
        orderBy: 'id ASC',
      );
      list.add(
        ClientSite.fromMap(
          row,
          companyId: (row['company_id'] ?? 1) as int,
          contactPersons: contactRows.map(ContactPerson.fromMap).toList(),
        ),
      );
    }
    return list;
  }

  Future<int> saveSite(
    ClientSite site, {
    required String performedBy,
  }) async {
    final db = await database;
    final now = DateTime.now().toIso8601String();

    return db.transaction<int>((txn) async {
      late int siteId;
      if (site.id == null) {
        final insertMap = site.copyWith(createdAt: now).toMap()..remove('id');
        siteId = await txn.insert('client_sites', insertMap);
      } else {
        siteId = site.id!;
        await txn.update(
          'client_sites',
          site.toMap(),
          where: 'id = ?',
          whereArgs: [siteId],
        );
        await txn.delete(
          'site_contacts',
          where: 'site_id = ?',
          whereArgs: [siteId],
        );
      }

      for (final p in site.contactPersons.where((e) => e.hasAnyValue)) {
        final m = p.toMap('site_id', siteId)..remove('id');
        await txn.insert('site_contacts', m);
      }

      await _insertAudit(
        txn,
        action: site.id == null ? 'CREATE_SITE' : 'UPDATE_SITE',
        targetId: '$siteId',
        performedBy: performedBy,
        details: 'Saved site: ${site.unitName}',
      );
      return siteId;
    });
  }

  Future<void> deleteSite(int id, {required String performedBy}) async {
    final db = await database;
    await db.delete('client_sites', where: 'id = ?', whereArgs: [id]);
    await _insertAudit(
      db,
      action: 'DELETE_SITE',
      targetId: '$id',
      performedBy: performedBy,
      details: 'Deleted site #$id',
    );
  }

  // ---------------------------------------------------------------------------
  // Master Field Options
  // ---------------------------------------------------------------------------

  Future<List<MasterOption>> getMasterOptions(
    String category, {
    bool activeOnly = true,
  }) async {
    final db = await database;
    final rows = await db.query(
      'master_options',
      where: activeOnly ? 'category = ? AND is_active = 1' : 'category = ?',
      whereArgs: [category],
      orderBy: 'sort_order ASC, label ASC',
    );
    return rows.map(MasterOption.fromMap).toList();
  }

  Future<void> addMasterOption(
    String category,
    String label, {
    required String performedBy,
  }) async {
    final db = await database;
    final existing = await db.query(
      'master_options',
      where: 'category = ?',
      whereArgs: [category],
    );
    await db.insert(
      'master_options',
      {
        'category': category,
        'label': label.trim(),
        'is_active': 1,
        'sort_order': existing.length + 1,
      },
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
    await _insertAudit(
      db,
      action: 'ADD_MASTER_OPTION',
      targetId: category,
      performedBy: performedBy,
      details: 'Added "$label" under $category',
    );
  }

  Future<void> toggleMasterOption(int id, bool isActive) async {
    final db = await database;
    await db.update(
      'master_options',
      {'is_active': isActive ? 1 : 0},
      where: 'id = ?',
      whereArgs: [id],
    );
  }

  Future<void> deleteMasterOption(int id) async {
    final db = await database;
    await db.delete('master_options', where: 'id = ?', whereArgs: [id]);
  }

  // ---------------------------------------------------------------------------
  // Employee Submission, Approval Workflow, Duplicate Aadhaar & CRUD
  // ---------------------------------------------------------------------------

  Future<String> previewNextEmployeeId() async {
    final db = await database;
    final settings = await getCompanySettings();
    final seq = await _computeNextSequence(db, settings);
    return settings.formatEmployeeId(seq);
  }

  Future<int> _computeNextSequence(
    DatabaseExecutor db,
    CompanySettings settings,
  ) async {
    int nextSeq = settings.nextSequence;
    final rows = await db.rawQuery('SELECT employee_id FROM employees');
    final prefix = settings.idPrefix.trim().toUpperCase();
    for (final row in rows) {
      final empId = (row['employee_id'] ?? '') as String;
      if (empId.toUpperCase().startsWith(prefix)) {
        final suffix = empId.substring(prefix.length);
        final numVal = int.tryParse(suffix);
        if (numVal != null && numVal >= nextSeq) {
          nextSeq = numVal + 1;
        }
      }
    }
    return nextSeq;
  }

  Future<String> _generateNextSubmissionRef(DatabaseExecutor db) async {
    final rows = await db.rawQuery('SELECT submission_ref FROM employees');
    int maxNum = 0;
    for (final row in rows) {
      final ref = (row['submission_ref'] ?? '') as String;
      if (ref.startsWith('REQ-')) {
        final numVal = int.tryParse(ref.substring(4));
        if (numVal != null && numVal > maxNum) {
          maxNum = numVal;
        }
      }
    }
    return 'REQ-${(maxNum + 1).toString().padLeft(4, '0')}';
  }

  /// Submits a new employee into the Admin Approval Queue WITHOUT generating an ID Number yet.
  Future<Employee> submitEmployeeForApproval(
    Employee employee, {
    required String performedBy,
  }) async {
    final db = await database;
    final now = DateTime.now().toIso8601String();

    return db.transaction<Employee>((txn) async {
      final subRef = await _generateNextSubmissionRef(txn);
      final computedAge =
          SecurityUtils.calculateAge(employee.dob) ?? employee.age;
      final effectivePresent = employee.samePresentAddress
          ? employee.permanentAddress
          : employee.presentAddress;

      // Keep internal FK key = subRef while approvalStatus == 'pending'
      final record = employee.copyWith(
        employeeId: subRef,
        submissionRef: subRef,
        approvalStatus: 'pending',
        approvedBy: '',
        approvedAt: '',
        rejectedReason: '',
        age: computedAge,
        presentAddress: effectivePresent,
        joiningDate: employee.joiningDate.isEmpty
            ? now.split('T').first
            : employee.joiningDate,
        createdBy: performedBy,
        createdAt: now,
        updatedBy: performedBy,
        updatedAt: now,
      );

      final insertMap = record.toMap()..remove('id');
      final rowId = await txn.insert('employees', insertMap);

      for (final exp in record.workExperiences.where((e) => e.hasAnyValue)) {
        await txn.insert('employee_work_experiences', exp.toMap(subRef));
      }

      for (final att in record.attachments.values) {
        await txn.insert(
          'employee_attachments',
          att.toMap(subRef),
          conflictAlgorithm: ConflictAlgorithm.replace,
        );
      }

      await _insertAudit(
        txn,
        action: 'SUBMIT_FOR_APPROVAL',
        targetId: subRef,
        performedBy: performedBy,
        details:
            'Submitted ${record.fullName} ($subRef) by @$performedBy for Admin approval',
      );

      return record.copyWith(id: rowId);
    });
  }

  /// Finds existing employees sharing the same Aadhaar number (excluding rejected / self).
  Future<List<Employee>> findDuplicateAadhaarEmployees(
    String aadharNumber, {
    int? excludeRowId,
  }) async {
    final clean = aadharNumber.trim();
    if (clean.isEmpty) return [];
    final db = await database;
    final rows = await db.query(
      'employees',
      where: excludeRowId != null
          ? "aadhar_number = ? AND id != ? AND approval_status != 'rejected'"
          : "aadhar_number = ? AND approval_status != 'rejected'",
      whereArgs: excludeRowId != null ? [clean, excludeRowId] : [clean],
      orderBy: 'id ASC',
    );
    final list = <Employee>[];
    for (final row in rows) {
      list.add(await _hydrateEmployee(db, row));
    }
    return list;
  }

  /// Approves a pending employee submission, verifies no duplicate approved Aadhaar exists,
  /// and generates the official shared-format Employee ID (`PG000001`).
  Future<Employee> approveEmployeeSubmission(
    Employee pendingEmployee, {
    required String approvedBy,
  }) async {
    final db = await database;
    final now = DateTime.now().toIso8601String();

    return db.transaction<Employee>((txn) async {
      // Check duplicate Aadhaar against already approved or other non-rejected entries
      final dupRows = await txn.query(
        'employees',
        where:
            "aadhar_number = ? AND id != ? AND approval_status = 'approved'",
        whereArgs: [pendingEmployee.aadharNumber.trim(), pendingEmployee.id ?? -1],
      );
      if (dupRows.isNotEmpty) {
        final existingId = (dupRows.first['employee_id'] ?? '') as String;
        final existingName = (dupRows.first['full_name'] ?? '') as String;
        throw DuplicateAadhaarException(
          'Duplicate Aadhaar! Already registered to $existingName ($existingId). Please Reject this duplicate entry.',
        );
      }

      final settingsRows =
          await txn.query('company_settings', where: 'id = 1', limit: 1);
      final settings = settingsRows.isEmpty
          ? const CompanySettings()
          : CompanySettings.fromMap(settingsRows.first);

      final seq = await _computeNextSequence(txn, settings);
      final generatedId = settings.formatEmployeeId(seq);
      final oldKey = pendingEmployee.employeeId;

      final existingExp = await txn.query(
        'employee_work_experiences',
        where: 'employee_id = ?',
        whereArgs: [oldKey],
      );
      final existingAtt = await txn.query(
        'employee_attachments',
        where: 'employee_id = ?',
        whereArgs: [oldKey],
      );

      // Remove child rows temporarily to avoid FK issues while switching key from REQ-xxxx -> PG000001
      await txn.delete(
        'employee_work_experiences',
        where: 'employee_id = ?',
        whereArgs: [oldKey],
      );
      await txn.delete(
        'employee_attachments',
        where: 'employee_id = ?',
        whereArgs: [oldKey],
      );

      final updated = pendingEmployee.copyWith(
        employeeId: generatedId,
        approvalStatus: 'approved',
        approvedBy: approvedBy,
        approvedAt: now,
        rejectedReason: '',
        updatedBy: approvedBy,
        updatedAt: now,
      );

      await txn.update(
        'employees',
        updated.toMap(),
        where: 'id = ?',
        whereArgs: [pendingEmployee.id],
      );

      for (final row in existingExp) {
        final exp = WorkExperience.fromMap(row);
        await txn.insert(
          'employee_work_experiences',
          exp.toMap(generatedId)..remove('id'),
        );
      }

      for (final row in existingAtt) {
        final att = EmployeeAttachment.fromMap(row);
        await txn.insert(
          'employee_attachments',
          att.toMap(generatedId)..remove('id'),
          conflictAlgorithm: ConflictAlgorithm.replace,
        );
      }

      await txn.update(
        'company_settings',
        {'next_sequence': seq + 1, 'updated_at': now},
        where: 'id = 1',
      );

      await _insertAudit(
        txn,
        action: 'APPROVE_EMPLOYEE',
        targetId: generatedId,
        performedBy: approvedBy,
        details:
            'Approved ${updated.fullName} (Entered by @${updated.createdBy}) -> Assigned ID $generatedId',
      );

      return updated;
    });
  }

  Future<void> rejectEmployeeSubmission(
    Employee pendingEmployee, {
    required String reason,
    required String rejectedBy,
  }) async {
    final db = await database;
    final now = DateTime.now().toIso8601String();
    await db.update(
      'employees',
      {
        'approval_status': 'rejected',
        'rejected_reason': reason.trim(),
        'updated_by': rejectedBy,
        'updated_at': now,
      },
      where: 'id = ?',
      whereArgs: [pendingEmployee.id],
    );
    await _insertAudit(
      db,
      action: 'REJECT_EMPLOYEE',
      targetId: pendingEmployee.displayCode,
      performedBy: rejectedBy,
      details:
          'Rejected ${pendingEmployee.fullName} (Entered by @${pendingEmployee.createdBy}): $reason',
    );
  }

  Future<List<Employee>> getEmployeesByApprovalStatus(
    String approvalStatus, {
    String? createdBy,
  }) async {
    final db = await database;
    final where = <String>['approval_status = ?'];
    final args = <dynamic>[approvalStatus];
    if (createdBy != null && createdBy.trim().isNotEmpty) {
      where.add('LOWER(created_by) = LOWER(?)');
      args.add(createdBy.trim());
    }
    final rows = await db.query(
      'employees',
      where: where.join(' AND '),
      whereArgs: args,
      orderBy: 'id DESC',
    );
    final list = <Employee>[];
    for (final row in rows) {
      list.add(await _hydrateEmployee(db, row));
    }
    return list;
  }

  /// Direct approved employee insert (used by admin/tests & migrations).
  Future<Employee> insertEmployee(
    Employee employee, {
    required String performedBy,
  }) async {
    final db = await database;
    final now = DateTime.now().toIso8601String();

    return db.transaction<Employee>((txn) async {
      final settingsRows =
          await txn.query('company_settings', where: 'id = 1', limit: 1);
      final settings = settingsRows.isEmpty
          ? const CompanySettings()
          : CompanySettings.fromMap(settingsRows.first);

      final seq = await _computeNextSequence(txn, settings);
      final generatedId = employee.employeeId.trim().isNotEmpty
          ? employee.employeeId.trim()
          : settings.formatEmployeeId(seq);

      final computedAge =
          SecurityUtils.calculateAge(employee.dob) ?? employee.age;
      final effectivePresent = employee.samePresentAddress
          ? employee.permanentAddress
          : employee.presentAddress;

      final record = employee.copyWith(
        employeeId: generatedId,
        approvalStatus: 'approved',
        approvedBy: performedBy,
        approvedAt: now,
        age: computedAge,
        presentAddress: effectivePresent,
        joiningDate: employee.joiningDate.isEmpty
            ? now.split('T').first
            : employee.joiningDate,
        createdBy: performedBy,
        createdAt: now,
        updatedBy: performedBy,
        updatedAt: now,
      );

      final insertMap = record.toMap()..remove('id');
      final rowId = await txn.insert('employees', insertMap);

      for (final exp in record.workExperiences.where((e) => e.hasAnyValue)) {
        await txn.insert('employee_work_experiences', exp.toMap(generatedId));
      }

      for (final att in record.attachments.values) {
        await txn.insert(
          'employee_attachments',
          att.toMap(generatedId),
          conflictAlgorithm: ConflictAlgorithm.replace,
        );
      }

      await txn.update(
        'company_settings',
        {'next_sequence': seq + 1, 'updated_at': now},
        where: 'id = 1',
      );

      await _insertAudit(
        txn,
        action: 'CREATE_EMPLOYEE',
        targetId: generatedId,
        performedBy: performedBy,
        details: 'Onboarded ${record.fullName} ($generatedId)',
      );

      return record.copyWith(id: rowId);
    });
  }

  Future<Employee> updateEmployee(
    Employee employee, {
    required String performedBy,
  }) async {
    final db = await database;
    final now = DateTime.now().toIso8601String();

    return db.transaction<Employee>((txn) async {
      final computedAge =
          SecurityUtils.calculateAge(employee.dob) ?? employee.age;
      final effectivePresent = employee.samePresentAddress
          ? employee.permanentAddress
          : employee.presentAddress;

      final updated = employee.copyWith(
        age: computedAge,
        presentAddress: effectivePresent,
        updatedBy: performedBy,
        updatedAt: now,
      );

      await txn.update(
        'employees',
        updated.toMap(),
        where: 'employee_id = ?',
        whereArgs: [updated.employeeId],
      );

      await txn.delete(
        'employee_work_experiences',
        where: 'employee_id = ?',
        whereArgs: [updated.employeeId],
      );
      for (final exp in updated.workExperiences.where((e) => e.hasAnyValue)) {
        await txn.insert(
          'employee_work_experiences',
          exp.toMap(updated.employeeId),
        );
      }

      await txn.delete(
        'employee_attachments',
        where: 'employee_id = ?',
        whereArgs: [updated.employeeId],
      );
      for (final att in updated.attachments.values) {
        await txn.insert(
          'employee_attachments',
          att.toMap(updated.employeeId),
          conflictAlgorithm: ConflictAlgorithm.replace,
        );
      }

      await _insertAudit(
        txn,
        action: 'UPDATE_EMPLOYEE',
        targetId: updated.employeeId,
        performedBy: performedBy,
        details: 'Updated employee profile for ${updated.fullName}',
      );

      return updated;
    });
  }

  Future<void> updateLeftEmployeeDetails({
    required String employeeId,
    required String leftDate,
    required String leftReason,
    required String fnfStatus,
    required String fnfAmount,
    required String fnfNotes,
    required String performedBy,
  }) async {
    final db = await database;
    final now = DateTime.now().toIso8601String();
    await db.update(
      'employees',
      {
        'status': 'left',
        'left_date': leftDate,
        'left_reason': leftReason,
        'fnf_status': fnfStatus,
        'fnf_amount': fnfAmount,
        'fnf_notes': fnfNotes,
        'updated_by': performedBy,
        'updated_at': now,
      },
      where: 'employee_id = ?',
      whereArgs: [employeeId],
    );
    await _insertAudit(
      db,
      action: 'LEFT_EMPLOYEE',
      targetId: employeeId,
      performedBy: performedBy,
      details: 'Marked Left ($leftDate) — F&F: $fnfStatus',
    );
  }

  Future<void> reactivateEmployee(
    String employeeId, {
    required String performedBy,
  }) async {
    final db = await database;
    final now = DateTime.now().toIso8601String();
    await db.update(
      'employees',
      {
        'status': 'active',
        'left_date': '',
        'left_reason': '',
        'updated_by': performedBy,
        'updated_at': now,
      },
      where: 'employee_id = ?',
      whereArgs: [employeeId],
    );
    await _insertAudit(
      db,
      action: 'REACTIVATE_EMPLOYEE',
      targetId: employeeId,
      performedBy: performedBy,
      details: 'Re-activated employee $employeeId',
    );
  }

  Future<Employee?> getEmployeeById(String employeeId) async {
    final db = await database;
    final rows = await db.query(
      'employees',
      where: 'LOWER(employee_id) = LOWER(?)',
      whereArgs: [employeeId.trim()],
      limit: 1,
    );
    if (rows.isEmpty) return null;
    return _hydrateEmployee(db, rows.first);
  }

  Future<List<Employee>> searchEmployees({
    String query = '',
    String? statusFilter, // null | 'active' | 'left'
    String? approvalFilter = 'approved', // null for all
    String? createdByFilter,
  }) async {
    final db = await database;
    final whereClauses = <String>[];
    final args = <dynamic>[];

    if (approvalFilter != null && approvalFilter.isNotEmpty) {
      whereClauses.add('approval_status = ?');
      args.add(approvalFilter);
    }

    if (statusFilter != null && statusFilter.isNotEmpty) {
      whereClauses.add('status = ?');
      args.add(statusFilter);
    }

    if (createdByFilter != null && createdByFilter.isNotEmpty) {
      whereClauses.add('LOWER(created_by) = LOWER(?)');
      args.add(createdByFilter.trim());
    }

    if (query.trim().isNotEmpty) {
      final like = '%${query.trim()}%';
      whereClauses.add(
        '(employee_id LIKE ? OR submission_ref LIKE ? OR full_name LIKE ? OR mobile_number LIKE ? OR aadhar_number LIKE ? OR client_name LIKE ?)',
      );
      args.addAll([like, like, like, like, like, like]);
    }

    final rows = await db.query(
      'employees',
      where: whereClauses.isEmpty ? null : whereClauses.join(' AND '),
      whereArgs: args.isEmpty ? null : args,
      orderBy: 'id DESC',
    );

    final list = <Employee>[];
    for (final row in rows) {
      list.add(await _hydrateEmployee(db, row));
    }
    return list;
  }

  Future<Employee> _hydrateEmployee(
    Database db,
    Map<String, dynamic> row,
  ) async {
    final empId = (row['employee_id'] ?? '') as String;
    final expRows = await db.query(
      'employee_work_experiences',
      where: 'employee_id = ?',
      whereArgs: [empId],
      orderBy: 'slot_index ASC',
    );
    final attRows = await db.query(
      'employee_attachments',
      where: 'employee_id = ?',
      whereArgs: [empId],
    );

    final attachments = <String, EmployeeAttachment>{};
    for (final att in attRows) {
      final parsed = EmployeeAttachment.fromMap(att);
      attachments[parsed.docKey] = parsed;
    }

    return Employee.fromMap(
      row,
      workExperiences: expRows.map(WorkExperience.fromMap).toList(),
      attachments: attachments,
    );
  }

  // ---------------------------------------------------------------------------
  // Dashboard KPIs & Audit Trail
  // ---------------------------------------------------------------------------

  Future<DashboardStats> getDashboardStats() async {
    final db = await database;
    final allRows = await db.query(
      'employees',
      columns: [
        'status',
        'approval_status',
        'fnf_status',
        'medical_issued_date',
        'bgv_issued_date',
        'created_at',
      ],
    );

    int totalApproved = 0;
    int active = 0;
    int left = 0;
    int pendingFnf = 0;
    int invalidCerts = 0;
    int joinedThisMonth = 0;
    int pendingApprovals = 0;
    int rejectedApprovals = 0;

    final now = DateTime.now();
    final monthPrefix =
        '${now.year.toString().padLeft(4, '0')}-${now.month.toString().padLeft(2, '0')}';

    for (final row in allRows) {
      final approval = (row['approval_status'] ?? 'approved') as String;
      if (approval == 'pending') {
        pendingApprovals++;
        continue;
      }
      if (approval == 'rejected') {
        rejectedApprovals++;
        continue;
      }

      totalApproved++;
      final status = (row['status'] ?? 'active') as String;
      final fnfStatus = (row['fnf_status'] ?? 'Pending') as String;
      final med = (row['medical_issued_date'] ?? '') as String;
      final bgv = (row['bgv_issued_date'] ?? '') as String;
      final createdAt = (row['created_at'] ?? '') as String;

      if (status == 'left') {
        left++;
        if (fnfStatus != 'Settled') {
          pendingFnf++;
        }
      } else {
        active++;
        if (med.isNotEmpty && !SecurityUtils.isWithinSixMonths(med) ||
            bgv.isNotEmpty && !SecurityUtils.isWithinSixMonths(bgv)) {
          invalidCerts++;
        }
      }

      if (createdAt.startsWith(monthPrefix)) {
        joinedThisMonth++;
      }
    }

    final userCountResult = await db.rawQuery(
      'SELECT COUNT(*) as cnt FROM app_users WHERE is_active = 1',
    );
    final activeUsers = (userCountResult.first['cnt'] as int?) ?? 0;

    return DashboardStats(
      totalEmployees: totalApproved,
      activeEmployees: active,
      leftEmployees: left,
      pendingFnf: pendingFnf,
      expiringOrInvalidCerts: invalidCerts,
      joinedThisMonth: joinedThisMonth,
      activeUsers: activeUsers,
      pendingApprovals: pendingApprovals,
      rejectedApprovals: rejectedApprovals,
    );
  }

  Future<List<AuditLogEntry>> getRecentAuditLogs({int limit = 40}) async {
    final db = await database;
    final rows = await db.query(
      'audit_logs',
      orderBy: 'id DESC',
      limit: limit,
    );
    return rows.map(AuditLogEntry.fromMap).toList();
  }

  Future<String> getMeta(String key, {String defaultValue = ''}) async {
    final db = await database;
    final rows = await db.query(
      'app_meta',
      where: 'meta_key = ?',
      whereArgs: [key],
      limit: 1,
    );
    if (rows.isEmpty) return defaultValue;
    return (rows.first['meta_value'] ?? defaultValue) as String;
  }

  Future<void> setMeta(String key, String value) async {
    final db = await database;
    await db.insert(
      'app_meta',
      {'meta_key': key, 'meta_value': value},
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  Future<void> _insertAudit(
    DatabaseExecutor db, {
    required String action,
    required String targetId,
    required String performedBy,
    required String details,
  }) async {
    await db.insert('audit_logs', {
      'action': action,
      'target_id': targetId,
      'performed_by': performedBy,
      'details': details,
      'created_at': DateTime.now().toIso8601String(),
    });
  }
}
