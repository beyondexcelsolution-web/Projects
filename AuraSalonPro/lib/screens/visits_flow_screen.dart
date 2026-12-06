import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../models/salon_models.dart';
import '../services/salon_repository.dart';
import '../theme/app_theme.dart';

class VisitsFlowScreen extends StatefulWidget {
  final SalonRepository repo;
  final int initialTab;
  final VoidCallback? onDataChanged;

  const VisitsFlowScreen({
    super.key,
    required this.repo,
    this.initialTab = 0,
    this.onDataChanged,
  });

  @override
  State<VisitsFlowScreen> createState() => _VisitsFlowScreenState();
}

class _VisitsFlowScreenState extends State<VisitsFlowScreen> with SingleTickerProviderStateMixin {
  late TabController _tabCtrl;
  bool _loading = true;
  List<BillSummaryRecord> _activeVisits = [];
  List<BillSummaryRecord> _completedVisits = [];
  List<PreBookingItem> _preBookings = [];
  List<ServiceItem> _services = [];
  List<UserAccount> _staff = [];

  @override
  void initState() {
    super.initState();
    final isOwner = widget.repo.currentUser?.isOwner ?? false;
    _tabCtrl = TabController(
      length: isOwner ? 3 : 2,
      vsync: this,
      initialIndex: widget.initialTab.clamp(0, isOwner ? 2 : 1),
    );
    _loadAll();
  }

