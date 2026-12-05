import 'dart:convert';
import 'dart:io';
import '../database/db_helper.dart';
import '../models/staff_user.dart';
import 'p2p_sync_service.dart';
import 'firebase_sync_service.dart';

class DevicePairingService {
  static const String keyIsDevicePaired = 'device_is_paired';
  static const String keyPairedStaffName = 'paired_staff_name';
  static const String keyPairedStaffUser = 'paired_staff_user';
  static const String keyPairedCanBill = 'paired_can_bill';
  static const String keyPairedCanInventory = 'paired_can_inventory';
  static const String keyPairedCanCredit = 'paired_can_credit';
  static const String keyPairedCanReports = 'paired_can_reports';
  static const String keyPairedCanInward = 'paired_can_inward';

  /// Generates pairing payload string to be embedded inside QR code or WhatsApp message.
  /// Lightweight pairing payload (credentials, store key, permissions, Wi-Fi IP)
  /// that fits safely within standard QR code capacity and renders instantly!
  static Future<String> generatePairingPayload({
    required StaffUser staff,
    required String storeName,
    required String storePhone,
  }) async {
    // Start local server on Owner phone so Staff can sync updates over Wi-Fi
    try {
      await P2PSyncService.startOwnerServer();
    } catch (_) {}

    String ownerIp = '';
    try {
      ownerIp = await P2PSyncService.getLocalIp() ?? '';
    } catch (_) {}

    // Auto-sync entire inventory live to Firebase Cloud in background
    try {
      FirebaseSyncService.uploadAllProductsToFirebase();
    } catch (_) {}

    String storeKey = '';
    try {
      storeKey = await FirebaseSyncService.getStoreKey();
    } catch (_) {
      storeKey = storePhone.isNotEmpty ? storePhone : '9876543210';
    }

    // Keep payload focused on pairing & auth so the QR code generates in 1ms
    // and easily fits standard QR code camera scanning capacity (< 300 bytes)
    final payloadMap = {
      'type': 'KIRANA_PAIRING_V2',
      'storeName': storeName,
      'storePhone': storePhone,
      'storeKey': storeKey,
      'staffId': staff.id,
      'staffName': staff.name,
      'staffUser': staff.username,
      'staffPass': staff.password,
      'canBill': staff.canBill,
      'canInventory': staff.canViewInventory,
      'canCredit': staff.canGiveCredit,
      'canReports': staff.canViewReports,
      'canInward': staff.canInwardStock,
      'ownerIp': ownerIp,
      'products': <Map<String, dynamic>>[],
      'pairedAt': DateTime.now().toIso8601String(),
    };

    final rawJson = jsonEncode(payloadMap);
    final rawBytes = utf8.encode(rawJson);
    final compressedBytes = gzip.encode(rawBytes);

    // Prefix with GZ: so the scanner knows it is gzip-compressed
    return 'GZ:${base64Encode(compressedBytes)}';
  }

  /// Checks if this Android device is permanently paired to an Owner's store
  static Future<bool> isDevicePaired() async {
    final val = await DatabaseHelper.instance.getSetting(keyIsDevicePaired, defaultValue: 'false');
    return val == 'true';
  }

  /// Get paired permissions and staff info
  static Future<Map<String, dynamic>> getPairedStaffInfo() async {
    final staffName = await DatabaseHelper.instance.getSetting(keyPairedStaffName, defaultValue: 'Counter Staff');
    final staffUser = await DatabaseHelper.instance.getSetting(keyPairedStaffUser, defaultValue: 'staff');
    final canBill = await DatabaseHelper.instance.getSetting(keyPairedCanBill, defaultValue: 'true') == 'true';
    final canInventory = await DatabaseHelper.instance.getSetting(keyPairedCanInventory, defaultValue: 'false') == 'true';
    final canCredit = await DatabaseHelper.instance.getSetting(keyPairedCanCredit, defaultValue: 'false') == 'true';
    final canReports = await DatabaseHelper.instance.getSetting(keyPairedCanReports, defaultValue: 'false') == 'true';
    final canInward = await DatabaseHelper.instance.getSetting(keyPairedCanInward, defaultValue: 'false') == 'true';

    return {
      'name': staffName,
      'user': staffUser,
      'canBill': canBill,
      'canInventory': canInventory,
      'canCredit': canCredit,
      'canReports': canReports,
      'canInward': canInward,
    };
  }

