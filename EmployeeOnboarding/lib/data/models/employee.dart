/// Structured address used for Permanent and Present addresses.
class AddressDetails {
  const AddressDetails({
    this.houseNo = '',
    this.buildingName = '',
    this.street = '',
    this.area = '',
    this.state = '',
    this.district = '',
    this.mandal = '',
    this.village = '',
    this.pinCode = '',
    this.policeStation = '',
    this.stayFrom = '',
    this.stayTo = '',
  });

  final String houseNo;
  final String buildingName;
  final String street;
  final String area;
  final String state;
  final String district;
  final String mandal;
  final String village;
  final String pinCode;
  final String policeStation;
  final String stayFrom;
  final String stayTo;

  bool get isEmpty =>
      houseNo.isEmpty &&
      buildingName.isEmpty &&
      street.isEmpty &&
      area.isEmpty &&
      state.isEmpty &&
      district.isEmpty &&
      mandal.isEmpty &&
      village.isEmpty &&
      pinCode.isEmpty &&
      policeStation.isEmpty;

  String formattedSingleLine() {
    final parts = [
      houseNo,
      buildingName,
      street,
      area,
      village,
      mandal,
      district,
      state,
      if (pinCode.isNotEmpty) 'PIN: $pinCode',
    ].where((e) => e.trim().isNotEmpty).toList();
    return parts.isEmpty ? '-' : parts.join(', ');
  }

  AddressDetails copyWith({
    String? houseNo,
    String? buildingName,
    String? street,
    String? area,
    String? state,
    String? district,
    String? mandal,
    String? village,
    String? pinCode,
    String? policeStation,
    String? stayFrom,
    String? stayTo,
  }) {
    return AddressDetails(
      houseNo: houseNo ?? this.houseNo,
      buildingName: buildingName ?? this.buildingName,
      street: street ?? this.street,
      area: area ?? this.area,
      state: state ?? this.state,
      district: district ?? this.district,
      mandal: mandal ?? this.mandal,
      village: village ?? this.village,
      pinCode: pinCode ?? this.pinCode,
      policeStation: policeStation ?? this.policeStation,
      stayFrom: stayFrom ?? this.stayFrom,
      stayTo: stayTo ?? this.stayTo,
    );
  }

  Map<String, dynamic> toPrefixedMap(String prefix) {
    return {
      '${prefix}_house_no': houseNo,
      '${prefix}_building': buildingName,
      '${prefix}_street': street,
      '${prefix}_area': area,
      '${prefix}_state': state,
      '${prefix}_district': district,
      '${prefix}_mandal': mandal,
      '${prefix}_village': village,
      '${prefix}_pin_code': pinCode,
      '${prefix}_police_station': policeStation,
      '${prefix}_stay_from': stayFrom,
      '${prefix}_stay_to': stayTo,
    };
  }

  factory AddressDetails.fromPrefixedMap(Map<String, dynamic> map, String prefix) {
    return AddressDetails(
      houseNo: (map['${prefix}_house_no'] ?? '') as String,
      buildingName: (map['${prefix}_building'] ?? '') as String,
      street: (map['${prefix}_street'] ?? '') as String,
      area: (map['${prefix}_area'] ?? '') as String,
      state: (map['${prefix}_state'] ?? '') as String,
      district: (map['${prefix}_district'] ?? '') as String,
      mandal: (map['${prefix}_mandal'] ?? '') as String,
      village: (map['${prefix}_village'] ?? '') as String,
      pinCode: (map['${prefix}_pin_code'] ?? '') as String,
      policeStation: (map['${prefix}_police_station'] ?? '') as String,
      stayFrom: (map['${prefix}_stay_from'] ?? '') as String,
      stayTo: (map['${prefix}_stay_to'] ?? '') as String,
    );
  }
}

/// Work experience row (up to 4 entries per employee as specified in the PDF).
class WorkExperience {
  const WorkExperience({
    this.id,
    this.employeeId = '',
    this.slotIndex = 1,
    this.organisationName = '',
    this.fromDate = '',
    this.toDate = '',
    this.designation = '',
    this.takeHomeSalary = '',
    this.reasonForLeaving = '',
  });

