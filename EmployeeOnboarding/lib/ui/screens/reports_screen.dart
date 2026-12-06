import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:printing/printing.dart';

import '../../core/theme/app_theme.dart';
import '../../core/utils/security_utils.dart';
import '../../data/db/app_database.dart';
import '../../data/models/employee.dart';
import '../../services/pdf_service.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';

/// Slides 4 & 5: Reports Download (ID Card, Bio-Data, F&F Settlement).
class ReportsScreen extends StatefulWidget {
  const ReportsScreen({super.key, required this.session});

  final AppSession session;

  @override
  State<ReportsScreen> createState() => _ReportsScreenState();
}

class _ReportsScreenState extends State<ReportsScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabCtrl;
  final _db = AppDatabase.instance;
  final _searchCtrl = TextEditingController();

  List<Employee> _employees = [];
  bool _loading = true;
  bool _generating = false;

  @override
  void initState() {
    super.initState();
    _tabCtrl = TabController(length: 3, vsync: this);
    _tabCtrl.addListener(() {
      if (!_tabCtrl.indexIsChanging) setState(() {});
    });
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final list = await _db.searchEmployees(query: _searchCtrl.text);
    if (mounted) {
      setState(() {
        _employees = list;
        _loading = false;
      });
    }
  }

  Future<void> _downloadReport(Employee emp, int tabIndex) async {
    setState(() => _generating = true);
    try {
      late final Uint8List bytes;
      late final String name;
      if (tabIndex == 0) {
        bytes = await PdfService.instance
            .generateIdCardPdf(emp, widget.session.settings);
        name = '${emp.employeeId}_ID_Card.pdf';
      } else if (tabIndex == 1) {
        bytes = await PdfService.instance
            .generateBioDataPdf(emp, widget.session.settings);
        name = '${emp.employeeId}_BioData.pdf';
      } else {
        bytes = await PdfService.instance
            .generateFnfPdf(emp, widget.session.settings);
        name = '${emp.employeeId}_FnF_Report.pdf';
      }
      await Printing.layoutPdf(onLayout: (_) async => bytes, name: name);
    } finally {
      if (mounted) setState(() => _generating = false);
    }
  }

  @override
  void dispose() {
    _tabCtrl.dispose();
    _searchCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final tabIdx = _tabCtrl.index;
    final filtered = tabIdx == 2
        ? _employees.where((e) => e.isLeft).toList()
        : _employees;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Reports & Downloads'),
        bottom: TabBar(
          controller: _tabCtrl,
          labelColor: AppTheme.primaryNavy,
          unselectedLabelColor: AppTheme.textSecondary,
          indicatorColor: AppTheme.primaryNavy,
          tabs: const [
            Tab(icon: Icon(Icons.badge_outlined), text: 'ID Card'),
            Tab(icon: Icon(Icons.description_outlined), text: 'Bio-Data'),
            Tab(icon: Icon(Icons.receipt_long_outlined), text: 'F&F'),
          ],
        ),
      ),
      body: Column(
        children: [
          Container(
            color: AppTheme.surfaceWhite,
            padding: const EdgeInsets.all(14),
            child: TextField(
              controller: _searchCtrl,
              onChanged: (_) => _load(),
              decoration: InputDecoration(
                hintText: 'Employee ID (e.g. PG000001) or Name — Search',
                prefixIcon: const Icon(Icons.search_rounded),
                suffixIcon: _searchCtrl.text.isNotEmpty
                    ? IconButton(
                        icon: const Icon(Icons.clear),
                        onPressed: () {
                          _searchCtrl.clear();
                          _load();
                        },
                      )
                    : null,
              ),
            ),
          ),
          const Divider(height: 1),
          if (_generating) const LinearProgressIndicator(minHeight: 2),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : filtered.isEmpty
                    ? Center(
                        child: Text(
                          tabIdx == 2
                              ? 'No Left employees found for F&F reports.'
                              : 'No employees found.',
                          style: const TextStyle(color: AppTheme.textSecondary),
                        ),
                      )
                    : ListView.separated(
                        padding: const EdgeInsets.all(16),
                        itemCount: filtered.length,
                        separatorBuilder: (_, __) => const SizedBox(height: 10),
                        itemBuilder: (_, idx) {
                          final emp = filtered[idx];
                          return Card(
                            child: ListTile(
                              contentPadding: const EdgeInsets.symmetric(
                                  horizontal: 14, vertical: 6),
                              leading: EmployeeAvatar(
                                fullName: emp.fullName,
                                photoPath: emp.photoRelativePath,
                              ),
                              title: Text(
                                '${emp.employeeId} • ${emp.fullName}',
                                style: const TextStyle(
                                  fontWeight: FontWeight.w700,
                                  fontSize: 14.5,
                                ),
                              ),
                              subtitle: Text(
                                tabIdx == 2
                                    ? 'Left: ${SecurityUtils.formatDisplayDate(emp.leftDate)} • F&F: ${emp.fnfStatus}'
                                    : '${emp.designation.isEmpty ? 'Employee' : emp.designation} • ${emp.mobileNumber}',
                                style: const TextStyle(fontSize: 12.5),
                              ),
                              trailing: ElevatedButton.icon(
                                style: ElevatedButton.styleFrom(
                                  padding: const EdgeInsets.symmetric(
                                      horizontal: 12, vertical: 8),
                                ),
                                onPressed: _generating
                                    ? null
                                    : () => _downloadReport(emp, tabIdx),
                                icon: const Icon(Icons.download_rounded,
                                    size: 16),
                                label: const Text('Download'),
                              ),
                            ),
                          );
                        },
                      ),
          ),
        ],
      ),
    );
  }
}
