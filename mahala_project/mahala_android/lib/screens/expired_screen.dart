import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../services/trial_service.dart';
import '../theme/app_theme.dart';

class ExpiredScreen extends StatelessWidget {
  final TrialInfo info;

  const ExpiredScreen({super.key, required this.info});

  @override
  Widget build(BuildContext context) {
    final isTampered = info.reason == 'clock_tampered';

    return PopScope(
      canPop: false,
      child: Scaffold(
        body: Container(
          width: double.infinity,
          height: double.infinity,
          decoration: const BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [AppColors.navy950, AppColors.navy800, AppColors.navy700],
            ),
          ),
          child: SafeArea(
            child: Center(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(24),
                child: Container(
                  constraints: const BoxConstraints(maxWidth: 420),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(18),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withOpacity(0.35),
                        blurRadius: 28,
                        offset: const Offset(0, 12),
                      ),
                    ],
                  ),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(18),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 24),
                          decoration: const BoxDecoration(
                            gradient: LinearGradient(colors: [AppColors.navy900, AppColors.navy800]),
                            border: Border(bottom: BorderSide(color: AppColors.goldLight, width: 3)),
                          ),
                          child: Column(
                            children: [
                              Container(
                                width: 58,
                                height: 58,
                                decoration: BoxDecoration(
                                  color: AppColors.rose.withOpacity(0.22),
                                  borderRadius: BorderRadius.circular(15),
                                  border: Border.all(color: const Color(0xFFFCA5A5).withOpacity(0.55)),
                                ),
                                child: const Icon(Icons.lock_clock_rounded, color: Colors.white, size: 30),
                              ),
                              const SizedBox(height: 12),
                              const Text(
                                'Mahala Enterprises',
                                style: TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w800),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                isTampered ? 'System Date/Time Changed' : '15-Day Demo Period Expired',
                                style: const TextStyle(color: Color(0xFFC5DAF6), fontSize: 13, fontWeight: FontWeight.w600),
                              ),
                            ],
                          ),
                        ),
                        Padding(
                          padding: const EdgeInsets.all(22),
                          child: Column(
                            children: [
                              Text(
                                isTampered
                                    ? 'Phone ki date/time change ki gayi hai. Demo security ke kaaran app lock kar di gayi hai.\n\nKripya sahi date set karein ya full version ke liye developer se sampark karein.'
                                    : 'Aapka ${info.demoDays} din ka Demo Version samapt ho gaya hai.\n\nFull lifetime version activate karne ke liye kripya developer se sampark karein.',
                                textAlign: TextAlign.center,
                                style: const TextStyle(fontSize: 14, height: 1.55, color: AppColors.tx2),
                              ),
                              const SizedBox(height: 18),
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                                decoration: BoxDecoration(
                                  color: AppColors.navy50,
                                  borderRadius: BorderRadius.circular(11),
                                  border: Border.all(color: AppColors.border),
                                ),
                                child: Row(
                                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                  children: [
                                    Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        const Text('DEMO START', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: AppColors.mut)),
                                        const SizedBox(height: 2),
                                        Text(info.startDate, style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900)),
                                      ],
                                    ),
                                    Column(
                                      crossAxisAlignment: CrossAxisAlignment.end,
                                      children: [
                                        const Text('EXPIRED ON', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: AppColors.mut)),
                                        const SizedBox(height: 2),
                                        Text(info.expiryDate, style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.rose)),
                                      ],
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(height: 16),
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                                decoration: BoxDecoration(
                                  color: AppColors.roseSoft,
                                  borderRadius: BorderRadius.circular(999),
                                  border: Border.all(color: const Color(0xFFFECACA)),
                                ),
                                child: const Text(
                                  'LICENSE REQUIRED • DEMO LOCKED',
                                  style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppColors.roseDark),
                                ),
                              ),
                              const SizedBox(height: 18),
                              SizedBox(
                                width: double.infinity,
                                child: ElevatedButton.icon(
                                  onPressed: () => SystemNavigator.pop(),
                                  style: ElevatedButton.styleFrom(backgroundColor: AppColors.navy900),
                                  icon: const Icon(Icons.exit_to_app_rounded, size: 18),
                                  label: const Text('Close App'),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