  final int? id;
  final String employeeId;
  final int slotIndex;
  final String organisationName;
  final String fromDate;
  final String toDate;
  final String designation;
  final String takeHomeSalary;
  final String reasonForLeaving;

  bool get hasAnyValue =>
      organisationName.trim().isNotEmpty ||
      fromDate.trim().isNotEmpty ||
      toDate.trim().isNotEmpty ||
      designation.trim().isNotEmpty ||
      takeHomeSalary.trim().isNotEmpty ||
      reasonForLeaving.trim().isNotEmpty;

  Map<String, dynamic> toMap(String empId) {
    return {
      if (id != null) 'id': id,
      'employee_id': empId,
      'slot_index': slotIndex,
      'organisation_name': organisationName,
      'from_date': fromDate,
      'to_date': toDate,
      'designation': designation,
      'take_home_salary': takeHomeSalary,
      'reason_for_leaving': reasonForLeaving,
    };
  }

  factory WorkExperience.fromMap(Map<String, dynamic> map) {
    return WorkExperience(
      id: map['id'] as int?,
      employeeId: (map['employee_id'] ?? '') as String,
      slotIndex: (map['slot_index'] ?? 1) as int,
      organisationName: (map['organisation_name'] ?? '') as String,
      fromDate: (map['from_date'] ?? '') as String,
      toDate: (map['to_date'] ?? '') as String,
      designation: (map['designation'] ?? '') as String,
      takeHomeSalary: (map['take_home_salary'] ?? '') as String,
      reasonForLeaving: (map['reason_for_leaving'] ?? '') as String,
    );
  }
}

/// Document attachment keys covering items 30-40 in Onboarding App.pdf.
class DocumentKeys {
  DocumentKeys._();

  static const employeePhoto = 'employee_photo';
  static const aadharFront = 'aadhar_front';
  static const aadharBack = 'aadhar_back';
  static const medicalCert = 'medical_certificate';
  static const bgvCert = 'police_bgv_certificate';
  static const insurancePolicy = 'insurance_policy';

  // Optional pool (at least 2 required per item 32)
  static const currentBill = 'current_bill';
  static const educationCert = 'education_certificate';
  static const regionCardFront = 'region_card_front';
  static const regionCardBack = 'region_card_back';
  static const voterIdFront = 'voter_id_front';
  static const voterIdBack = 'voter_id_back';
  static const panCard = 'pan_card';
  static const bankPassbook = 'bank_passbook';
  static const cancelledCheque = 'cancelled_cheque';

  static const List<String> optionalSupportingKeys = [
    currentBill,
    educationCert,
    regionCardFront,
    regionCardBack,
    voterIdFront,
    voterIdBack,
    panCard,
    bankPassbook,
    cancelledCheque,
  ];

  static const Map<String, String> labels = {
    employeePhoto: 'Employee Half size Photo (for ID Card)*',
    aadharFront: 'Aadhar Card Frontside*',
    aadharBack: 'Aadhar Card Backside*',
    medicalCert: 'Medical Certificate',
    bgvCert: 'Police (BGV) Verification',
    insurancePolicy: 'Health Insurance Policy Copy',
    currentBill: 'Current Bill',
    educationCert: 'Education Certificate',
    regionCardFront: 'Region Card Frontside',
    regionCardBack: 'Region Card Backside',
    voterIdFront: 'Voter ID Frontside',
    voterIdBack: 'Voter ID Backside',
    panCard: 'PAN Card',
    bankPassbook: 'Bank Passbook',
    cancelledCheque: 'Cancelled Cheque',
  };
}

/// Stored document attachment metadata (relative path inside app storage).
class EmployeeAttachment {
  const EmployeeAttachment({
    this.id,
    this.employeeId = '',
    required this.docKey,
    required this.relativePath,
    this.originalName = '',
    this.uploadedAt = '',
  });

  final int? id;
  final String employeeId;
  final String docKey;
  final String relativePath;
  final String originalName;
  final String uploadedAt;

  Map<String, dynamic> toMap(String empId) {
    return {
      if (id != null) 'id': id,
      'employee_id': empId,
      'doc_key': docKey,
      'relative_path': relativePath,
      'original_name': originalName,
      'uploaded_at': uploadedAt,
    };
  }

