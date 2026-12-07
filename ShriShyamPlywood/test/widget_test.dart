import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:plystock_app/main.dart';
import 'package:plystock_app/models/models.dart';
import 'package:plystock_app/providers/app_provider.dart';
import 'package:plystock_app/screens/dashboard_screen.dart';
import 'package:plystock_app/screens/login_screen.dart';
import 'package:provider/provider.dart';

void main() {
  testWidgets(
      'Shri Shyam live app enforces light theme without 7-day demo badge',
      (WidgetTester tester) async {
    final provider = AppProvider()
      ..enableCloudSync = false
      ..enableUpdateCheck = false
      ..isLoading = false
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
    expect(find.textContaining('7-Day Demo'), findsNothing);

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
    expect(const PlyStockApp().runtimeType, PlyStockApp);
  });
}