  /// Applies pairing payload scanned from Owner's QR code or received via invite
  static Future<bool> applyPairingPayload(String rawInput) async {
    try {
      String jsonStr;
      final trimmed = rawInput.trim();

      if (trimmed.startsWith('GZ:')) {
        final b64 = trimmed.substring(3);
        final bytes = base64Decode(b64);
        final decompressed = gzip.decode(bytes);
        jsonStr = utf8.decode(decompressed);
      } else if (!trimmed.startsWith('{')) {
        jsonStr = utf8.decode(base64Decode(trimmed));
      } else {
        jsonStr = trimmed;
      }

      final decoded = jsonDecode(jsonStr);
      if (decoded is! Map<String, dynamic>) {
        return false;
      }
      final type = decoded['type'] as String? ?? '';
      if (type != 'KIRANA_PAIRING_V1' && type != 'KIRANA_PAIRING_V2') {
        return false;
      }

      final storeName = decoded['storeName'] as String? ?? 'Shri Kirana Store';
      final storePhone = decoded['storePhone'] as String? ?? '';
      final staffName = decoded['staffName'] as String? ?? 'Counter Staff';
      final staffUser = decoded['staffUser'] as String? ?? 'staff';

      final canBill = decoded['canBill'] as bool? ?? true;
      final canInventory = decoded['canInventory'] as bool? ?? false;
      final canCredit = decoded['canCredit'] as bool? ?? false;
      final canReports = decoded['canReports'] as bool? ?? false;
      final canInward = decoded['canInward'] as bool? ?? false;
      final ownerIp = (decoded['ownerIp'] as String?) ?? '';

      final storeKey = decoded['storeKey'] as String? ?? (storePhone.isNotEmpty ? storePhone : '9876543210');

      // Save pairing state permanently on counter device
      await DatabaseHelper.instance.setSetting('app_device_role', 'STAFF_COUNTER');
      await DatabaseHelper.instance.setSetting(keyIsDevicePaired, 'true');
      await DatabaseHelper.instance.setSetting('auth_logged_in_role', 'STAFF');
      await DatabaseHelper.instance.setSetting('auth_logged_in_user', staffName);
      await DatabaseHelper.instance.setSetting('store_name', storeName);
      await DatabaseHelper.instance.setSetting('firebase_store_key', storeKey);
      if (storePhone.isNotEmpty) {
        await DatabaseHelper.instance.setSetting('store_phone', storePhone);
      }
      if (ownerIp.isNotEmpty) {
        await DatabaseHelper.instance.setSetting('owner_sync_ip', ownerIp);
      }

      await DatabaseHelper.instance.setSetting(keyPairedStaffName, staffName);
      await DatabaseHelper.instance.setSetting(keyPairedStaffUser, staffUser);
      await DatabaseHelper.instance.setSetting(keyPairedCanBill, canBill ? 'true' : 'false');
      await DatabaseHelper.instance.setSetting(keyPairedCanInventory, canInventory ? 'true' : 'false');
      await DatabaseHelper.instance.setSetting(keyPairedCanCredit, canCredit ? 'true' : 'false');
      await DatabaseHelper.instance.setSetting(keyPairedCanReports, canReports ? 'true' : 'false');
      await DatabaseHelper.instance.setSetting(keyPairedCanInward, canInward ? 'true' : 'false');

      // 1. Direct Inventory Import from QR code payload!
      int embeddedCount = 0;
      if (decoded['products'] is List) {
        final rawList = decoded['products'] as List;
        final products = rawList.map((e) => P2PSyncService.parseProductMap(e as Map<String, dynamic>)).toList();
        if (products.isNotEmpty) {
          await DatabaseHelper.instance.upsertProductsBatch(products);
          embeddedCount = products.length;
        }
      }

      // 2. Also fetch latest updates live from Firebase Cloud in background
      FirebaseSyncService.downloadAllProductsFromFirebase();

      // 3. If embedded products was 0 and ownerIp is available, try local Wi-Fi sync
      if (embeddedCount == 0 && ownerIp.isNotEmpty) {
        try {
          await P2PSyncService.syncFromOwner(overrideIp: ownerIp);
        } catch (_) {}
      }

      return true;
    } catch (_) {
      return false;
    }
  }

  /// Unpair device and return to initial setup
  static Future<void> unpairDevice() async {
    await DatabaseHelper.instance.setSetting(keyIsDevicePaired, 'false');
    await DatabaseHelper.instance.setSetting('app_device_role', 'NONE');
    await DatabaseHelper.instance.setSetting('auth_logged_in_role', 'NONE');
    await DatabaseHelper.instance.setSetting('auth_logged_in_user', '');
  }
}