  factory EmployeeAttachment.fromMap(Map<String, dynamic> map) {
    return EmployeeAttachment(
      id: map['id'] as int?,
      employeeId: (map['employee_id'] ?? '') as String,
      docKey: (map['doc_key'] ?? '') as String,
      relativePath: (map['relative_path'] ?? '') as String,
      originalName: (map['original_name'] ?? '') as String,
      uploadedAt: (map['uploaded_at'] ?? '') as String,
    );
  }
}

/// Complete Employee Onboarding record covering all 40 PDF items + exit/F&F data.
class Employee {
  const Employee({
    this.id,
    required this.employeeId,
    required this.fullName,
    required this.gender,
    required this.maritalStatus,
    required this.fatherName,
    this.husbandName = '',
    required this.aadharNumber,
    required this.mobileNumber,
    this.email = '',
    required this.dob,
    required this.age,
    this.motherName = '',
    this.educationalQualification = '',
    required this.motherTongue,
    this.religion = '',
    this.height = '',
    this.weight = '',
    this.bloodGroup = '',
    this.identificationMark1 = '',
    this.identificationMark2 = '',
    this.samePresentAddress = false,
    this.permanentAddress = const AddressDetails(),
    this.presentAddress = const AddressDetails(),
    this.workExperiences = const [],
    required this.nomineeName,
    required this.nomineeRelation,
    required this.nomineeAadhar,
    required this.nomineeDob,
    required this.nomineeMobile,
    this.family1Name = '',
    this.family1Relation = '',
    this.family1Mobile = '',
    this.family2Name = '',
    this.family2Relation = '',
    this.family2Mobile = '',
    this.neighbourName = '',
    this.neighbourMobile = '',
    this.neighbourAddress = '',
    this.friendName = '',
    this.friendMobile = '',
    this.friendAddress = '',
    this.epfUan = '',
    this.epfNo = '',
    this.esiNumber = '',
    this.insuranceCompany = '',
    this.insuranceNumber = '',
    this.insuranceExpiry = '',
    this.bankName = '',
    this.bankAccountNo = '',
    this.bankHolderName = '',
    this.bankIfsc = '',
    this.bankBranch = '',
    this.upiId = '',
    this.medicalIssuedDate = '',
    this.bgvIssuedDate = '',
    this.attachments = const {},
    this.companyId,
    this.companyName = '',
    this.clientId,
    this.clientName = '',
    this.siteId,
    this.siteName = '',
    this.designation = '',
    this.joiningDate = '',
    this.status = 'active',
    this.approvalStatus = 'pending',
    this.submissionRef = '',
    this.approvedBy = '',
    this.approvedAt = '',
    this.rejectedReason = '',
    this.leftDate = '',
    this.leftReason = '',
    this.fnfStatus = 'Pending',
    this.fnfAmount = '',
    this.fnfNotes = '',
    this.createdBy = '',
    this.createdAt = '',
    this.updatedBy = '',
    this.updatedAt = '',
  });

  final int? id;
  final String employeeId;
  final String fullName;
  final String gender;
  final String maritalStatus;
  final String fatherName;
  final String husbandName;
  final String aadharNumber;
  final String mobileNumber;
  final String email;
  final String dob; // yyyy-MM-dd
  final int age;
  final String motherName;
  final String educationalQualification;
  final String motherTongue;
  final String religion;
  final String height;
  final String weight;
  final String bloodGroup;
  final String identificationMark1;
  final String identificationMark2;
  final bool samePresentAddress;
  final AddressDetails permanentAddress;
  final AddressDetails presentAddress;
  final List<WorkExperience> workExperiences;
  final String nomineeName;
  final String nomineeRelation;
  final String nomineeAadhar;
  final String nomineeDob;
  final String nomineeMobile;
  final String family1Name;
  final String family1Relation;
  final String family1Mobile;
  final String family2Name;
  final String family2Relation;
  final String family2Mobile;
  final String neighbourName;
  final String neighbourMobile;
  final String neighbourAddress;
  final String friendName;
  final String friendMobile;
  final String friendAddress;
  final String epfUan;
  final String epfNo;
  final String esiNumber;
  final String insuranceCompany;
  final String insuranceNumber;
  final String insuranceExpiry;
  final String bankName;
  final String bankAccountNo;
  final String bankHolderName;
  final String bankIfsc;
  final String bankBranch;
  final String upiId;
  final String medicalIssuedDate;
  final String bgvIssuedDate;
  final Map<String, EmployeeAttachment> attachments;
  final int? companyId;
  final String companyName;
  final int? clientId;
  final String clientName;
  final int? siteId;
  final String siteName;
  final String designation;
  final String joiningDate;
  final String status; // 'active' | 'left'
  final String approvalStatus; // 'pending' | 'approved' | 'rejected'
  final String submissionRef;
  final String approvedBy;
  final String approvedAt;
  final String rejectedReason;
  final String leftDate;
  final String leftReason;
  final String fnfStatus; // 'Pending' | 'Processed' | 'Settled'
  final String fnfAmount;
  final String fnfNotes;
  final String createdBy;
  final String createdAt;
  final String updatedBy;
  final String updatedAt;

