import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:employee_onboarding/core/theme/app_theme.dart';
import 'package:employee_onboarding/state/app_session.dart';
import 'package:employee_onboarding/ui/screens/login_screen.dart';

void main() {
  testWidgets('LoginScreen renders corporate light theme portal', (tester) async {
    final session = AppSession();
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.lightTheme,
        themeMode: ThemeMode.light,
        home: LoginScreen(session: session),
      ),
    );

    expect(find.text('Sign In'), findsWidgets);
    expect(find.text('PG Corporate Group'), findsOneWidget);
    expect(find.text('Offline SQLite Secure Portal'), findsOneWidget);
    expect(Theme.of(tester.element(find.byType(LoginScreen))).brightness,
        Brightness.light);
  });
}
