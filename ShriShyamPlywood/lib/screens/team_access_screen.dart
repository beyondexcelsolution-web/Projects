import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:share_plus/share_plus.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../services/firebase_sync_service.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';

class TeamAccessScreen extends StatelessWidget {
  const TeamAccessScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    if (!provider.isAdmin) {
      return Scaffold(
        appBar: AppBar(title: const Text('Team & Access Control')),
        body: const PermissionDeniedView(moduleName: 'Team & Access Control'),
      );
    }

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Team & Access QR'),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 10),
            child: FilledButton.icon(
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const EmployeeEditorScreen()),
              ),
              icon: const Icon(Icons.person_add_rounded, size: 18),
              label: const Text('Add Staff'),
            ),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
        children: [
          // Firebase Live Sync & Godown ID Banner
          ClickableCard(
            color: AppColors.emeraldSoft,
            borderColor: AppColors.emerald.withOpacity(0.35),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(
                      provider.isCloudConnected
                          ? Icons.cloud_done_rounded
                          : Icons.cloud_off_rounded,
                      color: AppColors.emerald,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Firebase Live Sync • Godown ID: ${provider.syncGodownId}',
                        style: const TextStyle(
                          fontWeight: FontWeight.w800,
                          fontSize: 13.5,
                          color: AppColors.emerald,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  provider.lastSyncedAt != null
                      ? 'Last synced: ${AppFormatters.dateTime(provider.lastSyncedAt!)}\nTap "Access QR" on any staff card so they can scan & join with only their allowed screens.'
                      : 'Tap "Sync Now" to push latest staff IDs & data to Firebase.',
                  style: const TextStyle(
                      fontSize: 12, color: AppColors.textPrimary, height: 1.35),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(
                            backgroundColor: AppColors.emerald),
                        onPressed: () async {
                          await provider.syncNow();
                          if (context.mounted) {
                            showAppSnack(
                              context,
                              provider.lastSyncError == null
                                  ? 'Synced to Firebase!'
                                  : 'Sync issue: ${provider.lastSyncError}',
                              isError: provider.lastSyncError != null,
                            );
                          }
                        },
                        icon: const Icon(Icons.sync_rounded, size: 18),
                        label: const Text('Sync Now'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    OutlinedButton.icon(
                      onPressed: () =>
                          _showEditGodownIdDialog(context, provider),
                      icon: const Icon(Icons.edit_outlined, size: 18),
                      label: const Text('Godown ID'),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          ...provider.users.map((user) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: ClickableCard(
                  onTap: () => Navigator.push(
                    context,
                    MaterialPageRoute(
                      builder: (_) => EmployeeEditorScreen(existing: user),
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          CircleAvatar(
                            backgroundColor: user.isAdmin
                                ? AppColors.primary
                                : AppColors.emerald,
                            child: Icon(
                              user.isAdmin
                                  ? Icons.admin_panel_settings_rounded
                                  : Icons.person_rounded,
                              color: Colors.white,
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  user.name,
                                  style: const TextStyle(
                                      fontWeight: FontWeight.w700,
                                      fontSize: 15),
                                ),
                                Text(
                                  'ID: ${user.effectiveStaffId} • ${user.designation} • PIN: ${user.pin}',
                                  style: const TextStyle(
                                      fontSize: 12,
                                      color: AppColors.textSecondary),
                                ),
                              ],
                            ),
                          ),
                          StatusBadge(
                            label: user.isAdmin
                                ? 'ADMIN'
                                : user.isActive
                                    ? 'ACTIVE'
                                    : 'DISABLED',
                            color: user.isAdmin
                                ? AppColors.primary
                                : user.isActive
                                    ? AppColors.emerald
                                    : AppColors.red,
                            bgColor: user.isAdmin
                                ? AppColors.primarySoft
                                : user.isActive
                                    ? AppColors.emeraldSoft
                                    : AppColors.redSoft,
                          ),
                        ],
                      ),
                      if (!user.isAdmin) ...[
                        const SizedBox(height: 10),
                        Wrap(
                          spacing: 6,
                          runSpacing: 6,
                          children: AppModule.values.map((m) {
                            final p = user.permissionFor(m);
                            if (!p.view) return const SizedBox.shrink();
                            final letters = [
                              if (p.view) 'V',
                              if (p.create) 'C',
                              if (p.edit) 'E',
                              if (p.delete) 'D',
                            ].join('/');
                            return Container(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 8, vertical: 3),
                              decoration: BoxDecoration(
                                color: AppColors.surfaceAlt,
                                borderRadius: BorderRadius.circular(8),
                              ),
                              child: Text(
                                '${m.label.split(' ').first}: $letters',
                                style: const TextStyle(
                                    fontSize: 11, fontWeight: FontWeight.w600),
                              ),
                            );
                          }).toList(),
                        ),
                        const SizedBox(height: 10),
                        Row(
                          children: [
                            Expanded(
                              child: OutlinedButton.icon(
                                onPressed: () => showStaffAccessQrSheet(
                                    context, provider, user),
                                icon: const Icon(Icons.qr_code_2_rounded,
                                    size: 18),
                                label: const Text('Show Access QR'),
                              ),
                            ),
                            const SizedBox(width: 8),
                            OutlinedButton.icon(
                              onPressed: () => Navigator.push(
                                context,
                                MaterialPageRoute(
                                  builder: (_) =>
                                      EmployeeEditorScreen(existing: user),
                                ),
                              ),
                              icon: const Icon(Icons.edit_outlined, size: 18),
                              label: const Text('Permissions'),
                            ),
                          ],
                        ),
                      ],
                    ],
                  ),
                ),
              )),
        ],
      ),
    );
  }

  void _showEditGodownIdDialog(BuildContext context, AppProvider provider) {
    final ctrl = TextEditingController(text: provider.syncGodownId);
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.surface,
        title: const Text('Set Godown Sync ID'),
        content: TextField(
          controller: ctrl,
          decoration: const InputDecoration(
            labelText: 'Godown ID',
            hintText: 'e.g. SHYAM-01',
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () async {
              final next = ctrl.text.trim();
              if (next.isEmpty) return;
              Navigator.pop(ctx);
              await provider.updateGodownSyncId(next);
              if (context.mounted) {
                showAppSnack(context, 'Godown Sync ID updated to $next');
              }
            },
            child: const Text('Save & Sync'),
          ),
        ],
      ),
    );
  }
}