  bool get isLeft => status.toLowerCase() == 'left';
  bool get isPendingApproval => approvalStatus.toLowerCase() == 'pending';
  bool get isApproved => approvalStatus.toLowerCase() == 'approved';
  bool get isRejected => approvalStatus.toLowerCase() == 'rejected';
  String get displayCode => employeeId.isNotEmpty ? employeeId : submissionRef;

  int get referenceContactCount {
    int count = 0;
    if (family1Name.trim().isNotEmpty && family1Mobile.trim().isNotEmpty) {
      count++;
    }
    if (family2Name.trim().isNotEmpty && family2Mobile.trim().isNotEmpty) {
      count++;
    }
    if (neighbourName.trim().isNotEmpty && neighbourMobile.trim().isNotEmpty) {
      count++;
    }
    if (friendName.trim().isNotEmpty && friendMobile.trim().isNotEmpty) {
      count++;
    }
    return count;
  }

  String? get photoRelativePath => attachments[DocumentKeys.employeePhoto]?.relativePath;

  int get optionalAttachmentCount => DocumentKeys.optionalSupportingKeys
      .where((k) => attachments.containsKey(k))
      .length;

  Employee copyWith({
    int? id,
    String? employeeId,
    String? fullName,
    String? gender,
    String? maritalStatus,
    String? fatherName,
    String? husbandName,
    String? aadharNumber,
    String? mobileNumber,
    String? email,
    String? dob,
    int? age,
    String? motherName,
    String? educationalQualification,
    String? motherTongue,
    String? religion,
    String? height,
    String? weight,
    String? bloodGroup,
    String? identificationMark1,
    String? identificationMark2,
    bool? samePresentAddress,
    AddressDetails? permanentAddress,
    AddressDetails? presentAddress,
    List<WorkExperience>? workExperiences,
    String? nomineeName,
    String? nomineeRelation,
    String? nomineeAadhar,
    String? nomineeDob,
    String? nomineeMobile,
    String? family1Name,
    String? family1Relation,
    String? family1Mobile,
    String? family2Name,
    String? family2Relation,
    String? family2Mobile,
    String? neighbourName,
    String? neighbourMobile,
    String? neighbourAddress,
    String? friendName,
    String? friendMobile,
    String? friendAddress,
    String? epfUan,
    String? epfNo,
    String? esiNumber,
    String? insuranceCompany,
    String? insuranceNumber,
    String? insuranceExpiry,
    String? bankName,
    String? bankAccountNo,
    String? bankHolderName,
    String? bankIfsc,
    String? bankBranch,
    String? upiId,
    String? medicalIssuedDate,
    String? bgvIssuedDate,
    Map<String, EmployeeAttachment>? attachments,
    int? companyId,
    String? companyName,
    int? clientId,
    String? clientName,
    int? siteId,
    String? siteName,
    String? designation,
    String? joiningDate,
    String? status,
    String? approvalStatus,
    String? submissionRef,
    String? approvedBy,
    String? approvedAt,
    String? rejectedReason,
    String? leftDate,
    String? leftReason,
    String? fnfStatus,
    String? fnfAmount,
    String? fnfNotes,
    String? createdBy,
    String? createdAt,
    String? updatedBy,
    String? updatedAt,
  }) {
    return Employee(
      id: id ?? this.id,
      employeeId: employeeId ?? this.employeeId,
      fullName: fullName ?? this.fullName,
      gender: gender ?? this.gender,
      maritalStatus: maritalStatus ?? this.maritalStatus,
      fatherName: fatherName ?? this.fatherName,
      husbandName: husbandName ?? this.husbandName,
      aadharNumber: aadharNumber ?? this.aadharNumber,
      mobileNumber: mobileNumber ?? this.mobileNumber,
      email: email ?? this.email,
      dob: dob ?? this.dob,
      age: age ?? this.age,
      motherName: motherName ?? this.motherName,
      educationalQualification: educationalQualification ?? this.educationalQualification,
      motherTongue: motherTongue ?? this.motherTongue,
      religion: religion ?? this.religion,
      height: height ?? this.height,
      weight: weight ?? this.weight,
      bloodGroup: bloodGroup ?? this.bloodGroup,
      identificationMark1: identificationMark1 ?? this.identificationMark1,
      identificationMark2: identificationMark2 ?? this.identificationMark2,
      samePresentAddress: samePresentAddress ?? this.samePresentAddress,
      permanentAddress: permanentAddress ?? this.permanentAddress,
      presentAddress: presentAddress ?? this.presentAddress,
      workExperiences: workExperiences ?? this.workExperiences,
      nomineeName: nomineeName ?? this.nomineeName,
      nomineeRelation: nomineeRelation ?? this.nomineeRelation,
      nomineeAadhar: nomineeAadhar ?? this.nomineeAadhar,
      nomineeDob: nomineeDob ?? this.nomineeDob,
      nomineeMobile: nomineeMobile ?? this.nomineeMobile,
      family1Name: family1Name ?? this.family1Name,
      family1Relation: family1Relation ?? this.family1Relation,
      family1Mobile: family1Mobile ?? this.family1Mobile,
      family2Name: family2Name ?? this.family2Name,
      family2Relation: family2Relation ?? this.family2Relation,
      family2Mobile: family2Mobile ?? this.family2Mobile,
      neighbourName: neighbourName ?? this.neighbourName,
      neighbourMobile: neighbourMobile ?? this.neighbourMobile,
      neighbourAddress: neighbourAddress ?? this.neighbourAddress,
      friendName: friendName ?? this.friendName,
      friendMobile: friendMobile ?? this.friendMobile,
      friendAddress: friendAddress ?? this.friendAddress,
      epfUan: epfUan ?? this.epfUan,
      epfNo: epfNo ?? this.epfNo,
      esiNumber: esiNumber ?? this.esiNumber,
      insuranceCompany: insuranceCompany ?? this.insuranceCompany,
      insuranceNumber: insuranceNumber ?? this.insuranceNumber,
      insuranceExpiry: insuranceExpiry ?? this.insuranceExpiry,
      bankName: bankName ?? this.bankName,
      bankAccountNo: bankAccountNo ?? this.bankAccountNo,
      bankHolderName: bankHolderName ?? this.bankHolderName,
      bankIfsc: bankIfsc ?? this.bankIfsc,
      bankBranch: bankBranch ?? this.bankBranch,
      upiId: upiId ?? this.upiId,
      medicalIssuedDate: medicalIssuedDate ?? this.medicalIssuedDate,
      bgvIssuedDate: bgvIssuedDate ?? this.bgvIssuedDate,
      attachments: attachments ?? this.attachments,
      companyId: companyId ?? this.companyId,
      companyName: companyName ?? this.companyName,
      clientId: clientId ?? this.clientId,
      clientName: clientName ?? this.clientName,
      siteId: siteId ?? this.siteId,
      siteName: siteName ?? this.siteName,
      designation: designation ?? this.designation,
      joiningDate: joiningDate ?? this.joiningDate,
      status: status ?? this.status,
      approvalStatus: approvalStatus ?? this.approvalStatus,
      submissionRef: submissionRef ?? this.submissionRef,
      approvedBy: approvedBy ?? this.approvedBy,
      approvedAt: approvedAt ?? this.approvedAt,
      rejectedReason: rejectedReason ?? this.rejectedReason,
      leftDate: leftDate ?? this.leftDate,
      leftReason: leftReason ?? this.leftReason,
      fnfStatus: fnfStatus ?? this.fnfStatus,
      fnfAmount: fnfAmount ?? this.fnfAmount,
      fnfNotes: fnfNotes ?? this.fnfNotes,
      createdBy: createdBy ?? this.createdBy,
      createdAt: createdAt ?? this.createdAt,
      updatedBy: updatedBy ?? this.updatedBy,
      updatedAt: updatedAt ?? this.updatedAt,
    );
  }

