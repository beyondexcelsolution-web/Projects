/// Contact / Authorised person entry used in Client & Site records.
class ContactPerson {
  const ContactPerson({
    this.id,
    this.personName = '',
    this.designation = '',
    this.mobileNumber = '',
    this.email = '',
  });

  final int? id;
  final String personName;
  final String designation;
  final String mobileNumber;
  final String email;

  bool get hasAnyValue =>
      personName.trim().isNotEmpty ||
      designation.trim().isNotEmpty ||
      mobileNumber.trim().isNotEmpty ||
      email.trim().isNotEmpty;

  Map<String, dynamic> toMap(String parentCol, int parentId) {
    return {
      if (id != null) 'id': id,
      parentCol: parentId,
      'person_name': personName,
      'designation': designation,
      'mobile_number': mobileNumber,
      'email': email,
    };
  }

  factory ContactPerson.fromMap(Map<String, dynamic> map) {
    return ContactPerson(
      id: map['id'] as int?,
      personName: (map['person_name'] ?? '') as String,
      designation: (map['designation'] ?? '') as String,
      mobileNumber: (map['mobile_number'] ?? '') as String,
      email: (map['email'] ?? '') as String,
    );
  }
}

/// Company-wise Client record (Admin Portal #8).
class ClientRecord {
  const ClientRecord({
    this.id,
    required this.companyId,
    this.companyName = '',
    required this.clientName,
    this.billingAddress = '',
    this.gstNo = '',
    this.gstState = '',
    this.agreementNo = '',
    this.agreementDate = '',
    this.companyBankId,
    this.companyBankLabel = '',
    this.clientSegment = '',
    this.services = '',
    this.authorisedPersons = const [],
    this.isActive = true,
    this.createdAt = '',
  });

  final int? id;
  final int companyId;
  final String companyName;
  final String clientName;
  final String billingAddress;
  final String gstNo;
  final String gstState;
  final String agreementNo; // PO/WO/Agmnt No.
  final String agreementDate; // PO/WO/Agmnt Date
  final int? companyBankId;
  final String companyBankLabel;
  final String clientSegment;
  final String services;
  final List<ContactPerson> authorisedPersons;
  final bool isActive;
  final String createdAt;

  ClientRecord copyWith({
    int? id,
    int? companyId,
    String? companyName,
    String? clientName,
    String? billingAddress,
    String? gstNo,
    String? gstState,
    String? agreementNo,
    String? agreementDate,
    int? companyBankId,
    String? companyBankLabel,
    String? clientSegment,
    String? services,
    List<ContactPerson>? authorisedPersons,
    bool? isActive,
    String? createdAt,
  }) {
    return ClientRecord(
      id: id ?? this.id,
      companyId: companyId ?? this.companyId,
      companyName: companyName ?? this.companyName,
      clientName: clientName ?? this.clientName,
      billingAddress: billingAddress ?? this.billingAddress,
      gstNo: gstNo ?? this.gstNo,
      gstState: gstState ?? this.gstState,
      agreementNo: agreementNo ?? this.agreementNo,
      agreementDate: agreementDate ?? this.agreementDate,
      companyBankId: companyBankId ?? this.companyBankId,
      companyBankLabel: companyBankLabel ?? this.companyBankLabel,
      clientSegment: clientSegment ?? this.clientSegment,
      services: services ?? this.services,
      authorisedPersons: authorisedPersons ?? this.authorisedPersons,
      isActive: isActive ?? this.isActive,
      createdAt: createdAt ?? this.createdAt,
    );
  }

  Map<String, dynamic> toMap() {
    return {
      if (id != null) 'id': id,
      'company_id': companyId,
      'client_name': clientName,
      'billing_address': billingAddress,
      'gst_no': gstNo,
      'gst_state': gstState,
      'agreement_no': agreementNo,
      'agreement_date': agreementDate,
      'company_bank_id': companyBankId,
      'company_bank_label': companyBankLabel,
      'client_segment': clientSegment,
      'services': services,
      'is_active': isActive ? 1 : 0,
      'created_at': createdAt,
    };
  }

