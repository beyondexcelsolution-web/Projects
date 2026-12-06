import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../../core/theme/app_theme.dart';
import '../../data/db/app_database.dart';
import '../../data/models/company_settings.dart';
import '../../data/models/master_option.dart';
import '../../services/attachment_service.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';

/// Slide 1 (Item 5): Admin Settings — Company Profile, ID Prefix & Master Fields.
class AdminSettingsScreen extends StatefulWidget {
  const AdminSettingsScreen({super.key, required this.session});

  final AppSession session;

  @override
  State<AdminSettingsScreen> createState() => _AdminSettingsScreenState();
}

class _AdminSettingsScreenState extends State<AdminSettingsScreen> {
  final _db = AppDatabase.instance;
  final _nameCtrl = TextEditingController();
  final _prefixCtrl = TextEditingController();
  final _addressCtrl = TextEditingController();
  final _phoneCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();
  final _newOptionCtrl = TextEditingController();

  String _selectedCategory = MasterCategories.designation;
  List<MasterOption> _options = [];
  String _logoPath = '';
  File? _logoFile;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _loadSettings();
    _loadMasterOptions();
  }

  Future<void> _loadSettings() async {
    final s = await _db.getCompanySettings();
    _nameCtrl.text = s.companyName;
    _prefixCtrl.text = s.idPrefix;
    _addressCtrl.text = s.companyAddress;
    _phoneCtrl.text = s.companyPhone;
    _emailCtrl.text = s.companyEmail;
    _logoPath = s.logoPath;
    if (_logoPath.isNotEmpty) {
      _logoFile = await AttachmentService.instance.resolveFile(_logoPath);
    }
    if (mounted) setState(() {});
  }

  Future<void> _loadMasterOptions() async {
    final list = await _db.getMasterOptions(_selectedCategory, activeOnly: false);
    if (mounted) setState(() => _options = list);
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

  Future<void> _saveCompanyProfile() async {
    if (_nameCtrl.text.trim().isEmpty || _prefixCtrl.text.trim().isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Company Name and ID Prefix are required.'),
          backgroundColor: AppTheme.dangerRed,
        ),
      );
      return;
    }

    setState(() => _saving = true);
    try {
      final current = await _db.getCompanySettings();
      final updated = current.copyWith(
        companyName: _nameCtrl.text.trim(),
        idPrefix: _prefixCtrl.text.trim().toUpperCase(),
        companyAddress: _addressCtrl.text.trim(),
        companyPhone: _phoneCtrl.text.trim(),
        companyEmail: _emailCtrl.text.trim(),
        logoPath: _logoPath,
      );
      await _db.updateCompanySettings(
        updated,
        performedBy: widget.session.currentUser?.username ?? 'admin',
      );
      await widget.session.refresh();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Company settings saved.'),
            backgroundColor: AppTheme.successGreen,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _saving = false);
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
    await _loadMasterOptions();
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _prefixCtrl.dispose();
    _addressCtrl.dispose();
    _phoneCtrl.dispose();
    _emailCtrl.dispose();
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
            SectionCard(
              title: 'Company Profile & Employee ID Format',
              icon: Icons.business_outlined,
              child: Column(
                children: [
                  Row(
                    children: [
                      Container(
                        width: 60,
                        height: 60,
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
                              'Company Logo (Used on Login, ID Card & Bio-Data)',
                              style: TextStyle(
                                fontSize: 12.5,
                                color: AppTheme.textSecondary,
                              ),
                            ),
                            const SizedBox(height: 6),
                            OutlinedButton.icon(
                              onPressed: _pickLogo,
                              icon: const Icon(Icons.upload_outlined, size: 17),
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
                        const InputDecoration(labelText: 'Company Name *'),
                  ),
                  const SizedBox(height: 12),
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
                            labelText: 'Sample ID Format',
                          ),
                          child: Text(
                            previewSample,
                            style: const TextStyle(
                              fontWeight: FontWeight.w700,
                              color: AppTheme.primaryNavy,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _addressCtrl,
                    decoration:
                        const InputDecoration(labelText: 'Company Address'),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _phoneCtrl,
                          keyboardType: TextInputType.phone,
                          decoration:
                              const InputDecoration(labelText: 'HR Phone'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: TextFormField(
                          controller: _emailCtrl,
                          keyboardType: TextInputType.emailAddress,
                          decoration:
                              const InputDecoration(labelText: 'HR Email'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 14),
                  SizedBox(
                    width: double.infinity,
                    child: ElevatedButton.icon(
                      onPressed: _saving ? null : _saveCompanyProfile,
                      icon: const Icon(Icons.save_outlined, size: 18),
                      label: Text(_saving ? 'Saving...' : 'Save Company Profile'),
                    ),
                  ),
                ],
              ),
            ),
            SectionCard(
              title: 'Master Field Entries (Bio-Data Dropdowns)',
              subtitle: 'Manage dropdown choices used across onboarding forms',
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
                        _loadMasterOptions();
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
                                  await _loadMasterOptions();
                                }
                              },
                            ),
                            IconButton(
                              icon: const Icon(Icons.delete_outline,
                                  color: AppTheme.dangerRed, size: 19),
                              onPressed: () async {
                                if (opt.id != null) {
                                  await _db.deleteMasterOption(opt.id!);
                                  await _loadMasterOptions();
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
