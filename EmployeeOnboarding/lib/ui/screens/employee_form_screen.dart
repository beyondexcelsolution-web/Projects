import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:printing/printing.dart';

import '../../core/theme/app_theme.dart';
import '../../core/utils/security_utils.dart';
import '../../data/db/app_database.dart';
import '../../data/models/client_site.dart';
import '../../data/models/company_profile.dart';
import '../../data/models/employee.dart';
import '../../data/models/master_option.dart';
import '../../services/attachment_service.dart';
import '../../services/pdf_service.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';

class EmployeeFormScreen extends StatefulWidget {
  const EmployeeFormScreen({
    super.key,
    required this.session,
    this.existingEmployee,
  });

  final AppSession session;
  final Employee? existingEmployee;

  bool get isEditMode => existingEmployee != null;

  @override
  State<EmployeeFormScreen> createState() => _EmployeeFormScreenState();
}

class _EmployeeFormScreenState extends State<EmployeeFormScreen> {
  final _db = AppDatabase.instance;
  final _formKeys = List.generate(6, (_) => GlobalKey<FormState>());

  int _currentStep = 0;
  bool _loadingMasters = true;
  bool _saving = false;
  late String _draftFolderKey;

  // Master lists & Company / Client / Site cascades
  List<CompanyProfile> _companies = [];
  List<ClientRecord> _clients = [];
  List<ClientSite> _allSites = [];
  List<String> _religions = [];
  List<String> _bloodGroups = [];
  List<String> _motherTongues = [];
  List<String> _educations = [];
  List<String> _relations = [];
  List<String> _designations = [];
  List<String> _leavingReasons = [];

  int? _companyId;
  int? _clientId;
  int? _siteId;

  // Step 1: Personal
  final _nameCtrl = TextEditingController();
  final _fatherCtrl = TextEditingController();
  final _husbandCtrl = TextEditingController();
  final _aadharCtrl = TextEditingController();
  final _mobileCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();
  final _motherCtrl = TextEditingController();
  final _heightCtrl = TextEditingController();
  final _weightCtrl = TextEditingController();
  final _idMark1Ctrl = TextEditingController();
  final _idMark2Ctrl = TextEditingController();
  String _gender = 'Male';
  String _maritalStatus = 'Single';
  String _dob = '';
  String _joiningDate = '';
  String _education = '';
  String _motherTongue = '';
  String _religion = '';
  String _bloodGroup = '';
  String _designation = '';

  // Step 2: Addresses (Point 18 = Present Address FIRST, Point 19 = Permanent Address)
  bool _samePermanentAsPresent = false;
  late _AddressControllers _presCtrls;
  late _AddressControllers _permCtrls;

  // Step 3: Work Experience (1-4) & Nominee
  late List<_WorkExpControllers> _expCtrls;
  int _visibleExpCount = 1;
  final _nomineeNameCtrl = TextEditingController();
  String _nomineeRelation = '';
  final _nomineeAadharCtrl = TextEditingController();
  String _nomineeDob = '';
  final _nomineeMobileCtrl = TextEditingController();

  // Step 4: References (Any 2 must*), Statutory (+ EPF No), Insurance & Bank (+ UPI)
  final _fam1NameCtrl = TextEditingController();
  String _fam1Rel = '';
  final _fam1MobCtrl = TextEditingController();
  final _fam2NameCtrl = TextEditingController();
  String _fam2Rel = '';
  final _fam2MobCtrl = TextEditingController();
  final _neighbourNameCtrl = TextEditingController();
  final _neighbourMobCtrl = TextEditingController();
  final _neighbourAddrCtrl = TextEditingController();
  final _friendNameCtrl = TextEditingController();
  final _friendMobCtrl = TextEditingController();
  final _friendAddrCtrl = TextEditingController();

  final _epfUanCtrl = TextEditingController();
  final _epfNoCtrl = TextEditingController();
  final _esiCtrl = TextEditingController();
  final _insCompCtrl = TextEditingController();
  final _insNoCtrl = TextEditingController();
  String _insExpiry = '';
  final _bankNameCtrl = TextEditingController();
  final _bankAcCtrl = TextEditingController();
  final _bankHolderCtrl = TextEditingController();
  final _bankIfscCtrl = TextEditingController();
  final _bankBranchCtrl = TextEditingController();
  final _upiCtrl = TextEditingController();

  // Step 5: Medical, BGV (now optional!) & Attachments
  String _medicalDate = '';
  String _bgvDate = '';
  Map<String, EmployeeAttachment> _attachments = {};

  static const _stepTitles = [
    'Personal',
    'Address',
    'Exp & Nominee',
    'Ref & Bank',
    'Documents',
    'Review',
  ];

  @override
  void initState() {
    super.initState();
    _presCtrls = _AddressControllers();
    _permCtrls = _AddressControllers();
    _expCtrls = List.generate(4, (i) => _WorkExpControllers(i + 1));
    _draftFolderKey = widget.existingEmployee?.employeeId ??
        'draft_${DateTime.now().millisecondsSinceEpoch}';
    _initData();
  }

  Future<void> _initData() async {
    final companies = await _db.getAllCompanyProfiles();
    final clients = await _db.getClients();
    final sites = await _db.getSites();
    final religions = await _db.getMasterOptions(MasterCategories.religion);
    final bloods = await _db.getMasterOptions(MasterCategories.bloodGroup);
    final tongues = await _db.getMasterOptions(MasterCategories.motherTongue);
    final edus = await _db.getMasterOptions(MasterCategories.education);
    final rels = await _db.getMasterOptions(MasterCategories.relation);
    final desigs = await _db.getMasterOptions(MasterCategories.designation);
    final reasons = await _db.getMasterOptions(MasterCategories.leavingReason);

    if (!mounted) return;
    setState(() {
      _companies = companies;
      _clients = clients;
      _allSites = sites;
      if (companies.isNotEmpty && _companyId == null) {
        _companyId = companies.first.id;
      }
      _religions = religions.map((e) => e.label).toList();
      _bloodGroups = bloods.map((e) => e.label).toList();
      _motherTongues = tongues.map((e) => e.label).toList();
      _educations = edus.map((e) => e.label).toList();
      _relations = rels.map((e) => e.label).toList();
      _designations = desigs.map((e) => e.label).toList();
      _leavingReasons = reasons.map((e) => e.label).toList();
      _loadingMasters = false;
    });

    if (widget.existingEmployee != null) {
      _populateFromEmployee(widget.existingEmployee!);
    } else {
      _joiningDate = DateTime.now().toIso8601String().split('T').first;
    }
  }

