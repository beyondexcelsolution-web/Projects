import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../../data/db/app_database.dart';
import '../../data/models/app_user.dart';
import '../../state/app_session.dart';

/// Allows Admin to add staff/employees as app users & configure granular permissions.
class UserManagementScreen extends StatefulWidget {
  const UserManagementScreen({super.key, required this.session});

  final AppSession session;

  @override
  State<UserManagementScreen> createState() => _UserManagementScreenState();
}

class _UserManagementScreenState extends State<UserManagementScreen> {
  final _db = AppDatabase.instance;
  List<AppUser> _users = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _loadUsers();
  }

  Future<void> _loadUsers() async {
    setState(() => _loading = true);
    final users = await _db.getAllUsers();
    if (mounted) {
      setState(() {
        _users = users;
        _loading = false;
      });
    }
  }

  Future<void> _openUserDialog({AppUser? existing}) async {
    final saved = await showDialog<bool>(
      context: context,
      builder: (_) => _UserEditorDialog(
        existing: existing,
        performedBy: widget.session.currentUser?.username ?? 'admin',
      ),
    );
    if (saved == true) {
      await _loadUsers();
      await widget.session.refresh();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('User Access Control')),
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: AppTheme.primaryNavy,
        foregroundColor: Colors.white,
        icon: const Icon(Icons.person_add_outlined),
        label: const Text('Add App User'),
        onPressed: () => _openUserDialog(),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView.separated(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 90),
              itemCount: _users.length,
              separatorBuilder: (_, __) => const SizedBox(height: 10),
              itemBuilder: (_, idx) {
                final u = _users[idx];
                final perms = <String>[
                  if (u.canEntryNew) 'Entry',
                  if (u.canUpdateEmployee) 'Update',
                  if (u.canDownloadBiodata) 'Bio-Data PDF',
                  if (u.canViewReports) 'Reports',
                  if (u.canUpdateLeft) 'Left/F&F',
                  if (u.canAdminSettings) 'Settings',
                  if (u.canBackupRestore) 'Backup',
                  if (u.canManageUsers) 'Users',
                  if (u.canApproveEmployees) 'Approvals',
                  if (u.canManageClients) 'Clients/Sites',
                ];

                return Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            CircleAvatar(
                              backgroundColor: u.isAdmin
                                  ? const Color(0xFFDBEAFE)
                                  : AppTheme.surfaceTint,
                              child: Icon(
                                u.isAdmin
                                    ? Icons.admin_panel_settings
                                    : Icons.person_outline,
                                color: AppTheme.primaryNavy,
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    u.fullName,
                                    style: const TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                  Text(
                                    '@${u.username} • ${u.designation.isEmpty ? u.role.toUpperCase() : u.designation}',
                                    style: const TextStyle(
                                      fontSize: 12.5,
                                      color: AppTheme.textSecondary,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            Container(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 8, vertical: 3),
                              decoration: BoxDecoration(
                                color: u.isActive
                                    ? AppTheme.successBg
                                    : AppTheme.dangerBg,
                                borderRadius: BorderRadius.circular(8),
                              ),
                              child: Text(
                                u.isActive
                                    ? u.role.toUpperCase()
                                    : 'INACTIVE',
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w700,
                                  color: u.isActive
                                      ? AppTheme.successGreen
                                      : AppTheme.dangerRed,
                                ),
                              ),
                            ),
                            IconButton(
                              tooltip: 'Edit Access',
                              icon: const Icon(Icons.edit_outlined,
                                  color: AppTheme.primaryNavy),
                              onPressed: () => _openUserDialog(existing: u),
                            ),
                          ],
                        ),
                        const SizedBox(height: 10),
                        Wrap(
                          spacing: 6,
                          runSpacing: 6,
                          children: perms
                              .map((p) => Container(
                                    padding: const EdgeInsets.symmetric(
                                        horizontal: 8, vertical: 3),
                                    decoration: BoxDecoration(
                                      color: AppTheme.surfaceTint,
                                      borderRadius: BorderRadius.circular(6),
                                      border: Border.all(
                                          color: AppTheme.borderSlate),
                                    ),
                                    child: Text(
                                      p,
                                      style: const TextStyle(
                                        fontSize: 11,
                                        fontWeight: FontWeight.w600,
                                        color: AppTheme.primaryNavy,
                                      ),
                                    ),
                                  ))
                              .toList(),
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
    );
  }
}

