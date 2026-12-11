/// Dynamic master dropdown entry managed from Admin Settings.
class MasterOption {
  const MasterOption({
    this.id,
    required this.category,
    required this.label,
    this.isActive = true,
    this.sortOrder = 0,
  });

  final int? id;
  final String category;
  final String label;
  final bool isActive;
  final int sortOrder;

  Map<String, dynamic> toMap() {
    return {
      if (id != null) 'id': id,
      'category': category,
      'label': label,
      'is_active': isActive ? 1 : 0,
      'sort_order': sortOrder,
    };
  }

  factory MasterOption.fromMap(Map<String, dynamic> map) {
    return MasterOption(
      id: map['id'] as int?,
      category: (map['category'] ?? '') as String,
      label: (map['label'] ?? '') as String,
      isActive: (map['is_active'] ?? 1) == 1,
      sortOrder: (map['sort_order'] ?? 0) as int,
    );
  }
}

/// Supported master categories configurable in Admin Settings.
class MasterCategories {
  MasterCategories._();

  static const religion = 'religion';
  static const bloodGroup = 'blood_group';
  static const motherTongue = 'mother_tongue';
  static const education = 'education';
  static const relation = 'relation';
  static const designation = 'designation';
  static const leavingReason = 'leaving_reason';
  static const clientSegment = 'client_segment';
  static const serviceType = 'service_type';

  static const Map<String, String> labels = {
    religion: 'Religions',
    bloodGroup: 'Blood Groups',
    motherTongue: 'Mother Tongues',
    education: 'Educational Qualifications',
    relation: 'Nominee / Family Relations',
    designation: 'Designations',
    leavingReason: 'Left / Resignation Reasons',
    clientSegment: 'Client Segments',
    serviceType: 'Services',
  };
}
