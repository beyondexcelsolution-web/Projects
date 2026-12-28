import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

enum FieldType { text, number, date, select, fk }

class FkSpec {
  final String table;
  final String valueCol;
  final String labelExpr;
  final String where;

  const FkSpec(this.table, this.valueCol, this.labelExpr, [this.where = '1=1']);
}

class FieldDef {
  final String col;
  final String label;
  final FieldType type;
  final List<String>? options;
  final FkSpec? fk;

  const FieldDef(this.col, this.label, this.type, {this.options, this.fk});
}

class EntityDef {
  final String key;
  final String title;
  final String subtitle;
  final String emoji;
  final IconData icon;
  final String? uniqueCol;
  final List<FieldDef> fields;

  const EntityDef({
    required this.key,
    required this.title,
    required this.subtitle,
    required this.emoji,
    required this.icon,
    this.uniqueCol,
    required this.fields,
  });

  List<String> get allCols => fields.map((f) => f.col).toList();
  List<String> get allHeaders => fields.map((f) => f.label).toList();

  String labelFor(String col) {
    for (final f in fields) {
      if (f.col == col) return f.label;
    }
    return col;
  }
}

/// All 6 Work Types directly from client wireframe
class WorkTypes {
  static const agriWaste = 'Agri Waste';
  static const preProcessing = 'Pre-Processing';
  static const rentService = 'Rent / Service';
  static const loader = 'Loader';
  static const sale = 'Sale';
  static const binder = 'Binder';

  static const all = [
    agriWaste,
    preProcessing,
    rentService,
    loader,
    sale,
    binder,
  ];

  static IconData iconFor(String type) {
    switch (type) {
      case agriWaste:
        return Icons.agriculture_rounded;
      case preProcessing:
        return Icons.precision_manufacturing_rounded;
      case rentService:
        return Icons.handyman_rounded;
      case loader:
        return Icons.front_loader;
      case sale:
        return Icons.local_shipping_rounded;
      case binder:
        return Icons.inventory_2_rounded;
      default:
        return Icons.work_rounded;
    }
  }
}

const List<String> kPersonTypes = [
  'Farmer',
  'Worker',
  'Farmer + Worker',
  'Buyer / Plant',
  'Rent Party',
];

const List<String> kEquipmentTypes = [
  'Tractor',
  'Cutter',
  'Trolley',
  'Loader',
  'Binder',
  'Reaper',
  'Baler',
  'Other',
];

const List<String> kWorkerStatuses = [
  'Present',
  'Half Day',
  'Absent',
  'Paid',
  'Pending',
];

const List<String> kPaymentStatuses = [
  'Paid',
  'Partial',
  'Pending',
];

const List<String> kEquipmentBasis = [
  'Din',
  'Hr',
];

const List<String> kItemUnits = [
  'Qtl',
  'Kg',
  'Bags',
  'Packet',
  'Liter',
  'Ton',
  'Bale',
  'Acre',
  'Trip',
  'Piece',
];

const List<String> kFlowDirections = [
  'Paid',
  'Received',
];

const List<String> kAdvanceTypes = [
  'Cash Advance',
  'UPI / Bank Advance',
  'Saman / Deduction',
];

const List<String> kStockMoveTypes = [
  'Stock In',
  'Stock Out',
  'Drying Loss',
];