  void _populateFromEmployee(Employee emp) {
    _companyId = emp.companyId ?? (_companies.isNotEmpty ? _companies.first.id : null);
    _clientId = emp.clientId;
    _siteId = emp.siteId;

    _nameCtrl.text = emp.fullName;
    _gender = emp.gender;
    _maritalStatus = emp.maritalStatus;
    _fatherCtrl.text = emp.fatherName;
    _husbandCtrl.text = emp.husbandName;
    _aadharCtrl.text = emp.aadharNumber;
    _mobileCtrl.text = emp.mobileNumber;
    _emailCtrl.text = emp.email;
    _dob = emp.dob;
    _joiningDate = emp.joiningDate;
    _motherCtrl.text = emp.motherName;
    _education = emp.educationalQualification;
    _motherTongue = emp.motherTongue;
    _religion = emp.religion;
    _heightCtrl.text = emp.height;
    _weightCtrl.text = emp.weight;
    _bloodGroup = emp.bloodGroup;
    _idMark1Ctrl.text = emp.identificationMark1;
    _idMark2Ctrl.text = emp.identificationMark2;
    _designation = emp.designation;

    _samePermanentAsPresent = emp.samePresentAddress;
    _presCtrls.fill(emp.presentAddress);
    _permCtrls.fill(emp.permanentAddress);

    for (final exp in emp.workExperiences) {
      final idx = exp.slotIndex - 1;
      if (idx >= 0 && idx < 4) {
        _expCtrls[idx].fill(exp);
        if (exp.slotIndex > _visibleExpCount) {
          _visibleExpCount = exp.slotIndex;
        }
      }
    }

    _nomineeNameCtrl.text = emp.nomineeName;
    _nomineeRelation = emp.nomineeRelation;
    _nomineeAadharCtrl.text = emp.nomineeAadhar;
    _nomineeDob = emp.nomineeDob;
    _nomineeMobileCtrl.text = emp.nomineeMobile;

    _fam1NameCtrl.text = emp.family1Name;
    _fam1Rel = emp.family1Relation;
    _fam1MobCtrl.text = emp.family1Mobile;
    _fam2NameCtrl.text = emp.family2Name;
    _fam2Rel = emp.family2Relation;
    _fam2MobCtrl.text = emp.family2Mobile;
    _neighbourNameCtrl.text = emp.neighbourName;
    _neighbourMobCtrl.text = emp.neighbourMobile;
    _neighbourAddrCtrl.text = emp.neighbourAddress;
    _friendNameCtrl.text = emp.friendName;
    _friendMobCtrl.text = emp.friendMobile;
    _friendAddrCtrl.text = emp.friendAddress;

    _epfUanCtrl.text = emp.epfUan;
    _epfNoCtrl.text = emp.epfNo;
    _esiCtrl.text = emp.esiNumber;
    _insCompCtrl.text = emp.insuranceCompany;
    _insNoCtrl.text = emp.insuranceNumber;
    _insExpiry = emp.insuranceExpiry;

    _bankNameCtrl.text = emp.bankName;
    _bankAcCtrl.text = emp.bankAccountNo;
    _bankHolderCtrl.text = emp.bankHolderName;
    _bankIfscCtrl.text = emp.bankIfsc;
    _bankBranchCtrl.text = emp.bankBranch;
    _upiCtrl.text = emp.upiId;

    _medicalDate = emp.medicalIssuedDate;
    _bgvDate = emp.bgvIssuedDate;
    _attachments = Map<String, EmployeeAttachment>.from(emp.attachments);
    setState(() {});
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _fatherCtrl.dispose();
    _husbandCtrl.dispose();
    _aadharCtrl.dispose();
    _mobileCtrl.dispose();
    _emailCtrl.dispose();
    _motherCtrl.dispose();
    _heightCtrl.dispose();
    _weightCtrl.dispose();
    _idMark1Ctrl.dispose();
    _idMark2Ctrl.dispose();
    _presCtrls.dispose();
    _permCtrls.dispose();
    for (final e in _expCtrls) {
      e.dispose();
    }
    _nomineeNameCtrl.dispose();
    _nomineeAadharCtrl.dispose();
    _nomineeMobileCtrl.dispose();
    _fam1NameCtrl.dispose();
    _fam1MobCtrl.dispose();
    _fam2NameCtrl.dispose();
    _fam2MobCtrl.dispose();
    _neighbourNameCtrl.dispose();
    _neighbourMobCtrl.dispose();
    _neighbourAddrCtrl.dispose();
    _friendNameCtrl.dispose();
    _friendMobCtrl.dispose();
    _friendAddrCtrl.dispose();
    _epfUanCtrl.dispose();
    _epfNoCtrl.dispose();
    _esiCtrl.dispose();
    _insCompCtrl.dispose();
    _insNoCtrl.dispose();
    _bankNameCtrl.dispose();
    _bankAcCtrl.dispose();
    _bankHolderCtrl.dispose();
    _bankIfscCtrl.dispose();
    _bankBranchCtrl.dispose();
    _upiCtrl.dispose();
    super.dispose();
  }

  bool get _needsHusbandName =>
      _gender == 'Female' && _maritalStatus == 'Married';

  int get _optionalAttachedCount => DocumentKeys.optionalSupportingKeys
      .where((k) => _attachments.containsKey(k))
      .length;

  int get _filledReferenceCount {
    int count = 0;
    if (_fam1NameCtrl.text.trim().isNotEmpty &&
        SecurityUtils.isValidMobile(_fam1MobCtrl.text)) {
      count++;
    }
    if (_fam2NameCtrl.text.trim().isNotEmpty &&
        SecurityUtils.isValidMobile(_fam2MobCtrl.text)) {
      count++;
    }
    if (_neighbourNameCtrl.text.trim().isNotEmpty &&
        SecurityUtils.isValidMobile(_neighbourMobCtrl.text)) {
      count++;
    }
    if (_friendNameCtrl.text.trim().isNotEmpty &&
        SecurityUtils.isValidMobile(_friendMobCtrl.text)) {
      count++;
    }
    return count;
  }

  List<ClientRecord> get _filteredClients {
    if (_companyId == null) return _clients;
    final matching =
        _clients.where((c) => c.companyId == _companyId).toList();
    return matching.isNotEmpty ? matching : _clients;
  }

  List<ClientSite> get _filteredSites {
    if (_clientId == null) return [];
    return _allSites.where((s) => s.clientId == _clientId).toList();
  }

  String _selectedCompanyName() {
    final m = _companies.where((c) => c.id == _companyId).toList();
    return m.isNotEmpty ? m.first.companyName : '';
  }

  String _selectedClientName() {
    final m = _clients.where((c) => c.id == _clientId).toList();
    return m.isNotEmpty ? m.first.clientName : '';
  }

  String _selectedSiteName() {
    final m = _allSites.where((s) => s.id == _siteId).toList();
    return m.isNotEmpty ? m.first.unitName : '';
  }

  String? _validateCurrentStep(int step) {
    final formState = _formKeys[step].currentState;
    if (formState != null && !formState.validate()) {
      return 'Please fix the highlighted required fields.';
    }

    if (step == 0) {
      if (_dob.isEmpty) return 'Please select Date of Birth.';
      if (_motherTongue.isEmpty) return 'Please select Mother Tongue.';
    } else if (step == 2) {
      if (_nomineeDob.isEmpty) return 'Please select Nominee Date of Birth.';
    } else if (step == 3) {
      if (_filledReferenceCount < 2) {
        return 'At least 2 Reference Contacts (Name + 10-digit Mobile) are required (Point 25). Currently: $_filledReferenceCount/2.';
      }
    } else if (step == 4) {
      if (!_attachments.containsKey(DocumentKeys.employeePhoto)) {
        return 'Employee Half size Photo (for ID Card)* is mandatory.';
      }
      if (!_attachments.containsKey(DocumentKeys.aadharFront) ||
          !_attachments.containsKey(DocumentKeys.aadharBack)) {
        return 'Both Aadhar Card Frontside* & Backside* are mandatory.';
      }
      if (_optionalAttachedCount < 2) {
        return 'At least 2 supporting documents are required (Item 32). Currently attached: $_optionalAttachedCount/2.';
      }
    }
    return null;
  }

  List<String> _validateAllBeforeSubmit() {
    final errors = <String>[];
    if (_nameCtrl.text.trim().isEmpty) {
      errors.add('Employee Full Name (as per Aadhar Card)* missing');
    }
    if (_fatherCtrl.text.trim().isEmpty) errors.add('Father\'s Name* missing');
    if (_needsHusbandName && _husbandCtrl.text.trim().isEmpty) {
      errors.add('Husband\'s Name* required (Female & Married)');
    }
    if (!SecurityUtils.isValidAadhar(_aadharCtrl.text)) {
      errors.add('Valid 12-digit Aadhar Number* missing');
    }
    if (!SecurityUtils.isValidMobile(_mobileCtrl.text)) {
      errors.add('Valid 10-digit Mobile Number* missing');
    }
    if (_dob.isEmpty) errors.add('Date of Birth* missing');
    if (_motherTongue.isEmpty) errors.add('Mother Tongue* missing');

    if (_presCtrls.area.text.trim().isEmpty ||
        _presCtrls.village.text.trim().isEmpty ||
        _presCtrls.state.text.trim().isEmpty ||
        !SecurityUtils.isValidPinCode(_presCtrls.pinCode.text)) {
      errors.add(
          'Present Address* (Area/Locality*, Village/City*, State* & Pin Code*) missing');
    }

    if (!_samePermanentAsPresent &&
        (_permCtrls.area.text.trim().isEmpty ||
            _permCtrls.village.text.trim().isEmpty)) {
      errors.add(
          'Permanent Address (Area/Locality* & Village/City*) missing');
    }

    if (_nomineeNameCtrl.text.trim().isEmpty ||
        _nomineeRelation.isEmpty ||
        !SecurityUtils.isValidAadhar(_nomineeAadharCtrl.text) ||
        _nomineeDob.isEmpty ||
        !SecurityUtils.isValidMobile(_nomineeMobileCtrl.text)) {
      errors.add('Complete Nominee Details* missing or invalid');
    }

    if (_filledReferenceCount < 2) {
      errors.add(
          'Minimum 2 Reference Contacts* required ($_filledReferenceCount/2)');
    }

    if (!_attachments.containsKey(DocumentKeys.employeePhoto)) {
      errors.add('Employee Half size Photo (for ID Card)* missing');
    }
    if (!_attachments.containsKey(DocumentKeys.aadharFront) ||
        !_attachments.containsKey(DocumentKeys.aadharBack)) {
      errors.add('Aadhar Frontside* & Backside* missing');
    }
    if (_optionalAttachedCount < 2) {
      errors.add(
          'Minimum 2 supporting attachments required ($_optionalAttachedCount/2)');
    }
    return errors;
  }

