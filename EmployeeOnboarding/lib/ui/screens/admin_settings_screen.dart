import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../../core/theme/app_theme.dart';
import '../../data/db/app_database.dart';
import '../../data/models/company_profile.dart';
import '../../data/models/company_settings.dart';
import '../../data/models/master_option.dart';
import '../../services/attachment_service.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';
import 'client_site_screen.dart';

/// Admin Portal #5 & #6:
/// - Shared Employee ID Format (same prefix & format across all companies)
/// - Multi-Company Profiles (Add +) with per-company Logo, Branches (Add +) & Banks (Add +)
/// - Master Field Entries + Client & Site shortcut
class AdminSettingsScreen extends StatefulWidget {
  const AdminSettingsScreen({super.key, required this.session});

  final AppSession session;

  @override
  State<AdminSettingsScreen> createState() => _AdminSettingsScreenState();
}

class _AdminSettingsScreenState extends State<AdminSettingsScreen> {
  final _db = AppDatabase.instance;
  final _prefixCtrl = TextEditingController();
  final _newOptionCtrl = TextEditingController();

  List<CompanyProfile> _companies = [];
  String _selectedCategory = MasterCategories.designation;
  List<MasterOption> _options = [];
  bool _savingPrefix = false;

  @override
  void initState() {
    super.initState();
    _loadAll();
  }

  Future<void> _loadAll() async {
    final s = await _db.getCompanySettings();
    final companies = await _db.getAllCompanyProfiles(activeOnly: false);
    final opts =
        await _db.getMasterOptions(_selectedCategory, activeOnly: false);
    if (!mounted) return;
    setState(() {
      _prefixCtrl.text = s.idPrefix;
      _companies = companies;
      _options = opts;
    });
  }

