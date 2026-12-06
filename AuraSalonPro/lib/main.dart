import 'package:flutter/material.dart';

import 'screens/login_screen.dart';
import 'screens/main_shell.dart';
import 'screens/trial_expired_screen.dart';
import 'services/salon_repository.dart';
import 'theme/app_theme.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final repo = SalonRepository();
  await repo.init();
  runApp(AuraSalonApp(repo: repo));
}

class AuraSalonApp extends StatelessWidget {
  final SalonRepository repo;
  const AuraSalonApp({super.key, required this.repo});

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: repo,
      builder: (context, _) {
        final isTrialExpired = repo.trialStatus?.isExpired == true;
        return MaterialApp(
          title: 'Aura Salon Pro',
          debugShowCheckedModeBanner: false,
          theme: buildSalonTheme(),
          home: isTrialExpired
              ? TrialExpiredScreen(repo: repo)
              : (repo.currentUser == null ? LoginScreen(repo: repo) : MainShell(repo: repo)),
        );
      },
    );
  }
}