  factory ClientRecord.fromMap(
    Map<String, dynamic> map, {
    String companyName = '',
    List<ContactPerson> authorisedPersons = const [],
  }) {
    return ClientRecord(
      id: map['id'] as int?,
      companyId: (map['company_id'] ?? 1) as int,
      companyName: companyName.isNotEmpty
          ? companyName
          : ((map['company_name'] ?? '') as String),
      clientName: (map['client_name'] ?? '') as String,
      billingAddress: (map['billing_address'] ?? '') as String,
      gstNo: (map['gst_no'] ?? '') as String,
      gstState: (map['gst_state'] ?? '') as String,
      agreementNo: (map['agreement_no'] ?? '') as String,
      agreementDate: (map['agreement_date'] ?? '') as String,
      companyBankId: map['company_bank_id'] as int?,
      companyBankLabel: (map['company_bank_label'] ?? '') as String,
      clientSegment: (map['client_segment'] ?? '') as String,
      services: (map['services'] ?? '') as String,
      authorisedPersons: authorisedPersons,
      isActive: (map['is_active'] ?? 1) == 1,
      createdAt: (map['created_at'] ?? '') as String,
    );
  }
}

/// Client-wise Site / Unit record (Admin Portal #9).
class ClientSite {
  const ClientSite({
    this.id,
    required this.clientId,
    this.clientName = '',
    this.companyId = 1,
    required this.unitName,
    this.placeOfService = '',
    this.gstNo = '',
    this.gstState = '',
    this.clientSegment = '',
    this.services = '',
    this.contactPersons = const [],
    this.isActive = true,
    this.createdAt = '',
  });

  final int? id;
  final int clientId;
  final String clientName;
  final int companyId;
  final String unitName;
  final String placeOfService;
  final String gstNo;
  final String gstState;
  final String clientSegment;
  final String services;
  final List<ContactPerson> contactPersons;
  final bool isActive;
  final String createdAt;

  String get displayLabel => placeOfService.trim().isNotEmpty
      ? '$unitName ($placeOfService)'
      : unitName;

  ClientSite copyWith({
    int? id,
    int? clientId,
    String? clientName,
    int? companyId,
    String? unitName,
    String? placeOfService,
    String? gstNo,
    String? gstState,
    String? clientSegment,
    String? services,
    List<ContactPerson>? contactPersons,
    bool? isActive,
    String? createdAt,
  }) {
    return ClientSite(
      id: id ?? this.id,
      clientId: clientId ?? this.clientId,
      clientName: clientName ?? this.clientName,
      companyId: companyId ?? this.companyId,
      unitName: unitName ?? this.unitName,
      placeOfService: placeOfService ?? this.placeOfService,
      gstNo: gstNo ?? this.gstNo,
      gstState: gstState ?? this.gstState,
      clientSegment: clientSegment ?? this.clientSegment,
      services: services ?? this.services,
      contactPersons: contactPersons ?? this.contactPersons,
      isActive: isActive ?? this.isActive,
      createdAt: createdAt ?? this.createdAt,
    );
  }

  Map<String, dynamic> toMap() {
    return {
      if (id != null) 'id': id,
      'client_id': clientId,
      'unit_name': unitName,
      'place_of_service': placeOfService,
      'gst_no': gstNo,
      'gst_state': gstState,
      'client_segment': clientSegment,
      'services': services,
      'is_active': isActive ? 1 : 0,
      'created_at': createdAt,
    };
  }

  factory ClientSite.fromMap(
    Map<String, dynamic> map, {
    String clientName = '',
    int companyId = 1,
    List<ContactPerson> contactPersons = const [],
  }) {
    return ClientSite(
      id: map['id'] as int?,
      clientId: (map['client_id'] ?? 0) as int,
      clientName: clientName.isNotEmpty
          ? clientName
          : ((map['client_name'] ?? '') as String),
      companyId: companyId,
      unitName: (map['unit_name'] ?? '') as String,
      placeOfService: (map['place_of_service'] ?? '') as String,
      gstNo: (map['gst_no'] ?? '') as String,
      gstState: (map['gst_state'] ?? '') as String,
      clientSegment: (map['client_segment'] ?? '') as String,
      services: (map['services'] ?? '') as String,
      contactPersons: contactPersons,
      isActive: (map['is_active'] ?? 1) == 1,
      createdAt: (map['created_at'] ?? '') as String,
    );
  }
}
