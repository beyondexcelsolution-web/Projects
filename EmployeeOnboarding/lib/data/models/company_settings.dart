/// Corporate configuration stored in SQLite and editable via Admin Settings.
class CompanySettings {
  const CompanySettings({
    this.id = 1,
    this.companyName = 'PG Corporate Group',
    this.idPrefix = 'PG',
    this.idPadding = 6,
    this.nextSequence = 1,
    this.companyAddress = 'Corporate Head Office, India',
    this.companyPhone = '',
    this.companyEmail = '',
    this.logoPath = '',
    this.updatedAt = '',
  });

  final int id;
  final String companyName;
  final String idPrefix;
  final int idPadding;
  final int nextSequence;
  final String companyAddress;
  final String companyPhone;
  final String companyEmail;
  final String logoPath;
  final String updatedAt;

  /// Formats a numeric sequence into e.g. `PG000001`.
  String formatEmployeeId(int sequence) {
    final prefix = idPrefix.trim().isEmpty ? 'PG' : idPrefix.trim().toUpperCase();
    return '$prefix${sequence.toString().padLeft(idPadding, '0')}';
  }

  CompanySettings copyWith({
    int? id,
    String? companyName,
    String? idPrefix,
    int? idPadding,
    int? nextSequence,
    String? companyAddress,
    String? companyPhone,
    String? companyEmail,
    String? logoPath,
    String? updatedAt,
  }) {
    return CompanySettings(
      id: id ?? this.id,
      companyName: companyName ?? this.companyName,
      idPrefix: idPrefix ?? this.idPrefix,
      idPadding: idPadding ?? this.idPadding,
      nextSequence: nextSequence ?? this.nextSequence,
      companyAddress: companyAddress ?? this.companyAddress,
      companyPhone: companyPhone ?? this.companyPhone,
      companyEmail: companyEmail ?? this.companyEmail,
      logoPath: logoPath ?? this.logoPath,
      updatedAt: updatedAt ?? this.updatedAt,
    );
  }

  Map<String, dynamic> toMap() {
    return {
      'id': id,
      'company_name': companyName,
      'id_prefix': idPrefix,
      'id_padding': idPadding,
      'next_sequence': nextSequence,
      'company_address': companyAddress,
      'company_phone': companyPhone,
      'company_email': companyEmail,
      'logo_path': logoPath,
      'updated_at': updatedAt,
    };
  }

  factory CompanySettings.fromMap(Map<String, dynamic> map) {
    return CompanySettings(
      id: (map['id'] ?? 1) as int,
      companyName: (map['company_name'] ?? 'PG Corporate Group') as String,
      idPrefix: (map['id_prefix'] ?? 'PG') as String,
      idPadding: (map['id_padding'] ?? 6) as int,
      nextSequence: (map['next_sequence'] ?? 1) as int,
      companyAddress: (map['company_address'] ?? '') as String,
      companyPhone: (map['company_phone'] ?? '') as String,
      companyEmail: (map['company_email'] ?? '') as String,
      logoPath: (map['logo_path'] ?? '') as String,
      updatedAt: (map['updated_at'] ?? '') as String,
    );
  }
}
