import 'dart:convert';
import 'dart:math';

import 'package:crypto/crypto.dart';
import 'package:intl/intl.dart';

/// Security, validation, and date helpers used across the onboarding app.
class SecurityUtils {
  SecurityUtils._();

  /// Generates a random 16-byte hex salt for password hashing.
  static String generateSalt() {
    final random = Random.secure();
    final bytes = List<int>.generate(16, (_) => random.nextInt(256));
    return bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
  }

  /// Computes SHA-256 hash of `salt:password`.
  static String hashPassword(String password, String salt) {
    final bytes = utf8.encode('$salt:$password');
    return sha256.convert(bytes).toString();
  }

  /// Verifies a plaintext password against a stored salt and SHA-256 hash.
  static bool verifyPassword(String password, String salt, String expectedHash) {
    return hashPassword(password, salt) == expectedHash;
  }

  /// Calculates full years of age from an ISO `yyyy-MM-dd` date string.
  static int? calculateAge(String? isoDate) {
    if (isoDate == null || isoDate.trim().isEmpty) return null;
    final dob = DateTime.tryParse(isoDate);
    if (dob == null) return null;
    final now = DateTime.now();
    int age = now.year - dob.year;
    if (now.month < dob.month || (now.month == dob.month && now.day < dob.day)) {
      age--;
    }
    return age < 0 ? 0 : age;
  }

  /// Returns true if a certificate issued on `isoDate` is still within 6 months.
  static bool isWithinSixMonths(String? isoDate, {DateTime? referenceDate}) {
    if (isoDate == null || isoDate.trim().isEmpty) return false;
    final issued = DateTime.tryParse(isoDate);
    if (issued == null) return false;
    final now = referenceDate ?? DateTime.now();
    final issuedDate = DateTime(issued.year, issued.month, issued.day);
    final expiry = DateTime(issued.year, issued.month + 6, issued.day);
    final today = DateTime(now.year, now.month, now.day);
    return !today.isBefore(issuedDate) && !today.isAfter(expiry);
  }

  /// Computes the 6-month expiry date for Medical / BGV certificates.
  static DateTime? sixMonthExpiryDate(String? isoDate) {
    if (isoDate == null || isoDate.trim().isEmpty) return null;
    final issued = DateTime.tryParse(isoDate);
    if (issued == null) return null;
    return DateTime(issued.year, issued.month + 6, issued.day);
  }

  /// Formats an ISO `yyyy-MM-dd` date into `dd MMM yyyy` for display.
  static String formatDisplayDate(String? isoDate) {
    if (isoDate == null || isoDate.trim().isEmpty) return '-';
    final parsed = DateTime.tryParse(isoDate);
    if (parsed == null) return isoDate;
    return DateFormat('dd MMM yyyy').format(parsed);
  }

  static bool isValidAadhar(String value) {
    return RegExp(r'^\d{12}$').hasMatch(value.trim());
  }

  static bool isValidMobile(String value) {
    return RegExp(r'^[6-9]\d{9}$').hasMatch(value.trim());
  }

  static bool isValidPinCode(String value) {
    return RegExp(r'^\d{6}$').hasMatch(value.trim());
  }

  static bool isValidIfsc(String value) {
    return RegExp(r'^[A-Za-z]{4}0[A-Za-z0-9]{6}$').hasMatch(value.trim());
  }
}