  Future<void> _saveSharedIdPrefix() async {
    final prefix = _prefixCtrl.text.trim().toUpperCase();
    if (prefix.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Employee ID Prefix cannot be empty.'),
          backgroundColor: AppTheme.dangerRed,
        ),
      );
      return;
    }
    setState(() => _savingPrefix = true);
    try {
      final current = await _db.getCompanySettings();
      await _db.updateCompanySettings(
        current.copyWith(idPrefix: prefix),
        performedBy: widget.session.currentUser?.username ?? 'admin',
      );
      await widget.session.refresh();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Shared Employee ID format updated for all companies.'),
            backgroundColor: AppTheme.successGreen,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _savingPrefix = false);
    }
  }

  Future<void> _openCompanyEditor({CompanyProfile? existing}) async {
    final saved = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => _CompanyProfileEditorScreen(
          existing: existing,
          performedBy: widget.session.currentUser?.username ?? 'admin',
        ),
      ),
    );
    if (saved == true) {
      await _loadAll();
      await widget.session.refresh();
    }
  }

  Future<void> _addMasterOption() async {
    final label = _newOptionCtrl.text.trim();
    if (label.isEmpty) return;
    await _db.addMasterOption(
      _selectedCategory,
      label,
      performedBy: widget.session.currentUser?.username ?? 'admin',
    );
    _newOptionCtrl.clear();
    await _loadAll();
  }

  @override
  void dispose() {
    _prefixCtrl.dispose();
    _newOptionCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final previewSample = CompanySettings(
      idPrefix: _prefixCtrl.text.trim().isEmpty ? 'PG' : _prefixCtrl.text,
    ).formatEmployeeId(1);

    return Scaffold(
      appBar: AppBar(title: const Text('Admin Settings')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          children: [
            // 1. Shared Employee ID Format (Same across all companies)
            SectionCard(
              title: 'Shared Employee ID Format',
              subtitle:
                  'Same ID Prefix & format applies across all company profiles',
              icon: Icons.tag_rounded,
              child: Column(
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _prefixCtrl,
                          textCapitalization: TextCapitalization.characters,
                          onChanged: (_) => setState(() {}),
                          decoration: const InputDecoration(
                            labelText: 'ID Prefix (Default: PG) *',
                          ),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: InputDecorator(
                          decoration: const InputDecoration(
                            labelText: 'ID Format Preview',
                          ),
                          child: Text(
                            previewSample,
                            style: const TextStyle(
                              fontWeight: FontWeight.w800,
                              color: AppTheme.primaryNavy,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  SizedBox(
                    width: double.infinity,
                    child: ElevatedButton.icon(
                      onPressed: _savingPrefix ? null : _saveSharedIdPrefix,
                      icon: const Icon(Icons.save_outlined, size: 18),
                      label: Text(_savingPrefix
                          ? 'Saving...'
                          : 'Save Shared ID Format'),
                    ),
                  ),
                ],
              ),
            ),

            // 2. Multi-Company Profiles (Add + Option)
            SectionCard(
              title: 'Company Profiles (${_companies.length})',
              subtitle:
                  'Add company profiles with separate Logo, Branches & Bank details',
              icon: Icons.apartment_rounded,
              trailing: ElevatedButton.icon(
                style: ElevatedButton.styleFrom(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                ),
                onPressed: () => _openCompanyEditor(),
                icon: const Icon(Icons.add, size: 17),
                label: const Text('Add +'),
              ),
              child: _companies.isEmpty
                  ? const Text(
                      'No company profiles added yet. Tap Add + to create one.',
                      style: TextStyle(color: AppTheme.textMuted),
                    )
                  : Column(
                      children: _companies.map((c) {
                        return Container(
                          margin: const EdgeInsets.only(bottom: 10),
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: AppTheme.canvasBg,
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: AppTheme.borderSlate),
                          ),
                          child: Row(
                            children: [
                              _CompanyLogoThumb(logoPath: c.logoPath),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      c.companyName,
                                      style: const TextStyle(
                                        fontWeight: FontWeight.w700,
                                        fontSize: 14.5,
                                        color: AppTheme.textPrimary,
                                      ),
                                    ),
                                    const SizedBox(height: 2),
                                    Text(
                                      '${c.branches.length} Branch(es) • ${c.banks.length} Bank(s)',
                                      style: const TextStyle(
                                        fontSize: 12,
                                        color: AppTheme.primaryNavy,
                                        fontWeight: FontWeight.w600,
                                      ),
                                    ),
                                    if (c.officeAddress.isNotEmpty)
                                      Text(
                                        c.officeAddress,
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: const TextStyle(
                                          fontSize: 11.5,
                                          color: AppTheme.textSecondary,
                                        ),
                                      ),
                                  ],
                                ),
                              ),
                              IconButton(
                                tooltip: 'Edit Company',
                                icon: const Icon(Icons.edit_outlined,
                                    color: AppTheme.primaryNavy),
                                onPressed: () =>
                                    _openCompanyEditor(existing: c),
                              ),
                            ],
                          ),
                        );
                      }).toList(),
                    ),
            ),

            // 3. Company-wise Clients & Client-wise Sites Manager
            SectionCard(
              title: 'Company-wise Clients & Sites',
              subtitle:
                  'Manage Client Names & Client-wise Unit/Site Names used in User Onboarding',
              icon: Icons.domain_add_outlined,
              child: SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  onPressed: () {
                    Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) =>
                            ClientSiteScreen(session: widget.session),
                      ),
                    );
                  },
                  icon: const Icon(Icons.open_in_new_rounded, size: 18),
                  label: const Text('Open Add / Edit Client & Site'),
                ),
              ),
            ),

            // 4. Master Field Entries
            SectionCard(
              title: 'Master Field Entries (Bio-Data Dropdowns)',
              subtitle: 'Manage dropdown choices used across onboarding & clients',
              icon: Icons.list_alt_rounded,
              child: Column(
                children: [
                  DropdownButtonFormField<String>(
                    value: _selectedCategory,
                    decoration:
                        const InputDecoration(labelText: 'Select Master Field'),
                    items: MasterCategories.labels.entries
                        .map((e) => DropdownMenuItem(
                              value: e.key,
                              child: Text(e.value),
                            ))
                        .toList(),
                    onChanged: (v) {
                      if (v != null) {
                        setState(() => _selectedCategory = v);
                        _loadAll();
                      }
                    },
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _newOptionCtrl,
                          decoration: const InputDecoration(
                            labelText: 'Add New Option',
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      ElevatedButton(
                        onPressed: _addMasterOption,
                        child: const Text('Add'),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  ListView.separated(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    itemCount: _options.length,
                    separatorBuilder: (_, __) => const Divider(height: 1),
                    itemBuilder: (_, idx) {
                      final opt = _options[idx];
                      return ListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        title: Text(
                          opt.label,
                          style: TextStyle(
                            fontSize: 13.5,
                            fontWeight: FontWeight.w600,
                            color: opt.isActive
                                ? AppTheme.textPrimary
                                : AppTheme.textMuted,
                          ),
                        ),
                        trailing: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Switch(
                              value: opt.isActive,
                              onChanged: (val) async {
                                if (opt.id != null) {
                                  await _db.toggleMasterOption(opt.id!, val);
                                  await _loadAll();
                                }
                              },
                            ),
                            IconButton(
                              icon: const Icon(Icons.delete_outline,
                                  color: AppTheme.dangerRed, size: 19),
                              onPressed: () async {
                                if (opt.id != null) {
                                  await _db.deleteMasterOption(opt.id!);
                                  await _loadAll();
                                }
                              },
                            ),
                          ],
                        ),
                      );
                    },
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

class _CompanyLogoThumb extends StatefulWidget {
  const _CompanyLogoThumb({required this.logoPath});

  final String logoPath;

  @override
  State<_CompanyLogoThumb> createState() => _CompanyLogoThumbState();
}

class _CompanyLogoThumbState extends State<_CompanyLogoThumb> {
  File? _file;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant _CompanyLogoThumb oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.logoPath != widget.logoPath) _load();
  }

  Future<void> _load() async {
    final f = await AttachmentService.instance.resolveFile(widget.logoPath);
    if (mounted) setState(() => _file = f);
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 48,
      height: 48,
      decoration: BoxDecoration(
        color: AppTheme.surfaceWhite,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.borderSlate),
      ),
      clipBehavior: Clip.antiAlias,
      child: _file != null
          ? Image.file(_file!, fit: BoxFit.cover)
          : const Icon(Icons.apartment_rounded, color: AppTheme.primaryNavy),
    );
  }
}

