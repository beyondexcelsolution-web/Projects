import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:printing/printing.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/theme/app_theme.dart';
import '../../core/utils/security_utils.dart';
import '../../data/db/app_database.dart';
import '../../data/models/company_profile.dart';
import '../../data/models/employee.dart';
import '../../services/excel_service.dart';
import '../../services/pdf_service.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';

/// Admin Portal #4:
/// - ID Card (PDF) with mandatory Company selection (only logo/company changes)
/// - Bio-Data (PDF) with mandatory Company selection (only logo/company changes)
/// - All Employees Data (PDF & Excel .xlsx)
/// - F&F Report (PDF)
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
  List<CompanyProfile> _companies = [];
  int? _selectedCompanyId;
  bool _loading = true;
  bool _generating = false;

  @override
  void initState() {
    super.initState();
    _tabCtrl = TabController(length: 4, vsync: this);
    _tabCtrl.addListener(() {
      if (!_tabCtrl.indexIsChanging) setState(() {});
    });
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final list = await _db.searchEmployees(
      query: _searchCtrl.text,
      approvalFilter: 'approved',
    );
    final companies = await _db.getAllCompanyProfiles();
    if (!mounted) return;
    setState(() {
      _employees = list;
      _companies = companies;
      if (_selectedCompanyId == null && companies.isNotEmpty) {
        _selectedCompanyId = companies.first.id;
      }
      _loading = false;
    });
  }

  Future<CompanyProfile?> _pickCompanyForDownload(Employee? emp) async {
    if (_companies.isEmpty) return null;
    int selectedId =
        _selectedCompanyId ?? emp?.companyId ?? _companies.first.id!;
    if (!_companies.any((c) => c.id == selectedId)) {
      selectedId = _companies.first.id!;
    }

    return showDialog<CompanyProfile>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setDlgState) => AlertDialog(
          title: const Text('Select Company for Report'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Choose which Company Name & Logo should appear on this PDF:',
                style: TextStyle(fontSize: 13, color: AppTheme.textSecondary),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<int>(
                value: selectedId,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Company *'),
                items: _companies
                    .map((c) => DropdownMenuItem(
                          value: c.id!,
                          child: Text(c.companyName),
                        ))
                    .toList(),
                onChanged: (v) {
                  if (v != null) setDlgState(() => selectedId = v);
                },
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancel'),
            ),
            ElevatedButton(
              onPressed: () {
                final picked =
                    _companies.firstWhere((c) => c.id == selectedId);
                setState(() => _selectedCompanyId = selectedId);
                Navigator.pop(ctx, picked);
              },
              child: const Text('Download PDF'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _downloadSingleReport(Employee emp, int tabIndex) async {
    CompanyProfile? chosenCompany;
    if (tabIndex == 0 || tabIndex == 1) {
      chosenCompany = await _pickCompanyForDownload(emp);
      if (chosenCompany == null && _companies.isNotEmpty) return;
    } else if (_companies.isNotEmpty) {
      chosenCompany = _companies.firstWhere(
        (c) => c.id == (_selectedCompanyId ?? emp.companyId),
        orElse: () => _companies.first,
      );
    }

    setState(() => _generating = true);
    try {
      late final Uint8List bytes;
      late final String name;
      if (tabIndex == 0) {
        bytes = await PdfService.instance.generateIdCardPdf(
          emp,
          widget.session.settings,
          companyOverride: chosenCompany,
        );
        name = '${emp.employeeId}_ID_Card.pdf';
      } else if (tabIndex == 1) {
        bytes = await PdfService.instance.generateBioDataPdf(
          emp,
          widget.session.settings,
          companyOverride: chosenCompany,
        );
        name = '${emp.employeeId}_BioData.pdf';
      } else {
        bytes = await PdfService.instance.generateFnfPdf(
          emp,
          widget.session.settings,
          companyOverride: chosenCompany,
        );
        name = '${emp.employeeId}_FnF_Report.pdf';
      }
      await Printing.layoutPdf(onLayout: (_) async => bytes, name: name);
    } finally {
      if (mounted) setState(() => _generating = false);
    }
  }

  Future<void> _exportAllEmployeesPdf() async {
    if (_employees.isEmpty) return;
    final chosen = await _pickCompanyForDownload(null);
    if (chosen == null && _companies.isNotEmpty) return;

    setState(() => _generating = true);
    try {
      final bytes = await PdfService.instance.generateAllEmployeesPdf(
        _employees,
        widget.session.settings,
        companyOverride: chosen,
      );
      await Printing.layoutPdf(
        onLayout: (_) async => bytes,
        name: 'All_Employees_Data.pdf',
      );
    } finally {
      if (mounted) setState(() => _generating = false);
    }
  }

  Future<void> _exportAllEmployeesExcel() async {
    if (_employees.isEmpty) return;
    setState(() => _generating = true);
    try {
      final bytes = ExcelService.instance.generateAllEmployeesXlsx(_employees);
      final tempDir = await getTemporaryDirectory();
      final stamp = DateFormat('yyyyMMdd_HHmm').format(DateTime.now());
      final file =
          File(p.join(tempDir.path, 'All_Employees_Data_$stamp.xlsx'));
      await file.writeAsBytes(bytes, flush: true);

      await Share.shareXFiles(
        [XFile(file.path)],
        subject: 'All Employees Data (Excel)',
        text: 'All Employees Master Register (${_employees.length} records)',
      );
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
    final filtered =
        tabIdx == 3 ? _employees.where((e) => e.isLeft).toList() : _employees;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Reports & Downloads'),
        bottom: TabBar(
          controller: _tabCtrl,
          isScrollable: true,
          labelColor: AppTheme.primaryNavy,
          unselectedLabelColor: AppTheme.textSecondary,
          indicatorColor: AppTheme.primaryNavy,
          tabs: const [
            Tab(icon: Icon(Icons.badge_outlined), text: 'ID Card'),
            Tab(icon: Icon(Icons.description_outlined), text: 'Bio-Data'),
            Tab(icon: Icon(Icons.table_chart_outlined), text: 'All Employees'),
            Tab(icon: Icon(Icons.receipt_long_outlined), text: 'F&F'),
          ],
        ),
      ),
      body: Column(
        children: [
          Container(
            color: AppTheme.surfaceWhite,
            padding: const EdgeInsets.all(14),
            child: Column(
              children: [
                TextField(
                  controller: _searchCtrl,
                  onChanged: (_) => _load(),
                  decoration: InputDecoration(
                    hintText: 'Search Employee ID (PG000001), Name, Client...',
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
                if (tabIdx == 2) ...[
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: ElevatedButton.icon(
                          onPressed:
                              _generating || _employees.isEmpty
                                  ? null
                                  : _exportAllEmployeesPdf,
                          icon: const Icon(Icons.picture_as_pdf_outlined,
                              size: 18),
                          label: const Text('Export PDF'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed:
                              _generating || _employees.isEmpty
                                  ? null
                                  : _exportAllEmployeesExcel,
                          icon: const Icon(Icons.grid_on_rounded, size: 18),
                          label: const Text('Export Excel (.xlsx)'),
                        ),
                      ),
                    ],
                  ),
                ],
              ],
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
                          tabIdx == 3
                              ? 'No Left employees found for F&F reports.'
                              : 'No approved employees found.',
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
                                tabIdx == 3
                                    ? 'Left: ${SecurityUtils.formatDisplayDate(emp.leftDate)} • F&F: ${emp.fnfStatus}'
                                    : '${emp.clientName.isNotEmpty ? '${emp.clientName} • ' : ''}${emp.designation.isEmpty ? 'Employee' : emp.designation}',
                                style: const TextStyle(fontSize: 12.5),
                              ),
                              trailing: tabIdx == 2
                                  ? Text(
                                      emp.status.toUpperCase(),
                                      style: TextStyle(
                                        fontSize: 11,
                                        fontWeight: FontWeight.w700,
                                        color: emp.isLeft
                                            ? AppTheme.dangerRed
                                            : AppTheme.successGreen,
                                      ),
                                    )
                                  : ElevatedButton.icon(
                                      style: ElevatedButton.styleFrom(
                                        padding: const EdgeInsets.symmetric(
                                            horizontal: 12, vertical: 8),
                                      ),
                                      onPressed: _generating
                                          ? null
                                          : () => _downloadSingleReport(
                                              emp, tabIdx),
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
