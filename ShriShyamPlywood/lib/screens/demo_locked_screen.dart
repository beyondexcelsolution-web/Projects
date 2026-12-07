import 'package:flutter/material.dart';
import '../services/backup_service.dart';
import '../services/demo_trial_service.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';

class DemoLockedScreen extends StatelessWidget {
  final DemoTrialStatus status;
  const DemoLockedScreen({super.key, required this.status});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Container(
                padding: const EdgeInsets.all(24),
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: BorderRadius.circular(24),
                  border: Border.all(color: AppColors.border),
                  boxShadow: [
                    BoxShadow(
                      color: AppColors.primary.withOpacity(0.08),
                      blurRadius: 20,
                      offset: const Offset(0, 8),
                    ),
                  ],
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(18),
                      decoration: const BoxDecoration(
                        color: AppColors.amberSoft,
                        shape: BoxShape.circle,
                      ),
                      child: const Icon(
                        Icons.lock_clock_rounded,
                        size: 46,
                        color: AppColors.amber,
                      ),
                    ),
                    const SizedBox(height: 18),
                    const Text(
                      '7-Day Demo Period Ended',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 21,
                        fontWeight: FontWeight.w800,
                        color: AppColors.textPrimary,
                      ),
                    ),
                    const SizedBox(height: 10),
                    Text(
                      status.clockTampered
                          ? 'Device date mismatch detected. This 7-day demo copy of PlyStock Pro is now locked.'
                          : 'Your 7-day trial of PlyStock Pro (started ${AppFormatters.date(status.firstLaunchAt)}) has expired on ${AppFormatters.date(status.expiryAt)}.',
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        fontSize: 13.5,
                        color: AppColors.textSecondary,
                        height: 1.45,
                      ),
                    ),
                    const SizedBox(height: 18),
                    Container(
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: AppColors.surfaceAlt,
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(color: AppColors.border),
                      ),
                      child: const Column(
                        children: [
                          Row(
                            children: [
                              Icon(Icons.verified_user_outlined,
                                  color: AppColors.emerald, size: 20),
                              SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  'All your godown inventory, sales, clients & vendor records remain safely stored on this phone.',
                                  style: TextStyle(
                                    fontSize: 12.5,
                                    fontWeight: FontWeight.w600,
                                    color: AppColors.textPrimary,
                                  ),
                                ),
                              ),
                            ],
                          ),
                          SizedBox(height: 8),
                          Text(
                            'Please contact your software provider to upgrade to the full licensed version.',
                            style: TextStyle(
                              fontSize: 12,
                              color: AppColors.textSecondary,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 20),
                    OutlinedButton.icon(
                      onPressed: () async {
                        try {
                          final info =
                              await BackupService.instance.createLocalBackup();
                          await BackupService.instance.shareFile(
                            info.filePath,
                            subject: 'PlyStock Pro Safety Backup',
                          );
                          if (context.mounted) {
                            showAppSnack(
                                context, 'Safety backup saved: ${info.fileName}');
                          }
                        } catch (e) {
                          if (context.mounted) {
                            showAppSnack(context, e.toString(), isError: true);
                          }
                        }
                      },
                      icon: const Icon(Icons.save_alt_rounded, size: 18),
                      label: const Text('Export Local Safety Backup (.json)'),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