  @override
  void dispose() {
    _tabCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadAll() async {
    setState(() => _loading = true);
    try {
      final isOwner = widget.repo.currentUser?.isOwner ?? false;
      final active = await widget.repo.getBills(visitStatus: 'active');
      final completed = await widget.repo.getBills(visitStatus: 'completed');
      final services = await widget.repo.getServices();
      final staff = isOwner ? await widget.repo.getStaff() : <UserAccount>[];
      final pre = isOwner ? await widget.repo.getPreBookings() : <PreBookingItem>[];
      if (mounted) {
        setState(() {
          _activeVisits = active;
          _completedVisits = completed;
          _services = services;
          _staff = staff;
          _preBookings = pre;
          _loading = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _openNewWalkInWizard() {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _NewVisitWizardSheet(
        repo: widget.repo,
        services: _services,
        staff: _staff,
        onCompleted: () {
          _loadAll();
          widget.onDataChanged?.call();
        },
      ),
    );
  }

  void _openPaymentSheet(BillSummaryRecord visit) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _CrystalClearPaymentSheet(
        repo: widget.repo,
        visit: visit,
        onPaid: (updated) {
          _loadAll();
          widget.onDataChanged?.call();
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(
              content: Text('Payment saved for ${updated.tokenLabel} (${formatRupee(updated.totalAmount)})!'),
              backgroundColor: AppColors.emerald,
            ),
          );
        },
      ),
    );
  }

  Future<void> _completeVisitCycle(BillSummaryRecord visit) async {
    if (!visit.isPaid) {
      _openPaymentSheet(visit);
      return;
    }
    final updated = await widget.repo.updateVisitStatus(visit.id, 'completed');
    await _loadAll();
    widget.onDataChanged?.call();
    if (!mounted) return;
    if (widget.repo.currentUser?.hideCustomerDetails ?? true) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('${updated.tokenLabel} marked Completed!'), backgroundColor: AppColors.emerald),
      );
      return;
    }
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const CircleAvatar(
              radius: 28,
              backgroundColor: AppColors.emeraldSoft,
              child: Icon(Icons.verified_rounded, color: AppColors.emerald, size: 34),
            ),
            const SizedBox(height: 12),
            Text('${updated.billNumber} Completed!', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
            const SizedBox(height: 4),
            Text(
              '${updated.customerName} • ${formatRupee(updated.totalAmount)}\nAuto-reminders scheduled!',
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 12, color: AppColors.textMuted),
            ),
            const SizedBox(height: 14),
            if (updated.thankYouWhatsappUrl.isNotEmpty)
              SizedBox(
                width: double.infinity,
                child: ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(backgroundColor: AppColors.whatsapp),
                  onPressed: () {
                    SalonRepository.openWhatsAppChat(ctx, updated.customerPhone, updated.thankYouMessage);
                    Navigator.pop(ctx);
                  },
                  icon: const Icon(Icons.chat_rounded),
                  label: const Text('Send Thank You on WhatsApp'),
                ),
              ),
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Close')),
          ],
        ),
      ),
    );
  }

  void _openAddPreBookingSheet() {
    final nameCtrl = TextEditingController();
    final phoneCtrl = TextEditingController();
    final slotCtrl = TextEditingController(text: 'Today, 6:00 PM');
    final advCtrl = TextEditingController(text: '0');
    final notesCtrl = TextEditingController();
    final selectedIds = <int>{};

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModal) => Container(
          decoration: const BoxDecoration(color: Colors.white, borderRadius: BorderRadius.vertical(top: Radius.circular(26))),
          padding: EdgeInsets.fromLTRB(20, 16, 20, MediaQuery.of(ctx).viewInsets.bottom + 20),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Add WhatsApp Pre-Booking (Admin Only)',
                    style: TextStyle(fontSize: 17, fontWeight: FontWeight.w900)),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(child: TextField(controller: nameCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Customer Name'))),
                    const SizedBox(width: 8),
                    Expanded(
                      child: TextField(
                        controller: phoneCtrl,
                        keyboardType: TextInputType.phone,
                        maxLength: 10,
                        decoration: const InputDecoration(isDense: true, counterText: '', labelText: 'Mobile (10d)'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(flex: 2, child: TextField(controller: slotCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Time Slot'))),
                    const SizedBox(width: 8),
                    Expanded(
                      child: TextField(
                        controller: advCtrl,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(isDense: true, labelText: 'Advance (₹)'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                TextField(controller: notesCtrl, decoration: const InputDecoration(isDense: true, labelText: 'WhatsApp Note')),
                const SizedBox(height: 10),
                const Text('Requested Services:', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: _services.take(10).map((s) {
                    final sel = selectedIds.contains(s.id);
                    return FilterChip(
                      label: Text('${s.name} (${formatRupee(s.price)})', style: const TextStyle(fontSize: 11)),
                      selected: sel,
                      selectedColor: AppColors.primaryLight,
                      onSelected: (v) => setModal(() => v ? selectedIds.add(s.id) : selectedIds.remove(s.id)),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 14),
                ElevatedButton.icon(
                  onPressed: () async {
                    if (nameCtrl.text.trim().isEmpty || phoneCtrl.text.trim().length < 10 || selectedIds.isEmpty) return;
                    final chosen = _services.where((s) => selectedIds.contains(s.id)).toList();
                    await widget.repo.createPreBooking(
                      customerName: nameCtrl.text.trim(),
                      customerPhone: phoneCtrl.text.trim(),
                      scheduledAt: slotCtrl.text.trim(),
                      services: chosen,
                      advancePaid: double.tryParse(advCtrl.text) ?? 0,
                      notes: notesCtrl.text.trim(),
                    );
                    if (ctx.mounted) Navigator.pop(ctx);
                    await _loadAll();
                    widget.onDataChanged?.call();
                  },
                  icon: const Icon(Icons.event_available_rounded),
                  label: const Text('Save Pre-Booking'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _checkInPreBooking(PreBookingItem pb) async {
    int? chosenTechId = _staff.isNotEmpty ? _staff.first.id : null;
    String timing = 'after_service';

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlg) => AlertDialog(
          backgroundColor: Colors.white,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
          title: const Text('Check-In Pre-Booking', style: TextStyle(fontWeight: FontWeight.w900)),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('${pb.customerName} • ${pb.scheduledAt}', style: const TextStyle(fontWeight: FontWeight.w700)),
              const SizedBox(height: 10),
              DropdownButtonFormField<int?>(
                value: chosenTechId,
                decoration: const InputDecoration(isDense: true, labelText: 'Assign Technician (Name hidden from tech)'),
                items: _staff.map((u) => DropdownMenuItem<int?>(value: u.id, child: Text(u.name))).toList(),
                onChanged: (v) => setDlg(() => chosenTechId = v),
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: timing,
                decoration: const InputDecoration(isDense: true, labelText: 'Payment Timing'),
                items: const [
                  DropdownMenuItem(value: 'after_service', child: Text('Pay After Service')),
                  DropdownMenuItem(value: 'before_service', child: Text('Pay Before Service')),
                ],
                onChanged: (v) => setDlg(() => timing = v ?? 'after_service'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            ElevatedButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Start Salon Visit')),
          ],
        ),
      ),
    );

    if (ok == true) {
      await widget.repo.checkInPreBooking(pb, technicianId: chosenTechId, paymentTiming: timing);
      await _loadAll();
      widget.onDataChanged?.call();
      _tabCtrl.animateTo(0);
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = widget.repo.currentUser!;
    final isOwner = user.isOwner;
    final canCreate = user.hasPerm('can_create_visit');
    final pendingPreCount = _preBookings.where((p) => p.status != 'checked_in' && p.status != 'cancelled').length;

    return Scaffold(
      appBar: AppBar(
        title: Text(isOwner ? 'Salon Visit Flow' : 'My Assigned Jobs'),
        actions: [
          if (isOwner)
            TextButton.icon(
              onPressed: _openAddPreBookingSheet,
              icon: const Icon(Icons.chat_rounded, color: AppColors.whatsapp, size: 18),
              label: const Text('+ Pre-Book', style: TextStyle(fontWeight: FontWeight.w800, color: AppColors.whatsapp)),
            ),
        ],
        bottom: TabBar(
          controller: _tabCtrl,
          labelColor: AppColors.primary,
          unselectedLabelColor: AppColors.textMuted,
          indicatorColor: AppColors.primary,
          labelStyle: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13),
          tabs: [
            Tab(text: 'Active (${_activeVisits.length})'),
            if (isOwner) Tab(text: 'Pre-Books ($pendingPreCount)'),
            Tab(text: 'Completed (${_completedVisits.length})'),
          ],
        ),
      ),
      floatingActionButton: canCreate
          ? FloatingActionButton.extended(
              backgroundColor: AppColors.primary,
              foregroundColor: Colors.white,
              onPressed: _openNewWalkInWizard,
              icon: const Icon(Icons.add_rounded),
              label: const Text('New Walk-In', style: TextStyle(fontWeight: FontWeight.w800)),
            )
          : null,
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : TabBarView(
              controller: _tabCtrl,
              children: [
                _buildActiveList(),
                if (isOwner) _buildPreBookingsList(),
                _buildCompletedList(),
              ],
            ),
    );
  }

  Widget _buildActiveList() {
    final user = widget.repo.currentUser!;
    if (_activeVisits.isEmpty) {
      return const Center(
        child: Text('No active visits right now.\nTap "+ New Walk-In" to start a customer journey!',
            textAlign: TextAlign.center, style: TextStyle(color: AppColors.textMuted, fontWeight: FontWeight.w600)),
      );
    }

    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView.builder(
        padding: const EdgeInsets.fromLTRB(14, 12, 14, 90),
        itemCount: _activeVisits.length,
        itemBuilder: (_, i) {
          final v = _activeVisits[i];
          final canPay = user.hasPerm('can_collect_payment');
          final isServiceDone = v.visitStatus == 'service_done';

          return Card(
            margin: const EdgeInsets.only(bottom: 12),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                        decoration: BoxDecoration(color: AppColors.primaryLight, borderRadius: BorderRadius.circular(10)),
                        child: Text(v.tokenLabel, style: const TextStyle(fontWeight: FontWeight.w900, color: AppColors.primary, fontSize: 12)),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(v.customerName, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                            Text(
                              'Tech: ${v.technicianName} • ${v.paymentTiming == 'before_service' ? 'Pay First' : 'Pay After'}',
                              style: const TextStyle(fontSize: 11, color: AppColors.textMuted),
                            ),
                          ],
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                        decoration: BoxDecoration(
                          color: v.isPaid ? AppColors.emeraldSoft : AppColors.amberSoft,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Text(
                          v.isPaid ? 'PAID ${formatRupee(v.totalAmount)}' : 'DUE ${formatRupee(v.balanceDue)}',
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w900,
                            color: v.isPaid ? AppColors.emerald : const Color(0xFFB45309),
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  // 4-step Visual Cycle Bar
                  _VisitCycleStepper(
                    paid: v.isPaid,
                    serviceDone: isServiceDone,
                    completed: v.isCompleted,
                  ),
                  const SizedBox(height: 10),
                  Text(
                    v.itemNames.join(' • '),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppColors.textDark),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      if (!v.isPaid && canPay)
                        Expanded(
                          child: OutlinedButton.icon(
                            style: OutlinedButton.styleFrom(
                              foregroundColor: AppColors.sky,
                              side: const BorderSide(color: AppColors.sky),
                              padding: const EdgeInsets.symmetric(vertical: 10),
                            ),
                            onPressed: () => _openPaymentSheet(v),
                            icon: const Icon(Icons.qr_code_2_rounded, size: 17),
                            label: const Text('Pay / Split QR', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 12)),
                          ),
                        ),
                      if (!v.isPaid && canPay) const SizedBox(width: 8),
                      if (!isServiceDone)
                        Expanded(
                          child: ElevatedButton.icon(
                            style: ElevatedButton.styleFrom(
                              backgroundColor: AppColors.accentPink,
                              padding: const EdgeInsets.symmetric(vertical: 10),
                            ),
                            onPressed: () async {
                              await widget.repo.updateVisitStatus(v.id, 'service_done');
                              await _loadAll();
                            },
                            icon: const Icon(Icons.spa_rounded, size: 17),
                            label: const Text('Service Done', style: TextStyle(fontSize: 12)),
                          ),
                        )
                      else
                        Expanded(
                          child: ElevatedButton.icon(
                            style: ElevatedButton.styleFrom(
                              backgroundColor: v.isPaid ? AppColors.emerald : AppColors.primary,
                              padding: const EdgeInsets.symmetric(vertical: 10),
                            ),
                            onPressed: () => _completeVisitCycle(v),
                            icon: const Icon(Icons.check_circle_rounded, size: 17),
                            label: Text(
                              v.isPaid ? 'Finish & Thank You' : 'Pay & Finish Visit',
                              style: const TextStyle(fontSize: 12),
                            ),
                          ),
                        ),
                    ],
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildPreBookingsList() {
    if (_preBookings.isEmpty) {
      return const Center(child: Text('No WhatsApp pre-bookings yet.', style: TextStyle(color: AppColors.textMuted)));
    }
    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView.builder(
        padding: const EdgeInsets.fromLTRB(14, 12, 14, 90),
        itemCount: _preBookings.length,
        itemBuilder: (_, i) {
          final pb = _preBookings[i];
          final checkedIn = pb.status == 'checked_in';
          return Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const CircleAvatar(
                        backgroundColor: AppColors.emeraldSoft,
                        child: Icon(Icons.chat_rounded, color: AppColors.whatsapp),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(pb.customerName, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                            Text('${pb.customerPhone} • ${pb.scheduledAt}',
                                style: const TextStyle(fontSize: 12, color: AppColors.primary, fontWeight: FontWeight.w700)),
                          ],
                        ),
                      ),
                      Chip(
                        backgroundColor: checkedIn ? AppColors.emeraldSoft : AppColors.amberSoft,
                        label: Text(checkedIn ? 'Checked In' : 'Booked',
                            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: checkedIn ? AppColors.emerald : AppColors.amber)),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Text(pb.serviceNames.join(' • '), style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                  if (pb.notes.isNotEmpty)
                    Text('Note: ${pb.notes}', style: const TextStyle(fontSize: 11, color: AppColors.textMuted)),
                  if (!checkedIn) ...[
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Expanded(
                          child: OutlinedButton.icon(
                            style: OutlinedButton.styleFrom(foregroundColor: AppColors.whatsapp, side: const BorderSide(color: AppColors.whatsapp)),
                            onPressed: () => SalonRepository.openWhatsAppChat(
                              context,
                              pb.customerPhone,
                              'Hi ${pb.customerName}! Your booking at ${widget.repo.salon.name} for ${pb.scheduledAt} is CONFIRMED. See you soon!',
                            ),
                            icon: const Icon(Icons.chat_rounded, size: 16),
                            label: const Text('Confirm WA', style: TextStyle(fontSize: 12)),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: ElevatedButton.icon(
                            onPressed: () => _checkInPreBooking(pb),
                            icon: const Icon(Icons.login_rounded, size: 16),
                            label: const Text('Check-In Visit', style: TextStyle(fontSize: 12)),
                          ),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildCompletedList() {
    final hideCust = widget.repo.currentUser?.hideCustomerDetails ?? true;
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 80),
      itemCount: _completedVisits.length,
      itemBuilder: (_, i) {
        final b = _completedVisits[i];
        return Card(
          margin: const EdgeInsets.only(bottom: 8),
          child: ListTile(
            leading: CircleAvatar(
              backgroundColor: AppColors.emeraldSoft,
              child: const Icon(Icons.check_rounded, color: AppColors.emerald),
            ),
            title: Text('${b.billNumber} • ${b.customerName}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
            subtitle: Text(
              '${DateFormat('dd MMM, hh:mm a').format(b.createdAt)} • ${b.itemNames.take(2).join(', ')}',
              style: const TextStyle(fontSize: 11),
            ),
            trailing: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(formatRupee(b.totalAmount), style: const TextStyle(fontWeight: FontWeight.w900, color: AppColors.emerald)),
                if (!hideCust && b.thankYouWhatsappUrl.isNotEmpty)
                  InkWell(
                    onTap: () => SalonRepository.openWhatsAppChat(context, b.customerPhone, b.thankYouMessage),
                    child: const Text('Thank You WA >', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.whatsapp)),
                  ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _VisitCycleStepper extends StatelessWidget {
  final bool paid;
  final bool serviceDone;
  final bool completed;

  const _VisitCycleStepper({required this.paid, required this.serviceDone, required this.completed});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        _StepDot(label: 'Check-In', active: true),
        _StepLine(active: paid || serviceDone),
        _StepDot(label: paid ? 'Paid ✅' : 'Pay', active: paid),
        _StepLine(active: serviceDone),
        _StepDot(label: serviceDone ? 'Done ✅' : 'Service', active: serviceDone),
        _StepLine(active: completed),
        _StepDot(label: 'Close', active: completed),
      ],
    );
  }
}

class _StepDot extends StatelessWidget {
  final String label;
  final bool active;
  const _StepDot({required this.label, required this.active});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
      decoration: BoxDecoration(
        color: active ? AppColors.emeraldSoft : AppColors.surfaceSoft,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(
        label,
        style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: active ? AppColors.emerald : AppColors.textMuted),
      ),
    );
  }
}

class _StepLine extends StatelessWidget {
  final bool active;
  const _StepLine({required this.active});

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(height: 2, color: active ? AppColors.emerald : AppColors.border),
    );
  }
}

// 3-STEP LOW-SCROLL WALK-IN WIZARD
class _NewVisitWizardSheet extends StatefulWidget {
  final SalonRepository repo;
  final List<ServiceItem> services;
  final List<UserAccount> staff;
  final VoidCallback onCompleted;

  const _NewVisitWizardSheet({
    required this.repo,
    required this.services,
    required this.staff,
    required this.onCompleted,
  });

  @override
  State<_NewVisitWizardSheet> createState() => _NewVisitWizardSheetState();
}

class _NewVisitWizardSheetState extends State<_NewVisitWizardSheet> {
  int _step = 0; // 0: Customer+Tech, 1: Services, 2: Timing+Pay
  final _phoneCtrl = TextEditingController();
  final _nameCtrl = TextEditingController();
  int? _techId;
  String _paymentTiming = 'after_service'; // before_service | after_service
  String _catFilter = 'All';
  String _search = '';
  final List<BillCartItem> _cart = [];

  // Payment fields (if Pay Before Service)
  String _paymentMode = 'split';
  final _discountCtrl = TextEditingController(text: '0');
  final _cashCtrl = TextEditingController(text: '0');
  bool _submitting = false;

  @override
  void initState() {
    super.initState();
    _techId = widget.staff.isNotEmpty ? widget.staff.first.id : widget.repo.currentUser?.id;
  }

  @override
  void dispose() {
    _phoneCtrl.dispose();
    _nameCtrl.dispose();
    _discountCtrl.dispose();
    _cashCtrl.dispose();
    super.dispose();
  }

  double get _subtotal => _cart.fold<double>(0, (s, e) => s + e.lineTotal);
  double get _discount => (double.tryParse(_discountCtrl.text) ?? 0).clamp(0, _subtotal);
  double get _finalTotal => (_subtotal - _discount).clamp(0, _subtotal);
  double get _cashAmount => _paymentMode == 'cash' ? _finalTotal : (_paymentMode == 'upi' ? 0 : (double.tryParse(_cashCtrl.text) ?? 0).clamp(0, _finalTotal));
  double get _upiAmount => (_finalTotal - _cashAmount).clamp(0, _finalTotal);

  Future<void> _lookup(String v) async {
    if (v.replaceAll(RegExp(r'\D'), '').length < 10) return;
    final c = await widget.repo.lookupCustomerByPhone(v);
    if (c != null && mounted) setState(() => _nameCtrl.text = c.name);
  }

  Future<void> _submitVisit() async {
    setState(() => _submitting = true);
    try {
      final hideCust = widget.repo.currentUser?.hideCustomerDetails ?? true;
      final payNow = _paymentTiming == 'before_service';
      await widget.repo.createVisit(
        customerName: hideCust ? 'Walk-in Guest' : _nameCtrl.text.trim(),
        customerPhone: hideCust ? '9999999999' : _phoneCtrl.text.trim(),
        technicianId: _techId,
        items: _cart,
        discountAmount: _discount,
        paymentTiming: _paymentTiming,
        payNow: payNow,
        paymentMode: payNow ? _paymentMode : 'pending',
        cashPaid: payNow ? _cashAmount : 0,
      );
      if (mounted) {
        Navigator.pop(context);
        widget.onCompleted();
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.toString().replaceFirst('Exception: ', '')), backgroundColor: AppColors.rose),
        );
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final hideCust = widget.repo.currentUser?.hideCustomerDetails ?? true;
    final canDiscount = widget.repo.currentUser?.hasPerm('can_apply_discount') ?? false;
    final canCollect = widget.repo.currentUser?.hasPerm('can_collect_payment') ?? false;

    return Container(
      height: MediaQuery.of(context).size.height * 0.86,
      decoration: const BoxDecoration(color: AppColors.background, borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
      padding: EdgeInsets.fromLTRB(18, 12, 18, MediaQuery.of(context).viewInsets.bottom + 16),
      child: Column(
        children: [
          Container(width: 44, height: 5, decoration: BoxDecoration(color: Colors.grey.shade300, borderRadius: BorderRadius.circular(10))),
          const SizedBox(height: 10),
          Row(
            children: [
              Text('Step ${_step + 1} of 3 • ${_step == 0 ? 'Guest & Tech' : (_step == 1 ? 'Pick Services' : 'Payment & Start')}',
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900)),
              const Spacer(),
              Text(formatRupee(_finalTotal), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900, color: AppColors.primary)),
            ],
          ),
          const SizedBox(height: 8),
          LinearProgressIndicator(value: (_step + 1) / 3, borderRadius: BorderRadius.circular(8), color: AppColors.primary, backgroundColor: AppColors.primaryLight),
          const SizedBox(height: 12),

          Expanded(
            child: _step == 0
                ? SingleChildScrollView(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (!hideCust) ...[
                          TextField(
                            controller: _phoneCtrl,
                            keyboardType: TextInputType.phone,
                            maxLength: 10,
                            onChanged: _lookup,
                            decoration: const InputDecoration(counterText: '', labelText: 'Customer Mobile (10 digits)', prefixIcon: Icon(Icons.phone_android_rounded)),
                          ),
                          const SizedBox(height: 10),
                          TextField(
                            controller: _nameCtrl,
                            decoration: const InputDecoration(labelText: 'Customer Name', prefixIcon: Icon(Icons.person_rounded)),
                          ),
                          const SizedBox(height: 14),
                        ] else
                          Container(
                            padding: const EdgeInsets.all(12),
                            margin: const EdgeInsets.only(bottom: 12),
                            decoration: BoxDecoration(color: AppColors.primaryLight, borderRadius: BorderRadius.circular(14)),
                            child: const Text('Privacy Lock: Guest assigned anonymous Token automatically.',
                                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.primary)),
                          ),
                        if (widget.staff.isNotEmpty) ...[
                          const Text('Assign Technician', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
                          const SizedBox(height: 8),
                          Wrap(
                            spacing: 8,
                            runSpacing: 8,
                            children: widget.staff.map((u) {
                              final sel = _techId == u.id;
                              return ChoiceChip(
                                label: Text(u.name),
                                selected: sel,
                                selectedColor: AppColors.primary,
                                labelStyle: TextStyle(color: sel ? Colors.white : AppColors.textDark, fontWeight: FontWeight.w700),
                                onSelected: (_) => setState(() => _techId = u.id),
                              );
                            }).toList(),
                          ),
                          const SizedBox(height: 16),
                        ],
                        const Text('When will customer pay?', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
                        const SizedBox(height: 8),
                        Row(
                          children: [
                            Expanded(
                              child: _TimingCard(
                                title: 'Pay After Service',
                                subtitle: 'Normal salon flow',
                                icon: Icons.spa_rounded,
                                selected: _paymentTiming == 'after_service',
                                onTap: () => setState(() => _paymentTiming = 'after_service'),
                              ),
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: _TimingCard(
                                title: 'Pay Before Service',
                                subtitle: 'Advance upfront',
                                icon: Icons.payments_rounded,
                                selected: _paymentTiming == 'before_service',
                                onTap: canCollect ? () => setState(() => _paymentTiming = 'before_service') : null,
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  )
                : _step == 1
                    ? Column(
                        children: [
                          TextField(
                            onChanged: (v) => setState(() => _search = v),
                            decoration: const InputDecoration(isDense: true, hintText: 'Search services...', prefixIcon: Icon(Icons.search_rounded)),
                          ),
                          const SizedBox(height: 8),
                          SizedBox(
                            height: 34,
                            child: ListView(
                              scrollDirection: Axis.horizontal,
                              children: ['All', 'Hair', 'Spa', 'Facial', 'Nails', 'Grooming', 'Makeup']
                                  .map((c) => Padding(
                                        padding: const EdgeInsets.only(right: 6),
                                        child: ChoiceChip(
                                          label: Text(c, style: const TextStyle(fontSize: 11)),
                                          selected: _catFilter == c,
                                          selectedColor: AppColors.primary,
                                          labelStyle: TextStyle(color: _catFilter == c ? Colors.white : AppColors.textDark, fontWeight: FontWeight.w700),
                                          onSelected: (_) => setState(() => _catFilter = c),
                                        ),
                                      ))
                                  .toList(),
                            ),
                          ),
                          const SizedBox(height: 8),
                          Expanded(
                            child: ListView(
                              children: widget.services
                                  .where((s) =>
                                      (_catFilter == 'All' || s.category == _catFilter) &&
                                      (_search.isEmpty || s.name.toLowerCase().contains(_search.toLowerCase())))
                                  .map((s) {
                                final selected = _cart.any((c) => c.service?.id == s.id);
                                return Card(
                                  margin: const EdgeInsets.only(bottom: 6),
                                  color: selected ? AppColors.primaryLight : Colors.white,
                                  child: ListTile(
                                    dense: true,
                                    onTap: () => setState(() {
                                      if (selected) {
                                        _cart.removeWhere((c) => c.service?.id == s.id);
                                      } else {
                                        _cart.add(BillCartItem(itemType: 'service', service: s));
                                      }
                                    }),
                                    title: Text(s.name, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
                                    subtitle: Text('${s.category}${s.reminderEnabled ? ' • ${s.reminderDays}d auto-remind' : ''}', style: const TextStyle(fontSize: 11)),
                                    trailing: Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        Text(formatRupee(s.price), style: const TextStyle(fontWeight: FontWeight.w900, color: AppColors.primary)),
                                        const SizedBox(width: 6),
                                        Icon(selected ? Icons.check_circle_rounded : Icons.add_circle_outline_rounded,
                                            color: selected ? AppColors.primary : AppColors.textMuted),
                                      ],
                                    ),
                                  ),
                                );
                              }).toList(),
                            ),
                          ),
                        ],
                      )
                    : SingleChildScrollView(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Container(
                              padding: const EdgeInsets.all(14),
                              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(18), border: Border.all(color: AppColors.border)),
                              child: Column(
                                children: [
                                  Row(
                                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                    children: [
                                      Text('${_cart.length} Service(s)', style: const TextStyle(fontWeight: FontWeight.w700)),
                                      Text(formatRupee(_subtotal), style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 16)),
                                    ],
                                  ),
                                  if (canDiscount) ...[
                                    const SizedBox(height: 8),
                                    TextField(
                                      controller: _discountCtrl,
                                      keyboardType: TextInputType.number,
                                      onChanged: (_) => setState(() {}),
                                      decoration: const InputDecoration(isDense: true, labelText: 'Discount (₹)'),
                                    ),
                                  ],
                                ],
                              ),
                            ),
                            const SizedBox(height: 12),
                            if (_paymentTiming == 'after_service')
                              Container(
                                padding: const EdgeInsets.all(16),
                                decoration: BoxDecoration(color: AppColors.amberSoft, borderRadius: BorderRadius.circular(18)),
                                child: const Column(
                                  children: [
                                    Icon(Icons.spa_rounded, color: AppColors.amber, size: 32),
                                    SizedBox(height: 6),
                                    Text('Service First, Pay Later Selected', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 15)),
                                    SizedBox(height: 4),
                                    Text('Visit will start now. Collect Cash / Split UPI QR once services are finished.',
                                        textAlign: TextAlign.center, style: TextStyle(fontSize: 12)),
                                  ],
                                ),
                              )
                            else
                              _SimplePaymentControls(
                                total: _finalTotal,
                                upiId: widget.repo.salon.upiId,
                                salonName: widget.repo.salon.name,
                                paymentMode: _paymentMode,
                                cashCtrl: _cashCtrl,
                                onModeChanged: (m) => setState(() => _paymentMode = m),
                                onCashChanged: () => setState(() {}),
                              ),
                          ],
                        ),
                      ),
          ),

          const SizedBox(height: 10),
          Row(
            children: [
              if (_step > 0)
                Expanded(
                  child: OutlinedButton(
                    onPressed: () => setState(() => _step--),
                    child: const Text('Back'),
                  ),
                ),
              if (_step > 0) const SizedBox(width: 10),
              Expanded(
                flex: 2,
                child: ElevatedButton(
                  onPressed: _submitting
                      ? null
                      : () {
                          if (_step == 0) {
                            if (!hideCust && _phoneCtrl.text.replaceAll(RegExp(r'\D'), '').length < 10) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(content: Text('Enter 10-digit customer mobile'), backgroundColor: AppColors.rose),
                              );
                              return;
                            }
                            setState(() => _step = 1);
                          } else if (_step == 1) {
                            if (_cart.isEmpty) return;
                            if (_paymentTiming == 'before_service' && _finalTotal >= 2000 && _cashCtrl.text == '0') {
                              _cashCtrl.text = (_finalTotal * 0.35).round().toString();
                            }
                            setState(() => _step = 2);
                          } else {
                            _submitVisit();
                          }
                        },
                  child: Text(
                    _step < 2
                        ? 'Next'
                        : (_paymentTiming == 'before_service'
                            ? 'Pay ${formatRupee(_finalTotal)} & Start Service'
                            : 'Start Visit (${formatRupee(_finalTotal)})'),
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _TimingCard extends StatelessWidget {
  final String title;
  final String subtitle;
  final IconData icon;
  final bool selected;
  final VoidCallback? onTap;

  const _TimingCard({required this.title, required this.subtitle, required this.icon, required this.selected, this.onTap});

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Ink(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: selected ? AppColors.primaryLight : Colors.white,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: selected ? AppColors.primary : AppColors.border, width: selected ? 2 : 1),
        ),
        child: Column(
          children: [
            Icon(icon, color: selected ? AppColors.primary : AppColors.textMuted),
            const SizedBox(height: 6),
            Text(title, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12), textAlign: TextAlign.center),
            Text(subtitle, style: const TextStyle(fontSize: 10, color: AppColors.textMuted)),
          ],
        ),
      ),
    );
  }
}

class _CrystalClearPaymentSheet extends StatefulWidget {
  final SalonRepository repo;
  final BillSummaryRecord visit;
  final ValueChanged<BillSummaryRecord> onPaid;

  const _CrystalClearPaymentSheet({required this.repo, required this.visit, required this.onPaid});

  @override
  State<_CrystalClearPaymentSheet> createState() => _CrystalClearPaymentSheetState();
}

class _CrystalClearPaymentSheetState extends State<_CrystalClearPaymentSheet> {
  String _mode = 'split';
  final _cashCtrl = TextEditingController(text: '0');
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    if (widget.visit.balanceDue >= 2000) {
      _cashCtrl.text = (widget.visit.balanceDue * 0.35).round().toString();
    }
  }

  @override
  void dispose() {
    _cashCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final due = widget.visit.balanceDue;
    return Container(
      decoration: const BoxDecoration(color: AppColors.background, borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
      padding: EdgeInsets.fromLTRB(18, 14, 18, MediaQuery.of(context).viewInsets.bottom + 20),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Text('Collect Payment • ${widget.visit.tokenLabel}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w900)),
                const Spacer(),
                Text(formatRupee(due), style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w900, color: AppColors.primary)),
              ],
            ),
            const SizedBox(height: 12),
            _SimplePaymentControls(
              total: due,
              upiId: widget.repo.salon.upiId,
              salonName: widget.repo.salon.name,
              paymentMode: _mode,
              cashCtrl: _cashCtrl,
              onModeChanged: (m) => setState(() => _mode = m),
              onCashChanged: () => setState(() {}),
            ),
            const SizedBox(height: 14),
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald, padding: const EdgeInsets.symmetric(vertical: 15)),
              onPressed: _saving
                  ? null
                  : () async {
                      setState(() => _saving = true);
                      final cash = _mode == 'cash' ? due : (_mode == 'upi' ? 0.0 : (double.tryParse(_cashCtrl.text) ?? 0).clamp(0.0, due));
                      final updated = await widget.repo.collectPaymentForVisit(widget.visit.id, paymentMode: _mode, cashPaid: cash);
                      if (context.mounted) {
                        Navigator.pop(context);
                        widget.onPaid(updated);
                      }
                    },
              icon: const Icon(Icons.verified_rounded),
              label: Text('Confirm Payment (${formatRupee(due)})'),
            ),
          ],
        ),
      ),
    );
  }
}

class _SimplePaymentControls extends StatelessWidget {
  final double total;
  final String upiId;
  final String salonName;
  final String paymentMode;
  final TextEditingController cashCtrl;
  final ValueChanged<String> onModeChanged;
  final VoidCallback onCashChanged;

  const _SimplePaymentControls({
    required this.total,
    required this.upiId,
    required this.salonName,
    required this.paymentMode,
    required this.cashCtrl,
    required this.onModeChanged,
    required this.onCashChanged,
  });

  @override
  Widget build(BuildContext context) {
    final cash = paymentMode == 'cash' ? total : (paymentMode == 'upi' ? 0.0 : (double.tryParse(cashCtrl.text) ?? 0).clamp(0.0, total));
    final upi = (total - cash).clamp(0.0, total);
    final uri = 'upi://pay?pa=${Uri.encodeComponent(upiId)}&pn=${Uri.encodeComponent(salonName)}&am=${upi.toStringAsFixed(2)}&cu=INR';

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            _PayTab(label: 'Full Cash', selected: paymentMode == 'cash', color: AppColors.emerald, onTap: () => onModeChanged('cash')),
            const SizedBox(width: 8),
            _PayTab(label: 'Full UPI QR', selected: paymentMode == 'upi', color: AppColors.sky, onTap: () => onModeChanged('upi')),
            const SizedBox(width: 8),
            _PayTab(label: 'Cash + UPI', selected: paymentMode == 'split', color: AppColors.primary, onTap: () => onModeChanged('split')),
          ],
        ),
        if (paymentMode == 'split') ...[
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(16), border: Border.all(color: AppColors.border)),
            child: Column(
              children: [
                TextField(
                  controller: cashCtrl,
                  keyboardType: TextInputType.number,
                  onChanged: (_) => onCashChanged(),
                  decoration: const InputDecoration(isDense: true, labelText: 'Enter Cash Amount (₹)'),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 6,
                  children: [500, 1000, 2000, 3000].where((a) => a < total).map((amt) {
                    return ActionChip(
                      label: Text('₹$amt', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
                      onPressed: () {
                        cashCtrl.text = '$amt';
                        onCashChanged();
                      },
                    );
                  }).toList(),
                ),
                const Divider(),
                Text(
                  'Cash ${formatRupee(cash)}  +  UPI QR ${formatRupee(upi)}',
                  style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 14, color: AppColors.primary),
                ),
              ],
            ),
          ),
        ],
        if (upi > 0) ...[
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(20), border: Border.all(color: AppColors.sky.withOpacity(0.5))),
            child: Column(
              children: [
                Text('Scan QR to Pay ${formatRupee(upi)}',
                    style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 15, color: AppColors.sky)),
                const SizedBox(height: 8),
                QrImageView(data: uri, size: 155, backgroundColor: Colors.white),
                const SizedBox(height: 4),
                Text('UPI: $upiId', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.textMuted)),
              ],
            ),
          ),
        ],
      ],
    );
  }
}

class _PayTab extends StatelessWidget {
  final String label;
  final bool selected;
  final Color color;
  final VoidCallback onTap;

  const _PayTab({required this.label, required this.selected, required this.color, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Ink(
          padding: const EdgeInsets.symmetric(vertical: 11),
          decoration: BoxDecoration(
            color: selected ? color : Colors.white,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: selected ? color : AppColors.border),
          ),
          child: Text(
            label,
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: selected ? Colors.white : AppColors.textDark),
          ),
        ),
      ),
    );
  }
}
