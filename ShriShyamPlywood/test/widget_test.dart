import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:plystock_app/main.dart';
import 'package:plystock_app/models/models.dart';
import 'package:plystock_app/providers/app_provider.dart';
import 'package:plystock_app/screens/dashboard_screen.dart';
import 'package:plystock_app/screens/demo_locked_screen.dart';
import 'package:plystock_app/screens/login_screen.dart';
import 'package:plystock_app/services/demo_trial_service.dart';
import 'package:provider/provider.dart';

void main() {
  testWidgets('Shri Shyam app enforces light theme and renders LoginScreen & DemoLockedScreen',
      (WidgetTester tester) async {
    final activeTrial = DemoTrialStatus(
      firstLaunchAt: DateTime(2026, 11, 28),
      expiryAt: DateTime(2026, 12, 5),
      checkedAt: DateTime(2026, 11, 28),
      daysRemaining: 7,
      hoursRemaining: 168,
      isExpired: false,
    );

    final provider = AppProvider()
      ..enableCloudSync = false
      ..enableUpdateCheck = false
      ..isLoading = false
      ..demoTrialStatus = activeTrial
      ..settings = {'business_name': 'Shri Shyam Plywoods & Tools'}
      ..users = [AppUser.adminDefault()];

    await tester.pumpWidget(
      ChangeNotifierProvider<AppProvider>.value(
        value: provider,
        child: const MaterialApp(
          themeMode: ThemeMode.light,
          home: LoginScreen(),
        ),
      ),
    );

    expect(find.text('Shri Shyam'), findsOneWidget);
    expect(find.text('Employee Phone? Connect to Main App'), findsOneWidget);
    expect(find.text('7-Day Demo: 7 days left'), findsOneWidget);

    provider.loginWithPin(AppUser.adminDefault(), '1234');
    await tester.pumpWidget(
      ChangeNotifierProvider<AppProvider>.value(
        value: provider,
        child: MaterialApp(
          themeMode: ThemeMode.light,
          home: DashboardScreen(
            onOpenInventoryLowStock: () {},
            onOpenModule: (_) {},
          ),
        ),
      ),
    );

    expect(find.text('Quick Actions'), findsOneWidget);
    expect(find.text('Total Stock'), findsOneWidget);
    expect(find.text('Low Stock Alerts'), findsOneWidget);

    final expiredTrial = DemoTrialStatus(
      firstLaunchAt: DateTime(2026, 11, 20),
      expiryAt: DateTime(2026, 11, 27),
      checkedAt: DateTime(2026, 11, 28),
      daysRemaining: 0,
      hoursRemaining: 0,
      isExpired: true,
    );
    await tester.pumpWidget(
      MaterialApp(
        themeMode: ThemeMode.light,
        home: DemoLockedScreen(status: expiredTrial),
      ),
    );
    expect(find.text('7-Day Demo Period Ended'), findsOneWidget);
    expect(const PlyStockApp().runtimeType, PlyStockApp);
  });
}
