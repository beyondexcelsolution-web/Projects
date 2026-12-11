import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../../data/db/app_database.dart';
import '../../data/models/client_site.dart';
import '../../data/models/company_profile.dart';
import '../../data/models/master_option.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';

/// Admin Portal #7, #8, #9: Add / Edit Company-wise Clients & Client-wise Sites.
class ClientSiteScreen extends StatefulWidget {
  const ClientSiteScreen({super.key, required this.session});

  final AppSession session;

  @override
  State<ClientSiteScreen> createState() => _ClientSiteScreenState();
}

class _ClientSiteScreenState extends State<ClientSiteScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabCtrl;
  final _db = AppDatabase.instance;

  List<CompanyProfile> _companies = [];
  List<ClientRecord> _clients = [];
  List<ClientSite> _sites = [];
  List<String> _segments = [];
  List<String> _services = [];
  int? _filterCompanyId;
  int? _filterClientId;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _tabCtrl = TabController(length: 2, vsync: this);
    _tabCtrl.addListener(() {
      if (!_tabCtrl.indexIsChanging) setState(() {});
    });
    _loadData();
  }

  Future<void> _loadData() async {
    setState(() => _loading = true);
    final companies = await _db.getAllCompanyProfiles();
    final clients = await _db.getClients(companyId: _filterCompanyId);
    final sites = await _db.getSites(clientId: _filterClientId);
    final segs = await _db.getMasterOptions(MasterCategories.clientSegment);
    final srvs = await _db.getMasterOptions(MasterCategories.serviceType);
    if (!mounted) return;
    setState(() {
      _companies = companies;
      _clients = clients;
      _sites = sites;
      _segments = segs.map((e) => e.label).toList();
      _services = srvs.map((e) => e.label).toList();
      _loading = false;
    });
  }

  Future<void> _openClientEditor({ClientRecord? existing}) async {
    if (_companies.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Please add a Company Profile in Admin Settings first.'),
        ),
      );
      return;
    }
    final saved = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => _ClientEditorScreen(
          companies: _companies,
          segments: _segments,
          services: _services,
          existing: existing,
          performedBy: widget.session.currentUser?.username ?? 'admin',
        ),
      ),
    );
    if (saved == true) await _loadData();
  }

  Future<void> _openSiteEditor({ClientSite? existing}) async {
    final allClients = await _db.getClients();
    if (allClients.isEmpty) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Please add a Client first.')),
        );
      }
      return;
    }
    if (!mounted) return;
    final saved = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => _SiteEditorScreen(
          clients: allClients,
          segments: _segments,
          services: _services,
          existing: existing,
          performedBy: widget.session.currentUser?.username ?? 'admin',
        ),
      ),
    );
    if (saved == true) await _loadData();
  }

  @override
  void dispose() {
    _tabCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final onClientsTab = _tabCtrl.index == 0;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Add / Edit Client & Site'),
        bottom: TabBar(
          controller: _tabCtrl,
          labelColor: AppTheme.primaryNavy,
          unselectedLabelColor: AppTheme.textSecondary,
          indicatorColor: AppTheme.primaryNavy,
          tabs: const [
            Tab(icon: Icon(Icons.business_center_outlined), text: 'Clients'),
            Tab(icon: Icon(Icons.location_on_outlined), text: 'Sites / Units'),
          ],
        ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: AppTheme.primaryNavy,
        foregroundColor: Colors.white,
        icon: const Icon(Icons.add),
        label: Text(onClientsTab ? 'Add Client' : 'Add Site'),
        onPressed: onClientsTab ? () => _openClientEditor() : () => _openSiteEditor(),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : TabBarView(
              controller: _tabCtrl,
              children: [
                _buildClientsTab(),
                _buildSitesTab(),
              ],
            ),
    );
  }

  Widget _buildClientsTab() {
    return Column(
      children: [
        Container(
          color: AppTheme.surfaceWhite,
          padding: const EdgeInsets.all(14),
          child: DropdownButtonFormField<int?>(
            value: _filterCompanyId,
            decoration:
                const InputDecoration(labelText: 'Filter by Company Profile'),
            items: [
              const DropdownMenuItem<int?>(
                  value: null, child: Text('All Companies')),
              ..._companies.map((c) => DropdownMenuItem<int?>(
                    value: c.id,
                    child: Text(c.companyName),
                  )),
            ],
            onChanged: (v) {
              setState(() => _filterCompanyId = v);
              _loadData();
            },
          ),
        ),
        const Divider(height: 1),
        Expanded(
          child: _clients.isEmpty
              ? const Center(
                  child: Text(
                    'No clients added yet. Tap + Add Client.',
                    style: TextStyle(color: AppTheme.textSecondary),
                  ),
                )
              : ListView.separated(
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 90),
                  itemCount: _clients.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 10),
                  itemBuilder: (_, idx) {
                    final c = _clients[idx];
                    return Card(
                      child: ListTile(
                        title: Text(
                          c.clientName,
                          style: const TextStyle(
                              fontWeight: FontWeight.w700, fontSize: 15),
                        ),
                        subtitle: Text(
                          '${c.companyName} • ${c.clientSegment.isEmpty ? 'General' : c.clientSegment}'
                          '${c.gstNo.isNotEmpty ? '\nGST: ${c.gstNo}' : ''}'
                          '${c.agreementNo.isNotEmpty ? ' • PO/WO: ${c.agreementNo}' : ''}',
                          style: const TextStyle(fontSize: 12.5),
                        ),
                        isThreeLine: c.gstNo.isNotEmpty || c.agreementNo.isNotEmpty,
                        trailing: IconButton(
                          icon: const Icon(Icons.edit_outlined,
                              color: AppTheme.primaryNavy),
                          onPressed: () => _openClientEditor(existing: c),
                        ),
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }

  Widget _buildSitesTab() {
    return Column(
      children: [
        Container(
          color: AppTheme.surfaceWhite,
          padding: const EdgeInsets.all(14),
          child: DropdownButtonFormField<int?>(
            value: _filterClientId,
            decoration: const InputDecoration(labelText: 'Filter by Client'),
            items: [
              const DropdownMenuItem<int?>(
                  value: null, child: Text('All Clients')),
              ..._clients.map((c) => DropdownMenuItem<int?>(
                    value: c.id,
                    child: Text('${c.clientName} (${c.companyName})'),
                  )),
            ],
            onChanged: (v) {
              setState(() => _filterClientId = v);
              _loadData();
            },
          ),
        ),
        const Divider(height: 1),
        Expanded(
          child: _sites.isEmpty
              ? const Center(
                  child: Text(
                    'No sites added yet. Tap + Add Site.',
                    style: TextStyle(color: AppTheme.textSecondary),
                  ),
                )
              : ListView.separated(
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 90),
                  itemCount: _sites.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 10),
                  itemBuilder: (_, idx) {
                    final s = _sites[idx];
                    return Card(
                      child: ListTile(
                        title: Text(
                          s.unitName,
                          style: const TextStyle(
                              fontWeight: FontWeight.w700, fontSize: 15),
                        ),
                        subtitle: Text(
                          'Client: ${s.clientName}\nPlace: ${s.placeOfService.isEmpty ? '-' : s.placeOfService}'
                          '${s.services.isNotEmpty ? ' • ${s.services}' : ''}',
                          style: const TextStyle(fontSize: 12.5),
                        ),
                        isThreeLine: true,
                        trailing: IconButton(
                          icon: const Icon(Icons.edit_outlined,
                              color: AppTheme.primaryNavy),
                          onPressed: () => _openSiteEditor(existing: s),
                        ),
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }
}

class _ClientEditorScreen extends StatefulWidget {
  const _ClientEditorScreen({
    required this.companies,
    required this.segments,
    required this.services,
    this.existing,
    required this.performedBy,
  });

  final List<CompanyProfile> companies;
  final List<String> segments;
  final List<String> services;
  final ClientRecord? existing;
  final String performedBy;

  @override
  State<_ClientEditorScreen> createState() => _ClientEditorScreenState();
}

class _ClientEditorScreenState extends State<_ClientEditorScreen> {
  final _formKey = GlobalKey<FormState>();
  final _clientNameCtrl = TextEditingController();
  final _billingAddrCtrl = TextEditingController();
  final _gstNoCtrl = TextEditingController();
  final _gstStateCtrl = TextEditingController();
  final _agmntNoCtrl = TextEditingController();

  late int _companyId;
  int? _companyBankId;
  String _companyBankLabel = '';
  String _agmntDate = '';
  String _segment = '';
  String _service = '';
  final List<_ContactFormCtrls> _contactCtrls = [];
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _companyId = e?.companyId ?? widget.companies.first.id!;
    if (e != null) {
      _clientNameCtrl.text = e.clientName;
      _billingAddrCtrl.text = e.billingAddress;
      _gstNoCtrl.text = e.gstNo;
      _gstStateCtrl.text = e.gstState;
      _agmntNoCtrl.text = e.agreementNo;
      _agmntDate = e.agreementDate;
      _companyBankId = e.companyBankId;
      _companyBankLabel = e.companyBankLabel;
      _segment = e.clientSegment;
      _service = e.services;
      for (final p in e.authorisedPersons) {
        _contactCtrls.add(_ContactFormCtrls.fromModel(p));
      }
    }
    if (_contactCtrls.isEmpty) {
      _contactCtrls.add(_ContactFormCtrls());
    }
  }

  CompanyProfile get _selectedCompany => widget.companies.firstWhere(
        (c) => c.id == _companyId,
        orElse: () => widget.companies.first,
      );

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final client = ClientRecord(
        id: widget.existing?.id,
        companyId: _companyId,
        companyName: _selectedCompany.companyName,
        clientName: _clientNameCtrl.text.trim(),
        billingAddress: _billingAddrCtrl.text.trim(),
        gstNo: _gstNoCtrl.text.trim().toUpperCase(),
        gstState: _gstStateCtrl.text.trim(),
        agreementNo: _agmntNoCtrl.text.trim(),
        agreementDate: _agmntDate,
        companyBankId: _companyBankId,
        companyBankLabel: _companyBankLabel,
        clientSegment: _segment,
        services: _service,
        authorisedPersons: _contactCtrls.map((c) => c.toModel()).toList(),
        createdAt: widget.existing?.createdAt ?? '',
      );
      await AppDatabase.instance
          .saveClient(client, performedBy: widget.performedBy);
      if (mounted) Navigator.pop(context, true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  void dispose() {
    _clientNameCtrl.dispose();
    _billingAddrCtrl.dispose();
    _gstNoCtrl.dispose();
    _gstStateCtrl.dispose();
    _agmntNoCtrl.dispose();
    for (final c in _contactCtrls) {
      c.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final banks = _selectedCompany.banks;

    return Scaffold(
      appBar: AppBar(
        title: Text(widget.existing == null ? 'Add Client' : 'Edit Client'),
      ),
      body: Form(
        key: _formKey,
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              SectionCard(
                title: 'Client Information (Company-wise)',
                icon: Icons.business_center_outlined,
                child: Column(
                  children: [
                    DropdownButtonFormField<int>(
                      value: _companyId,
                      decoration: const InputDecoration(
                          labelText: '1. Company Under *'),
                      items: widget.companies
                          .map((c) => DropdownMenuItem(
                                value: c.id!,
                                child: Text(c.companyName),
                              ))
                          .toList(),
                      onChanged: (v) {
                        if (v != null) {
                          setState(() {
                            _companyId = v;
                            _companyBankId = null;
                            _companyBankLabel = '';
                          });
                        }
                      },
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _clientNameCtrl,
                      decoration:
                          const InputDecoration(labelText: '2. Client Name *'),
                      validator: (v) =>
                          (v == null || v.trim().isEmpty) ? 'Required' : null,
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _billingAddrCtrl,
                      maxLines: 2,
                      decoration: const InputDecoration(
                          labelText: '3. Billing Address'),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: TextFormField(
                            controller: _gstNoCtrl,
                            textCapitalization: TextCapitalization.characters,
                            decoration:
                                const InputDecoration(labelText: '4. GST No'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextFormField(
                            controller: _gstStateCtrl,
                            decoration: const InputDecoration(
                                labelText: 'GST State'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: TextFormField(
                            controller: _agmntNoCtrl,
                            decoration: const InputDecoration(
                                labelText: '5. PO / WO / Agmnt No.'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: DatePickerField(
                            label: 'PO/WO Date',
                            value: _agmntDate,
                            onChanged: (v) => setState(() => _agmntDate = v),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<int?>(
                      value: banks.any((b) => b.id == _companyBankId)
                          ? _companyBankId
                          : null,
                      isExpanded: true,
                      decoration: const InputDecoration(
                          labelText: '6. Select Company-wise Bank'),
                      items: banks
                          .map((b) => DropdownMenuItem<int?>(
                                value: b.id,
                                child: Text(b.displayLabel,
                                    overflow: TextOverflow.ellipsis),
                              ))
                          .toList(),
                      onChanged: (v) {
                        final match = banks.where((b) => b.id == v).toList();
                        setState(() {
                          _companyBankId = v;
                          _companyBankLabel =
                              match.isNotEmpty ? match.first.displayLabel : '';
                        });
                      },
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: LabeledDropdown(
                            label: '8. Client Segment',
                            value: _segment,
                            items: widget.segments,
                            onChanged: (v) => setState(() => _segment = v),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: LabeledDropdown(
                            label: '9. Services',
                            value: _service,
                            items: widget.services,
                            onChanged: (v) => setState(() => _service = v),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),

              // 7. Authorised Person Details (Add +)
              SectionCard(
                title: '7. Authorised Person Details (${_contactCtrls.length})',
                icon: Icons.contact_phone_outlined,
                trailing: TextButton.icon(
                  onPressed: () =>
                      setState(() => _contactCtrls.add(_ContactFormCtrls())),
                  icon: const Icon(Icons.add, size: 18),
                  label: const Text('Add +'),
                ),
                child: Column(
                  children: List.generate(_contactCtrls.length, (i) {
                    final c = _contactCtrls[i];
                    return _ContactEditorCard(
                      index: i,
                      ctrls: c,
                      onRemove: _contactCtrls.length > 1
                          ? () => setState(() {
                                c.dispose();
                                _contactCtrls.removeAt(i);
                              })
                          : null,
                    );
                  }),
                ),
              ),

              SizedBox(
                width: double.infinity,
                child: ElevatedButton.icon(
                  onPressed: _saving ? null : _save,
                  icon: const Icon(Icons.save_outlined),
                  label: Text(_saving ? 'Saving...' : 'Save Client'),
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

class _SiteEditorScreen extends StatefulWidget {
  const _SiteEditorScreen({
    required this.clients,
    required this.segments,
    required this.services,
    this.existing,
    required this.performedBy,
  });

  final List<ClientRecord> clients;
  final List<String> segments;
  final List<String> services;
  final ClientSite? existing;
  final String performedBy;

  @override
  State<_SiteEditorScreen> createState() => _SiteEditorScreenState();
}

class _SiteEditorScreenState extends State<_SiteEditorScreen> {
  final _formKey = GlobalKey<FormState>();
  final _unitNameCtrl = TextEditingController();
  final _placeCtrl = TextEditingController();
  final _gstNoCtrl = TextEditingController();
  final _gstStateCtrl = TextEditingController();

  late int _clientId;
  String _segment = '';
  String _service = '';
  final List<_ContactFormCtrls> _contactCtrls = [];
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _clientId = e?.clientId ?? widget.clients.first.id!;
    if (e != null) {
      _unitNameCtrl.text = e.unitName;
      _placeCtrl.text = e.placeOfService;
      _gstNoCtrl.text = e.gstNo;
      _gstStateCtrl.text = e.gstState;
      _segment = e.clientSegment;
      _service = e.services;
      for (final p in e.contactPersons) {
        _contactCtrls.add(_ContactFormCtrls.fromModel(p));
      }
    }
    if (_contactCtrls.isEmpty) {
      _contactCtrls.add(_ContactFormCtrls());
    }
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final selectedClient = widget.clients.firstWhere(
        (c) => c.id == _clientId,
        orElse: () => widget.clients.first,
      );
      final site = ClientSite(
        id: widget.existing?.id,
        clientId: _clientId,
        clientName: selectedClient.clientName,
        companyId: selectedClient.companyId,
        unitName: _unitNameCtrl.text.trim(),
        placeOfService: _placeCtrl.text.trim(),
        gstNo: _gstNoCtrl.text.trim().toUpperCase(),
        gstState: _gstStateCtrl.text.trim(),
        clientSegment: _segment,
        services: _service,
        contactPersons: _contactCtrls.map((c) => c.toModel()).toList(),
        createdAt: widget.existing?.createdAt ?? '',
      );
      await AppDatabase.instance.saveSite(site, performedBy: widget.performedBy);
      if (mounted) Navigator.pop(context, true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  void dispose() {
    _unitNameCtrl.dispose();
    _placeCtrl.dispose();
    _gstNoCtrl.dispose();
    _gstStateCtrl.dispose();
    for (final c in _contactCtrls) {
      c.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.existing == null ? 'Add Site' : 'Edit Site'),
      ),
      body: Form(
        key: _formKey,
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              SectionCard(
                title: 'Site / Unit Details (Client-wise)',
                icon: Icons.location_on_outlined,
                child: Column(
                  children: [
                    DropdownButtonFormField<int>(
                      value: _clientId,
                      isExpanded: true,
                      decoration:
                          const InputDecoration(labelText: 'Client Name *'),
                      items: widget.clients
                          .map((c) => DropdownMenuItem(
                                value: c.id!,
                                child: Text('${c.clientName} (${c.companyName})'),
                              ))
                          .toList(),
                      onChanged: (v) {
                        if (v != null) setState(() => _clientId = v);
                      },
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _unitNameCtrl,
                      decoration:
                          const InputDecoration(labelText: '1. Unit Name *'),
                      validator: (v) =>
                          (v == null || v.trim().isEmpty) ? 'Required' : null,
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _placeCtrl,
                      decoration: const InputDecoration(
                          labelText: '2. Place of Service'),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: TextFormField(
                            controller: _gstNoCtrl,
                            textCapitalization: TextCapitalization.characters,
                            decoration:
                                const InputDecoration(labelText: '3. GST No'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextFormField(
                            controller: _gstStateCtrl,
                            decoration: const InputDecoration(
                                labelText: '4. GST State'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: LabeledDropdown(
                            label: '10. Client Segment',
                            value: _segment,
                            items: widget.segments,
                            onChanged: (v) => setState(() => _segment = v),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: LabeledDropdown(
                            label: '11. Services',
                            value: _service,
                            items: widget.services,
                            onChanged: (v) => setState(() => _service = v),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              SectionCard(
                title: '5–9. Site Contact Persons (${_contactCtrls.length})',
                icon: Icons.contacts_outlined,
                trailing: TextButton.icon(
                  onPressed: () =>
                      setState(() => _contactCtrls.add(_ContactFormCtrls())),
                  icon: const Icon(Icons.add, size: 18),
                  label: const Text('Add +'),
                ),
                child: Column(
                  children: List.generate(_contactCtrls.length, (i) {
                    final c = _contactCtrls[i];
                    return _ContactEditorCard(
                      index: i,
                      ctrls: c,
                      onRemove: _contactCtrls.length > 1
                          ? () => setState(() {
                                c.dispose();
                                _contactCtrls.removeAt(i);
                              })
                          : null,
                    );
                  }),
                ),
              ),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton.icon(
                  onPressed: _saving ? null : _save,
                  icon: const Icon(Icons.save_outlined),
                  label: Text(_saving ? 'Saving...' : 'Save Site'),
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

class _ContactFormCtrls {
  _ContactFormCtrls();
  final name = TextEditingController();
  final designation = TextEditingController();
  final mobile = TextEditingController();
  final email = TextEditingController();

  factory _ContactFormCtrls.fromModel(ContactPerson p) {
    final c = _ContactFormCtrls();
    c.name.text = p.personName;
    c.designation.text = p.designation;
    c.mobile.text = p.mobileNumber;
    c.email.text = p.email;
    return c;
  }

  ContactPerson toModel() => ContactPerson(
        personName: name.text.trim(),
        designation: designation.text.trim(),
        mobileNumber: mobile.text.trim(),
        email: email.text.trim(),
      );

  void dispose() {
    name.dispose();
    designation.dispose();
    mobile.dispose();
    email.dispose();
  }
}

class _ContactEditorCard extends StatelessWidget {
  const _ContactEditorCard({
    required this.index,
    required this.ctrls,
    this.onRemove,
  });

  final int index;
  final _ContactFormCtrls ctrls;
  final VoidCallback? onRemove;

  @override
  Widget build(BuildContext context) {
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
                'Person #${index + 1}',
                style: const TextStyle(
                    fontWeight: FontWeight.w700, color: AppTheme.primaryNavy),
              ),
              const Spacer(),
              if (onRemove != null)
                IconButton(
                  icon: const Icon(Icons.delete_outline,
                      color: AppTheme.dangerRed, size: 19),
                  onPressed: onRemove,
                ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: TextFormField(
                  controller: ctrls.name,
                  decoration: const InputDecoration(labelText: 'Person Name'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: TextFormField(
                  controller: ctrls.designation,
                  decoration: const InputDecoration(labelText: 'Designation'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: TextFormField(
                  controller: ctrls.mobile,
                  keyboardType: TextInputType.phone,
                  decoration: const InputDecoration(labelText: 'Mobile Number'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: TextFormField(
                  controller: ctrls.email,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(labelText: 'Email ID'),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
