import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'screens/login_screen.dart';
import 'screens/pos_billing_screen.dart';
import 'screens/dashboard_screen.dart';
import 'services/device_pairing_service.dart';
import 'services/auth_service.dart';
import 'database/db_helper.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Lock to portrait orientation for standard POS mobile use
  try {
    await SystemChrome.setPreferredOrientations([
      DeviceOrientation.portraitUp,
      DeviceOrientation.portraitDown,
    ]);
  } catch (_) {}

  runApp(const KiranaStoreApp());
}

class KiranaStoreApp extends StatelessWidget {
  const KiranaStoreApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Kirana Store POS',
      debugShowCheckedModeBanner: false,
      builder: (context, child) {
        // Keep text legible & prevent button/layout clipping on 5-inch / budget phones with large system font settings
        final media = MediaQuery.of(context);
        final clampedScaler = media.textScaler.clamp(minScaleFactor: 0.85, maxScaleFactor: 1.15);
        return MediaQuery(
          data: media.copyWith(textScaler: clampedScaler),
          child: child ?? const SizedBox.shrink(),
        );
      },
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF00796B), // Deep Teal
          brightness: Brightness.light,
          primary: const Color(0xFF00796B),
        ),
        appBarTheme: const AppBarTheme(
          centerTitle: false,
          elevation: 0,
          backgroundColor: Color(0xFF00796B),
          foregroundColor: Colors.white,
          titleTextStyle: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Colors.white),
        ),
        cardTheme: CardTheme(
          elevation: 1.5,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.grey.shade50,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
        ),
      ),
      home: const AppRoot(),
    );
  }
}

class AppRoot extends StatelessWidget {
  const AppRoot({super.key});

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<String>(
      future: _determineRole(),
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) {
          return const Scaffold(
            backgroundColor: Color(0xFF00796B),
            body: Center(child: CircularProgressIndicator(color: Colors.white)),
          );
        }

        final role = snapshot.data ?? 'NONE';
        if (role == 'STAFF_COUNTER') {
          // Permanently paired Counter Staff device!
          // Opens straight to billing screen every morning without asking for QR or password!
          return const PosBillingScreen(isStaffMode: true);
        } else if (role == 'OWNER') {
          // Logged-in Owner device -> Straight to Admin Dashboard!
          return const DashboardScreen();
        }

        // Unpaired device -> Setup screen
        return const LoginScreen();
      },
    );
  }

  static Future<String> _determineRole() async {
    try {
      final isPaired = await DevicePairingService.isDevicePaired();
      if (isPaired) {
        return 'STAFF_COUNTER';
      }

      final deviceRole = await DatabaseHelper.instance.getSetting('app_device_role', defaultValue: 'NONE');
      if (deviceRole == 'STAFF_COUNTER') return 'STAFF_COUNTER';
      if (deviceRole == 'OWNER') return 'OWNER';

      final authRole = await AuthService.getCurrentRole();
      if (authRole == UserRole.admin) return 'OWNER';
      if (authRole == UserRole.staff) return 'STAFF_COUNTER';
    } catch (_) {
      return 'NONE';
    }

    return 'NONE';
  }
}
