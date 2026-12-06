import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:printing/printing.dart';

import '../../core/theme/app_theme.dart';
import '../../data/db/app_database.dart';
import '../../data/models/employee.dart';
import '../../data/models/master_option.dart';
import '../../services/pdf_service.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';

/// Slide 1 (Item 4): Update Left Employee Details & Full & Final (F&F) Settlement.
class LeftEmployeeScreen extends StatefulWidget {
  const LeftEmployeeScreen({
    super.key,
    required this.session,
    this.initialEmployeeId,
  });

  final AppSession session;
  final String? initialEmployeeId;

  @override
  State<LeftEmployeeScreen> createState() => _LeftEmployeeScreenState();
}

class _LeftEmployeeScreenState extends State<LeftEmployeeScreen> {
  final _db = AppDatabase.instance;
  final _searchCtrl = TextEditingController();
  final _amountCtrl = TextEditingController();
  final _notesCtrl = TextEditingController();

  Employee? _selected;
  List<Employee> _matches = [];
  List<String> _reasons = [];
  String _leftDate = '';
  String _leftReason = '';
  String _fnfStatus = 'Pending';
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _leftDate = DateFormat('yyyy-MM-dd').format(DateTime.now());
    _init();
  }

  Future<void> _init() async {
    final reasons = await _db.getMasterOptions(MasterCategories.leavingReason);
    _reasons = reasons.map((e) => e.label).toList();
    if (widget.initialEmployeeId != null) {
      _searchCtrl.text = widget.initialEmployeeId!;
      final emp = await _db.getEmployeeById(widget.initialEmployeeId!);
      if (emp != null) {
        _selectEmployee(emp);
      }
    } else {
      await _search();
    }
    if (mounted) setState(() {});
  }

  Future<void> _search() async {
    final list = await _db.searchEmployees(query: _searchCtrl.text);
    if (mounted) setState(() => _matches = list);
  }

  void _selectEmployee(Employee emp) {
    setState(() {
      _selected = emp;
      _leftDate = emp.leftDate.isNotEmpty
          ? emp.leftDate
          : DateFormat('yyyy-MM-dd').format(DateTime.now());
      _leftReason = emp.leftReason;
      _fnfStatus = emp.fnfStatus.isNotEmpty ? emp.fnfStatus : 'Pending';
      _amountCtrl.text = emp.fnfAmount;
      _notesCtrl.text = emp.fnfNotes;
    });
  }

  Future<void> _saveLeftDetails() async {
    if (_selected == null) return;
    if (_leftDate.isEmpty || _leftReason.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Please select Left Date and Leaving Reason.'),
          backgroundColor: AppTheme.dangerRed,
        ),
      );
      return;
    }

    setState(() => _saving = true);
    try {
      final performer = widget.session.currentUser?.username ?? 'admin';
      await _db.updateLeftEmployeeDetails(
        employeeId: _selected!.employeeId,
        leftDate: _leftDate,
        leftReason: _leftReason,
        fnfStatus: _fnfStatus,
        fnfAmount: _amountCtrl.text.trim(),
        fnfNotes: _notesCtrl.text.trim(),
        performedBy: performer,
      );
      final refreshed = await _db.getEmployeeById(_selected!.employeeId);
      await widget.session.refresh();
      await _search();
      if (mounted) {
        setState(() => _selected = refreshed);
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Left employee & F&F details updated.'),
            backgroundColor: AppTheme.successGreen,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _reactivate() async {
    if (_selected == null) return;
    final performer = widget.session.currentUser?.username ?? 'admin';
    await _db.reactivateEmployee(_selected!.employeeId, performedBy: performer);
    final refreshed = await _db.getEmployeeById(_selected!.employeeId);
    await widget.session.refresh();
    await _search();
    if (mounted) {
      setState(() => _selected = refreshed);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Employee restored to Active status.')),
      );
    }
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    _amountCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Update Left Employee Details')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          children: [
            SectionCard(
              title: 'Select Employee',
              icon: Icons.person_search_outlined,
              child: Column(
                children: [
                  TextField(
                    controller: _searchCtrl,
                    onChanged: (_) => _search(),
                    decoration: const InputDecoration(
                      hintText: 'Search by ID (PG000001) or Name...',
                      prefixIcon: Icon(Icons.search),
                    ),
                  ),
                  const SizedBox(height: 10),
                  if (_matches.isEmpty)
                    const Text(
                      'No matching employees.',
                      style: TextStyle(color: AppTheme.textMuted),
                    )
                  else
                    SizedBox(
                      height: 170,
                      child: ListView.separated(
                        itemCount: _matches.length,
                        separatorBuilder: (_, __) => const Divider(height: 1),
                        itemBuilder: (_, idx) {
                          final emp = _matches[idx];
                          final isSelected =
                              _selected?.employeeId == emp.employeeId;
                          return ListTile(
                            dense: true,
                            selected: isSelected,
                            selectedTileColor: AppTheme.surfaceTint,
                            leading: EmployeeAvatar(
                              fullName: emp.fullName,
                              photoPath: emp.photoRelativePath,
                              radius: 18,
                            ),
                            title: Text(
                              '${emp.employeeId} • ${emp.fullName}',
                              style: const TextStyle(
                                  fontWeight: FontWeight.w600, fontSize: 13.5),
                            ),
                            subtitle: Text(
                              emp.isLeft
                                  ? 'Left on ${emp.leftDate} • F&F: ${emp.fnfStatus}'
                                  : 'Active • ${emp.mobileNumber}',
                              style: const TextStyle(fontSize: 12),
                            ),
                            onTap: () => _selectEmployee(emp),
                          );
                        },
                      ),
                    ),
                ],
              ),
            ),
            if (_selected != null)
              SectionCard(
                title: 'Exit & F&F Settlement (${_selected!.employeeId})',
                subtitle: _selected!.fullName,
                icon: Icons.exit_to_app_rounded,
                child: Column(
                  children: [
                    DatePickerField(
                      label: 'Last Working / Left Date',
                      isRequired: true,
                      value: _leftDate,
                      onChanged: (v) => setState(() => _leftDate = v),
                    ),
                    const SizedBox(height: 12),
                    LabeledDropdown(
                      label: 'Reason for Leaving',
                      isRequired: true,
                      value: _leftReason,
                      items: _reasons,
                      onChanged: (v) => setState(() => _leftReason = v),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: LabeledDropdown(
                            label: 'F&F Status',
                            value: _fnfStatus,
                            items: const ['Pending', 'Processed', 'Settled'],
                            onChanged: (v) => setState(() => _fnfStatus = v),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextFormField(
                            controller: _amountCtrl,
                            keyboardType: TextInputType.number,
                            decoration: const InputDecoration(
                              labelText: 'F&F Amount (INR)',
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _notesCtrl,
                      maxLines: 3,
                      decoration: const InputDecoration(
                        labelText: 'Clearance / Handover Notes',
                      ),
                    ),
                    const SizedBox(height: 16),
                    Row(
                      children: [
                        Expanded(
                          child: ElevatedButton.icon(
                            onPressed: _saving ? null : _saveLeftDetails,
                            icon: const Icon(Icons.save_outlined, size: 18),
                            label: Text(_saving ? 'Saving...' : 'Save Exit / F&F'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        if (_selected!.isLeft) ...[
                          Expanded(
                            child: OutlinedButton.icon(
                              onPressed: () async {
                                final bytes = await PdfService.instance
                                    .generateFnfPdf(
                                  _selected!,
                                  widget.session.settings,
                                );
                                await Printing.layoutPdf(
                                  onLayout: (_) async => bytes,
                                  name: '${_selected!.employeeId}_FnF.pdf',
                                );
                              },
                              icon: const Icon(Icons.picture_as_pdf_outlined,
                                  size: 18),
                              label: const Text('F&F PDF'),
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: OutlinedButton.icon(
                              onPressed: _reactivate,
                              icon: const Icon(Icons.restore_rounded, size: 18),
                              label: const Text('Reactivate'),
                            ),
                          ),
                        ],
                      ],
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}
