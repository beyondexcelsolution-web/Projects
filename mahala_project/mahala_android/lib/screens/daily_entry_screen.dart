import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../theme/app_theme.dart';
import 'daily_sheet_editor.dart';

class DailyEntryScreen extends StatefulWidget {
  final VoidCallback? onDataChanged;

  const DailyEntryScreen({super.key, this.onDataChanged});

  @override
  State<DailyEntryScreen> createState() => DailyEntryScreenState();
}

class DailyEntryScreenState extends State<DailyEntryScreen> {
  String _selectedDate = todayIso();
  bool _showAllDates = false;
  List<DailySheetSummary> _sheets = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    setState(() => _loading = true);
    final list = await DatabaseHelper.instance.listSheets(
      dateFilter: _showAllDates ? null : _selectedDate,
    );
    if (!mounted) return;
    setState(() {
      _sheets = list;
      _loading = false;
    });
  }

  Future<void> _pickDate() async {
    DateTime init = DateTime.now();
    try {
      init = DateFormat('yyyy-MM-dd').parse(_selectedDate);
    } catch (_) {}
    final picked = await showDatePicker(
      context: context,
      initialDate: init,
      firstDate: DateTime(2020),
      lastDate: DateTime(2035),
      builder: (ctx, child) => Theme(data: AppTheme.light, child: child!),
    );
    if (picked != null) {
      setState(() {
        _selectedDate = DateFormat('yyyy-MM-dd').format(picked);
        _showAllDates = false;
      });
      await reload();
    }
  }

  Future<void> _shiftDay(int delta) async {
    DateTime cur = DateTime.now();
    try {
      cur = DateFormat('yyyy-MM-dd').parse(_selectedDate);
    } catch (_) {}
    setState(() {
      _selectedDate = DateFormat('yyyy-MM-dd').format(cur.add(Duration(days: delta)));
      _showAllDates = false;
    });
    await reload();
  }

  Future<void> _openEditor({int? sheetId}) async {
    final changed = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => DailySheetEditor(
          sheetId: sheetId,
          initialDate: _selectedDate,
        ),
      ),
    );
    if (changed == true) {
      await reload();
      widget.onDataChanged?.call();
    }
  }

  String _prettyDate(String iso) {
    try {
      return DateFormat('dd MMM yyyy (EEE)').format(DateFormat('yyyy-MM-dd').parse(iso));
    } catch (_) {
      return iso;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.bg,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _openEditor(),
        icon: const Icon(Icons.add_rounded),
        label: const Text('New Team Entry', style: TextStyle(fontWeight: FontWeight.w700)),
      ),
      body: RefreshIndicator(
        color: AppColors.navy800,
        onRefresh: reload,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(14, 14, 14, 92),
          children: [
            // ===== STEP 1: SELECT DATE HERO =====
            Container(
              padding: const EdgeInsets.all(15),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                  colors: [AppColors.navy950, AppColors.navy800, AppColors.navy700],
                ),
                borderRadius: BorderRadius.circular(16),
                boxShadow: [
                  BoxShadow(
                    color: AppColors.navy900.withOpacity(0.24),
                    blurRadius: 14,
                    offset: const Offset(0, 5),
                  ),
                ],
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        width: 40,
                        height: 40,
                        decoration: BoxDecoration(
                          color: Colors.white.withOpacity(0.15),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: const Icon(Icons.calendar_month_rounded, color: AppColors.goldLight, size: 22),
                      ),
                      const SizedBox(width: 11),
                      const Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Date-Wise Daily Entry',
                              style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800),
                            ),
                            Text(
                              'Date → Team → Workers → Equipment → Work',
                              style: TextStyle(color: Color(0xFFC5DAF6), fontSize: 11.5),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 13),
                  Row(
                    children: [
                      _dayArrow(Icons.chevron_left_rounded, () => _shiftDay(-1)),
                      const SizedBox(width: 8),
                      Expanded(
                        child: InkWell(
                          onTap: _pickDate,
                          borderRadius: BorderRadius.circular(10),
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                            decoration: BoxDecoration(
                              color: Colors.white,
                              borderRadius: BorderRadius.circular(10),
                            ),
                            child: Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                const Icon(Icons.event_rounded, size: 17, color: AppColors.navy800),
                                const SizedBox(width: 7),
                                Flexible(
                                  child: Text(
                                    _prettyDate(_selectedDate),
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      color: AppColors.navy900,
                                      fontWeight: FontWeight.w800,
                                      fontSize: 13.5,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      _dayArrow(Icons.chevron_right_rounded, () => _shiftDay(1)),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: ChoiceChip(
                          label: const Text('Selected Date Only'),
                          selected: !_showAllDates,
                          onSelected: (_) {
                            setState(() => _showAllDates = false);
                            reload();
                          },
                          selectedColor: AppColors.goldLight,
                          backgroundColor: Colors.white.withOpacity(0.14),
                          labelStyle: TextStyle(
                            color: !_showAllDates ? AppColors.navy950 : Colors.white,
                            fontWeight: FontWeight.w700,
                            fontSize: 12,
                          ),
                          side: BorderSide.none,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: ChoiceChip(
                          label: const Text('All Dates History'),
                          selected: _showAllDates,
                          onSelected: (_) {
                            setState(() => _showAllDates = true);
                            reload();
                          },
                          selectedColor: AppColors.goldLight,
                          backgroundColor: Colors.white.withOpacity(0.14),
                          labelStyle: TextStyle(
                            color: _showAllDates ? AppColors.navy950 : Colors.white,
                            fontWeight: FontWeight.w700,
                            fontSize: 12,
                          ),
                          side: BorderSide.none,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 14),

            // ===== SHEETS LIST =====
            if (_loading)
              const Padding(
                padding: EdgeInsets.all(40),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_sheets.isEmpty)
              Container(
                padding: const EdgeInsets.symmetric(vertical: 42, horizontal: 20),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: AppColors.border),
                ),
                child: Column(
                  children: [
                    Icon(Icons.assignment_add, size: 46, color: AppColors.navy700.withOpacity(0.55)),
                    const SizedBox(height: 10),
                    Text(
                      _showAllDates
                          ? 'Abhi koi daily entry nahi bani hai.'
                          : '${_prettyDate(_selectedDate)} ki koi entry nahi hai.',
                      textAlign: TextAlign.center,
                      style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: AppColors.navy900),
                    ),
                    const SizedBox(height: 5),
                    const Text(
                      'Niche button dabakar Team, Workers, Equipment aur Work entry shuru karein.',
                      textAlign: TextAlign.center,
                      style: TextStyle(fontSize: 12.5, color: AppColors.mut),
                    ),
                    const SizedBox(height: 14),
                    ElevatedButton.icon(
                      onPressed: () => _openEditor(),
                      style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
                      icon: const Icon(Icons.add_rounded),
                      label: const Text('+ Start Daily Entry'),
                    ),
                  ],
                ),
              )
            else
              ..._sheets.map(_sheetCard),
          ],
        ),
      ),
    );
  }

  Widget _dayArrow(IconData icon, VoidCallback onTap) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(10),
      child: Container(
        padding: const EdgeInsets.all(9),
        decoration: BoxDecoration(
          color: Colors.white.withOpacity(0.16),
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: Colors.white.withOpacity(0.25)),
        ),
        child: Icon(icon, color: Colors.white, size: 22),
      ),
    );
  }

  Widget _sheetCard(DailySheetSummary s) {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.border),
        boxShadow: [
          BoxShadow(
            color: AppColors.navy900.withOpacity(0.07),
            blurRadius: 10,
            offset: const Offset(0, 3),
          ),
        ],
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: () => _openEditor(sheetId: s.id),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
              decoration: const BoxDecoration(
                color: AppColors.navy50,
                borderRadius: BorderRadius.vertical(top: Radius.circular(13)),
                border: Border(bottom: BorderSide(color: AppColors.borderSoft)),
              ),
              child: Row(
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                    decoration: BoxDecoration(
                      color: AppColors.navy800,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(
                      s.entryDate,
                      style: const TextStyle(color: Colors.white, fontSize: 11.5, fontWeight: FontWeight.w700),
                    ),
                  ),
                  const SizedBox(width: 9),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          s.teamName,
                          style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15, color: AppColors.navy900),
                        ),
                        if (s.teamLabel.isNotEmpty)
                          Text(
                            s.teamLabel,
                            style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.navy600),
                          ),
                      ],
                    ),
                  ),
                  const Icon(Icons.edit_note_rounded, color: AppColors.navy700, size: 22),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(child: _miniStat('👷 Workers', '${s.workerCount} tasks', '₹${fmtNum(s.totalWages)}')),
                      const SizedBox(width: 8),
                      Expanded(child: _miniStat('🚜 Equip', '${s.equipmentCount} items', '₹${fmtNum(s.totalEquipmentCost)}')),
                      const SizedBox(width: 8),
                      Expanded(child: _miniStat('🌾 Works', '${s.workCount} jobs', '₹${fmtNum(s.totalWorkAmount)}')),
                    ],
                  ),
                  if (s.remarks.isNotEmpty) ...[
                    const SizedBox(height: 9),
                    Text(
                      'Remark: ${s.remarks}',
                      style: const TextStyle(fontSize: 12, color: AppColors.mut, fontStyle: FontStyle.italic),
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _miniStat(String title, String count, String amt) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 8),
      decoration: BoxDecoration(
        color: AppColors.navy50,
        borderRadius: BorderRadius.circular(9),
        border: Border.all(color: AppColors.borderSoft),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700, color: AppColors.mut)),
          const SizedBox(height: 2),
          Text(count, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.navy900)),
          Text(amt, style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.emerald)),
        ],
      ),
    );
  }
}