class _CompanyProfileEditorScreen extends StatefulWidget {
  const _CompanyProfileEditorScreen({
    this.existing,
    required this.performedBy,
  });

  final CompanyProfile? existing;
  final String performedBy;

  @override
  State<_CompanyProfileEditorScreen> createState() =>
      _CompanyProfileEditorScreenState();
}

class _CompanyProfileEditorScreenState
    extends State<_CompanyProfileEditorScreen> {
  final _formKey = GlobalKey<FormState>();
  final _nameCtrl = TextEditingController();
  final _addressCtrl = TextEditingController();
  final _mobileCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();

  String _logoPath = '';
  File? _logoFile;
  final List<_BranchFormCtrls> _branchCtrls = [];
  final List<_BankFormCtrls> _bankCtrls = [];
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    if (e != null) {
      _nameCtrl.text = e.companyName;
      _addressCtrl.text = e.officeAddress;
      _mobileCtrl.text = e.mobileNumber;
      _emailCtrl.text = e.email;
      _logoPath = e.logoPath;
      for (final b in e.branches) {
        _branchCtrls.add(_BranchFormCtrls.fromModel(b));
      }
      for (final bk in e.banks) {
        _bankCtrls.add(_BankFormCtrls.fromModel(bk));
      }
      _resolveLogo();
    } else {
      _branchCtrls.add(_BranchFormCtrls());
      _bankCtrls.add(_BankFormCtrls());
    }
  }

  Future<void> _resolveLogo() async {
    if (_logoPath.isEmpty) return;
    final f = await AttachmentService.instance.resolveFile(_logoPath);
    if (mounted) setState(() => _logoFile = f);
  }

  Future<void> _pickLogo() async {
    final xFile = await ImagePicker().pickImage(
      source: ImageSource.gallery,
      imageQuality: 85,
      maxWidth: 800,
    );
    if (xFile == null) return;
    final rel = await AttachmentService.instance.saveCompanyLogo(xFile.path);
    final resolved = await AttachmentService.instance.resolveFile(rel);
    if (mounted) {
      setState(() {
        _logoPath = rel;
        _logoFile = resolved;
      });
    }
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final profile = CompanyProfile(
        id: widget.existing?.id,
        companyName: _nameCtrl.text.trim(),
        logoPath: _logoPath,
        officeAddress: _addressCtrl.text.trim(),
        mobileNumber: _mobileCtrl.text.trim(),
        email: _emailCtrl.text.trim(),
        branches: _branchCtrls.map((c) => c.toModel()).toList(),
        banks: _bankCtrls.map((c) => c.toModel()).toList(),
        createdAt: widget.existing?.createdAt ?? '',
      );
      await AppDatabase.instance.saveCompanyProfile(
        profile,
        performedBy: widget.performedBy,
      );
      if (mounted) Navigator.pop(context, true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _addressCtrl.dispose();
    _mobileCtrl.dispose();
    _emailCtrl.dispose();
    for (final b in _branchCtrls) {
      b.dispose();
    }
    for (final bk in _bankCtrls) {
      bk.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(
          widget.existing == null ? 'Add Company Profile' : 'Edit Company Profile',
        ),
      ),
      body: Form(
        key: _formKey,
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              SectionCard(
                title: 'Company Details',
                icon: Icons.apartment_rounded,
                child: Column(
                  children: [
                    Row(
                      children: [
                        Container(
                          width: 64,
                          height: 64,
                          decoration: BoxDecoration(
                            color: AppTheme.surfaceTint,
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: AppTheme.borderSlate),
                          ),
                          clipBehavior: Clip.antiAlias,
                          child: _logoFile != null
                              ? Image.file(_logoFile!, fit: BoxFit.cover)
                              : const Icon(Icons.apartment_rounded,
                                  color: AppTheme.primaryNavy, size: 30),
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text(
                                'Company Logo (Shown on ID Card & Bio-Data PDF)',
                                style: TextStyle(
                                    fontSize: 12, color: AppTheme.textSecondary),
                              ),
                              const SizedBox(height: 6),
                              OutlinedButton.icon(
                                onPressed: _pickLogo,
                                icon:
                                    const Icon(Icons.upload_outlined, size: 17),
                                label: const Text('Upload Logo'),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),
                    TextFormField(
                      controller: _nameCtrl,
                      decoration:
                          const InputDecoration(labelText: '1. Company Name *'),
                      validator: (v) =>
                          (v == null || v.trim().isEmpty) ? 'Required' : null,
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _addressCtrl,
                      maxLines: 2,
                      decoration: const InputDecoration(
                          labelText: '3. Office Address'),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: TextFormField(
                            controller: _mobileCtrl,
                            keyboardType: TextInputType.phone,
                            decoration: const InputDecoration(
                                labelText: 'Mobile Number'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextFormField(
                            controller: _emailCtrl,
                            keyboardType: TextInputType.emailAddress,
                            decoration:
                                const InputDecoration(labelText: 'Mail ID'),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),

              // Branches (Add + Option)
              SectionCard(
                title: '4. Branches (${_branchCtrls.length})',
                icon: Icons.location_city_outlined,
                trailing: TextButton.icon(
                  onPressed: () =>
                      setState(() => _branchCtrls.add(_BranchFormCtrls())),
                  icon: const Icon(Icons.add, size: 18),
                  label: const Text('Add +'),
                ),
                child: Column(
                  children: List.generate(_branchCtrls.length, (i) {
                    final b = _branchCtrls[i];
                    return Container(
                      margin: const EdgeInsets.only(bottom: 12),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: AppTheme.canvasBg,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: AppTheme.borderSlate),
                      ),
                      child: Column(
                        children: [
                          Row(
                            children: [
                              Text(
                                'Branch #${i + 1}',
                                style: const TextStyle(
                                  fontWeight: FontWeight.w700,
                                  color: AppTheme.primaryNavy,
                                ),
                              ),
                              const Spacer(),
                              if (_branchCtrls.length > 1)
                                IconButton(
                                  icon: const Icon(Icons.delete_outline,
                                      color: AppTheme.dangerRed, size: 19),
                                  onPressed: () {
                                    setState(() {
                                      b.dispose();
                                      _branchCtrls.removeAt(i);
                                    });
                                  },
                                ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Expanded(
                                child: TextFormField(
                                  controller: b.nickname,
                                  decoration: const InputDecoration(
                                      labelText: 'Branch Nickname'),
                                ),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: TextFormField(
                                  controller: b.branchName,
                                  decoration: const InputDecoration(
                                      labelText: 'Branch Name'),
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 10),
                          TextFormField(
                            controller: b.officeAddress,
                            decoration: const InputDecoration(
                                labelText: 'Office Address'),
                          ),
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              Expanded(
                                child: TextFormField(
                                  controller: b.mobile,
                                  keyboardType: TextInputType.phone,
                                  decoration: const InputDecoration(
                                      labelText: 'Mobile Number'),
                                ),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: TextFormField(
                                  controller: b.email,
                                  keyboardType: TextInputType.emailAddress,
                                  decoration: const InputDecoration(
                                      labelText: 'Mail ID'),
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              Expanded(
                                child: TextFormField(
                                  controller: b.gstin,
                                  textCapitalization:
                                      TextCapitalization.characters,
                                  decoration: const InputDecoration(
                                      labelText: 'GSTIN'),
                                ),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: TextFormField(
                                  controller: b.stateCode,
                                  decoration: const InputDecoration(
                                      labelText: 'State Code'),
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    );
                  }),
                ),
              ),

              // Bank Details (Add + Option)
              SectionCard(
                title: '5. Bank Details (${_bankCtrls.length})',
                icon: Icons.account_balance_outlined,
                trailing: TextButton.icon(
                  onPressed: () =>
                      setState(() => _bankCtrls.add(_BankFormCtrls())),
                  icon: const Icon(Icons.add, size: 18),
                  label: const Text('Add +'),
                ),
                child: Column(
                  children: List.generate(_bankCtrls.length, (i) {
                    final bk = _bankCtrls[i];
                    return Container(
                      margin: const EdgeInsets.only(bottom: 12),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: AppTheme.canvasBg,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: AppTheme.borderSlate),
                      ),
                      child: Column(
                        children: [
                          Row(
                            children: [
                              Text(
                                'Bank #${i + 1}',
                                style: const TextStyle(
                                  fontWeight: FontWeight.w700,
                                  color: AppTheme.primaryNavy,
                                ),
                              ),
                              const Spacer(),
                              if (_bankCtrls.length > 1)
                                IconButton(
                                  icon: const Icon(Icons.delete_outline,
                                      color: AppTheme.dangerRed, size: 19),
                                  onPressed: () {
                                    setState(() {
                                      bk.dispose();
                                      _bankCtrls.removeAt(i);
                                    });
                                  },
                                ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Expanded(
                                child: TextFormField(
                                  controller: bk.nickname,
                                  decoration: const InputDecoration(
                                      labelText: 'Bank Nickname'),
                                ),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: TextFormField(
                                  controller: bk.bankName,
                                  decoration: const InputDecoration(
                                      labelText: 'Bank Name'),
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 10),
                          TextFormField(
                            controller: bk.holderName,
                            decoration: const InputDecoration(
                                labelText: 'AC Holder Name'),
                          ),
                          const SizedBox(height: 10),
                          TextFormField(
                            controller: bk.accountNo,
                            keyboardType: TextInputType.number,
                            decoration:
                                const InputDecoration(labelText: 'AC Number'),
                          ),
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              Expanded(
                                child: TextFormField(
                                  controller: bk.ifsc,
                                  textCapitalization:
                                      TextCapitalization.characters,
                                  decoration: const InputDecoration(
                                      labelText: 'IFSC Code'),
                                ),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: TextFormField(
                                  controller: bk.branchName,
                                  decoration: const InputDecoration(
                                      labelText: 'Branch Name'),
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    );
                  }),
                ),
              ),

              SizedBox(
                width: double.infinity,
                child: ElevatedButton.icon(
                  onPressed: _saving ? null : _save,
                  icon: const Icon(Icons.save_outlined),
                  label: Text(_saving ? 'Saving...' : 'Save Company Profile'),
                ),
              ),
              const SizedBox(height: 20),
            ],
          ),
        ),
      ),
    );
  }
}

class _BranchFormCtrls {
  _BranchFormCtrls();
  final nickname = TextEditingController();
  final branchName = TextEditingController();
  final officeAddress = TextEditingController();
  final mobile = TextEditingController();
  final email = TextEditingController();
  final gstin = TextEditingController();
  final stateCode = TextEditingController();

  factory _BranchFormCtrls.fromModel(CompanyBranch b) {
    final c = _BranchFormCtrls();
    c.nickname.text = b.nickname;
    c.branchName.text = b.branchName;
    c.officeAddress.text = b.officeAddress;
    c.mobile.text = b.mobileNumber;
    c.email.text = b.email;
    c.gstin.text = b.gstin;
    c.stateCode.text = b.stateCode;
    return c;
  }

  CompanyBranch toModel() => CompanyBranch(
        nickname: nickname.text.trim(),
        branchName: branchName.text.trim(),
        officeAddress: officeAddress.text.trim(),
        mobileNumber: mobile.text.trim(),
        email: email.text.trim(),
        gstin: gstin.text.trim().toUpperCase(),
        stateCode: stateCode.text.trim(),
      );

  void dispose() {
    nickname.dispose();
    branchName.dispose();
    officeAddress.dispose();
    mobile.dispose();
    email.dispose();
    gstin.dispose();
    stateCode.dispose();
  }
}

class _BankFormCtrls {
  _BankFormCtrls();
  final nickname = TextEditingController();
  final bankName = TextEditingController();
  final holderName = TextEditingController();
  final accountNo = TextEditingController();
  final ifsc = TextEditingController();
  final branchName = TextEditingController();

  factory _BankFormCtrls.fromModel(CompanyBank b) {
    final c = _BankFormCtrls();
    c.nickname.text = b.nickname;
    c.bankName.text = b.bankName;
    c.holderName.text = b.accountHolderName;
    c.accountNo.text = b.accountNumber;
    c.ifsc.text = b.ifscCode;
    c.branchName.text = b.branchName;
    return c;
  }

  CompanyBank toModel() => CompanyBank(
        nickname: nickname.text.trim(),
        bankName: bankName.text.trim(),
        accountHolderName: holderName.text.trim(),
        accountNumber: accountNo.text.trim(),
        ifscCode: ifsc.text.trim().toUpperCase(),
        branchName: branchName.text.trim(),
      );

  void dispose() {
    nickname.dispose();
    bankName.dispose();
    holderName.dispose();
    accountNo.dispose();
    ifsc.dispose();
    branchName.dispose();
  }
}
