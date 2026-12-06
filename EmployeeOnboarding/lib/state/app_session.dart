import 'package:flutter/foundation.dart';

import '../data/db/app_database.dart';
import '../data/models/app_user.dart';
import '../data/models/company_settings.dart';
import '../services/backup_service.dart';

/// Holds active user session, company settings, and dashboard metrics.
class AppSession extends ChangeNotifier {
  final AppDatabase _db = AppDatabase.instance;

  AppUser? _currentUser;
  CompanySettings _settings = const CompanySettings();
  DashboardStats _stats = const DashboardStats();
  bool _loading = false;
  String? _autoRestoredNotice;

  AppUser? get currentUser => _currentUser;
  CompanySettings get settings => _settings;
  DashboardStats get stats => _stats;
  bool get isLoading => _loading;
  bool get isLoggedIn => _currentUser != null;
  String? get autoRestoredNotice => _autoRestoredNotice;

  Future<void> initialize() async {
    _loading = true;
    notifyListeners();
    try {
      await _db.database;
      final autoRestored =
          await BackupService.instance.autoReconnectPreUpdateBackupIfNeeded();
      if (autoRestored != null) {
        _autoRestoredNotice =
            'Restored ${autoRestored.restoredEmployees} employees from pre-update backup.';
      }
      _settings = await _db.getCompanySettings();
      _stats = await _db.getDashboardStats();
    } finally {
      _loading = false;
      notifyListeners();
    }
  }

  Future<bool> login(String username, String password) async {
    final user = await _db.authenticate(username, password);
    if (user == null) {
      return false;
    }
    _currentUser = user;
    await refresh();
    return true;
  }

  Future<void> refresh() async {
    _settings = await _db.getCompanySettings();
    _stats = await _db.getDashboardStats();
    if (_currentUser?.id != null) {
      final latestUser = await _db.getUserById(_currentUser!.id!);
      if (latestUser != null && latestUser.isActive) {
        _currentUser = latestUser;
      } else {
        _currentUser = null;
      }
    }
    notifyListeners();
  }

  void logout() {
    _currentUser = null;
    notifyListeners();
  }
}