  Employee _buildEmployeeObject(
    String finalEmpId,
    Map<String, EmployeeAttachment> finalAttachments,
  ) {
    final pres = _presCtrls.toAddress();
    final perm = _samePermanentAsPresent ? pres : _permCtrls.toAddress();
    final computedAge = SecurityUtils.calculateAge(_dob) ?? 0;

    return Employee(
      id: widget.existingEmployee?.id,
      employeeId: finalEmpId,
      fullName: _nameCtrl.text.trim(),
      gender: _gender,
      maritalStatus: _maritalStatus,
      fatherName: _fatherCtrl.text.trim(),
      husbandName: _needsHusbandName ? _husbandCtrl.text.trim() : '',
      aadharNumber: _aadharCtrl.text.trim(),
      mobileNumber: _mobileCtrl.text.trim(),
      email: _emailCtrl.text.trim(),
      dob: _dob,
      age: computedAge,
      motherName: _motherCtrl.text.trim(),
      educationalQualification: _education,
      motherTongue: _motherTongue,
      religion: _religion,
      height: _heightCtrl.text.trim(),
      weight: _weightCtrl.text.trim(),
      bloodGroup: _bloodGroup,
      identificationMark1: _idMark1Ctrl.text.trim(),
      identificationMark2: _idMark2Ctrl.text.trim(),
      samePresentAddress: _samePermanentAsPresent,
      presentAddress: pres,
      permanentAddress: perm,
      workExperiences: _expCtrls
          .take(_visibleExpCount)
          .map((c) => c.toWorkExperience(finalEmpId))
          .where((e) => e.hasAnyValue)
          .toList(),
      nomineeName: _nomineeNameCtrl.text.trim(),
      nomineeRelation: _nomineeRelation,
      nomineeAadhar: _nomineeAadharCtrl.text.trim(),
      nomineeDob: _nomineeDob,
      nomineeMobile: _nomineeMobileCtrl.text.trim(),
      family1Name: _fam1NameCtrl.text.trim(),
      family1Relation: _fam1Rel,
      family1Mobile: _fam1MobCtrl.text.trim(),
      family2Name: _fam2NameCtrl.text.trim(),
      family2Relation: _fam2Rel,
      family2Mobile: _fam2MobCtrl.text.trim(),
      neighbourName: _neighbourNameCtrl.text.trim(),
      neighbourMobile: _neighbourMobCtrl.text.trim(),
      neighbourAddress: _neighbourAddrCtrl.text.trim(),
      friendName: _friendNameCtrl.text.trim(),
      friendMobile: _friendMobCtrl.text.trim(),
      friendAddress: _friendAddrCtrl.text.trim(),
      epfUan: _epfUanCtrl.text.trim(),
      epfNo: _epfNoCtrl.text.trim(),
      esiNumber: _esiCtrl.text.trim(),
      insuranceCompany: _insCompCtrl.text.trim(),
      insuranceNumber: _insNoCtrl.text.trim(),
      insuranceExpiry: _insExpiry,
      bankName: _bankNameCtrl.text.trim(),
      bankAccountNo: _bankAcCtrl.text.trim(),
      bankHolderName: _bankHolderCtrl.text.trim(),
      bankIfsc: _bankIfscCtrl.text.trim().toUpperCase(),
      bankBranch: _bankBranchCtrl.text.trim(),
      upiId: _upiCtrl.text.trim(),
      medicalIssuedDate: _medicalDate,
      bgvIssuedDate: _bgvDate,
      attachments: finalAttachments,
      companyId: _companyId,
      companyName: _selectedCompanyName(),
      clientId: _clientId,
      clientName: _selectedClientName(),
      siteId: _siteId,
      siteName: _selectedSiteName(),
      designation: _designation,
      joiningDate: _joiningDate,
      status: widget.existingEmployee?.status ?? 'active',
      approvalStatus: widget.existingEmployee?.approvalStatus ?? 'pending',
      submissionRef: widget.existingEmployee?.submissionRef ?? '',
      approvedBy: widget.existingEmployee?.approvedBy ?? '',
      approvedAt: widget.existingEmployee?.approvedAt ?? '',
      rejectedReason: widget.existingEmployee?.rejectedReason ?? '',
      leftDate: widget.existingEmployee?.leftDate ?? '',
      leftReason: widget.existingEmployee?.leftReason ?? '',
      fnfStatus: widget.existingEmployee?.fnfStatus ?? 'Pending',
      fnfAmount: widget.existingEmployee?.fnfAmount ?? '',
      fnfNotes: widget.existingEmployee?.fnfNotes ?? '',
      createdBy: widget.existingEmployee?.createdBy ?? '',
      createdAt: widget.existingEmployee?.createdAt ?? '',
    );
  }

