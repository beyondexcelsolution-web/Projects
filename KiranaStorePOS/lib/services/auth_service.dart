import '../database/db_helper.dart';

enum UserRole { admin, staff }

class AuthService {
  static const String keyLoggedInRole = 'auth_logged_in_role'; // 'ADMIN', 'STAFF', 'NONE'
  static const String keyLoggedInUser = 'auth_logged_in_user';
  static const String keyAdminUser = 'auth_admin_user';
  static const String keyAdminPass = 'auth_admin_pass';

  /// Check if a user is currently logged in
  static Future<bool> isLoggedIn() async {
    final role = await getCurrentRole();
    return role == UserRole.admin || role == UserRole.staff;
  }

  /// Get current role
  static Future<UserRole?> getCurrentRole() async {
    final roleStr = await DatabaseHelper.instance.getSetting(keyLoggedInRole, defaultValue: 'NONE');
    if (roleStr == 'ADMIN') return UserRole.admin;
    if (roleStr == 'STAFF') return UserRole.staff;
    return null;
  }

  /// Get current logged in username or staff display name
  static Future<String> getCurrentUsername() async {
    return await DatabaseHelper.instance.getSetting(keyLoggedInUser, defaultValue: '');
  }

  /// Authenticate and set session
  static Future<UserRole?> login(String username, String password) async {
    final cleanUser = username.trim();
    final cleanPass = password.trim();

    if (cleanUser.isEmpty || cleanPass.isEmpty) return null;

    // 1. Check Owner / Admin credentials
    final adminUser = await DatabaseHelper.instance.getSetting(keyAdminUser, defaultValue: 'admin');
    final adminPass = await DatabaseHelper.instance.getSetting(keyAdminPass, defaultValue: 'admin123');

    if (cleanUser.toLowerCase() == adminUser.toLowerCase() && cleanPass == adminPass) {
      await DatabaseHelper.instance.setSetting(keyLoggedInRole, 'ADMIN');
      await DatabaseHelper.instance.setSetting(keyLoggedInUser, adminUser);
      return UserRole.admin;
    }

    // 2. Check Multiple Staff Members in Database
    try {
      final staff = await DatabaseHelper.instance.getStaffByUsername(cleanUser);
      if (staff != null && staff.isActive && staff.password == cleanPass) {
        await DatabaseHelper.instance.setSetting(keyLoggedInRole, 'STAFF');
        await DatabaseHelper.instance.setSetting(
          keyLoggedInUser,
          staff.name.isNotEmpty ? staff.name : staff.username,
        );
        return UserRole.staff;
      }
    } catch (_) {}

    // 3. Fallback for default staff if database was fresh
    if (cleanUser.toLowerCase() == 'staff' && (cleanPass == 'staff123' || cleanPass == '123')) {
      await DatabaseHelper.instance.setSetting(keyLoggedInRole, 'STAFF');
      await DatabaseHelper.instance.setSetting(keyLoggedInUser, 'Billing Staff');
      return UserRole.staff;
    }

    return null;
  }

  /// Clear session
  static Future<void> logout() async {
    await DatabaseHelper.instance.setSetting(keyLoggedInRole, 'NONE');
    await DatabaseHelper.instance.setSetting(keyLoggedInUser, '');
  }

  /// Update admin credentials
  static Future<void> updateAdminCredentials(String user, String pass) async {
    await DatabaseHelper.instance.setSetting(keyAdminUser, user.trim());
    await DatabaseHelper.instance.setSetting(keyAdminPass, pass.trim());
  }

  /// Get admin username
  static Future<String> getAdminUsername() async {
    return await DatabaseHelper.instance.getSetting(keyAdminUser, defaultValue: 'admin');
  }

  /// Get current credential info
  static Future<Map<String, String>> getCredentialDetails() async {
    final adminUser = await DatabaseHelper.instance.getSetting(keyAdminUser, defaultValue: 'admin');
    final adminPass = await DatabaseHelper.instance.getSetting(keyAdminPass, defaultValue: 'admin123');
    return {
      'adminUser': adminUser,
      'adminPass': adminPass,
    };
  }
}
