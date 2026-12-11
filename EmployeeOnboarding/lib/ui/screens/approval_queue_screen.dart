import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../../core/utils/security_utils.dart';
import '../../data/db/app_database.dart';
import '../../data/models/employee.dart';
import '../../services/attachment_service.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';

/// Admin Portal #1, #2, #3 + User Portal #14:
/// - Shows who entered each employee submission (`Entered by: @username`)
/// - Detects Duplicate Aadhaar numbers and flags error for Admin rejection
/// - Generates Employee ID (`PG000001`) ONLY after Admin Approval
/// - Can also be opened by standard Users to track their own submission status
class ApprovalQueueScreen extends StatefulWidget {
  const ApprovalQueueScreen({
    super.key,
    required this.session,
    this.mySubmissionsOnly = false,
  });

  final AppSession session;
  final bool mySubmissionsOnly;

  @override
  State<ApprovalQueueScreen> createState() => _ApprovalQueueScreenState();
}

class _ApprovalQueueScreenState extends State<ApprovalQueueScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabCtrl;
  final _db = AppDatabase.instance;

  List<Employee> _pending = [];
  List<Employee> _approved = [];
  List<Employee> _rejected = [];
  Map<int, List<Employee>> _duplicatesByRowId = {};
  bool _loading = true;
  bool _processing = false;

  @override
  void initState() {
    super.initState();
    _tabCtrl = TabController(length: 3, vsync: this);
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final filterUser = widget.mySubmissionsOnly
        ? widget.session.currentUser?.username
        : null;
    final pending =
        await _db.getEmployeesByApprovalStatus('pending', createdBy: filterUser);
    final approved = await _db.getEmployeesByApprovalStatus('approved',
        createdBy: filterUser);
    final rejected = await _db.getEmployeesByApprovalStatus('rejected',
        createdBy: filterUser);

    final dupMap = <int, List<Employee>>{};
    for (final emp in pending) {
      if (emp.id != null) {
        final dups = await _db.findDuplicateAadhaarEmployees(
          emp.aadharNumber,
          excludeRowId: emp.id,
        );
        if (dups.isNotEmpty) {
          dupMap[emp.id!] = dups;
        }
      }
    }

    if (!mounted) return;
    setState(() {
      _pending = pending;
      _approved = approved;
      _rejected = rejected;
      _duplicatesByRowId = dupMap;
      _loading = false;
    });
  }

  Future<void> _approveEmployee(Employee emp) async {
    setState(() => _processing = true);
    try {
      final approver = widget.session.currentUser?.username ?? 'admin';
      final approved = await _db.approveEmployeeSubmission(
        emp,
        approvedBy: approver,
      );

      // Finalize attachments under newly generated Employee ID folder
      final finalAtts = await AttachmentService.instance.finalizeDraftAttachments(
        employeeId: approved.employeeId,
        draftMap: approved.attachments,
      );
      if (finalAtts.isNotEmpty) {
        await _db.updateEmployee(
          approved.copyWith(attachments: finalAtts),
          performedBy: approver,
        );
      }

      await widget.session.refresh();
      await _load();

      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            'Approved! Generated ID: ${approved.employeeId} for ${approved.fullName}',
          ),
          backgroundColor: AppTheme.successGreen,
        ),
      );
    } on DuplicateAadhaarException catch (e) {
      if (mounted) {
        showDialog<void>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Row(
              children: [
                Icon(Icons.error_outline, color: AppTheme.dangerRed),
                SizedBox(width: 8),
                Expanded(child: Text('Duplicate Aadhaar Error')),
              ],
            ),
            content: Text(e.message),
            actions: [
              ElevatedButton(
                onPressed: () => Navigator.pop(ctx),
                child: const Text('OK'),
              ),
            ],
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _processing = false);
    }
  }

  Future<void> _rejectEmployee(Employee emp) async {
    final reasonCtrl = TextEditingController();
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Reject ${emp.fullName}?'),
        content: TextField(
          controller: reasonCtrl,
          maxLines: 2,
          decoration: const InputDecoration(
            labelText: 'Rejection Reason *',
            hintText: 'e.g. Duplicate Aadhaar number / incomplete documents',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppTheme.dangerRed),
            onPressed: () {
              if (reasonCtrl.text.trim().isEmpty) return;
              Navigator.pop(ctx, true);
            },
            child: const Text('Reject Entry'),
          ),
        ],
      ),
    );
    if (confirm != true) {
      reasonCtrl.dispose();
      return;
    }

    setState(() => _processing = true);
    try {
      await _db.rejectEmployeeSubmission(
        emp,
        reason: reasonCtrl.text.trim(),
        rejectedBy: widget.session.currentUser?.username ?? 'admin',
      );
      await widget.session.refresh();
      await _load();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Submission rejected.'),
            backgroundColor: AppTheme.warningAmber,
          ),
        );
      }
    } finally {
      reasonCtrl.dispose();
      if (mounted) setState(() => _processing = false);
    }
  }

  void _openReviewSheet(Employee emp, List<Employee> duplicates) {
    final canApprove = !widget.mySubmissionsOnly &&
        (widget.session.currentUser?.canApproveEmployees ?? false);

    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppTheme.surfaceWhite,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.78,
        maxChildSize: 0.94,
        builder: (_, scrollCtrl) => ListView(
          controller: scrollCtrl,
          padding: const EdgeInsets.all(20),
          children: [
            Row(
              children: [
                EmployeeAvatar(
                  fullName: emp.fullName,
                  photoPath: emp.photoRelativePath,
                  radius: 28,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        emp.fullName,
                        style: const TextStyle(
                            fontSize: 17, fontWeight: FontWeight.w700),
                      ),
                      Text(
                        '${emp.isApproved ? emp.employeeId : 'Ref: ${emp.submissionRef}'} • Entered by @${emp.createdBy}',
                        style: const TextStyle(
                          fontSize: 12.5,
                          color: AppTheme.primaryNavy,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            if (duplicates.isNotEmpty) ...[
              const SizedBox(height: 14),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AppTheme.dangerBg,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: const Color(0xFFFCA5A5)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Row(
                      children: [
                        Icon(Icons.error_outline,
                            color: AppTheme.dangerRed, size: 20),
                        SizedBox(width: 8),
                        Text(
                          'DUPLICATE AADHAAR DETECTED!',
                          style: TextStyle(
                            color: AppTheme.dangerRed,
                            fontWeight: FontWeight.w800,
                            fontSize: 13,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    ...duplicates.map(
                      (d) => Text(
                        'Conflicts with: ${d.fullName} (${d.displayCode}) • Status: ${d.approvalStatus.toUpperCase()} • Entered by @${d.createdBy}',
                        style: const TextStyle(
                          color: AppTheme.dangerRed,
                          fontSize: 12.5,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
            const Divider(height: 24),
            _row('Client / Site',
                '${emp.clientName.isEmpty ? '-' : emp.clientName} / ${emp.siteName.isEmpty ? '-' : emp.siteName}'),
            _row('Aadhaar Number', emp.aadharNumber),
            _row('Mobile / Email', '${emp.mobileNumber} | ${emp.email}'),
            _row('Gender / Marital', '${emp.gender} / ${emp.maritalStatus}'),
            _row('Father / Husband',
                '${emp.fatherName}${emp.husbandName.isNotEmpty ? ' / ${emp.husbandName}' : ''}'),
            _row('DOB / Age',
                '${SecurityUtils.formatDisplayDate(emp.dob)} (${emp.age} yrs)'),
            _row('Present Address', emp.presentAddress.formattedSingleLine()),
            _row('Permanent Address', emp.permanentAddress.formattedSingleLine()),
            _row('Nominee',
                '${emp.nomineeName} (${emp.nomineeRelation}) - ${emp.nomineeMobile}'),
            _row('EPF UAN / EPF No / ESI',
                '${emp.epfUan} | ${emp.epfNo} | ${emp.esiNumber}'),
            _row('Bank & UPI',
                '${emp.bankName} • ${emp.bankAccountNo} (${emp.bankIfsc})${emp.upiId.isNotEmpty ? ' • UPI: ${emp.upiId}' : ''}'),
            _row('Entered By', '@${emp.createdBy} on ${emp.createdAt.split('T').first}'),
            if (emp.isRejected && emp.rejectedReason.isNotEmpty)
              _row('Rejection Reason', emp.rejectedReason),
            if (emp.isPendingApproval && canApprove) ...[
              const SizedBox(height: 18),
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton.icon(
                      style: OutlinedButton.styleFrom(
                        foregroundColor: AppTheme.dangerRed,
                        side: const BorderSide(color: AppTheme.dangerRed),
                      ),
                      onPressed: _processing
                          ? null
                          : () {
                              Navigator.pop(ctx);
                              _rejectEmployee(emp);
                            },
                      icon: const Icon(Icons.close_rounded),
                      label: const Text('Reject'),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: ElevatedButton.icon(
                      style: ElevatedButton.styleFrom(
                        backgroundColor: AppTheme.successGreen,
                      ),
                      onPressed: _processing || duplicates.isNotEmpty
                          ? null
                          : () {
                              Navigator.pop(ctx);
                              _approveEmployee(emp);
                            },
                      icon: const Icon(Icons.check_rounded),
                      label: const Text('Approve & Gen ID'),
                    ),
                  ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _row(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 125,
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
  void dispose() {
    _tabCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.mySubmissionsOnly
            ? 'My Submissions & IDs'
            : 'Employee Approvals'),
        bottom: TabBar(
          controller: _tabCtrl,
          labelColor: AppTheme.primaryNavy,
          unselectedLabelColor: AppTheme.textSecondary,
          indicatorColor: AppTheme.primaryNavy,
          tabs: [
            Tab(text: 'Pending (${_pending.length})'),
            Tab(text: 'Approved (${_approved.length})'),
            Tab(text: 'Rejected (${_rejected.length})'),
          ],
        ),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : TabBarView(
              controller: _tabCtrl,
              children: [
                _buildList(_pending, isPending: true),
                _buildList(_approved),
                _buildList(_rejected),
              ],
            ),
    );
  }

  Widget _buildList(List<Employee> list, {bool isPending = false}) {
    if (list.isEmpty) {
      return const Center(
        child: Text(
          'No submissions in this category.',
          style: TextStyle(color: AppTheme.textSecondary),
        ),
      );
    }

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: list.length,
        separatorBuilder: (_, __) => const SizedBox(height: 10),
        itemBuilder: (_, idx) {
          final emp = list[idx];
          final dups = emp.id != null ? (_duplicatesByRowId[emp.id!] ?? []) : <Employee>[];
          return Card(
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14),
              side: BorderSide(
                color: dups.isNotEmpty
                    ? AppTheme.dangerRed
                    : AppTheme.borderSlate,
                width: dups.isNotEmpty ? 1.5 : 1,
              ),
            ),
            child: InkWell(
              borderRadius: BorderRadius.circular(14),
              onTap: () => _openReviewSheet(emp, dups),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        EmployeeAvatar(
                          fullName: emp.fullName,
                          photoPath: emp.photoRelativePath,
                          radius: 22,
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                emp.fullName,
                                style: const TextStyle(
                                  fontWeight: FontWeight.w700,
                                  fontSize: 15,
                                ),
                              ),
                              Text(
                                emp.isApproved
                                    ? 'ID: ${emp.employeeId} • Entered by @${emp.createdBy}'
                                    : 'Ref: ${emp.submissionRef} • Entered by @${emp.createdBy}',
                                style: const TextStyle(
                                  fontSize: 12,
                                  color: AppTheme.primaryNavy,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                              if (emp.clientName.isNotEmpty)
                                Text(
                                  '${emp.clientName} • ${emp.siteName}',
                                  style: const TextStyle(
                                    fontSize: 12,
                                    color: AppTheme.textSecondary,
                                  ),
                                ),
                            ],
                          ),
                        ),
                        _ApprovalChip(status: emp.approvalStatus),
                      ],
                    ),
                    if (isPending && dups.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.symmetric(
                            horizontal: 10, vertical: 6),
                        decoration: BoxDecoration(
                          color: AppTheme.dangerBg,
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text(
                          'Duplicate Aadhaar (${emp.aadharNumber}) matches ${dups.first.fullName} (${dups.first.displayCode}) — Tap to Reject',
                          style: const TextStyle(
                            color: AppTheme.dangerRed,
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    ],
                    if (emp.isRejected && emp.rejectedReason.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Text(
                        'Reason: ${emp.rejectedReason}',
                        style: const TextStyle(
                          color: AppTheme.dangerRed,
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

class _ApprovalChip extends StatelessWidget {
  const _ApprovalChip({required this.status});

  final String status;

  @override
  Widget build(BuildContext context) {
    final s = status.toLowerCase();
    final Color bg = s == 'approved'
        ? AppTheme.successBg
        : (s == 'rejected' ? AppTheme.dangerBg : AppTheme.warningBg);
    final Color fg = s == 'approved'
        ? AppTheme.successGreen
        : (s == 'rejected' ? AppTheme.dangerRed : AppTheme.warningAmber);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(
        s.toUpperCase(),
        style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700, color: fg),
      ),
    );
  }
}