  Future<void> _submitForm() async {
    final errors = _validateAllBeforeSubmit();
    if (errors.isNotEmpty) {
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Incomplete Mandatory Fields'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: errors
                  .map((e) => Padding(
                        padding: const EdgeInsets.only(bottom: 6),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Icon(Icons.error_outline,
                                color: AppTheme.dangerRed, size: 17),
                            const SizedBox(width: 8),
                            Expanded(child: Text(e)),
                          ],
                        ),
                      ))
                  .toList(),
            ),
          ),
          actions: [
            ElevatedButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Fix Fields'),
            ),
          ],
        ),
      );
      return;
    }

    setState(() => _saving = true);
    try {
      final performer = widget.session.currentUser?.username ?? 'system';
      late Employee saved;

      if (widget.isEditMode) {
        final empId = widget.existingEmployee!.employeeId;
        final finalAtts =
            await AttachmentService.instance.finalizeDraftAttachments(
          employeeId: empId,
          draftMap: _attachments,
        );
        final emp = _buildEmployeeObject(empId, finalAtts);
        saved = await _db.updateEmployee(emp, performedBy: performer);
      } else {
        final draft = _buildEmployeeObject('', _attachments);
        saved = await _db.submitEmployeeForApproval(
          draft,
          performedBy: performer,
        );
        final finalAtts =
            await AttachmentService.instance.finalizeDraftAttachments(
          employeeId: saved.submissionRef,
          draftMap: _attachments,
        );
        if (finalAtts.isNotEmpty) {
          saved = await _db.updateEmployee(
            saved.copyWith(attachments: finalAtts),
            performedBy: performer,
          );
        }
      }

      await widget.session.refresh();
      if (!mounted) return;

      final canDownload = widget.isEditMode &&
          saved.isApproved &&
          (widget.session.currentUser?.canDownloadBiodata ?? false);

      await showDialog<void>(
        context: context,
        barrierDismissible: false,
        builder: (ctx) => AlertDialog(
          title: Row(
            children: [
              Icon(
                widget.isEditMode
                    ? Icons.check_circle_rounded
                    : Icons.hourglass_top_rounded,
                color: widget.isEditMode
                    ? AppTheme.successGreen
                    : AppTheme.primaryNavy,
                size: 26,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  widget.isEditMode
                      ? 'Employee Updated'
                      : 'Sent for Admin Approval',
                ),
              ),
            ],
          ),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: AppTheme.surfaceTint,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: AppTheme.borderSlate),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      widget.isEditMode
                          ? 'Employee ID'
                          : 'Submission Reference (Pending Approval)',
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppTheme.textSecondary,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      saved.displayCode,
                      style: const TextStyle(
                        fontSize: 21,
                        fontWeight: FontWeight.w800,
                        color: AppTheme.primaryNavy,
                        letterSpacing: 0.8,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      saved.fullName,
                      style: const TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    Text(
                      'Entered by: @$performer',
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppTheme.textSecondary,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              Text(
                widget.isEditMode
                    ? 'All changes have been saved to the SQLite database.'
                    : 'Employee data has been submitted to Admin Portal for review. Employee ID Number will be generated automatically once Admin approves.',
                style: const TextStyle(
                  fontSize: 13,
                  color: AppTheme.textSecondary,
                ),
              ),
            ],
          ),
          actions: [
            if (canDownload)
              OutlinedButton.icon(
                icon: const Icon(Icons.picture_as_pdf_outlined, size: 18),
                label: const Text('Download Bio-Data'),
                onPressed: () async {
                  final bytes = await PdfService.instance.generateBioDataPdf(
                    saved,
                    widget.session.settings,
                  );
                  await Printing.layoutPdf(
                    onLayout: (_) async => bytes,
                    name: '${saved.employeeId}_BioData.pdf',
                  );
                },
              ),
            ElevatedButton(
              onPressed: () {
                Navigator.pop(ctx);
                Navigator.pop(context, true);
              },
              child: const Text('Done'),
            ),
          ],
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Failed to save: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  void _goNext() {
    final err = _validateCurrentStep(_currentStep);
    if (err != null && !widget.isEditMode) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(err),
          backgroundColor: AppTheme.dangerRed,
        ),
      );
      return;
    }
    if (_currentStep < _stepTitles.length - 1) {
      setState(() => _currentStep++);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(
          widget.isEditMode
              ? 'Update ${widget.existingEmployee!.displayCode}'
              : 'New Employee Entry',
        ),
      ),
      body: _loadingMasters
          ? const Center(child: CircularProgressIndicator())
          : Column(
              children: [
                Container(
                  color: AppTheme.surfaceWhite,
                  padding: const EdgeInsets.symmetric(vertical: 10),
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    padding: const EdgeInsets.symmetric(horizontal: 14),
                    child: Row(
                      children: List.generate(_stepTitles.length, (index) {
                        final active = index == _currentStep;
                        final done = index < _currentStep;
                        return Padding(
                          padding: const EdgeInsets.only(right: 8),
                          child: InkWell(
                            borderRadius: BorderRadius.circular(20),
                            onTap: () {
                              if (widget.isEditMode || index <= _currentStep) {
                                setState(() => _currentStep = index);
                              }
                            },
                            child: Container(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 12, vertical: 7),
                              decoration: BoxDecoration(
                                color: active
                                    ? AppTheme.primaryNavy
                                    : (done
                                        ? const Color(0xFFDBEAFE)
                                        : AppTheme.surfaceTint),
                                borderRadius: BorderRadius.circular(20),
                                border: Border.all(
                                  color: active
                                      ? AppTheme.primaryNavy
                                      : AppTheme.borderSlate,
                                ),
                              ),
                              child: Row(
                                children: [
                                  CircleAvatar(
                                    radius: 10,
                                    backgroundColor: active
                                        ? Colors.white
                                        : AppTheme.primaryNavy,
                                    child: Text(
                                      '${index + 1}',
                                      style: TextStyle(
                                        fontSize: 11,
                                        fontWeight: FontWeight.w700,
                                        color: active
                                            ? AppTheme.primaryNavy
                                            : Colors.white,
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 6),
                                  Text(
                                    _stepTitles[index],
                                    style: TextStyle(
                                      fontSize: 12.5,
                                      fontWeight: FontWeight.w600,
                                      color: active
                                          ? Colors.white
                                          : AppTheme.primaryNavy,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        );
                      }),
                    ),
                  ),
                ),
                const Divider(height: 1),
                Expanded(
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.all(16),
                    child: _buildStepBody(_currentStep),
                  ),
                ),
                Container(
                  padding: const EdgeInsets.fromLTRB(16, 10, 16, 16),
                  decoration: const BoxDecoration(
                    color: AppTheme.surfaceWhite,
                    border: Border(
                      top: BorderSide(color: AppTheme.borderSlate),
                    ),
                  ),
                  child: SafeArea(
                    top: false,
                    child: Row(
                      children: [
                        if (_currentStep > 0)
                          Expanded(
                            child: OutlinedButton(
                              onPressed: _saving
                                  ? null
                                  : () => setState(() => _currentStep--),
                              child: const Text('Back'),
                            ),
                          ),
                        if (_currentStep > 0) const SizedBox(width: 12),
                        Expanded(
                          flex: 2,
                          child: _currentStep < _stepTitles.length - 1
                              ? ElevatedButton.icon(
                                  onPressed: _goNext,
                                  icon: const Icon(Icons.arrow_forward_rounded,
                                      size: 18),
                                  label: Text(
                                      'Next: ${_stepTitles[_currentStep + 1]}'),
                                )
                              : ElevatedButton.icon(
                                  onPressed: _saving ? null : _submitForm,
                                  icon: _saving
                                      ? const SizedBox(
                                          width: 18,
                                          height: 18,
                                          child: CircularProgressIndicator(
                                            strokeWidth: 2,
                                            color: Colors.white,
                                          ),
                                        )
                                      : const Icon(Icons.check_circle_outline),
                                  label: Text(widget.isEditMode
                                      ? 'SAVE CHANGES'
                                      : 'SUBMIT FOR APPROVAL'),
                                ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
    );
  }

  Widget _buildStepBody(int step) {
    switch (step) {
      case 0:
        return _buildStep1Personal();
      case 1:
        return _buildStep2Addresses();
      case 2:
        return _buildStep3ExperienceAndNominee();
      case 3:
        return _buildStep4ReferencesAndBank();
      case 4:
        return _buildStep5Documents();
      default:
        return _buildStep6Review();
    }
  }

  Widget _buildStep1Personal() {
    final computedAge = SecurityUtils.calculateAge(_dob);
    final clientList = _filteredClients;
    final siteList = _filteredSites;

    return Form(
      key: _formKeys[0],
      child: Column(
        children: [
          SectionCard(
            title: 'Basic Identity, Client & Site Details',
            subtitle: 'Fields marked * are mandatory (as per Aadhar Card)',
            icon: Icons.badge_outlined,
            child: Column(
              children: [
                TextFormField(
                  controller: _nameCtrl,
                  textCapitalization: TextCapitalization.words,
                  decoration: const InputDecoration(
                    labelText: '1. Employee Full Name (as per Aadhar Card) *',
                  ),
                  validator: (v) =>
                      (v == null || v.trim().isEmpty) ? 'Required' : null,
                ),
                const SizedBox(height: 12),
                if (_companies.length > 1) ...[
                  DropdownButtonFormField<int?>(
                    value: _companies.any((c) => c.id == _companyId)
                        ? _companyId
                        : null,
                    isExpanded: true,
                    decoration:
                        const InputDecoration(labelText: 'Company Under'),
                    items: _companies
                        .map((c) => DropdownMenuItem<int?>(
                              value: c.id,
                              child: Text(c.companyName),
                            ))
                        .toList(),
                    onChanged: (v) {
                      setState(() {
                        _companyId = v;
                        _clientId = null;
                        _siteId = null;
                      });
                    },
                  ),
                  const SizedBox(height: 12),
                ],
                Row(
                  children: [
                    Expanded(
                      child: DropdownButtonFormField<int?>(
                        value: clientList.any((c) => c.id == _clientId)
                            ? _clientId
                            : null,
                        isExpanded: true,
                        decoration:
                            const InputDecoration(labelText: '2. Client Name'),
                        items: clientList
                            .map((c) => DropdownMenuItem<int?>(
                                  value: c.id,
                                  child: Text(c.clientName,
                                      overflow: TextOverflow.ellipsis),
                                ))
                            .toList(),
                        onChanged: (v) {
                          final selected =
                              clientList.where((c) => c.id == v).toList();
                          setState(() {
                            _clientId = v;
                            if (selected.isNotEmpty) {
                              _companyId = selected.first.companyId;
                            }
                            _siteId = null;
                          });
                        },
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: DropdownButtonFormField<int?>(
                        value: siteList.any((s) => s.id == _siteId)
                            ? _siteId
                            : null,
                        isExpanded: true,
                        decoration:
                            const InputDecoration(labelText: '3. Site Name'),
                        items: siteList
                            .map((s) => DropdownMenuItem<int?>(
                                  value: s.id,
                                  child: Text(s.unitName,
                                      overflow: TextOverflow.ellipsis),
                                ))
                            .toList(),
                        onChanged: (v) => setState(() => _siteId = v),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: LabeledDropdown(
                        label: 'Designation',
                        value: _designation,
                        items: _designations,
                        onChanged: (v) => setState(() => _designation = v),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: DatePickerField(
                        label: 'Joining Date',
                        value: _joiningDate,
                        onChanged: (v) => setState(() => _joiningDate = v),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: LabeledDropdown(
                        label: 'Gender',
                        isRequired: true,
                        value: _gender,
                        items: const ['Male', 'Female', 'Others'],
                        onChanged: (v) => setState(() => _gender = v),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: LabeledDropdown(
                        label: 'Marital Status',
                        isRequired: true,
                        value: _maritalStatus,
                        items: const [
                          'Single',
                          'Married',
                          'Divorced',
                          'Separated',
                          'Widowed',
                        ],
                        onChanged: (v) => setState(() => _maritalStatus = v),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _fatherCtrl,
                  textCapitalization: TextCapitalization.words,
                  decoration: const InputDecoration(
                    labelText: '4. Father\'s Name *',
                  ),
                  validator: (v) =>
                      (v == null || v.trim().isEmpty) ? 'Required' : null,
                ),
                if (_needsHusbandName) ...[
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _husbandCtrl,
                    textCapitalization: TextCapitalization.words,
                    decoration: const InputDecoration(
                      labelText:
                          '5. Husband\'s Name * (Required for Female & Married)',
                    ),
                    validator: (v) => (_needsHusbandName &&
                            (v == null || v.trim().isEmpty))
                        ? 'Husband\'s Name is required'
                        : null,
                  ),
                ],
                const SizedBox(height: 12),
                TextFormField(
                  controller: _aadharCtrl,
                  keyboardType: TextInputType.number,
                  inputFormatters: [
                    FilteringTextInputFormatter.digitsOnly,
                    LengthLimitingTextInputFormatter(12),
                  ],
                  decoration: const InputDecoration(
                    labelText: '6. Aadhar Card Number (12 Digits) *',
                  ),
                  validator: (v) =>
                      SecurityUtils.isValidAadhar(v ?? '')
                          ? null
                          : 'Enter valid 12-digit Aadhar number',
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _mobileCtrl,
                        keyboardType: TextInputType.phone,
                        inputFormatters: [
                          FilteringTextInputFormatter.digitsOnly,
                          LengthLimitingTextInputFormatter(10),
                        ],
                        decoration: const InputDecoration(
                          labelText: '7. Personal Mobile *',
                        ),
                        validator: (v) =>
                            SecurityUtils.isValidMobile(v ?? '')
                                ? null
                                : '10-digit mobile required',
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: TextFormField(
                        controller: _emailCtrl,
                        keyboardType: TextInputType.emailAddress,
                        decoration: const InputDecoration(
                          labelText: '8. Personal Email ID',
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      flex: 2,
                      child: DatePickerField(
                        label: '9. Date of Birth',
                        isRequired: true,
                        value: _dob,
                        lastDate: DateTime.now(),
                        onChanged: (v) => setState(() => _dob = v),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: InputDecorator(
                        decoration: const InputDecoration(
                          labelText: 'Auto Age',
                        ),
                        child: Text(
                          computedAge != null ? '$computedAge yrs' : '-',
                          style: const TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w700,
                            color: AppTheme.primaryNavy,
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          SectionCard(
            title: 'Background & Physical Attributes',
            icon: Icons.person_search_outlined,
            child: Column(
              children: [
                TextFormField(
                  controller: _motherCtrl,
                  textCapitalization: TextCapitalization.words,
                  decoration: const InputDecoration(
                    labelText: '10. Mother Name',
                  ),
                ),
                const SizedBox(height: 12),
                LabeledDropdown(
                  label: '11. Educational Qualification',
                  value: _education,
                  items: _educations,
                  onChanged: (v) => setState(() => _education = v),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: LabeledDropdown(
                        label: '12. Mother Tongue',
                        isRequired: true,
                        value: _motherTongue,
                        items: _motherTongues,
                        onChanged: (v) => setState(() => _motherTongue = v),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: LabeledDropdown(
                        label: '13. Religion',
                        value: _religion,
                        items: _religions,
                        onChanged: (v) => setState(() => _religion = v),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _heightCtrl,
                        decoration: const InputDecoration(
                          labelText: '14. Height (e.g. 5\'7")',
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextFormField(
                        controller: _weightCtrl,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(
                          labelText: '15. Weight (kg)',
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: LabeledDropdown(
                        label: '16. Blood Group',
                        value: _bloodGroup,
                        items: _bloodGroups,
                        onChanged: (v) => setState(() => _bloodGroup = v),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _idMark1Ctrl,
                  decoration: const InputDecoration(
                    labelText: '17. Identification Mark 1',
                  ),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _idMark2Ctrl,
                  decoration: const InputDecoration(
                    labelText: '17. Identification Mark 2',
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  /// User Portal #5, #6, #7: Present Address (18) comes FIRST, then Permanent Address (19).
  /// Both have Area/Locality* and Village/City* mandatory.
  Widget _buildStep2Addresses() {
    return Form(
      key: _formKeys[1],
      child: Column(
        children: [
          SectionCard(
            title: '18. Present Address *',
            subtitle: 'Area/Locality* and Village/City* are mandatory',
            icon: Icons.location_on_outlined,
            child: _AddressFieldsGroup(
              ctrls: _presCtrls,
              isFullRequired: true,
              requireAreaAndVillage: true,
            ),
          ),
          SectionCard(
            title: '19. Permanent Address',
            icon: Icons.home_work_outlined,
            trailing: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text('Same', style: TextStyle(fontSize: 12.5)),
                Switch(
                  value: _samePermanentAsPresent,
                  onChanged: (val) {
                    setState(() {
                      _samePermanentAsPresent = val;
                      if (val) {
                        _permCtrls.fill(_presCtrls.toAddress());
                      }
                    });
                  },
                ),
              ],
            ),
            child: _samePermanentAsPresent
                ? Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: AppTheme.surfaceTint,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: const Text(
                      'Permanent address will be saved identical to Present Address.',
                      style: TextStyle(
                        fontSize: 13,
                        color: AppTheme.primaryNavy,
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                  )
                : _AddressFieldsGroup(
                    ctrls: _permCtrls,
                    isFullRequired: false,
                    requireAreaAndVillage: true,
                  ),
          ),
        ],
      ),
    );
  }

  Widget _buildStep3ExperienceAndNominee() {
    return Form(
      key: _formKeys[2],
      child: Column(
        children: [
          SectionCard(
            title: '20–23. Work Experience (Up to 4)',
            subtitle: 'Add previous employment details if experienced',
            icon: Icons.work_history_outlined,
            trailing: _visibleExpCount < 4
                ? TextButton.icon(
                    onPressed: () => setState(() => _visibleExpCount++),
                    icon: const Icon(Icons.add, size: 18),
                    label: const Text('Add Slot'),
                  )
                : null,
            child: Column(
              children: List.generate(_visibleExpCount, (idx) {
                final c = _expCtrls[idx];
                return Container(
                  margin: const EdgeInsets.only(bottom: 12),
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: AppTheme.canvasBg,
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: AppTheme.borderSlate),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Work Experience - ${idx + 1}',
                        style: const TextStyle(
                          fontWeight: FontWeight.w700,
                          color: AppTheme.primaryNavy,
                          fontSize: 13.5,
                        ),
                      ),
                      const SizedBox(height: 10),
                      TextFormField(
                        controller: c.orgCtrl,
                        decoration: const InputDecoration(
                          labelText: 'Name of the Organisation',
                        ),
                      ),
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: DatePickerField(
                              label: 'Working From',
                              value: c.fromDate,
                              onChanged: (v) => setState(() => c.fromDate = v),
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: DatePickerField(
                              label: 'Working To',
                              value: c.toDate,
                              onChanged: (v) => setState(() => c.toDate = v),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: TextFormField(
                              controller: c.desigCtrl,
                              decoration: const InputDecoration(
                                labelText: 'Designation',
                              ),
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: TextFormField(
                              controller: c.salaryCtrl,
                              keyboardType: TextInputType.number,
                              decoration: const InputDecoration(
                                labelText: 'Take Home Salary',
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      DropdownButtonFormField<String>(
                        value: c.reasonCtrl.text.isEmpty
                            ? null
                            : c.reasonCtrl.text,
                        isExpanded: true,
                        decoration: const InputDecoration(
                          labelText: 'Reason for Leaving',
                        ),
                        items: {
                          ..._leavingReasons,
                          if (c.reasonCtrl.text.isNotEmpty) c.reasonCtrl.text,
                        }
                            .map((r) =>
                                DropdownMenuItem(value: r, child: Text(r)))
                            .toList(),
                        onChanged: (v) {
                          if (v != null) {
                            setState(() => c.reasonCtrl.text = v);
                          }
                        },
                      ),
                    ],
                  ),
                );
              }),
            ),
          ),
          SectionCard(
            title: '24. Nominee Details *',
            icon: Icons.family_restroom_outlined,
            child: Column(
              children: [
                TextFormField(
                  controller: _nomineeNameCtrl,
                  textCapitalization: TextCapitalization.words,
                  decoration: const InputDecoration(
                    labelText: 'Nominee Name *',
                  ),
                  validator: (v) =>
                      (v == null || v.trim().isEmpty) ? 'Required' : null,
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: LabeledDropdown(
                        label: 'Relation',
                        isRequired: true,
                        value: _nomineeRelation,
                        items: _relations,
                        onChanged: (v) => setState(() => _nomineeRelation = v),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: DatePickerField(
                        label: 'Nominee DOB',
                        isRequired: true,
                        value: _nomineeDob,
                        lastDate: DateTime.now(),
                        onChanged: (v) => setState(() => _nomineeDob = v),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _nomineeAadharCtrl,
                        keyboardType: TextInputType.number,
                        inputFormatters: [
                          FilteringTextInputFormatter.digitsOnly,
                          LengthLimitingTextInputFormatter(12),
                        ],
                        decoration: const InputDecoration(
                          labelText: 'Nominee Aadhar *',
                        ),
                        validator: (v) =>
                            SecurityUtils.isValidAadhar(v ?? '')
                                ? null
                                : '12 digits required',
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: TextFormField(
                        controller: _nomineeMobileCtrl,
                        keyboardType: TextInputType.phone,
                        inputFormatters: [
                          FilteringTextInputFormatter.digitsOnly,
                          LengthLimitingTextInputFormatter(10),
                        ],
                        decoration: const InputDecoration(
                          labelText: 'Nominee Mobile *',
                        ),
                        validator: (v) =>
                            SecurityUtils.isValidMobile(v ?? '')
                                ? null
                                : '10 digits required',
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildStep4ReferencesAndBank() {
    final refCount = _filledReferenceCount;

    return Form(
      key: _formKeys[3],
      child: Column(
        children: [
          SectionCard(
            title: '25. Reference Contact Details (Any two must*)',
            subtitle:
                'Fill Name + 10-digit Mobile for any 2 references ($refCount/2 complete)',
            icon: Icons.contacts_outlined,
            trailing: Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(
                color: refCount >= 2 ? AppTheme.successBg : AppTheme.warningBg,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Text(
                '$refCount/2',
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                  color: refCount >= 2
                      ? AppTheme.successGreen
                      : AppTheme.warningAmber,
                ),
              ),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Family Member 1',
                    style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                const SizedBox(height: 8),
                TextFormField(
                  controller: _fam1NameCtrl,
                  onChanged: (_) => setState(() {}),
                  decoration: const InputDecoration(labelText: 'Relative Name'),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: LabeledDropdown(
                        label: 'Relation',
                        value: _fam1Rel,
                        items: _relations,
                        onChanged: (v) => setState(() => _fam1Rel = v),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextFormField(
                        controller: _fam1MobCtrl,
                        onChanged: (_) => setState(() {}),
                        keyboardType: TextInputType.phone,
                        inputFormatters: [
                          FilteringTextInputFormatter.digitsOnly,
                          LengthLimitingTextInputFormatter(10),
                        ],
                        decoration:
                            const InputDecoration(labelText: 'Mobile Number'),
                      ),
                    ),
                  ],
                ),
                const Divider(height: 24),
                const Text('Family Member 2',
                    style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                const SizedBox(height: 8),
                TextFormField(
                  controller: _fam2NameCtrl,
                  onChanged: (_) => setState(() {}),
                  decoration: const InputDecoration(labelText: 'Relative Name'),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: LabeledDropdown(
                        label: 'Relation',
                        value: _fam2Rel,
                        items: _relations,
                        onChanged: (v) => setState(() => _fam2Rel = v),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextFormField(
                        controller: _fam2MobCtrl,
                        onChanged: (_) => setState(() {}),
                        keyboardType: TextInputType.phone,
                        inputFormatters: [
                          FilteringTextInputFormatter.digitsOnly,
                          LengthLimitingTextInputFormatter(10),
                        ],
                        decoration:
                            const InputDecoration(labelText: 'Mobile Number'),
                      ),
                    ),
                  ],
                ),
                const Divider(height: 24),
                const Text('Neighbour Details',
                    style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _neighbourNameCtrl,
                        onChanged: (_) => setState(() {}),
                        decoration:
                            const InputDecoration(labelText: 'Neighbour Name'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextFormField(
                        controller: _neighbourMobCtrl,
                        onChanged: (_) => setState(() {}),
                        keyboardType: TextInputType.phone,
                        inputFormatters: [
                          FilteringTextInputFormatter.digitsOnly,
                          LengthLimitingTextInputFormatter(10),
                        ],
                        decoration:
                            const InputDecoration(labelText: 'Mobile Number'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                TextFormField(
                  controller: _neighbourAddrCtrl,
                  decoration:
                      const InputDecoration(labelText: 'Neighbour Address'),
                ),
                const Divider(height: 24),
                const Text('Friend Details',
                    style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _friendNameCtrl,
                        onChanged: (_) => setState(() {}),
                        decoration:
                            const InputDecoration(labelText: 'Friend Name'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextFormField(
                        controller: _friendMobCtrl,
                        onChanged: (_) => setState(() {}),
                        keyboardType: TextInputType.phone,
                        inputFormatters: [
                          FilteringTextInputFormatter.digitsOnly,
                          LengthLimitingTextInputFormatter(10),
                        ],
                        decoration:
                            const InputDecoration(labelText: 'Mobile Number'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                TextFormField(
                  controller: _friendAddrCtrl,
                  decoration:
                      const InputDecoration(labelText: 'Friend Address'),
                ),
              ],
            ),
          ),
          SectionCard(
            title: '26–28. EPF UAN, EPF No, ESI & Health Insurance',
            icon: Icons.health_and_safety_outlined,
            child: Column(
              children: [
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _epfUanCtrl,
                        decoration: const InputDecoration(
                            labelText: '26. EPF UAN Number'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextFormField(
                        controller: _epfNoCtrl,
                        decoration: const InputDecoration(
                            labelText: 'EPF No'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _esiCtrl,
                  decoration:
                      const InputDecoration(labelText: '27. ESI Number'),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _insCompCtrl,
                  decoration: const InputDecoration(
                    labelText: '28. Insurance Company Name',
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _insNoCtrl,
                        decoration: const InputDecoration(
                          labelText: 'Insurance Number',
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: DatePickerField(
                        label: 'Policy Expiry Date',
                        value: _insExpiry,
                        onChanged: (v) => setState(() => _insExpiry = v),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                DocumentUploadTile(
                  label: 'Policy Copy Attachment',
                  docKey: DocumentKeys.insurancePolicy,
                  folderKey: _draftFolderKey,
                  attachment: _attachments[DocumentKeys.insurancePolicy],
                  onUploaded: (att) => setState(
                      () => _attachments[DocumentKeys.insurancePolicy] = att),
                  onRemoved: () => setState(
                      () => _attachments.remove(DocumentKeys.insurancePolicy)),
                ),
              ],
            ),
          ),
          SectionCard(
            title: '29. Bank Account & UPI Details',
            icon: Icons.account_balance_outlined,
            child: Column(
              children: [
                TextFormField(
                  controller: _bankNameCtrl,
                  decoration: const InputDecoration(labelText: 'Bank Name'),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _bankAcCtrl,
                  keyboardType: TextInputType.number,
                  decoration:
                      const InputDecoration(labelText: 'Bank Account Number'),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _bankHolderCtrl,
                  textCapitalization: TextCapitalization.words,
                  decoration:
                      const InputDecoration(labelText: 'Account Holder Name'),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _bankIfscCtrl,
                        textCapitalization: TextCapitalization.characters,
                        decoration:
                            const InputDecoration(labelText: 'IFSC Code'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextFormField(
                        controller: _bankBranchCtrl,
                        decoration:
                            const InputDecoration(labelText: 'Branch Name'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _upiCtrl,
                  decoration: const InputDecoration(
                    labelText: 'UPI No / ID (Optional)',
                    hintText: 'e.g. 9876543210@upi or name@okaxis',
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildStep5Documents() {
    final medValid = SecurityUtils.isWithinSixMonths(_medicalDate);
    final bgvValid = SecurityUtils.isWithinSixMonths(_bgvDate);

    return Form(
      key: _formKeys[4],
      child: Column(
        children: [
          SectionCard(
            title: '30–31. Medical & Police (BGV) Verification (Optional)',
            subtitle: 'Certificates are valid for 6 months from issued date',
            icon: Icons.verified_user_outlined,
            child: Column(
              children: [
                DatePickerField(
                  label: '30. Medical Certificate Issued Date',
                  value: _medicalDate,
                  lastDate: DateTime.now(),
                  onChanged: (v) => setState(() => _medicalDate = v),
                ),
                if (_medicalDate.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 6, bottom: 8),
                    child: _ValidityBanner(
                      isValid: medValid,
                      issuedDate: _medicalDate,
                    ),
                  )
                else
                  const SizedBox(height: 10),
                DocumentUploadTile(
                  label: 'Medical Certificate Attachment',
                  isRequired: false,
                  docKey: DocumentKeys.medicalCert,
                  folderKey: _draftFolderKey,
                  attachment: _attachments[DocumentKeys.medicalCert],
                  onUploaded: (att) => setState(
                      () => _attachments[DocumentKeys.medicalCert] = att),
                  onRemoved: () => setState(
                      () => _attachments.remove(DocumentKeys.medicalCert)),
                ),
                const Divider(height: 22),
                DatePickerField(
                  label: '31. Police (BGV) Issued Date',
                  value: _bgvDate,
                  lastDate: DateTime.now(),
                  onChanged: (v) => setState(() => _bgvDate = v),
                ),
                if (_bgvDate.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 6, bottom: 8),
                    child: _ValidityBanner(
                      isValid: bgvValid,
                      issuedDate: _bgvDate,
                    ),
                  )
                else
                  const SizedBox(height: 10),
                DocumentUploadTile(
                  label: 'Police (BGV) Attachment',
                  isRequired: false,
                  docKey: DocumentKeys.bgvCert,
                  folderKey: _draftFolderKey,
                  attachment: _attachments[DocumentKeys.bgvCert],
                  onUploaded: (att) =>
                      setState(() => _attachments[DocumentKeys.bgvCert] = att),
                  onRemoved: () =>
                      setState(() => _attachments.remove(DocumentKeys.bgvCert)),
                ),
              ],
            ),
          ),
          SectionCard(
            title: '33–34. Mandatory Photo & Aadhar Uploads',
            icon: Icons.camera_front_outlined,
            child: Column(
              children: [
                DocumentUploadTile(
                  label: '33. Employee Half size Photo (for ID Card)',
                  isRequired: true,
                  docKey: DocumentKeys.employeePhoto,
                  folderKey: _draftFolderKey,
                  attachment: _attachments[DocumentKeys.employeePhoto],
                  onUploaded: (att) => setState(
                      () => _attachments[DocumentKeys.employeePhoto] = att),
                  onRemoved: () => setState(
                      () => _attachments.remove(DocumentKeys.employeePhoto)),
                ),
                DocumentUploadTile(
                  label: '34. Aadhar Card Frontside',
                  isRequired: true,
                  docKey: DocumentKeys.aadharFront,
                  folderKey: _draftFolderKey,
                  attachment: _attachments[DocumentKeys.aadharFront],
                  onUploaded: (att) => setState(
                      () => _attachments[DocumentKeys.aadharFront] = att),
                  onRemoved: () => setState(
                      () => _attachments.remove(DocumentKeys.aadharFront)),
                ),
                DocumentUploadTile(
                  label: '34. Aadhar Card Backside',
                  isRequired: true,
                  docKey: DocumentKeys.aadharBack,
                  folderKey: _draftFolderKey,
                  attachment: _attachments[DocumentKeys.aadharBack],
                  onUploaded: (att) => setState(
                      () => _attachments[DocumentKeys.aadharBack] = att),
                  onRemoved: () => setState(
                      () => _attachments.remove(DocumentKeys.aadharBack)),
                ),
              ],
            ),
          ),
          SectionCard(
            title: '32 & 35–40. Supporting Attachments (Any 2 Must*)',
            subtitle:
                'Uploaded: $_optionalAttachedCount / 2 minimum required',
            icon: Icons.folder_copy_outlined,
            trailing: Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(
                color: _optionalAttachedCount >= 2
                    ? AppTheme.successBg
                    : AppTheme.warningBg,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Text(
                '$_optionalAttachedCount/2',
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                  color: _optionalAttachedCount >= 2
                      ? AppTheme.successGreen
                      : AppTheme.warningAmber,
                ),
              ),
            ),
            child: Column(
              children: DocumentKeys.optionalSupportingKeys.map((key) {
                return DocumentUploadTile(
                  label: DocumentKeys.labels[key] ?? key,
                  docKey: key,
                  folderKey: _draftFolderKey,
                  attachment: _attachments[key],
                  onUploaded: (att) =>
                      setState(() => _attachments[key] = att),
                  onRemoved: () => setState(() => _attachments.remove(key)),
                );
              }).toList(),
            ),
          ),
        ],
      ),
    );
  }

  /// User Portal #13: Full Detailed Review before submitting for Admin Approval.
  Widget _buildStep6Review() {
    final errors = _validateAllBeforeSubmit();
    final age = SecurityUtils.calculateAge(_dob);
    final pres = _presCtrls.toAddress();
    final perm = _samePermanentAsPresent ? pres : _permCtrls.toAddress();
    final exps = _expCtrls
        .take(_visibleExpCount)
        .map((c) => c.toWorkExperience(''))
        .where((e) => e.hasAnyValue)
        .toList();

    return Column(
      children: [
        SectionCard(
          title: 'Pre-Submit Verification Checklist',
          icon: Icons.fact_check_outlined,
          child: errors.isEmpty
              ? Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: AppTheme.successBg,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: const Row(
                    children: [
                      Icon(Icons.check_circle, color: AppTheme.successGreen),
                      SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          'All mandatory fields and attachments are complete. Ready to submit for Admin Approval.',
                          style: TextStyle(
                            color: AppTheme.successGreen,
                            fontWeight: FontWeight.w600,
                            fontSize: 13,
                          ),
                        ),
                      ),
                    ],
                  ),
                )
              : Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: errors
                      .map((e) => Padding(
                            padding: const EdgeInsets.only(bottom: 6),
                            child: Row(
                              children: [
                                const Icon(Icons.warning_amber_rounded,
                                    color: AppTheme.dangerRed, size: 18),
                                const SizedBox(width: 8),
                                Expanded(
                                  child: Text(
                                    e,
                                    style: const TextStyle(
                                      color: AppTheme.dangerRed,
                                      fontSize: 13,
                                      fontWeight: FontWeight.w500,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ))
                      .toList(),
                ),
        ),
        SectionCard(
          title: '1–17. Full Personal & Client Details',
          icon: Icons.person_outline_rounded,
          child: Column(
            children: [
              _summaryRow('Full Name (Aadhar)', _nameCtrl.text),
              _summaryRow('Company Under', _selectedCompanyName()),
              _summaryRow('Client Name', _selectedClientName()),
              _summaryRow('Site / Unit Name', _selectedSiteName()),
              _summaryRow('Designation', _designation),
              _summaryRow(
                  'Joining Date', SecurityUtils.formatDisplayDate(_joiningDate)),
              _summaryRow('Gender / Marital', '$_gender / $_maritalStatus'),
              _summaryRow('Father Name', _fatherCtrl.text),
              if (_needsHusbandName)
                _summaryRow('Husband Name', _husbandCtrl.text),
              _summaryRow('Mother Name', _motherCtrl.text),
              _summaryRow('Aadhar Number', _aadharCtrl.text),
              _summaryRow('Mobile / Email', '${_mobileCtrl.text} | ${_emailCtrl.text}'),
              _summaryRow('DOB / Age',
                  '${SecurityUtils.formatDisplayDate(_dob)} (${age ?? '-'} yrs)'),
              _summaryRow('Education', _education),
              _summaryRow('Mother Tongue / Religion', '$_motherTongue / $_religion'),
              _summaryRow('Height / Weight / Blood',
                  '${_heightCtrl.text} / ${_weightCtrl.text} / $_bloodGroup'),
              _summaryRow('ID Mark 1', _idMark1Ctrl.text),
              _summaryRow('ID Mark 2', _idMark2Ctrl.text),
            ],
          ),
        ),
        SectionCard(
          title: '18–19. Present & Permanent Addresses',
          icon: Icons.location_on_outlined,
          child: Column(
            children: [
              _summaryRow('Present Address', pres.formattedSingleLine()),
              _summaryRow('Pres. Police Station', pres.policeStation),
              _summaryRow('Pres. Stay Period', '${pres.stayFrom} to ${pres.stayTo}'),
              const Divider(height: 16),
              _summaryRow(
                  'Permanent Address',
                  _samePermanentAsPresent
                      ? 'Same as Present Address'
                      : perm.formattedSingleLine()),
              _summaryRow('Perm. Police Station', perm.policeStation),
              _summaryRow('Perm. Stay Period', '${perm.stayFrom} to ${perm.stayTo}'),
            ],
          ),
        ),
        SectionCard(
          title: '20–24. Work Experience & Nominee',
          icon: Icons.work_outline,
          child: Column(
            children: [
              if (exps.isEmpty)
                _summaryRow('Work Experience', 'Fresher / None')
              else
                ...exps.map((w) => _summaryRow(
                      'Experience ${w.slotIndex}',
                      '${w.organisationName} (${w.designation}, ${w.fromDate} to ${w.toDate}, Take Home: ${w.takeHomeSalary})',
                    )),
              const Divider(height: 16),
              _summaryRow('Nominee Name', _nomineeNameCtrl.text),
              _summaryRow('Nominee Relation', _nomineeRelation),
              _summaryRow('Nominee Aadhar', _nomineeAadharCtrl.text),
              _summaryRow(
                  'Nominee DOB', SecurityUtils.formatDisplayDate(_nomineeDob)),
              _summaryRow('Nominee Mobile', _nomineeMobileCtrl.text),
            ],
          ),
        ),
        SectionCard(
          title: '25–29. References, Statutory & Bank/UPI',
          icon: Icons.account_balance_outlined,
          child: Column(
            children: [
              _summaryRow('Family Ref 1',
                  '${_fam1NameCtrl.text} ($_fam1Rel) - ${_fam1MobCtrl.text}'),
              _summaryRow('Family Ref 2',
                  '${_fam2NameCtrl.text} ($_fam2Rel) - ${_fam2MobCtrl.text}'),
              _summaryRow('Neighbour Ref',
                  '${_neighbourNameCtrl.text} - ${_neighbourMobCtrl.text} (${_neighbourAddrCtrl.text})'),
              _summaryRow('Friend Ref',
                  '${_friendNameCtrl.text} - ${_friendMobCtrl.text} (${_friendAddrCtrl.text})'),
              const Divider(height: 16),
              _summaryRow('EPF UAN / EPF No',
                  '${_epfUanCtrl.text} / ${_epfNoCtrl.text}'),
              _summaryRow('ESI Number', _esiCtrl.text),
              _summaryRow('Health Insurance',
                  '${_insCompCtrl.text} • ${_insNoCtrl.text} (Exp: ${SecurityUtils.formatDisplayDate(_insExpiry)})'),
              _summaryRow('Bank Name & Branch',
                  '${_bankNameCtrl.text} (${_bankBranchCtrl.text})'),
              _summaryRow('Bank AC & IFSC',
                  '${_bankAcCtrl.text} • ${_bankIfscCtrl.text}'),
              _summaryRow('Account Holder', _bankHolderCtrl.text),
              _summaryRow('UPI No / ID', _upiCtrl.text),
            ],
          ),
        ),
        SectionCard(
          title: '30–40. Verifications & Uploaded Documents',
          icon: Icons.folder_open_outlined,
          child: Column(
            children: [
              _summaryRow('Medical Date',
                  SecurityUtils.formatDisplayDate(_medicalDate)),
              _summaryRow(
                  'BGV Date', SecurityUtils.formatDisplayDate(_bgvDate)),
              _summaryRow(
                'Attached Docs (${_attachments.length})',
                _attachments.keys
                    .map((k) => DocumentKeys.labels[k] ?? k)
                    .join(', '),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _summaryRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 132,
            child: Text(
              label,
              style: const TextStyle(
                fontSize: 12,
                color: AppTheme.textSecondary,
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
          Expanded(
            child: Text(
              value.trim().isEmpty ? '-' : value,
              style: const TextStyle(
                fontSize: 12.5,
                color: AppTheme.textPrimary,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _ValidityBanner extends StatelessWidget {
  const _ValidityBanner({required this.isValid, required this.issuedDate});

  final bool isValid;
  final String issuedDate;

  @override
  Widget build(BuildContext context) {
    final expiry = SecurityUtils.sixMonthExpiryDate(issuedDate);
    final expiryStr = expiry == null
        ? '-'
        : SecurityUtils.formatDisplayDate(
            expiry.toIso8601String().split('T').first);

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
      decoration: BoxDecoration(
        color: isValid ? AppTheme.successBg : AppTheme.dangerBg,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        children: [
          Icon(
            isValid ? Icons.verified_rounded : Icons.error_outline,
            size: 16,
            color: isValid ? AppTheme.successGreen : AppTheme.dangerRed,
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              isValid
                  ? 'Valid (6-month window until $expiryStr)'
                  : 'Expired! 6-month validity ended on $expiryStr',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: isValid ? AppTheme.successGreen : AppTheme.dangerRed,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _AddressControllers {
  final houseNo = TextEditingController();
  final building = TextEditingController();
  final street = TextEditingController();
  final area = TextEditingController();
  final state = TextEditingController();
  final district = TextEditingController();
  final mandal = TextEditingController();
  final village = TextEditingController();
  final pinCode = TextEditingController();
  final policeStation = TextEditingController();
  String stayFrom = '';
  String stayTo = '';

  void fill(AddressDetails a) {
    houseNo.text = a.houseNo;
    building.text = a.buildingName;
    street.text = a.street;
    area.text = a.area;
    state.text = a.state;
    district.text = a.district;
    mandal.text = a.mandal;
    village.text = a.village;
    pinCode.text = a.pinCode;
    policeStation.text = a.policeStation;
    stayFrom = a.stayFrom;
    stayTo = a.stayTo;
  }

  AddressDetails toAddress() => AddressDetails(
        houseNo: houseNo.text.trim(),
        buildingName: building.text.trim(),
        street: street.text.trim(),
        area: area.text.trim(),
        state: state.text.trim(),
        district: district.text.trim(),
        mandal: mandal.text.trim(),
        village: village.text.trim(),
        pinCode: pinCode.text.trim(),
        policeStation: policeStation.text.trim(),
        stayFrom: stayFrom,
        stayTo: stayTo,
      );

  void dispose() {
    houseNo.dispose();
    building.dispose();
    street.dispose();
    area.dispose();
    state.dispose();
    district.dispose();
    mandal.dispose();
    village.dispose();
    pinCode.dispose();
    policeStation.dispose();
  }
}

class _AddressFieldsGroup extends StatefulWidget {
  const _AddressFieldsGroup({
    required this.ctrls,
    required this.isFullRequired,
    this.requireAreaAndVillage = true,
  });

  final _AddressControllers ctrls;
  final bool isFullRequired;
  final bool requireAreaAndVillage;

  @override
  State<_AddressFieldsGroup> createState() => _AddressFieldsGroupState();
}

class _AddressFieldsGroupState extends State<_AddressFieldsGroup> {
  @override
  Widget build(BuildContext context) {
    final c = widget.ctrls;
    return Column(
      children: [
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: c.houseNo,
                decoration: const InputDecoration(labelText: 'House / Flat No'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: TextFormField(
                controller: c.building,
                decoration: const InputDecoration(labelText: 'Building Name'),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: c.street,
                decoration: const InputDecoration(labelText: 'Street'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: TextFormField(
                controller: c.area,
                decoration: InputDecoration(
                  labelText: widget.requireAreaAndVillage
                      ? 'Area / Locality *'
                      : 'Area / Locality',
                ),
                validator: widget.requireAreaAndVillage
                    ? (v) =>
                        (v == null || v.trim().isEmpty) ? 'Required' : null
                    : null,
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: c.village,
                decoration: InputDecoration(
                  labelText: widget.requireAreaAndVillage
                      ? 'Village / City *'
                      : 'Village / City',
                ),
                validator: widget.requireAreaAndVillage
                    ? (v) =>
                        (v == null || v.trim().isEmpty) ? 'Required' : null
                    : null,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: TextFormField(
                controller: c.mandal,
                decoration: const InputDecoration(labelText: 'Mandal / Tehsil'),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: c.district,
                decoration: const InputDecoration(labelText: 'District'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: TextFormField(
                controller: c.state,
                decoration: InputDecoration(
                  labelText: widget.isFullRequired ? 'State *' : 'State',
                ),
                validator: widget.isFullRequired
                    ? (v) =>
                        (v == null || v.trim().isEmpty) ? 'Required' : null
                    : null,
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: c.pinCode,
                keyboardType: TextInputType.number,
                inputFormatters: [
                  FilteringTextInputFormatter.digitsOnly,
                  LengthLimitingTextInputFormatter(6),
                ],
                decoration: InputDecoration(
                  labelText: widget.isFullRequired ? 'Pin Code *' : 'Pin Code',
                ),
                validator: widget.isFullRequired
                    ? (v) => SecurityUtils.isValidPinCode(v ?? '')
                        ? null
                        : '6-digit PIN required'
                    : null,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: TextFormField(
                controller: c.policeStation,
                decoration:
                    const InputDecoration(labelText: 'Police Station Limits'),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: DatePickerField(
                label: 'Stay From',
                value: c.stayFrom,
                onChanged: (v) => setState(() => c.stayFrom = v),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: DatePickerField(
                label: 'Stay To',
                value: c.stayTo,
                onChanged: (v) => setState(() => c.stayTo = v),
              ),
            ),
          ],
        ),
      ],
    );
  }
}

class _WorkExpControllers {
  _WorkExpControllers(this.slotIndex);

  final int slotIndex;
  final orgCtrl = TextEditingController();
  final desigCtrl = TextEditingController();
  final salaryCtrl = TextEditingController();
  final reasonCtrl = TextEditingController();
  String fromDate = '';
  String toDate = '';

  void fill(WorkExperience w) {
    orgCtrl.text = w.organisationName;
    fromDate = w.fromDate;
    toDate = w.toDate;
    desigCtrl.text = w.designation;
    salaryCtrl.text = w.takeHomeSalary;
    reasonCtrl.text = w.reasonForLeaving;
  }

  WorkExperience toWorkExperience(String empId) => WorkExperience(
        employeeId: empId,
        slotIndex: slotIndex,
        organisationName: orgCtrl.text.trim(),
        fromDate: fromDate,
        toDate: toDate,
        designation: desigCtrl.text.trim(),
        takeHomeSalary: salaryCtrl.text.trim(),
        reasonForLeaving: reasonCtrl.text.trim(),
      );

  void dispose() {
    orgCtrl.dispose();
    desigCtrl.dispose();
    salaryCtrl.dispose();
    reasonCtrl.dispose();
  }
}
