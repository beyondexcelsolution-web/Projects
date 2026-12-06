import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../models/salon_models.dart';
import '../services/salon_repository.dart';
import '../services/trial_service.dart';
import '../theme/app_theme.dart';
import 'app_update_screen.dart';

// 1. SERVICES & CUSTOM REMINDER DAYS CONFIG (OWNER ONLY)
class ServicesConfigScreen extends StatefulWidget {
  final SalonRepository repo;
  const ServicesConfigScreen({super.key, required this.repo});

  @override
  State<ServicesConfigScreen> createState() => _ServicesConfigScreenState();
}

class _ServicesConfigScreenState extends State<ServicesConfigScreen> {
  List<ServiceItem> _services = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final list = await widget.repo.getServices(includeInactive: true);
    if (mounted) {
      setState(() {
        _services = list;
        _loading = false;
      });
    }
  }

  void _openServiceEditor({ServiceItem? service}) {
    final nameCtrl = TextEditingController(text: service?.name ?? '');
    final priceCtrl = TextEditingController(text: service != null ? '${service.price.round()}' : '1200');
    final daysCtrl = TextEditingController(text: '${service?.reminderDays ?? 20}');
    final followCtrl = TextEditingController(text: service?.followUpService ?? '');
    final tplCtrl = TextEditingController(
      text: service?.reminderTemplate ??
          "Hi {customer_name}! It's been {days} days since your {service_name} at {salon_name}. Ready for a fresh {follow_up_service}? Reply to book!",
    );
    String category = service?.category ?? 'Spa';
    bool remEnabled = service?.reminderEnabled ?? true;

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
                Text(service == null ? 'Add Salon Service' : 'Edit Service & Reminder Days',
                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
                const SizedBox(height: 10),
                TextField(controller: nameCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Service Name')),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: category,
                        decoration: const InputDecoration(isDense: true, labelText: 'Category'),
                        items: ['Hair', 'Spa', 'Facial', 'Nails', 'Grooming', 'Makeup']
                            .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                            .toList(),
                        onChanged: (v) => setModal(() => category = v ?? 'Spa'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextField(controller: priceCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(isDense: true, labelText: 'Price (₹)')),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(color: AppColors.amberSoft.withOpacity(0.55), borderRadius: BorderRadius.circular(16)),
                  child: Column(
                    children: [
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        dense: true,
                        title: const Text('Enable Auto Follow-up Reminder', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
                        value: remEnabled,
                        onChanged: (v) => setModal(() => remEnabled = v),
                      ),
                      if (remEnabled) ...[
                        Row(
                          children: [
                            Expanded(
                              flex: 2,
                              child: TextField(controller: daysCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(isDense: true, labelText: 'Days')),
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              flex: 3,
                              child: TextField(controller: followCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Follow-up Service')),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        TextField(controller: tplCtrl, maxLines: 2, decoration: const InputDecoration(isDense: true, labelText: 'WhatsApp Template')),
                      ],
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                ElevatedButton(
                  onPressed: () async {
                    if (nameCtrl.text.trim().isEmpty) return;
                    await widget.repo.saveService(
                      id: service?.id,
                      name: nameCtrl.text.trim(),
                      category: category,
                      price: double.tryParse(priceCtrl.text) ?? 500,
                      durationMins: service?.durationMins ?? 45,
                      reminderEnabled: remEnabled,
                      reminderDays: int.tryParse(daysCtrl.text) ?? 20,
                      followUpService: followCtrl.text.trim(),
                      reminderTemplate: tplCtrl.text.trim(),
                    );
                    if (ctx.mounted) Navigator.pop(ctx);
                    await _load();
                  },
                  child: const Text('Save Service Settings'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Services & Reminder Days'),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: ElevatedButton.icon(onPressed: () => _openServiceEditor(), icon: const Icon(Icons.add_rounded, size: 18), label: const Text('Add')),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView.builder(
              padding: const EdgeInsets.all(14),
              itemCount: _services.length,
              itemBuilder: (_, i) {
                final s = _services[i];
                final color = AppColors.categoryColor(s.category);
                return Card(
                  margin: const EdgeInsets.only(bottom: 8),
                  child: ListTile(
                    dense: true,
                    onTap: () => _openServiceEditor(service: s),
                    leading: CircleAvatar(backgroundColor: AppColors.categorySoftColor(s.category), child: Icon(Icons.spa_rounded, color: color, size: 18)),
                    title: Text(s.name, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
                    subtitle: Text(s.reminderEnabled ? '${s.category} • Auto-remind ${s.reminderDays}d' : '${s.category} • Reminder OFF', style: const TextStyle(fontSize: 11)),
                    trailing: Text(formatRupee(s.price), style: TextStyle(fontWeight: FontWeight.w900, fontSize: 14, color: color)),
                  ),
                );
              },
            ),
    );
  }
}

// 2. TECHNICIAN CREATION & ACCESS CONTROL (OWNER ONLY)
class StaffAccessScreen extends StatefulWidget {
  final SalonRepository repo;
  const StaffAccessScreen({super.key, required this.repo});

  @override
  State<StaffAccessScreen> createState() => _StaffAccessScreenState();
}

class _StaffAccessScreenState extends State<StaffAccessScreen> {
  List<UserAccount> _staff = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final list = await widget.repo.getStaff();
    if (mounted) {
      setState(() {
        _staff = list;
        _loading = false;
      });
    }
  }

  void _openAddTechnicianDialog() {
    final nameCtrl = TextEditingController();
    final userCtrl = TextEditingController();
    final passCtrl = TextEditingController(text: 'emp123');
    final phoneCtrl = TextEditingController();
    final roleCtrl = TextEditingController(text: 'Hair & Spa Technician');
    bool hideCust = true;
    bool canCreateVisit = false;
    bool canCollectPay = false;
    bool canReqStock = true;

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
                const Text('Create Technician & Set Access', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 18)),
                const SizedBox(height: 10),
                TextField(controller: nameCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Technician Full Name')),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(child: TextField(controller: userCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Login Username'))),
                    const SizedBox(width: 8),
                    Expanded(child: TextField(controller: passCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Password'))),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(child: TextField(controller: phoneCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Phone'))),
                    const SizedBox(width: 8),
                    Expanded(child: TextField(controller: roleCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Designation'))),
                  ],
                ),
                const SizedBox(height: 8),
                SwitchListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Hide Customer Name & Mobile (Recommended)', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800)),
                  value: hideCust,
                  activeColor: AppColors.emerald,
                  onChanged: (v) => setModal(() => hideCust = v),
                ),
                SwitchListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Can Create Walk-In Visits', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                  value: canCreateVisit,
                  onChanged: (v) => setModal(() => canCreateVisit = v),
                ),
                SwitchListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Can Collect Cash / UPI QR Payment', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                  value: canCollectPay,
                  onChanged: (v) => setModal(() => canCollectPay = v),
                ),
                SwitchListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Can Raise Daily Stock Issue to Owner', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                  value: canReqStock,
                  onChanged: (v) => setModal(() => canReqStock = v),
                ),
                const SizedBox(height: 8),
                ElevatedButton(
                  onPressed: () async {
                    if (nameCtrl.text.trim().isEmpty || userCtrl.text.trim().isEmpty) return;
                    await widget.repo.createStaff(
                      name: nameCtrl.text.trim(),
                      username: userCtrl.text.trim(),
                      password: passCtrl.text.trim(),
                      phone: phoneCtrl.text.trim(),
                      designation: roleCtrl.text.trim(),
                      permissions: {
                        'hide_customer_details': hideCust,
                        'can_create_visit': canCreateVisit,
                        'can_collect_payment': canCollectPay,
                        'can_apply_discount': false,
                        'can_view_inventory': true,
                        'can_request_stock': canReqStock,
                        'can_view_own_jobs': true,
                        'can_send_reminders': false,
                      },
                    );
                    if (ctx.mounted) Navigator.pop(ctx);
                    await _load();
                  },
                  child: const Text('Create Technician Account'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    const permLabels = {
      'hide_customer_details': 'Hide Customer Name & Mobile Number',
      'can_create_visit': 'Create Walk-In Visits',
      'can_collect_payment': 'Collect Cash / UPI QR Payments',
      'can_apply_discount': 'Give Bill Discounts',
      'can_view_inventory': 'View Stock Quantity (Cost Hidden)',
      'can_request_stock': 'Raise Daily Stock Issue Alert',
      'can_send_reminders': 'Open WhatsApp Reminders',
    };

    return Scaffold(
      appBar: AppBar(
        title: const Text('Technicians & Access'),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: ElevatedButton.icon(onPressed: _openAddTechnicianDialog, icon: const Icon(Icons.person_add_rounded, size: 18), label: const Text('Create Tech')),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(14),
              children: [
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(color: AppColors.primaryLight, borderRadius: BorderRadius.circular(16)),
                  child: const Row(
                    children: [
                      Icon(Icons.shield_rounded, color: AppColors.primary),
                      SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          'Owner Control: You create Technicians & choose every permission. With Privacy Lock ON, Technicians only see Token # — NO Customer Name or Mobile!',
                          style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.textDark),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                ..._staff.map(
                  (emp) => Card(
                    margin: const EdgeInsets.only(bottom: 12),
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              CircleAvatar(
                                backgroundColor: emp.isActive ? AppColors.emeraldSoft : AppColors.roseSoft,
                                child: Icon(Icons.badge_rounded, color: emp.isActive ? AppColors.emerald : AppColors.rose),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(emp.name, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                                    Text('${emp.designation} • @${emp.username}', style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
                                  ],
                                ),
                              ),
                              Switch(
                                value: emp.isActive,
                                activeColor: AppColors.emerald,
                                onChanged: (val) async {
                                  await widget.repo.updateStaff(emp.id, isActive: val);
                                  await _load();
                                },
                              ),
                            ],
                          ),
                          const Divider(),
                          ...permLabels.entries.map((entry) {
                            final current = emp.permissions[entry.key] ?? (entry.key == 'hide_customer_details');
                            return SwitchListTile(
                              dense: true,
                              contentPadding: EdgeInsets.zero,
                              title: Text(entry.value, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                              value: current,
                              activeColor: entry.key == 'hide_customer_details' ? AppColors.emerald : AppColors.primary,
                              onChanged: (val) async {
                                final updated = Map<String, bool>.from(emp.permissions);
                                updated[entry.key] = val;
                                await widget.repo.updateStaff(emp.id, permissions: updated);
                                await _load();
                              },
                            );
                          }),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
    );
  }
}

// 3. OWNER CUSTOMER DIRECTORY (OWNER ONLY)
class CustomersDirectoryScreen extends StatefulWidget {
  final SalonRepository repo;
  const CustomersDirectoryScreen({super.key, required this.repo});

  @override
  State<CustomersDirectoryScreen> createState() => _CustomersDirectoryScreenState();
}

class _CustomersDirectoryScreenState extends State<CustomersDirectoryScreen> {
  List<CustomerRecord> _customers = [];
  bool _loading = true;
  String _search = '';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final list = await widget.repo.getCustomersDirectory();
    if (mounted) {
      setState(() {
        _customers = list;
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final filtered = _customers
        .where((c) => c.name.toLowerCase().contains(_search.toLowerCase()) || c.phone.contains(_search))
        .toList();
    return Scaffold(
      appBar: AppBar(title: const Text('VIP Customers (Owner Only)')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : Column(
              children: [
                Padding(
                  padding: const EdgeInsets.all(14),
                  child: TextField(
                    onChanged: (v) => setState(() => _search = v),
                    decoration: const InputDecoration(isDense: true, hintText: 'Search name or phone...', prefixIcon: Icon(Icons.search_rounded)),
                  ),
                ),
                Expanded(
                  child: ListView.builder(
                    padding: const EdgeInsets.symmetric(horizontal: 14),
                    itemCount: filtered.length,
                    itemBuilder: (_, i) {
                      final c = filtered[i];
                      return Card(
                        margin: const EdgeInsets.only(bottom: 8),
                        child: ListTile(
                          dense: true,
                          leading: CircleAvatar(
                            backgroundColor: AppColors.accentPinkSoft,
                            child: Text(c.name.isNotEmpty ? c.name[0] : 'C',
                                style: const TextStyle(fontWeight: FontWeight.w900, color: AppColors.accentPink)),
                          ),
                          title: Text(c.name, style: const TextStyle(fontWeight: FontWeight.w800)),
                          subtitle: Text('${c.phone} • ${c.totalVisits} visits • Last: ${c.lastVisitAt != null ? DateFormat('dd MMM').format(c.lastVisitAt!) : 'N/A'}',
                              style: const TextStyle(fontSize: 11)),
                          trailing: Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            crossAxisAlignment: CrossAxisAlignment.end,
                            children: [
                              Text(formatRupee(c.totalSpent), style: const TextStyle(fontWeight: FontWeight.w900, color: AppColors.emerald)),
                              InkWell(
                                onTap: () => SalonRepository.openWhatsAppChat(context, c.phone, 'Hi ${c.name}, greetings from ${widget.repo.salon.name}!'),
                                child: const Text('WhatsApp >', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.whatsapp)),
                              ),
                            ],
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

// 4. SALON & WHATSAPP SETTINGS (OWNER ONLY)
class SalonSettingsScreen extends StatefulWidget {
  final SalonRepository repo;
  const SalonSettingsScreen({super.key, required this.repo});

  @override
  State<SalonSettingsScreen> createState() => _SalonSettingsScreenState();
}

class _SalonSettingsScreenState extends State<SalonSettingsScreen> {
  late final TextEditingController _nameCtrl;
  late final TextEditingController _upiCtrl;
  late final TextEditingController _ownerCtrl;
  late final TextEditingController _phoneCtrl;
  late final TextEditingController _addressCtrl;
  late String _waMode;

  @override
  void initState() {
    super.initState();
    final s = widget.repo.salon;
    _nameCtrl = TextEditingController(text: s.name);
    _upiCtrl = TextEditingController(text: s.upiId);
    _ownerCtrl = TextEditingController(text: s.ownerName);
    _phoneCtrl = TextEditingController(text: s.phone);
    _addressCtrl = TextEditingController(text: s.address);
    _waMode = s.whatsappMode;
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _upiCtrl.dispose();
    _ownerCtrl.dispose();
    _phoneCtrl.dispose();
    _addressCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Salon & UPI QR Settings')),
      body: ListView(
        padding: const EdgeInsets.all(14),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text('UPI & Salon Profile', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 16)),
                  const SizedBox(height: 10),
                  TextField(controller: _nameCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Salon Name')),
                  const SizedBox(height: 8),
                  TextField(controller: _upiCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Merchant UPI ID (Dynamic QR)')),
                  const SizedBox(height: 8),
                  TextField(controller: _ownerCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Owner Name')),
                  const SizedBox(height: 8),
                  TextField(controller: _phoneCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Owner WhatsApp Phone (Receives Stock Alerts)')),
                  const SizedBox(height: 8),
                  TextField(controller: _addressCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Address')),
                  const SizedBox(height: 12),
                  ElevatedButton(
                    onPressed: () async {
                      await widget.repo.updateSalonConfig(
                        name: _nameCtrl.text.trim(),
                        upiId: _upiCtrl.text.trim(),
                        ownerName: _ownerCtrl.text.trim(),
                        phone: _phoneCtrl.text.trim(),
                        address: _addressCtrl.text.trim(),
                        whatsappMode: _waMode,
                      );
                      if (context.mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(content: Text('Salon settings updated!'), backgroundColor: AppColors.emerald),
                        );
                      }
                    },
                    child: const Text('Save Salon Settings'),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('WhatsApp Mode', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 15)),
                  RadioListTile<String>(
                    dense: true,
                    value: 'semi_auto',
                    groupValue: _waMode,
                    onChanged: (v) => setState(() => _waMode = v ?? 'semi_auto'),
                    title: const Text('Semi-Auto WhatsApp (₹0/msg — Active)', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                  ),
                  RadioListTile<String>(
                    dense: true,
                    value: 'meta_cloud_api',
                    groupValue: _waMode,
                    onChanged: (v) => setState(() => _waMode = v ?? 'meta_cloud_api'),
                    title: const Text('Meta Cloud API (Full Auto Upgrade)', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 10),
          Card(
            child: ListTile(
              onTap: () => _openActivationDialog(context),
              leading: CircleAvatar(
                backgroundColor: (widget.repo.trialStatus?.isActivated ?? false) ? AppColors.emeraldSoft : AppColors.amberSoft,
                child: Icon(
                  (widget.repo.trialStatus?.isActivated ?? false) ? Icons.verified_rounded : Icons.key_rounded,
                  color: (widget.repo.trialStatus?.isActivated ?? false) ? AppColors.emerald : AppColors.amber,
                ),
              ),
              title: Text(
                (widget.repo.trialStatus?.isActivated ?? false)
                    ? 'Full Unlimited License Active'
                    : '15-Day Demo (${widget.repo.trialStatus?.daysLeft ?? 15} days left)',
                style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14),
              ),
              subtitle: const Text('Tap to enter Activation Key or extend demo', style: TextStyle(fontSize: 11)),
              trailing: const Icon(Icons.chevron_right_rounded),
            ),
          ),
          const SizedBox(height: 10),
          Card(
            child: ListTile(
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => AppUpdateScreen(repo: widget.repo)),
              ),
              leading: const CircleAvatar(
                backgroundColor: AppColors.skySoft,
                child: Icon(Icons.system_update_rounded, color: AppColors.sky),
              ),
              title: const Text('App Updates & Auto-Backup', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
              subtitle: const Text('Check GitHub repository for latest features & zero-data-loss upgrade', style: TextStyle(fontSize: 11)),
              trailing: const Icon(Icons.chevron_right_rounded),
            ),
          ),
          const SizedBox(height: 10),
          Card(
            color: AppColors.roseSoft.withOpacity(0.5),
            child: ListTile(
              onTap: () => _confirmClearDummyData(context),
              leading: const CircleAvatar(
                backgroundColor: AppColors.roseSoft,
                child: Icon(Icons.cleaning_services_rounded, color: AppColors.rose),
              ),
              title: const Text('Remove Dummy Data (Start Fresh)',
                  style: TextStyle(fontWeight: FontWeight.w800, fontSize: 14, color: AppColors.rose)),
              subtitle: const Text('Deletes all sample bills, customers, reminders & logs so you start 100% clean',
                  style: TextStyle(fontSize: 11)),
              trailing: const Icon(Icons.chevron_right_rounded, color: AppColors.rose),
            ),
          ),
          const SizedBox(height: 10),
          OutlinedButton.icon(
            onPressed: () async {
              await widget.repo.resetDemoData();
              if (context.mounted) {
                ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Demo sample data restored!')));
              }
            },
            icon: const Icon(Icons.refresh_rounded),
            label: const Text('Restore Sample Demo Data'),
          ),
        ],
      ),
    );
  }

  void _confirmClearDummyData(BuildContext context) {
    bool wipeStaffAndStock = false;
    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlg) => AlertDialog(
          backgroundColor: Colors.white,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
          title: const Text('Remove All Dummy Data?', style: TextStyle(fontWeight: FontWeight.w900)),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text(
                'This clears all sample Visits, Bills, Customers, Pre-Bookings, Reminders, Offers, and Stock Logs so your salon starts fresh.',
                style: TextStyle(fontSize: 12),
              ),
              const SizedBox(height: 10),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                title: const Text('Also remove sample Technicians & set Stock Qty to 0', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                value: wipeStaffAndStock,
                onChanged: (v) => setDlg(() => wipeStaffAndStock = v ?? false),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.rose),
              onPressed: () async {
                await widget.repo.clearDummyData(clearCatalogAndStaff: wipeStaffAndStock);
                if (ctx.mounted) Navigator.pop(ctx);
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('All dummy data removed! Salon ready for real billing.'), backgroundColor: AppColors.emerald),
                  );
                }
              },
              child: const Text('Clear Dummy Data'),
            ),
          ],
        ),
      ),
    );
  }

  void _openActivationDialog(BuildContext context) {
    final keyCtrl = TextEditingController();
    String? err;
    showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlg) => AlertDialog(
          backgroundColor: Colors.white,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
          title: const Text('License / Activation Key', style: TextStyle(fontWeight: FontWeight.w900)),
          content: TextField(
            controller: keyCtrl,
            textCapitalization: TextCapitalization.characters,
            decoration: InputDecoration(
              labelText: 'Activation Key',
              hintText: 'Enter key',
              prefixIcon: const Icon(Icons.key_rounded, color: AppColors.primary),
              errorText: err,
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              onPressed: () async {
                final res = await TrialService.activateWithKey(keyCtrl.text);
                if (res == KeyActivationType.invalid) {
                  setDlg(() => err = 'Invalid activation key');
                  return;
                }
                if (!ctx.mounted) return;
                Navigator.pop(ctx);
                await widget.repo.refreshTrialStatus();
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: Text(res == KeyActivationType.lifetime ? 'Full License Activated!' : 'Demo Extended!'),
                      backgroundColor: AppColors.emerald,
                    ),
                  );
                }
              },
              child: const Text('Activate'),
            ),
          ],
        ),
      ),
    );
  }
}