void showStaffAccessQrSheet(
  BuildContext context,
  AppProvider provider,
  AppUser user,
) {
  final payload = StaffJoinPayload(
    godownId: provider.syncGodownId,
    staffId: user.effectiveStaffId,
    pin: user.pin,
  );
  final allowedModules = AppModule.values
      .where((m) => user.permissionFor(m).view)
      .map((m) => m.label.split(' ').first)
      .join(', ');

  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppColors.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
    ),
    builder: (ctx) => Padding(
      padding: const EdgeInsets.all(22),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            '${user.name} • Access QR',
            style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: 4),
          const Text(
            'Scan on Employee phone to grant ONLY their allowed screens',
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 16),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: AppColors.border, width: 1.5),
            ),
            child: QrImageView(
              data: payload.toQrJson(),
              size: 200,
              backgroundColor: Colors.white,
            ),
          ),
          const SizedBox(height: 14),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: AppColors.surfaceAlt,
              borderRadius: BorderRadius.circular(12),
            ),
            child: Column(
              children: [
                Text(
                  'Godown ID: ${payload.godownId}  |  Staff ID: ${payload.staffId}  |  PIN: ${payload.pin}',
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                      fontWeight: FontWeight.w700, fontSize: 12.5),
                ),
                const SizedBox(height: 4),
                Text(
                  'Allowed Screens: ${allowedModules.isEmpty ? 'None' : allowedModules}',
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                      fontSize: 11.5, color: AppColors.textSecondary),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () {
                    Share.share(
                      'Shri Shyam Ply - Staff Access\n'
                      'Name: ${user.name}\n'
                      'Godown ID: ${payload.godownId}\n'
                      'Staff ID: ${payload.staffId}\n'
                      'PIN: ${payload.pin}',
                      subject: 'Staff Access Credentials',
                    );
                  },
                  icon: const Icon(Icons.share_rounded, size: 18),
                  label: const Text('Share ID & PIN'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: ElevatedButton(
                  onPressed: () => Navigator.pop(ctx),
                  child: const Text('Done'),
                ),
              ),
            ],
          ),
        ],
      ),
    ),
  );
}

class EmployeeEditorScreen extends StatefulWidget {
  final AppUser? existing;
  const EmployeeEditorScreen({super.key, this.existing});

  @override
  State<EmployeeEditorScreen> createState() => _EmployeeEditorScreenState();
}

