import 'package:flutter/material.dart';

import 'core/theme/app_theme.dart';
import 'state/app_session.dart';
import 'ui/screens/dashboard_screen.dart';
import 'ui/screens/login_screen.dart';
import 'ui/screens/trial_expired_screen.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const CorporateOnboardingApp());
}

class CorporateOnboardingApp extends StatefulWidget {
  const CorporateOnboardingApp({super.key});

  @override
  State<CorporateOnboardingApp> createState() => _CorporateOnboardingAppState();
}

class _CorporateOnboardingAppState extends State<CorporateOnboardingApp> {
  final AppSession _session = AppSession();

  @override
  void initState() {
    super.initState();
    _session.initialize();
  }

  @override
  void dispose() {
    _session.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _session,
      builder: (context, _) {
        return MaterialApp(
          title: 'PROBITY GROUP - Operations',
          debugShowCheckedModeBanner: false,
          theme: AppTheme.lightTheme,
          themeMode: ThemeMode.light,
          home: _session.isLoading
              ? const Scaffold(
                  backgroundColor: AppTheme.canvasBg,
                  body: Center(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        CircularProgressIndicator(color: AppTheme.primaryNavy),
                        SizedBox(height: 14),
                        Text(
                          'Initializing Corporate HR Database...',
                          style: TextStyle(
                            color: AppTheme.textSecondary,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                  ),
                )
              : (_session.trialStatus?.isExpired == true
                  ? TrialExpiredScreen(session: _session)
                  : (_session.isLoggedIn
                      ? DashboardScreen(session: _session)
                      : LoginScreen(session: _session))),
        );
      },
    );
  }
}