  Map<String, dynamic> toMap() {
    return {
      if (id != null) 'id': id,
      'employee_id': employeeId,
      'full_name': fullName,
      'gender': gender,
      'marital_status': maritalStatus,
      'father_name': fatherName,
      'husband_name': husbandName,
      'aadhar_number': aadharNumber,
      'mobile_number': mobileNumber,
      'email': email,
      'dob': dob,
      'age': age,
      'mother_name': motherName,
      'educational_qualification': educationalQualification,
      'mother_tongue': motherTongue,
      'religion': religion,
      'height': height,
      'weight': weight,
      'blood_group': bloodGroup,
      'identification_mark_1': identificationMark1,
      'identification_mark_2': identificationMark2,
      'same_present_address': samePresentAddress ? 1 : 0,
      ...permanentAddress.toPrefixedMap('perm'),
      ...presentAddress.toPrefixedMap('pres'),
      'nominee_name': nomineeName,
      'nominee_relation': nomineeRelation,
      'nominee_aadhar': nomineeAadhar,
      'nominee_dob': nomineeDob,
      'nominee_mobile': nomineeMobile,
      'family1_name': family1Name,
      'family1_relation': family1Relation,
      'family1_mobile': family1Mobile,
      'family2_name': family2Name,
      'family2_relation': family2Relation,
      'family2_mobile': family2Mobile,
      'neighbour_name': neighbourName,
      'neighbour_mobile': neighbourMobile,
      'neighbour_address': neighbourAddress,
      'friend_name': friendName,
      'friend_mobile': friendMobile,
      'friend_address': friendAddress,
      'epf_uan': epfUan,
      'epf_no': epfNo,
      'esi_number': esiNumber,
      'insurance_company': insuranceCompany,
      'insurance_number': insuranceNumber,
      'insurance_expiry': insuranceExpiry,
      'bank_name': bankName,
      'bank_account_no': bankAccountNo,
      'bank_holder_name': bankHolderName,
      'bank_ifsc': bankIfsc,
      'bank_branch': bankBranch,
      'upi_id': upiId,
      'medical_issued_date': medicalIssuedDate,
      'bgv_issued_date': bgvIssuedDate,
      'company_id': companyId,
      'company_name': companyName,
      'client_id': clientId,
      'client_name': clientName,
      'site_id': siteId,
      'site_name': siteName,
      'designation': designation,
      'joining_date': joiningDate,
      'status': status,
      'approval_status': approvalStatus,
      'submission_ref': submissionRef,
      'approved_by': approvedBy,
      'approved_at': approvedAt,
      'rejected_reason': rejectedReason,
      'left_date': leftDate,
      'left_reason': leftReason,
      'fnf_status': fnfStatus,
      'fnf_amount': fnfAmount,
      'fnf_notes': fnfNotes,
      'created_by': createdBy,
      'created_at': createdAt,
      'updated_by': updatedBy,
      'updated_at': updatedAt,
    };
  }