/// Primary List + Core Masters
final Map<String, EntityDef> kMasters = {
  'people': const EntityDef(
    key: 'people',
    title: 'Primary List',
    subtitle: 'Custom ID, Name, Category (Farmer/Worker/Party), Rate & Remarks',
    emoji: '🪪',
    icon: Icons.badge_rounded,
    uniqueCol: 'person_id',
    fields: [
      FieldDef('person_id', 'ID (e.g. P-001 / WK-01)', FieldType.text),
      FieldDef('name', 'Name', FieldType.text),
      FieldDef('person_type', 'Category / Type', FieldType.select, options: kPersonTypes),
      FieldDef('default_role', 'Default Role / Tag (for Worker)', FieldType.text),
      FieldDef('default_rate', 'Default Rate / Wage ₹', FieldType.number),
      FieldDef('village', 'Gaon / Address', FieldType.text),
      FieldDef('phone', 'Phone', FieldType.text),
      FieldDef('remarks', 'Remarks', FieldType.text),
    ],
  ),
  'teams': const EntityDef(
    key: 'teams',
    title: 'Team Master',
    subtitle: 'Team Name, custom Label & Remarks',
    emoji: '👥',
    icon: Icons.groups_rounded,
    uniqueCol: 'name',
    fields: [
      FieldDef('name', 'Team Name', FieldType.text),
      FieldDef('label', 'Default Label', FieldType.text),
      FieldDef('remarks', 'Remarks', FieldType.text),
    ],
  ),
  'roles': const EntityDef(
    key: 'roles',
    title: 'Role / Tag Master',
    subtitle: 'Dynamic Worker Tags & Default Wages (Driver, Loader, Binder...)',
    emoji: '🏷️',
    icon: Icons.label_important_rounded,
    uniqueCol: 'name',
    fields: [
      FieldDef('name', 'Role / Tag Name', FieldType.text),
      FieldDef('default_rate', 'Tag Wage / Rate ₹', FieldType.number),
      FieldDef('remarks', 'Remarks', FieldType.text),
    ],
  ),
  'equipment': const EntityDef(
    key: 'equipment',
    title: 'Equipment Master',
    subtitle: 'Equipment Type, Party Name, Din/Hr & Rate',
    emoji: '🚜',
    icon: Icons.agriculture_rounded,
    uniqueCol: 'code',
    fields: [
      FieldDef('code', 'Equipment ID (TR-01)', FieldType.text),
      FieldDef('name', 'Equipment Name / Model', FieldType.text),
      FieldDef('etype', 'Equipment Type', FieldType.select, options: kEquipmentTypes),
      FieldDef('party_name', 'Party / Owner Name', FieldType.text),
      FieldDef('default_basis', 'Default Din / Hr', FieldType.select, options: kEquipmentBasis),
      FieldDef('default_rate', 'Default Rate ₹', FieldType.number),
      FieldDef('remarks', 'Remarks', FieldType.text),
    ],
  ),
  'items': const EntityDef(
    key: 'items',
    title: 'Item Master',
    subtitle: 'Items, Units (Qtl, Kg, Bags, Packet, Liter) & Opening Stock',
    emoji: '🌾',
    icon: Icons.grass_rounded,
    uniqueCol: 'name',
    fields: [
      FieldDef('name', 'Item Name', FieldType.text),
      FieldDef('unit', 'Unit', FieldType.select, options: kItemUnits),
      FieldDef('default_rate', 'Default Rate ₹', FieldType.number),
      FieldDef('opening_stock', 'Opening Stock', FieldType.number),
      FieldDef('remarks', 'Remarks', FieldType.text),
    ],
  ),
  'accounts': const EntityDef(
    key: 'accounts',
    title: 'Account Type Master',
    subtitle: 'Cash, UPI, Bank Accounts & Udhar',
    emoji: '🏦',
    icon: Icons.account_balance_wallet_rounded,
    uniqueCol: 'name',
    fields: [
      FieldDef('name', 'Account Name', FieldType.text),
      FieldDef('acc_group', 'Group', FieldType.select, options: ['Cash', 'UPI / Online', 'Bank', 'Credit / Udhar']),
      FieldDef('remarks', 'Remarks', FieldType.text),
    ],
  ),
};

final NumberFormat _numFmt = NumberFormat('#,##0.##');

double toNum(dynamic v) {
  if (v == null) return 0.0;
  if (v is num) return v.toDouble();
  return double.tryParse(v.toString().trim()) ?? 0.0;
}

String fmtNum(num v) => _numFmt.format(v);

String todayIso() => DateFormat('yyyy-MM-dd').format(DateTime.now());
String currentMonthIso() => DateFormat('yyyy-MM').format(DateTime.now());