class _UserEditorDialog extends StatefulWidget {
  const _UserEditorDialog({
    this.existing,
    required this.performedBy,
  });

  final AppUser? existing;
  final String performedBy;

  @override
  State<_UserEditorDialog> createState() => _UserEditorDialogState();
}

class _UserEditorDialogState extends State<_UserEditorDialog> {
  final _formKey = GlobalKey<FormState>();
  final _usernameCtrl = TextEditingController();
  final _fullNameCtrl = TextEditingController();
  final _mobileCtrl = TextEditingController();
  final _designationCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();

  String _role = 'user';
  bool _isActive = true;
  bool _canEntryNew = true;
  bool _canUpdateEmployee = false;
  bool _canDownloadBiodata = false;
  bool _canViewReports = false;
  bool _canUpdateLeft = false;
  bool _canAdminSettings = false;
  bool _canBackupRestore = false;
  bool _canManageUsers = false;
  bool _canApproveEmployees = false;
  bool _canManageClients = false;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    if (e != null) {
      _usernameCtrl.text = e.username;
      _fullNameCtrl.text = e.fullName;
      _mobileCtrl.text = e.mobile;
      _designationCtrl.text = e.designation;
      _role = e.role;
      _isActive = e.isActive;
      _canEntryNew = e.canEntryNew;
      _canUpdateEmployee = e.canUpdateEmployee;
      _canDownloadBiodata = e.canDownloadBiodata;
      _canViewReports = e.canViewReports;
      _canUpdateLeft = e.canUpdateLeft;
      _canAdminSettings = e.canAdminSettings;
      _canBackupRestore = e.canBackupRestore;
      _canManageUsers = e.canManageUsers;
      _canApproveEmployees = e.canApproveEmployees;
      _canManageClients = e.canManageClients;
    }
  }

  void _applyRolePreset(String role) {
    final isAdmin = role == 'admin';
    setState(() {
      _role = role;
      _canEntryNew = true;
      _canUpdateEmployee = isAdmin;
      _canDownloadBiodata = isAdmin;
      _canViewReports = isAdmin;
      _canUpdateLeft = isAdmin;
      _canAdminSettings = isAdmin;
      _canBackupRestore = isAdmin;
      _canManageUsers = isAdmin;
      _canApproveEmployees = isAdmin;
      _canManageClients = isAdmin;
    });
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final db = AppDatabase.instance;
      if (widget.existing == null) {
        await db.createUser(
          username: _usernameCtrl.text,
          fullName: _fullNameCtrl.text,
          password: _passwordCtrl.text,
          role: _role,
          mobile: _mobileCtrl.text,
          designation: _designationCtrl.text,
          canEntryNew: _canEntryNew,
          canUpdateEmployee: _canUpdateEmployee,
          canDownloadBiodata: _canDownloadBiodata,
          canViewReports: _canViewReports,
          canUpdateLeft: _canUpdateLeft,
          canAdminSettings: _canAdminSettings,
          canBackupRestore: _canBackupRestore,
          canManageUsers: _canManageUsers,
          canApproveEmployees: _canApproveEmployees,
          canManageClients: _canManageClients,
          performedBy: widget.performedBy,
        );
      } else {
        final updated = widget.existing!.copyWith(
          fullName: _fullNameCtrl.text.trim(),
          mobile: _mobileCtrl.text.trim(),
          designation: _designationCtrl.text.trim(),
          role: _role,
          isActive: _isActive,
          canEntryNew: _role == 'admin' ? true : _canEntryNew,
          canUpdateEmployee: _role == 'admin' ? true : _canUpdateEmployee,
          canDownloadBiodata: _role == 'admin' ? true : _canDownloadBiodata,
          canViewReports: _role == 'admin' ? true : _canViewReports,
          canUpdateLeft: _role == 'admin' ? true : _canUpdateLeft,
          canAdminSettings: _role == 'admin' ? true : _canAdminSettings,
          canBackupRestore: _role == 'admin' ? true : _canBackupRestore,
          canManageUsers: _role == 'admin' ? true : _canManageUsers,
          canApproveEmployees: _role == 'admin' ? true : _canApproveEmployees,
          canManageClients: _role == 'admin' ? true : _canManageClients,
        );
        await db.updateUser(
          updated,
          newPassword: _passwordCtrl.text.trim().isEmpty
              ? null
              : _passwordCtrl.text.trim(),
          performedBy: widget.performedBy,
        );
      }
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Error saving user: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  void dispose() {
    _usernameCtrl.dispose();
    _fullNameCtrl.dispose();
    _mobileCtrl.dispose();
    _designationCtrl.dispose();
    _passwordCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final isNew = widget.existing == null;

    return AlertDialog(
      title: Text(isNew ? 'Create App User' : 'Edit User Access'),
      content: SingleChildScrollView(
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              TextFormField(
                controller: _usernameCtrl,
                enabled: isNew,
                decoration: const InputDecoration(labelText: 'Username *'),
                validator: (v) =>
                    (v == null || v.trim().isEmpty) ? 'Required' : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _fullNameCtrl,
                decoration: const InputDecoration(labelText: 'Full Name *'),
                validator: (v) =>
                    (v == null || v.trim().isEmpty) ? 'Required' : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _designationCtrl,
                decoration: const InputDecoration(labelText: 'Designation'),
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _mobileCtrl,
                keyboardType: TextInputType.phone,
                decoration: const InputDecoration(labelText: 'Mobile Number'),
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _passwordCtrl,
                obscureText: true,
                decoration: InputDecoration(
                  labelText:
                      isNew ? 'Password *' : 'New Password (leave blank to keep)',
                ),
                validator: isNew
                    ? (v) => (v == null || v.length < 4)
                        ? 'Min 4 characters'
                        : null
                    : null,
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                value: _role,
                decoration: const InputDecoration(labelText: 'Role Preset'),
                items: const [
                  DropdownMenuItem(value: 'user', child: Text('User (Staff)')),
                  DropdownMenuItem(
                      value: 'admin', child: Text('Admin (Full Control)')),
                ],
                onChanged: (v) {
                  if (v != null) _applyRolePreset(v);
                },
              ),
              if (!isNew)
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Account Active',
                      style: TextStyle(fontSize: 13.5)),
                  value: _isActive,
                  onChanged: (v) => setState(() => _isActive = v),
                ),
              if (_role != 'admin') ...[
                const Divider(height: 20),
                const Text(
                  'Module Permissions',
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 13,
                    color: AppTheme.primaryNavy,
                  ),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Entry New Employee'),
                  value: _canEntryNew,
                  onChanged: (v) => setState(() => _canEntryNew = v ?? false),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Update / Edit Employee'),
                  value: _canUpdateEmployee,
                  onChanged: (v) =>
                      setState(() => _canUpdateEmployee = v ?? false),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Download Bio-Data PDF'),
                  value: _canDownloadBiodata,
                  onChanged: (v) =>
                      setState(() => _canDownloadBiodata = v ?? false),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Reports (ID Card / F&F)'),
                  value: _canViewReports,
                  onChanged: (v) =>
                      setState(() => _canViewReports = v ?? false),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Update Left Employee'),
                  value: _canUpdateLeft,
                  onChanged: (v) =>
                      setState(() => _canUpdateLeft = v ?? false),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Backup & Restore'),
                  value: _canBackupRestore,
                  onChanged: (v) =>
                      setState(() => _canBackupRestore = v ?? false),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Employee Approvals'),
                  value: _canApproveEmployees,
                  onChanged: (v) =>
                      setState(() => _canApproveEmployees = v ?? false),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Add / Edit Client & Site'),
                  value: _canManageClients,
                  onChanged: (v) =>
                      setState(() => _canManageClients = v ?? false),
                ),
              ],
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _saving ? null : () => Navigator.pop(context, false),
          child: const Text('Cancel'),
        ),
        ElevatedButton(
          onPressed: _saving ? null : _save,
          child: Text(_saving ? 'Saving...' : 'Save User'),
        ),
      ],
    );
  }
}