  factory Employee.fromMap(
    Map<String, dynamic> map, {
    List<WorkExperience> workExperiences = const [],
    Map<String, EmployeeAttachment> attachments = const {},
  }) {
    return Employee(
      id: map['id'] as int?,
      employeeId: (map['employee_id'] ?? '') as String,
      fullName: (map['full_name'] ?? '') as String,
      gender: (map['gender'] ?? 'Male') as String,
      maritalStatus: (map['marital_status'] ?? 'Single') as String,
      fatherName: (map['father_name'] ?? '') as String,
      husbandName: (map['husband_name'] ?? '') as String,
      aadharNumber: (map['aadhar_number'] ?? '') as String,
      mobileNumber: (map['mobile_number'] ?? '') as String,
      email: (map['email'] ?? '') as String,
      dob: (map['dob'] ?? '') as String,
      age: (map['age'] ?? 0) as int,
      motherName: (map['mother_name'] ?? '') as String,
      educationalQualification: (map['educational_qualification'] ?? '') as String,
      motherTongue: (map['mother_tongue'] ?? '') as String,
      religion: (map['religion'] ?? '') as String,
      height: (map['height'] ?? '') as String,
      weight: (map['weight'] ?? '') as String,
      bloodGroup: (map['blood_group'] ?? '') as String,
      identificationMark1: (map['identification_mark_1'] ?? '') as String,
      identificationMark2: (map['identification_mark_2'] ?? '') as String,
      samePresentAddress: (map['same_present_address'] ?? 0) == 1,
      permanentAddress: AddressDetails.fromPrefixedMap(map, 'perm'),
      presentAddress: AddressDetails.fromPrefixedMap(map, 'pres'),
      workExperiences: workExperiences,
      nomineeName: (map['nominee_name'] ?? '') as String,
      nomineeRelation: (map['nominee_relation'] ?? '') as String,
      nomineeAadhar: (map['nominee_aadhar'] ?? '') as String,
      nomineeDob: (map['nominee_dob'] ?? '') as String,
      nomineeMobile: (map['nominee_mobile'] ?? '') as String,
      family1Name: (map['family1_name'] ?? '') as String,
      family1Relation: (map['family1_relation'] ?? '') as String,
      family1Mobile: (map['family1_mobile'] ?? '') as String,
      family2Name: (map['family2_name'] ?? '') as String,
      family2Relation: (map['family2_relation'] ?? '') as String,
      family2Mobile: (map['family2_mobile'] ?? '') as String,
      neighbourName: (map['neighbour_name'] ?? '') as String,
      neighbourMobile: (map['neighbour_mobile'] ?? '') as String,
      neighbourAddress: (map['neighbour_address'] ?? '') as String,
      friendName: (map['friend_name'] ?? '') as String,
      friendMobile: (map['friend_mobile'] ?? '') as String,
      friendAddress: (map['friend_address'] ?? '') as String,
      epfUan: (map['epf_uan'] ?? '') as String,
      epfNo: (map['epf_no'] ?? '') as String,
      esiNumber: (map['esi_number'] ?? '') as String,
      insuranceCompany: (map['insurance_company'] ?? '') as String,
      insuranceNumber: (map['insurance_number'] ?? '') as String,
      insuranceExpiry: (map['insurance_expiry'] ?? '') as String,
      bankName: (map['bank_name'] ?? '') as String,
      bankAccountNo: (map['bank_account_no'] ?? '') as String,
      bankHolderName: (map['bank_holder_name'] ?? '') as String,
      bankIfsc: (map['bank_ifsc'] ?? '') as String,
      bankBranch: (map['bank_branch'] ?? '') as String,
      upiId: (map['upi_id'] ?? '') as String,
      medicalIssuedDate: (map['medical_issued_date'] ?? '') as String,
      bgvIssuedDate: (map['bgv_issued_date'] ?? '') as String,
      attachments: attachments,
      companyId: map['company_id'] as int?,
      companyName: (map['company_name'] ?? '') as String,
      clientId: map['client_id'] as int?,
      clientName: (map['client_name'] ?? '') as String,
      siteId: map['site_id'] as int?,
      siteName: (map['site_name'] ?? '') as String,
      designation: (map['designation'] ?? '') as String,
      joiningDate: (map['joining_date'] ?? '') as String,
      status: (map['status'] ?? 'active') as String,
      approvalStatus: (map['approval_status'] ?? 'approved') as String,
      submissionRef: (map['submission_ref'] ?? '') as String,
      approvedBy: (map['approved_by'] ?? '') as String,
      approvedAt: (map['approved_at'] ?? '') as String,
      rejectedReason: (map['rejected_reason'] ?? '') as String,
      leftDate: (map['left_date'] ?? '') as String,
      leftReason: (map['left_reason'] ?? '') as String,
      fnfStatus: (map['fnf_status'] ?? 'Pending') as String,
      fnfAmount: (map['fnf_amount'] ?? '') as String,
      fnfNotes: (map['fnf_notes'] ?? '') as String,
      createdBy: (map['created_by'] ?? '') as String,
      createdAt: (map['created_at'] ?? '') as String,
      updatedBy: (map['updated_by'] ?? '') as String,
      updatedAt: (map['updated_at'] ?? '') as String,
    );
  }
}
