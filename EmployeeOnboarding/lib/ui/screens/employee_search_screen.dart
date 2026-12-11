import 'package:flutter/material.dart';
import 'package:printing/printing.dart';

import '../../core/theme/app_theme.dart';
import '../../core/utils/security_utils.dart';
import '../../data/db/app_database.dart';
import '../../data/models/employee.dart';
import '../../services/pdf_service.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';
import 'employee_form_screen.dart';
import 'left_employee_screen.dart';

/// Slide 3: Search employees by Employee ID (`PG000001`), Name, Mobile, or Aadhar.
class EmployeeSearchScreen extends StatefulWidget {
  const EmployeeSearchScreen({
    super.key,
    required this.session,
    this.initialStatusFilter,
    this.title = 'Employee Directory & Update',
  });

  final AppSession session;
  final String? initialStatusFilter;
  final String title;

  @override
  State<EmployeeSearchScreen> createState() => _EmployeeSearchScreenState();
}

class _EmployeeSearchScreenState extends State<EmployeeSearchScreen> {
  final _searchCtrl = TextEditingController();
  final _db = AppDatabase.instance;

  List<Employee> _employees = [];
  String? _statusFilter;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _statusFilter = widget.initialStatusFilter;
    _loadEmployees();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadEmployees() async {
    setState(() => _loading = true);
    final results = await _db.searchEmployees(
      query: _searchCtrl.text,
      statusFilter: _statusFilter,
    );
    if (mounted) {
      setState(() {
        _employees = results;
        _loading = false;
      });
    }
  }

