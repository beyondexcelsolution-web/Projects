import 'package:flutter/material.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../theme/app_theme.dart';

class MastersHubScreen extends StatefulWidget {
  final void Function(String masterKey) onOpenMaster;

  const MastersHubScreen({super.key, required this.onOpenMaster});

  @override
  State<MastersHubScreen> createState() => MastersHubScreenState();
}

class MastersHubScreenState extends State<MastersHubScreen> {
  Map<String, int> _counts = {};
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    setState(() => _loading = true);
    final counts = await DatabaseHelper.instance.getSummaryCounts();
    if (!mounted) return;
    setState(() {
      _counts = counts;
      _loading = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      color: AppColors.navy800,
      onRefresh: reload,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 28),
        children: [
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                colors: [AppColors.navy950, AppColors.navy800, AppColors.navy700],
              ),
              borderRadius: BorderRadius.circular(15),
              boxShadow: [
                BoxShadow(
                  color: AppColors.navy900.withOpacity(0.22),
                  blurRadius: 14,
                  offset: const Offset(0, 5),
                ),
              ],
            ),
            child: Row(
              children: [
                Container(
                  width: 44,
                  height: 44,
                  decoration: BoxDecoration(
                    color: Colors.white.withOpacity(0.15),
                    borderRadius: BorderRadius.circular(11),
                  ),
                  child: const Icon(Icons.folder_special_rounded, color: AppColors.goldLight, size: 24),
                ),
                const SizedBox(width: 12),
                const Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Master Setup',
                        style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800),
                      ),
                      SizedBox(height: 2),
                      Text(
                        'Sabse pehle Masters banayein — daily entry mein turant select honge',
                        style: TextStyle(color: Color(0xFFC5DAF6), fontSize: 12),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          if (_loading)
            const Padding(padding: EdgeInsets.all(36), child: Center(child: CircularProgressIndicator()))
          else
            ...kMasters.values.map((m) {
              final cnt = _counts[m.key] ?? 0;
              return Container(
                margin: const EdgeInsets.only(bottom: 10),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(13),
                  border: Border.all(color: AppColors.border),
                  boxShadow: [
                    BoxShadow(
                      color: AppColors.navy900.withOpacity(0.06),
                      blurRadius: 8,
                      offset: const Offset(0, 2),
                    ),
                  ],
                ),
                child: ListTile(
                  contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                  leading: Container(
                    width: 44,
                    height: 44,
                    decoration: BoxDecoration(
                      color: AppColors.navy100,
                      borderRadius: BorderRadius.circular(11),
                    ),
                    child: Icon(m.icon, color: AppColors.navy800, size: 22),
                  ),
                  title: Text(
                    m.title,
                    style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15, color: AppColors.navy900),
                  ),
                  subtitle: Text(
                    m.subtitle,
                    style: const TextStyle(fontSize: 12, color: AppColors.mut),
                  ),
                  trailing: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: BoxDecoration(
                          color: AppColors.navy800,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          '$cnt',
                          style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 12),
                        ),
                      ),
                      const SizedBox(width: 4),
                      const Icon(Icons.chevron_right_rounded, color: AppColors.mut),
                    ],
                  ),
                  onTap: () => widget.onOpenMaster(m.key),
                ),
              );
            }),
        ],
      ),
    );
  }
}
