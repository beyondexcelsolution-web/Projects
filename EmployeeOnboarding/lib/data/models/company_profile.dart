/// Represents a Branch under a Company Profile (Admin Portal #6.4).
class CompanyBranch {
  const CompanyBranch({
    this.id,
    this.companyId = 0,
    this.nickname = '',
    this.branchName = '',
    this.officeAddress = '',
    this.mobileNumber = '',
    this.email = '',
    this.gstin = '',
    this.stateCode = '',
  });

  final int? id;
  final int companyId;
  final String nickname;
  final String branchName;
  final String officeAddress;
  final String mobileNumber;
  final String email;
  final String gstin;
  final String stateCode;

  String get displayLabel =>
      nickname.trim().isNotEmpty ? '$nickname ($branchName)' : branchName;

  Map<String, dynamic> toMap(int compId) {
    return {
      if (id != null) 'id': id,
      'company_id': compId,
      'nickname': nickname,
      'branch_name': branchName,
      'office_address': officeAddress,
      'mobile_number': mobileNumber,
      'email': email,
      'gstin': gstin,
      'state_code': stateCode,
    };
  }

  factory CompanyBranch.fromMap(Map<String, dynamic> map) {
    return CompanyBranch(
      id: map['id'] as int?,
      companyId: (map['company_id'] ?? 0) as int,
      nickname: (map['nickname'] ?? '') as String,
      branchName: (map['branch_name'] ?? '') as String,
      officeAddress: (map['office_address'] ?? '') as String,
      mobileNumber: (map['mobile_number'] ?? '') as String,
      email: (map['email'] ?? '') as String,
      gstin: (map['gstin'] ?? '') as String,
      stateCode: (map['state_code'] ?? '') as String,
    );
  }
}

/// Represents a Bank Account under a Company Profile (Admin Portal #6.5).
class CompanyBank {
  const CompanyBank({
    this.id,
    this.companyId = 0,
    this.nickname = '',
    this.bankName = '',
    this.accountHolderName = '',
    this.accountNumber = '',
    this.ifscCode = '',
    this.branchName = '',
  });

  final int? id;
  final int companyId;
  final String nickname;
  final String bankName;
  final String accountHolderName;
  final String accountNumber;
  final String ifscCode;
  final String branchName;

  String get displayLabel {
    final prefix = nickname.trim().isNotEmpty ? '$nickname - ' : '';
    return '$prefix$bankName ($accountNumber)';
  }

  Map<String, dynamic> toMap(int compId) {
    return {
      if (id != null) 'id': id,
      'company_id': compId,
      'nickname': nickname,
      'bank_name': bankName,
      'account_holder_name': accountHolderName,
      'account_number': accountNumber,
      'ifsc_code': ifscCode,
      'branch_name': branchName,
    };
  }

  factory CompanyBank.fromMap(Map<String, dynamic> map) {
    return CompanyBank(
      id: map['id'] as int?,
      companyId: (map['company_id'] ?? 0) as int,
      nickname: (map['nickname'] ?? '') as String,
      bankName: (map['bank_name'] ?? '') as String,
      accountHolderName: (map['account_holder_name'] ?? '') as String,
      accountNumber: (map['account_number'] ?? '') as String,
      ifscCode: (map['ifsc_code'] ?? '') as String,
      branchName: (map['branch_name'] ?? '') as String,
    );
  }
}

/// Represents a Company Profile in Admin Settings (Admin Portal #6).
class CompanyProfile {
  const CompanyProfile({
    this.id,
    required this.companyName,
    this.logoPath = '',
    this.officeAddress = '',
    this.mobileNumber = '',
    this.email = '',
    this.branches = const [],
    this.banks = const [],
    this.isActive = true,
    this.createdAt = '',
  });

  final int? id;
  final String companyName;
  final String logoPath;
  final String officeAddress;
  final String mobileNumber;
  final String email;
  final List<CompanyBranch> branches;
  final List<CompanyBank> banks;
  final bool isActive;
  final String createdAt;

  CompanyProfile copyWith({
    int? id,
    String? companyName,
    String? logoPath,
    String? officeAddress,
    String? mobileNumber,
    String? email,
    List<CompanyBranch>? branches,
    List<CompanyBank>? banks,
    bool? isActive,
    String? createdAt,
  }) {
    return CompanyProfile(
      id: id ?? this.id,
      companyName: companyName ?? this.companyName,
      logoPath: logoPath ?? this.logoPath,
      officeAddress: officeAddress ?? this.officeAddress,
      mobileNumber: mobileNumber ?? this.mobileNumber,
      email: email ?? this.email,
      branches: branches ?? this.branches,
      banks: banks ?? this.banks,
      isActive: isActive ?? this.isActive,
      createdAt: createdAt ?? this.createdAt,
    );
  }

  Map<String, dynamic> toMap() {
    return {
      if (id != null) 'id': id,
      'company_name': companyName,
      'logo_path': logoPath,
      'office_address': officeAddress,
      'mobile_number': mobileNumber,
      'email': email,
      'is_active': isActive ? 1 : 0,
      'created_at': createdAt,
    };
  }

  factory CompanyProfile.fromMap(
    Map<String, dynamic> map, {
    List<CompanyBranch> branches = const [],
    List<CompanyBank> banks = const [],
  }) {
    return CompanyProfile(
      id: map['id'] as int?,
      companyName: (map['company_name'] ?? '') as String,
      logoPath: (map['logo_path'] ?? '') as String,
      officeAddress: (map['office_address'] ?? '') as String,
      mobileNumber: (map['mobile_number'] ?? '') as String,
      email: (map['email'] ?? '') as String,
      branches: branches,
      banks: banks,
      isActive: (map['is_active'] ?? 1) == 1,
      createdAt: (map['created_at'] ?? '') as String,
    );
  }
}