class _EmployeeEditorScreenState extends State<EmployeeEditorScreen> {
  final _formKey = GlobalKey<FormState>();
  late TextEditingController _staffIdCtrl;
  late TextEditingController _nameCtrl;
  late TextEditingController _phoneCtrl;
  late TextEditingController _desigCtrl;
  late TextEditingController _pinCtrl;
  late bool _isActive;
  late bool _canViewProfit;
  late Map<String, ModulePermission> _perms;

  bool get isAdminUser => widget.existing?.isAdmin ?? false;

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    final provider = context.read<AppProvider>();
    final nextEmpNum = provider.users.length;
    _staffIdCtrl = TextEditingController(
      text: e?.effectiveStaffId ?? 'EMP-${nextEmpNum.toString().padLeft(2, '0')}',
    );
    _nameCtrl = TextEditingController(text: e?.name ?? '');
    _phoneCtrl = TextEditingController(text: e?.phone ?? '');
    _desigCtrl = TextEditingController(text: e?.designation ?? 'Godown Staff');
    _pinCtrl = TextEditingController(text: e?.pin ?? '3333');
    _isActive = e?.isActive ?? true;
    _canViewProfit = e?.canViewCostAndProfit ?? false;
    _perms = {
      for (final m in AppModule.values)
        m.key: e?.permissionFor(m) ?? const ModulePermission(view: true),
    };
  }

  @override
  void dispose() {
    _staffIdCtrl.dispose();
    _nameCtrl.dispose();
    _phoneCtrl.dispose();
    _desigCtrl.dispose();
    _pinCtrl.dispose();
    super.dispose();
  }

  void _applyPreset(String preset) {
    setState(() {
      if (preset == 'manager') {
        for (final m in AppModule.values) {
          _perms[m.key] = ModulePermission(
            view: m != AppModule.backup,
            create: m != AppModule.backup && m != AppModule.reports,
            edit: m != AppModule.backup && m != AppModule.reports,
            delete: false,
          );
        }
      } else if (preset == 'dispatch') {
        for (final m in AppModule.values) {
          final isBasic = m == AppModule.dashboard ||
              m == AppModule.inventory ||
              m == AppModule.stock ||
              m == AppModule.sales;
          _perms[m.key] = ModulePermission(
            view: isBasic,
            create: m == AppModule.stock || m == AppModule.sales,
            edit: false,
            delete: false,
          );
        }
      } else {
        for (final m in AppModule.values) {
          _perms[m.key] = ModulePermission(
            view: m != AppModule.backup,
            create: false,
            edit: false,
            delete: false,
          );
        }
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.read<AppProvider>();

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: Text(widget.existing == null
            ? 'Add Employee'
            : isAdminUser
                ? 'Edit Admin Profile'
                : 'Edit Employee & Access'),
        actions: [
          if (widget.existing != null && !isAdminUser)
            IconButton(
              icon: const Icon(Icons.delete_outline_rounded,
                  color: AppColors.red),
              onPressed: () async {
                final ok = await showConfirmDialog(
                  context,
                  title: 'Remove Employee',
                  message:
                      'Remove "${widget.existing!.name}"? They will no longer be able to log in or sync.',
                  confirmLabel: 'Remove',
                  isDestructive: true,
                );
                if (ok && context.mounted) {
                  await provider.deleteUser(widget.existing!.id!);
                  if (context.mounted) Navigator.pop(context);
                }
              },
            ),
        ],
      ),
      body: Form(
        key: _formKey,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 30),
          children: [
            ClickableCard(
              child: Column(
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _staffIdCtrl,
                          decoration: InputDecoration(
                            labelText: isAdminUser ? 'Admin ID *' : 'Staff ID *',
                          ),
                          validator: (v) =>
                              v == null || v.trim().isEmpty ? 'Required' : null,
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: TextFormField(
                          controller: _pinCtrl,
                          keyboardType: isAdminUser
                              ? TextInputType.text
                              : TextInputType.number,
                          maxLength: isAdminUser ? 32 : 6,
                          decoration: InputDecoration(
                            labelText: isAdminUser
                                ? 'Admin Password *'
                                : 'Login PIN *',
                            counterText: '',
                          ),
                          validator: (v) => (v == null || v.trim().length < 4)
                              ? 'Min 4 characters'
                              : null,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: _nameCtrl,
                    decoration: const InputDecoration(labelText: 'Full Name *'),
                    validator: (v) =>
                        v == null || v.trim().isEmpty ? 'Required' : null,
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _desigCtrl,
                          decoration:
                              const InputDecoration(labelText: 'Designation'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: TextFormField(
                          controller: _phoneCtrl,
                          keyboardType: TextInputType.phone,
                          decoration:
                              const InputDecoration(labelText: 'Phone Number'),
                        ),
                      ),
                    ],
                  ),
                  if (!isAdminUser) ...[
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Account Active'),
                      value: _isActive,
                      activeColor: AppColors.emerald,
                      onChanged: (v) => setState(() => _isActive = v),
                    ),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Can View P Rate & Profit Margin'),
                      subtitle: const Text(
                          'Hide purchase rate & profit from regular staff'),
                      value: _canViewProfit,
                      activeColor: AppColors.primary,
                      onChanged: (v) => setState(() => _canViewProfit = v),
                    ),
                  ],
                ],
              ),
            ),
            if (!isAdminUser) ...[
              const SizedBox(height: 14),
              const Text(
                'Quick Role Presets',
                style: TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                children: [
                  ActionChip(
                    label: const Text('Godown Manager'),
                    onPressed: () => _applyPreset('manager'),
                  ),
                  ActionChip(
                    label: const Text('Dispatch / Billing'),
                    onPressed: () => _applyPreset('dispatch'),
                  ),
                  ActionChip(
                    label: const Text('View Only'),
                    onPressed: () => _applyPreset('viewer'),
                  ),
                ],
              ),
              const SizedBox(height: 14),
              const Text(
                'Module Permissions (View / Create / Edit / Delete)',
                style: TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
              ),
              const SizedBox(height: 8),
              ...AppModule.values.map((m) {
                final perm = _perms[m.key]!;
                return Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: ClickableCard(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(m.label,
                            style: const TextStyle(
                                fontWeight: FontWeight.w700, fontSize: 13.5)),
                        const SizedBox(height: 6),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            _permCheck('View', perm.view, (v) {
                              setState(() {
                                _perms[m.key] = v
                                    ? perm.copyWith(view: true)
                                    : const ModulePermission(
                                        view: false,
                                        create: false,
                                        edit: false,
                                        delete: false,
                                      );
                              });
                            }),
                            _permCheck('Create', perm.create, (v) {
                              setState(() => _perms[m.key] = perm.copyWith(
                                  create: v, view: v ? true : perm.view));
                            }),
                            _permCheck('Edit', perm.edit, (v) {
                              setState(() => _perms[m.key] = perm.copyWith(
                                  edit: v, view: v ? true : perm.view));
                            }),
                            _permCheck('Delete', perm.delete, (v) {
                              setState(() => _perms[m.key] = perm.copyWith(
                                  delete: v, view: v ? true : perm.view));
                            }),
                          ],
                        ),
                      ],
                    ),
                  ),
                );
              }),
            ],
            const SizedBox(height: 16),
            ElevatedButton(
              onPressed: () async {
                if (!_formKey.currentState!.validate()) return;
                final user = AppUser(
                  id: widget.existing?.id,
                  staffId: _staffIdCtrl.text.trim(),
                  name: _nameCtrl.text.trim(),
                  phone: _phoneCtrl.text.trim(),
                  role: isAdminUser ? 'admin' : 'employee',
                  designation: _desigCtrl.text.trim(),
                  pin: _pinCtrl.text.trim(),
                  isActive: _isActive,
                  canViewCostAndProfit: isAdminUser ? true : _canViewProfit,
                  permissions: _perms,
                  createdAt: widget.existing?.createdAt ?? DateTime.now(),
                );
                await provider.saveUser(user);
                if (context.mounted) {
                  Navigator.pop(context);
                  showAppSnack(
                      context, 'Staff ID & permissions saved & synced!');
                }
              },
              child: const Text('Save & Sync Permissions'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _permCheck(String label, bool val, ValueChanged<bool> onChanged) {
    return InkWell(
      onTap: () => onChanged(!val),
      borderRadius: BorderRadius.circular(8),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Checkbox(
            value: val,
            onChanged: (v) => onChanged(v ?? false),
            visualDensity: VisualDensity.compact,
            activeColor: AppColors.primary,
          ),
          Text(label, style: const TextStyle(fontSize: 12.5)),
        ],
      ),
    );
  }
}