  Future<void> _openEdit(Employee emp) async {
    final updated = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => EmployeeFormScreen(
          session: widget.session,
          existingEmployee: emp,
        ),
      ),
    );
    if (updated == true) {
      await _loadEmployees();
      await widget.session.refresh();
    }
  }

  void _showEmployeeDetailSheet(Employee emp) {
    final user = widget.session.currentUser;
    final canEdit = user?.canUpdateEmployee ?? false;
    final canDownload = user?.canDownloadBiodata ?? false;
    final canReports = user?.canViewReports ?? false;
    final canLeft = user?.canUpdateLeft ?? false;

    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppTheme.surfaceWhite,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.65,
        maxChildSize: 0.9,
        builder: (_, scrollCtrl) => ListView(
          controller: scrollCtrl,
          padding: const EdgeInsets.all(20),
          children: [
            Row(
              children: [
                EmployeeAvatar(
                  fullName: emp.fullName,
                  photoPath: emp.photoRelativePath,
                  radius: 30,
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        emp.fullName,
                        style: const TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        '${emp.employeeId} • ${emp.designation.isEmpty ? 'Employee' : emp.designation}',
                        style: const TextStyle(
                          fontSize: 13,
                          color: AppTheme.primaryNavy,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
                _StatusBadge(isLeft: emp.isLeft),
              ],
            ),
            const Divider(height: 24),
            _infoRow('Entered By', '@${emp.createdBy}'),
            if (emp.companyName.isNotEmpty)
              _infoRow('Company', emp.companyName),
            if (emp.clientName.isNotEmpty || emp.siteName.isNotEmpty)
              _infoRow('Client / Site', '${emp.clientName} / ${emp.siteName}'),
            _infoRow('Mobile', emp.mobileNumber),
            _infoRow('Aadhar', emp.aadharNumber),
            _infoRow('DOB / Age',
                '${SecurityUtils.formatDisplayDate(emp.dob)} (${emp.age} yrs)'),
            _infoRow('Father Name', emp.fatherName),
            _infoRow('EPF UAN / EPF No', '${emp.epfUan} / ${emp.epfNo}'),
            _infoRow('Nominee',
                '${emp.nomineeName} (${emp.nomineeRelation}) - ${emp.nomineeMobile}'),
            _infoRow('Bank & UPI',
                '${emp.bankName} • ${emp.bankAccountNo} (${emp.bankIfsc})${emp.upiId.isNotEmpty ? ' • UPI: ${emp.upiId}' : ''}'),
            _infoRow(
              'Medical Valid',
              SecurityUtils.isWithinSixMonths(emp.medicalIssuedDate)
                  ? 'Valid (Issued ${SecurityUtils.formatDisplayDate(emp.medicalIssuedDate)})'
                  : 'Expired / Missing',
            ),
            _infoRow(
              'Police BGV Valid',
              SecurityUtils.isWithinSixMonths(emp.bgvIssuedDate)
                  ? 'Valid (Issued ${SecurityUtils.formatDisplayDate(emp.bgvIssuedDate)})'
                  : 'Expired / Missing',
            ),
            if (emp.isLeft) ...[
              const Divider(height: 20),
              _infoRow('Left Date', SecurityUtils.formatDisplayDate(emp.leftDate)),
              _infoRow('Left Reason', emp.leftReason),
              _infoRow('F&F Status', '${emp.fnfStatus} (INR ${emp.fnfAmount})'),
            ],
            const SizedBox(height: 18),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                if (canEdit)
                  ElevatedButton.icon(
                    onPressed: () {
                      Navigator.pop(ctx);
                      _openEdit(emp);
                    },
                    icon: const Icon(Icons.edit_outlined, size: 18),
                    label: const Text('EDIT'),
                  ),
                if (canDownload || canReports)
                  OutlinedButton.icon(
                    onPressed: () async {
                      final bytes = await PdfService.instance
                          .generateBioDataPdf(emp, widget.session.settings);
                      await Printing.layoutPdf(
                        onLayout: (_) async => bytes,
                        name: '${emp.employeeId}_BioData.pdf',
                      );
                    },
                    icon: const Icon(Icons.picture_as_pdf_outlined, size: 18),
                    label: const Text('Bio-Data PDF'),
                  ),
                if (canReports)
                  OutlinedButton.icon(
                    onPressed: () async {
                      final bytes = await PdfService.instance
                          .generateIdCardPdf(emp, widget.session.settings);
                      await Printing.layoutPdf(
                        onLayout: (_) async => bytes,
                        name: '${emp.employeeId}_ID_Card.pdf',
                      );
                    },
                    icon: const Icon(Icons.badge_outlined, size: 18),
                    label: const Text('ID Card PDF'),
                  ),
                if (canLeft)
                  OutlinedButton.icon(
                    onPressed: () async {
                      Navigator.pop(ctx);
                      await Navigator.push(
                        context,
                        MaterialPageRoute(
                          builder: (_) => LeftEmployeeScreen(
                            session: widget.session,
                            initialEmployeeId: emp.employeeId,
                          ),
                        ),
                      );
                      await _loadEmployees();
                    },
                    icon: const Icon(Icons.person_off_outlined, size: 18),
                    label: Text(emp.isLeft ? 'Update F&F' : 'Mark Left'),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _infoRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 120,
            child: Text(
              label,
              style: const TextStyle(
                fontSize: 12.5,
                color: AppTheme.textSecondary,
              ),
            ),
          ),
          Expanded(
            child: Text(
              value.trim().isEmpty ? '-' : value,
              style: const TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w600,
                color: AppTheme.textPrimary,
              ),
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final canEdit = widget.session.currentUser?.canUpdateEmployee ?? false;

    return Scaffold(
      appBar: AppBar(title: Text(widget.title)),
      body: Column(
        children: [
          Container(
            color: AppTheme.surfaceWhite,
            padding: const EdgeInsets.fromLTRB(16, 10, 16, 12),
            child: Column(
              children: [
                TextField(
                  controller: _searchCtrl,
                  onChanged: (_) => _loadEmployees(),
                  decoration: InputDecoration(
                    hintText: 'Search Employee ID (PG000001), Name, Mobile...',
                    prefixIcon: const Icon(Icons.search_rounded),
                    suffixIcon: _searchCtrl.text.isNotEmpty
                        ? IconButton(
                            icon: const Icon(Icons.clear),
                            onPressed: () {
                              _searchCtrl.clear();
                              _loadEmployees();
                            },
                          )
                        : null,
                  ),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    _filterChip('All', null),
                    const SizedBox(width: 8),
                    _filterChip('Active', 'active'),
                    const SizedBox(width: 8),
                    _filterChip('Left', 'left'),
                    const Spacer(),
                    Text(
                      '${_employees.length} found',
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: AppTheme.textMuted,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const Divider(height: 1),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _employees.isEmpty
                    ? Center(
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(Icons.people_outline_rounded,
                                size: 54,
                                color: AppTheme.textMuted.withOpacity(0.5)),
                            const SizedBox(height: 8),
                            const Text(
                              'No employee records found.',
                              style: TextStyle(
                                color: AppTheme.textSecondary,
                                fontWeight: FontWeight.w500,
                              ),
                            ),
                          ],
                        ),
                      )
                    : ListView.separated(
                        padding: const EdgeInsets.all(16),
                        itemCount: _employees.length,
                        separatorBuilder: (_, __) => const SizedBox(height: 10),
                        itemBuilder: (ctx, idx) {
                          final emp = _employees[idx];
                          return Card(
                            child: InkWell(
                              borderRadius: BorderRadius.circular(14),
                              onTap: () => _showEmployeeDetailSheet(emp),
                              child: Padding(
                                padding: const EdgeInsets.all(14),
                                child: Row(
                                  children: [
                                    EmployeeAvatar(
                                      fullName: emp.fullName,
                                      photoPath: emp.photoRelativePath,
                                      radius: 25,
                                    ),
                                    const SizedBox(width: 12),
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                          Row(
                                            children: [
                                              Container(
                                                padding:
                                                    const EdgeInsets.symmetric(
                                                        horizontal: 7,
                                                        vertical: 2),
                                                decoration: BoxDecoration(
                                                  color: AppTheme.surfaceTint,
                                                  borderRadius:
                                                      BorderRadius.circular(6),
                                                ),
                                                child: Text(
                                                  emp.employeeId,
                                                  style: const TextStyle(
                                                    fontSize: 11.5,
                                                    fontWeight: FontWeight.w700,
                                                    color: AppTheme.primaryNavy,
                                                  ),
                                                ),
                                              ),
                                              const SizedBox(width: 8),
                                              _StatusBadge(isLeft: emp.isLeft),
                                            ],
                                          ),
                                          const SizedBox(height: 5),
                                          Text(
                                            emp.fullName,
                                            style: const TextStyle(
                                              fontSize: 15,
                                              fontWeight: FontWeight.w700,
                                              color: AppTheme.textPrimary,
                                            ),
                                          ),
                                          const SizedBox(height: 2),
                                          Text(
                                            '${emp.mobileNumber} • ${emp.designation.isEmpty ? 'Staff' : emp.designation}',
                                            style: const TextStyle(
                                              fontSize: 12.5,
                                              color: AppTheme.textSecondary,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                                    if (canEdit)
                                      IconButton(
                                        tooltip: 'Edit Employee',
                                        icon: const Icon(Icons.edit_outlined,
                                            color: AppTheme.primaryNavy),
                                        onPressed: () => _openEdit(emp),
                                      ),
                                  ],
                                ),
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

  Widget _filterChip(String label, String? value) {
    final selected = _statusFilter == value;
    return ChoiceChip(
      label: Text(label),
      selected: selected,
      onSelected: (_) {
        setState(() => _statusFilter = value);
        _loadEmployees();
      },
    );
  }
}

class _StatusBadge extends StatelessWidget {
  const _StatusBadge({required this.isLeft});

  final bool isLeft;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: isLeft ? AppTheme.dangerBg : AppTheme.successBg,
        borderRadius: BorderRadius.circular(6),
      ),
      child: Text(
        isLeft ? 'LEFT' : 'ACTIVE',
        style: TextStyle(
          fontSize: 10.5,
          fontWeight: FontWeight.w700,
          color: isLeft ? AppTheme.dangerRed : AppTheme.successGreen,
        ),
      ),
    );
  }
}
