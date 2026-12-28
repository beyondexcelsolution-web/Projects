import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../theme/app_theme.dart';

/// Exact 4-Step Client Wireframe Editor:
/// Step 0: Select Date & Team (Name, Label, Remarks)
/// Step 1: Select Workers (+ Add multiple rows; SAME worker can have N dynamic labels!)
/// Step 2: Select Equipment (Name, Type, Party Name, Din/Hr, Qty, Rate, Total, Info, Remarks)
/// Step 3: Select Work (6 Branches: Agri Waste, Pre-Processing, Rent/Service, Loader, Sale, Binder)
class DailySheetEditor extends StatefulWidget {
  final int? sheetId;
  final String initialDate;

  const DailySheetEditor({
    super.key,
    this.sheetId,
    required this.initialDate,
  });

  @override
  State<DailySheetEditor> createState() => _DailySheetEditorState();
}

class _DailySheetEditorState extends State<DailySheetEditor> {
  int? _sheetId;
  int _step = 0; // 0=Team, 1=Workers, 2=Equipment, 3=Work
  bool _loading = true;
  bool _changed = false;

  // Step 1: Date & Team
  late String _entryDate;
  final _teamNameCtrl = TextEditingController();
  final _teamLabelCtrl = TextEditingController();
  final _teamRemarkCtrl = TextEditingController();

  // Child Lists
  List<Map<String, dynamic>> _workers = [];
  List<Map<String, dynamic>> _equipments = [];
  List<Map<String, dynamic>> _works = [];

  // Master Lookups
  List<Map<String, dynamic>> _mTeams = [];
  List<Map<String, dynamic>> _mWorkers = [];
  List<Map<String, dynamic>> _mRoles = [];
  List<Map<String, dynamic>> _mEquip = [];
  List<Map<String, dynamic>> _mFarmers = [];
  List<Map<String, dynamic>> _mItems = [];
  List<Map<String, dynamic>> _mAccounts = [];
  Map<String, ({String personId, int tagCount, double dayWage, List<String> tags})> _dayTotals = {};

  @override
  void initState() {
    super.initState();
    _sheetId = widget.sheetId;
    _entryDate = widget.initialDate;
    _loadAll();
  }

  @override
  void dispose() {
    _teamNameCtrl.dispose();
    _teamLabelCtrl.dispose();
    _teamRemarkCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadAll() async {
    setState(() => _loading = true);
    final db = DatabaseHelper.instance;

    final results = await Future.wait([
      db.listMaster('teams'),
      db.listPeople(typeFilter: 'Worker'),
      db.listMaster('roles'),
      db.listMaster('equipment'),
      db.listPeople(),
      db.listMaster('items'),
      db.listMaster('accounts'),
    ]);

    _mTeams = results[0];
    _mWorkers = results[1];
    _mRoles = results[2];
    _mEquip = results[3];
    _mFarmers = results[4];
    _mItems = results[5];
    _mAccounts = results[6];

    if (_sheetId != null) {
      final s = await db.getSheet(_sheetId!);
      if (s != null) {
        _entryDate = (s['entry_date'] ?? widget.initialDate).toString();
        _teamNameCtrl.text = (s['team_name'] ?? '').toString();
        _teamLabelCtrl.text = (s['team_label'] ?? '').toString();
        _teamRemarkCtrl.text = (s['remarks'] ?? '').toString();
      }
      _workers = await db.listSheetWorkers(_sheetId!);
      _equipments = await db.listSheetEquipment(_sheetId!);
      _works = await db.listSheetWorks(_sheetId!);
    }
    _dayTotals = await db.getDayWorkerTotals(_entryDate);

    if (!mounted) return;
    setState(() => _loading = false);
  }

  Future<bool> _ensureSheetSaved() async {
    final tName = _teamNameCtrl.text.trim();
    if (tName.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Pehle Team Name select ya enter karein.'),
          backgroundColor: AppColors.amber,
        ),
      );
      setState(() => _step = 0);
      return false;
    }

    final db = DatabaseHelper.instance;
    if (_sheetId == null) {
      _sheetId = await db.createSheet(
        entryDate: _entryDate,
        teamName: tName,
        teamLabel: _teamLabelCtrl.text.trim(),
        remarks: _teamRemarkCtrl.text.trim(),
      );
    } else {
      await db.updateSheet(
        _sheetId!,
        entryDate: _entryDate,
        teamName: tName,
        teamLabel: _teamLabelCtrl.text.trim(),
        remarks: _teamRemarkCtrl.text.trim(),
      );
    }
    _changed = true;
    return true;
  }

  Future<void> _goStep(int target) async {
    if (target > 0) {
      final ok = await _ensureSheetSaved();
      if (!ok) return;
    }
    setState(() => _step = target);
  }

  Future<void> _pickDate() async {
    DateTime init = DateTime.now();
    try {
      init = DateFormat('yyyy-MM-dd').parse(_entryDate);
    } catch (_) {}
    final picked = await showDatePicker(
      context: context,
      initialDate: init,
      firstDate: DateTime(2020),
      lastDate: DateTime(2035),
      builder: (ctx, child) => Theme(data: AppTheme.light, child: child!),
    );
    if (picked != null) {
      setState(() => _entryDate = DateFormat('yyyy-MM-dd').format(picked));
    }
  }

  Future<void> _deleteSheet() async {
    if (_sheetId == null) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Poori Daily Sheet Delete Karein?'),
        content: const Text('Is sheet ke saare Workers, Equipment aur Work entries delete ho jayenge.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.rose),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    await DatabaseHelper.instance.deleteSheet(_sheetId!);
    if (!mounted) return;
    Navigator.pop(context, true);
  }

  // ==================== WORKER ADD / EDIT MODAL ====================
  Future<void> _openWorkerModal({Map<String, dynamic>? existing}) async {
    if (!await _ensureSheetSaved()) return;

    final nameCtrl = TextEditingController(text: (existing?['worker_name'] ?? '').toString());
    String workerCode = (existing?['worker_code'] ?? '').toString();
    final roleCtrl = TextEditingController(text: (existing?['role_label'] ?? '').toString());
    final rateCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['rate']) : '');
    final wageCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['wage']) : '');
    String status = (existing?['status'] ?? 'Present').toString();
    final remCtrl = TextEditingController(text: (existing?['remarks'] ?? '').toString());
    if (!kWorkerStatuses.contains(status)) status = 'Present';

    if (!mounted) return;
    final res = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(18)),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModal) => Padding(
          padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 18),
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              mainAxisSize: MainAxisSize.min,
              children: [
                _modalHeader(
                  existing == null ? '👷 Add Worker & Dynamic Label' : '👷 Edit Worker Entry',
                  'Same worker multiple roles/labels ke liye add ho sakta hai',
                ),
                const SizedBox(height: 12),
                if (_mWorkers.isNotEmpty) ...[
                  const Text('Primary List se Worker chunein:', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.mut)),
                  const SizedBox(height: 6),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: _mWorkers.map((w) {
                        final wName = (w['name'] ?? '').toString();
                        final wId = (w['person_id'] ?? '').toString();
                        final sel = nameCtrl.text == wName;
                        return Padding(
                          padding: const EdgeInsets.only(right: 6),
                          child: ChoiceChip(
                            label: Text('$wId • $wName'),
                            selected: sel,
                            selectedColor: AppColors.navy800,
                            labelStyle: TextStyle(
                              color: sel ? Colors.white : AppColors.navy900,
                              fontWeight: FontWeight.w700,
                              fontSize: 12,
                            ),
                            onSelected: (_) {
                              setModal(() {
                                nameCtrl.text = wName;
                                workerCode = wId;
                                if (roleCtrl.text.isEmpty) {
                                  roleCtrl.text = (w['default_role'] ?? '').toString();
                                }
                                final r = toNum(w['default_rate']);
                                if (r > 0 && rateCtrl.text.isEmpty) {
                                  rateCtrl.text = _cleanNum(r);
                                  wageCtrl.text = _cleanNum(r);
                                }
                              });
                            },
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                  const SizedBox(height: 10),
                ],
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Worker Name *'),
                ),
                const SizedBox(height: 12),
                if (_mRoles.isNotEmpty) ...[
                  const Text('Dynamic Role / Label (Select ya apna custom likhein):',
                      style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.mut)),
                  const SizedBox(height: 6),
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: _mRoles.map((r) {
                      final rName = (r['name'] ?? '').toString();
                      final sel = roleCtrl.text == rName;
                      return ChoiceChip(
                        label: Text(rName),
                        selected: sel,
                        selectedColor: AppColors.navy700,
                        labelStyle: TextStyle(
                          color: sel ? Colors.white : AppColors.navy900,
                          fontSize: 11.5,
                          fontWeight: FontWeight.w700,
                        ),
                        onSelected: (_) {
                          setModal(() {
                            roleCtrl.text = rName;
                            final dr = toNum(r['default_rate']);
                            if (dr > 0) {
                              rateCtrl.text = _cleanNum(dr);
                              wageCtrl.text = _cleanNum(dr);
                            }
                          });
                        },
                      );
                    }).toList(),
                  ),
                  const SizedBox(height: 10),
                ],
                TextField(
                  controller: roleCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Role / Task Label *',
                    hintText: 'e.g. Tractor Driver, Loader, Binder, Task 1...',
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: rateCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Rate ₹'),
                        onChanged: (v) {
                          if (status != 'Absent') {
                            final numVal = toNum(v);
                            wageCtrl.text = _cleanNum(status == 'Half Day' ? numVal / 2 : numVal);
                          }
                        },
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextField(
                        controller: wageCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Wage ₹'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  value: status,
                  decoration: const InputDecoration(labelText: 'Status'),
                  items: kWorkerStatuses.map((s) => DropdownMenuItem(value: s, child: Text(s))).toList(),
                  onChanged: (v) {
                    if (v == null) return;
                    setModal(() {
                      status = v;
                      final rt = toNum(rateCtrl.text);
                      if (v == 'Absent') {
                        wageCtrl.text = '0';
                      } else if (v == 'Half Day' && rt > 0) {
                        wageCtrl.text = _cleanNum(rt / 2);
                      } else if (rt > 0 && toNum(wageCtrl.text) == 0) {
                        wageCtrl.text = _cleanNum(rt);
                      }
                    });
                  },
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: remCtrl,
                  decoration: const InputDecoration(labelText: 'Remarks'),
                ),
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: ElevatedButton.icon(
                        onPressed: () async {
                          if (nameCtrl.text.trim().isEmpty || roleCtrl.text.trim().isEmpty) {
                            ScaffoldMessenger.of(ctx).showSnackBar(
                              const SnackBar(content: Text('Worker Name aur Role/Label zaroori hai.')),
                            );
                            return;
                          }
                          await DatabaseHelper.instance.saveSheetWorker({
                            'sheet_id': _sheetId,
                            'worker_code': workerCode,
                            'worker_name': nameCtrl.text.trim(),
                            'role_label': roleCtrl.text.trim(),
                            'rate': toNum(rateCtrl.text),
                            'wage': toNum(wageCtrl.text),
                            'status': status,
                            'remarks': remCtrl.text.trim(),
                          }, id: existing?['id'] as int?);
                          if (ctx.mounted) Navigator.pop(ctx, 'saved');
                        },
                        icon: const Icon(Icons.save_rounded, size: 18),
                        label: const Text('Save'),
                      ),
                    ),
                    if (existing == null) ...[
                      const SizedBox(width: 8),
                      Expanded(
                        child: ElevatedButton.icon(
                          style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
                          onPressed: () async {
                            if (nameCtrl.text.trim().isEmpty || roleCtrl.text.trim().isEmpty) return;
                            await DatabaseHelper.instance.saveSheetWorker({
                              'sheet_id': _sheetId,
                              'worker_code': workerCode,
                              'worker_name': nameCtrl.text.trim(),
                              'role_label': roleCtrl.text.trim(),
                              'rate': toNum(rateCtrl.text),
                              'wage': toNum(wageCtrl.text),
                              'status': status,
                              'remarks': remCtrl.text.trim(),
                            });
                            if (ctx.mounted) Navigator.pop(ctx, 'again');
                          },
                          icon: const Icon(Icons.add_rounded, size: 18),
                          label: const Text('Save + Add'),
                        ),
                      ),
                    ],
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );

    if (res != null) {
      _changed = true;
      await _loadAll();
      if (res == 'again' && mounted) {
        await _openWorkerModal();
      }
    }
  }

  // ==================== EQUIPMENT ADD / EDIT MODAL ====================
  Future<void> _openEquipmentModal({Map<String, dynamic>? existing}) async {
    if (!await _ensureSheetSaved()) return;

    final nameCtrl = TextEditingController(text: (existing?['equipment_name'] ?? '').toString());
    String eqType = (existing?['equipment_type'] ?? 'Tractor').toString();
    if (!kEquipmentTypes.contains(eqType)) eqType = 'Tractor';
    final partyCtrl = TextEditingController(text: (existing?['party_name'] ?? '').toString());
    String basis = (existing?['basis'] ?? 'Din').toString();
    if (!kEquipmentBasis.contains(basis)) basis = 'Din';
    final qtyCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['qty']) : '1');
    final rateCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['rate']) : '');
    final totalCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['total_amount']) : '');
    final dieselCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['diesel_ltr']) : '');
    final infoCtrl = TextEditingController(text: (existing?['extra_info'] ?? '').toString());
    final remCtrl = TextEditingController(text: (existing?['remarks'] ?? '').toString());

    void recalc() {
      final t = toNum(qtyCtrl.text) * toNum(rateCtrl.text);
      totalCtrl.text = _cleanNum(t);
    }

    if (!mounted) return;
    final res = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(18))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModal) => Padding(
          padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 18),
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              mainAxisSize: MainAxisSize.min,
              children: [
                _modalHeader(
                  existing == null ? '🚜 Add Equipment' : '🚜 Edit Equipment',
                  'Party Name, Din ya Hr, Equipment Type aur info enter karein',
                ),
                const SizedBox(height: 12),
                if (_mEquip.isNotEmpty) ...[
                  const Text('Quick Select Equipment Master:', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.mut)),
                  const SizedBox(height: 6),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: _mEquip.map((eq) {
                        final en = (eq['name'] ?? '').toString();
                        final sel = nameCtrl.text == en;
                        return Padding(
                          padding: const EdgeInsets.only(right: 6),
                          child: ChoiceChip(
                            label: Text('${eq['code']} • $en'),
                            selected: sel,
                            selectedColor: AppColors.navy800,
                            labelStyle: TextStyle(
                              color: sel ? Colors.white : AppColors.navy900,
                              fontWeight: FontWeight.w700,
                              fontSize: 11.5,
                            ),
                            onSelected: (_) {
                              setModal(() {
                                nameCtrl.text = en;
                                final tp = (eq['etype'] ?? 'Tractor').toString();
                                if (kEquipmentTypes.contains(tp)) eqType = tp;
                                partyCtrl.text = (eq['party_name'] ?? '').toString();
                                final b = (eq['default_basis'] ?? 'Din').toString();
                                if (kEquipmentBasis.contains(b)) basis = b;
                                final dr = toNum(eq['default_rate']);
                                if (dr > 0) {
                                  rateCtrl.text = _cleanNum(dr);
                                  recalc();
                                }
                              });
                            },
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                  const SizedBox(height: 10),
                ],
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Equipment Name *'),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: eqType,
                        isExpanded: true,
                        decoration: const InputDecoration(labelText: 'Equipment Type'),
                        items: kEquipmentTypes.map((e) => DropdownMenuItem(value: e, child: Text(e))).toList(),
                        onChanged: (v) => setModal(() => eqType = v ?? 'Tractor'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: basis,
                        isExpanded: true,
                        decoration: const InputDecoration(labelText: 'Din / Hr'),
                        items: const [
                          DropdownMenuItem(value: 'Din', child: Text('Din (Per Day)')),
                          DropdownMenuItem(value: 'Hr', child: Text('Hr (Per Hour)')),
                        ],
                        onChanged: (v) => setModal(() => basis = v ?? 'Din'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: partyCtrl,
                  decoration: const InputDecoration(labelText: 'Party / Owner Name'),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: qtyCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: InputDecoration(labelText: 'Qty ($basis)'),
                        onChanged: (_) => setModal(recalc),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: TextField(
                        controller: rateCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: InputDecoration(labelText: 'Rate ₹/$basis'),
                        onChanged: (_) => setModal(recalc),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: TextField(
                        controller: totalCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Total ₹'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: dieselCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Diesel (Ltr)'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      flex: 2,
                      child: TextField(
                        controller: infoCtrl,
                        decoration: const InputDecoration(labelText: 'Related Info (Meter / Repair)'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: remCtrl,
                  decoration: const InputDecoration(labelText: 'Remarks'),
                ),
                const SizedBox(height: 16),
                ElevatedButton.icon(
                  onPressed: () async {
                    if (nameCtrl.text.trim().isEmpty) return;
                    await DatabaseHelper.instance.saveSheetEquipment({
                      'sheet_id': _sheetId,
                      'equipment_name': nameCtrl.text.trim(),
                      'equipment_type': eqType,
                      'party_name': partyCtrl.text.trim(),
                      'basis': basis,
                      'qty': toNum(qtyCtrl.text),
                      'rate': toNum(rateCtrl.text),
                      'total_amount': toNum(totalCtrl.text),
                      'diesel_ltr': toNum(dieselCtrl.text),
                      'extra_info': infoCtrl.text.trim(),
                      'remarks': remCtrl.text.trim(),
                    }, id: existing?['id'] as int?);
                    if (ctx.mounted) Navigator.pop(ctx, 'saved');
                  },
                  icon: const Icon(Icons.save_rounded, size: 18),
                  label: const Text('Save Equipment'),
                ),
              ],
            ),
          ),
        ),
      ),
    );

    if (res != null) {
      _changed = true;
      await _loadAll();
    }
  }

  // ==================== WORK ADD / EDIT MODAL (ALL 6 BRANCHES) ====================
  Future<void> _openWorkModal({required String workType, Map<String, dynamic>? existing}) async {
    if (!await _ensureSheetSaved()) return;

    String wt = (existing?['work_type'] ?? workType).toString();
    final farmerCtrl = TextEditingController(text: (existing?['farmer_name'] ?? '').toString());
    final itemCtrl = TextEditingController(text: (existing?['item_name'] ?? '').toString());
    String itemUnit = (existing?['unit'] ?? 'Qtl').toString();
    if (!kItemUnits.contains(itemUnit)) itemUnit = 'Qtl';
    final vehCtrl = TextEditingController(text: (existing?['vehicle_no'] ?? '').toString());
    String rentBasis = (existing?['basis'] ?? 'Din').toString();
    if (!kEquipmentBasis.contains(rentBasis)) rentBasis = 'Din';

    final qtyCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['qty']) : '');
    final rateCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['rate']) : '');
    final lumpCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['lumpsum']) : '');
    String lastCalcSource = (existing != null && toNum(existing['lumpsum']) > 0 && toNum(existing['rate']) == 0)
        ? 'lumpsum'
        : 'rate';

    void onQtyChanged() {
      final q = toNum(qtyCtrl.text);
      if (q <= 0) return;
      if (lastCalcSource == 'lumpsum') {
        final l = toNum(lumpCtrl.text);
        if (l > 0) rateCtrl.text = _cleanNum(double.parse((l / q).toStringAsFixed(2)));
      } else {
        final r = toNum(rateCtrl.text);
        if (r > 0) lumpCtrl.text = _cleanNum(double.parse((q * r).toStringAsFixed(2)));
      }
    }

    void onRateChanged() {
      lastCalcSource = 'rate';
      final q = toNum(qtyCtrl.text);
      final r = toNum(rateCtrl.text);
      if (q > 0) {
        lumpCtrl.text = r > 0 ? _cleanNum(double.parse((q * r).toStringAsFixed(2))) : '';
      }
    }

    void onLumpChanged() {
      lastCalcSource = 'lumpsum';
      final q = toNum(qtyCtrl.text);
      final l = toNum(lumpCtrl.text);
      if (q > 0) {
        rateCtrl.text = l > 0 ? _cleanNum(double.parse((l / q).toStringAsFixed(2))) : '';
      }
    }

    final lotCtrl = TextEditingController(text: (existing?['processed_lot'] ?? '').toString());
    final lotTakenCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['lot_taken_qtl']) : '');
    final procQtyCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['processed_qty']) : '');
    final loaderChgCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['loader_charge']) : '');
    final transChgCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['transport_charge']) : '');
    final paidCtrl = TextEditingController(text: existing != null ? _cleanNum(existing['paid_amount']) : '');
    final remCtrl = TextEditingController(text: (existing?['remarks'] ?? '').toString());

    String flowDir = (existing?['flow_dir'] ?? (wt == WorkTypes.sale ? 'Received' : 'Paid')).toString();
    if (!kFlowDirections.contains(flowDir)) {
      flowDir = wt == WorkTypes.sale ? 'Received' : 'Paid';
    }

    final accNames = _mAccounts.map((a) => (a['name'] ?? '').toString()).where((s) => s.isNotEmpty).toList();
    if (accNames.isEmpty) accNames.addAll(['Cash', 'UPI / PhonePe', 'Bank', 'Udhar / Credit']);
    String accType = (existing?['account_type'] ?? accNames.first).toString();
    if (!accNames.contains(accType)) accNames.insert(0, accType);

    String statusSel = existing != null ? (existing['status'] ?? 'Auto').toString() : 'Auto';
    final statusOpts = ['Auto', ...kPaymentStatuses];
    if (!statusOpts.contains(statusSel)) statusSel = 'Auto';

    if (!mounted) return;
    final res = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(18))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModal) {
          final math = DatabaseHelper.computeWorkMath(
            qty: toNum(qtyCtrl.text),
            rate: toNum(rateCtrl.text),
            lumpsum: toNum(lumpCtrl.text),
            paid: toNum(paidCtrl.text),
            overrideStatus: statusSel,
          );

          final isAgri = wt == WorkTypes.agriWaste;
          final isPre = wt == WorkTypes.preProcessing;
          final isRent = wt == WorkTypes.rentService;
          final isLoader = wt == WorkTypes.loader;
          final isSale = wt == WorkTypes.sale;
          final isBinder = wt == WorkTypes.binder;

          final partyLabel = isSale
              ? 'Buyer / Plant Name'
              : (isRent || isLoader ? 'Party / Farmer Name' : 'Farmer Name');
          final paidLabel = flowDir == 'Received' ? 'Amount Received (Mila) ₹' : 'Abhi Payment Diya (Paid) ₹';

          return Padding(
            padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 18),
            child: SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                mainAxisSize: MainAxisSize.min,
                children: [
                  _modalHeader(
                    '${existing == null ? 'Add' : 'Edit'} Work — $wt',
                    'Rate ya Lumpsum mein se koi ek dalein — dusra auto-calculate hoga',
                  ),
                  const SizedBox(height: 10),

                  // Live Calculation Strip
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                    decoration: BoxDecoration(
                      color: AppColors.navy50,
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('TOTAL ₹', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: AppColors.mut)),
                            Text('₹${fmtNum(math.total)}', style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: AppColors.navy900)),
                          ],
                        ),
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.center,
                          children: [
                            const Text('BALANCE ₹', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: AppColors.mut)),
                            Text(
                              '₹${fmtNum(math.balance)}',
                              style: TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w800,
                                color: math.balance > 0 ? AppColors.rose : AppColors.emerald,
                              ),
                            ),
                          ],
                        ),
                        _statusPill(math.status),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),

                  // Quick Farmer / Party Pick
                  if (_mFarmers.isNotEmpty) ...[
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: Row(
                        children: _mFarmers.map((f) {
                          final fn = (f['name'] ?? '').toString();
                          final sel = farmerCtrl.text == fn;
                          return Padding(
                            padding: const EdgeInsets.only(right: 6),
                            child: ChoiceChip(
                              label: Text(fn),
                              selected: sel,
                              selectedColor: AppColors.navy800,
                              labelStyle: TextStyle(
                                color: sel ? Colors.white : AppColors.navy900,
                                fontSize: 11.5,
                                fontWeight: FontWeight.w700,
                              ),
                              onSelected: (_) => setModal(() => farmerCtrl.text = fn),
                            ),
                          );
                        }).toList(),
                      ),
                    ),
                    const SizedBox(height: 8),
                  ],
                  TextField(
                    controller: farmerCtrl,
                    decoration: InputDecoration(labelText: '$partyLabel *'),
                  ),
                  const SizedBox(height: 10),

                  // Quick Item Pick
                  if (_mItems.isNotEmpty) ...[
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: Row(
                        children: _mItems.map((it) {
                          final iname = (it['name'] ?? '').toString();
                          final sel = itemCtrl.text == iname;
                          return Padding(
                            padding: const EdgeInsets.only(right: 6),
                            child: ChoiceChip(
                              label: Text('$iname (${it['unit'] ?? 'Qtl'})'),
                              selected: sel,
                              selectedColor: AppColors.navy700,
                              labelStyle: TextStyle(
                                color: sel ? Colors.white : AppColors.navy900,
                                fontSize: 11.5,
                                fontWeight: FontWeight.w700,
                              ),
                              onSelected: (_) => setModal(() {
                                itemCtrl.text = iname;
                                final u = (it['unit'] ?? 'Qtl').toString();
                                if (kItemUnits.contains(u)) itemUnit = u;
                                final dr = toNum(it['default_rate']);
                                if (dr > 0 && rateCtrl.text.isEmpty) {
                                  rateCtrl.text = _cleanNum(dr);
                                  onRateChanged();
                                }
                              }),
                            ),
                          );
                        }).toList(),
                      ),
                    ),
                    const SizedBox(height: 8),
                  ],
                  Row(
                    children: [
                      Expanded(
                        flex: 3,
                        child: TextField(
                          controller: itemCtrl,
                          decoration: InputDecoration(
                            labelText: isRent ? 'Service / Item' : 'Item (Naya naam likh sakte hain)',
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        flex: 2,
                        child: DropdownButtonFormField<String>(
                          value: itemUnit,
                          isExpanded: true,
                          decoration: const InputDecoration(labelText: 'Unit'),
                          items: kItemUnits.map((u) => DropdownMenuItem(value: u, child: Text(u))).toList(),
                          onChanged: (v) => setModal(() => itemUnit = v ?? 'Qtl'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),

                  if (isSale || isLoader) ...[
                    TextField(
                      controller: vehCtrl,
                      decoration: const InputDecoration(labelText: 'Vehicle No.'),
                    ),
                    const SizedBox(height: 10),
                  ],

                  if (isRent) ...[
                    DropdownButtonFormField<String>(
                      value: rentBasis,
                      decoration: const InputDecoration(labelText: 'Din / Hr'),
                      items: const [
                        DropdownMenuItem(value: 'Din', child: Text('Din (Per Day)')),
                        DropdownMenuItem(value: 'Hr', child: Text('Hr (Per Hour)')),
                      ],
                      onChanged: (v) => setModal(() => rentBasis = v ?? 'Din'),
                    ),
                    const SizedBox(height: 10),
                  ],

                  // Qty, Rate, Lumpsum (Bidirectional Auto-Calc!)
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: qtyCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: InputDecoration(labelText: isSale ? 'Net Qty ($itemUnit)' : 'Qty ($itemUnit)'),
                          onChanged: (_) => setModal(onQtyChanged),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextField(
                          controller: rateCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: InputDecoration(labelText: 'Rate ₹/$itemUnit'),
                          onChanged: (_) => setModal(onRateChanged),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextField(
                          controller: lumpCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: const InputDecoration(labelText: 'Lumpsum ₹'),
                          onChanged: (_) => setModal(onLumpChanged),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),

                  // Agri Waste specific fields (from client image!)
                  if (isAgri) ...[
                    Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: lotCtrl,
                            decoration: const InputDecoration(labelText: 'Processed Lot'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextField(
                            controller: lotTakenCtrl,
                            keyboardType: const TextInputType.numberWithOptions(decimal: true),
                            decoration: const InputDecoration(labelText: 'Lot se kitna Qtl liya'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                  ],

                  // Pre-Processing & Binder specific field (from client image!)
                  if (isPre || isBinder) ...[
                    TextField(
                      controller: procQtyCtrl,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: const InputDecoration(labelText: 'Processed Qty'),
                    ),
                    const SizedBox(height: 10),
                  ],

                  // Sale extra charges
                  if (isSale) ...[
                    Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: loaderChgCtrl,
                            keyboardType: const TextInputType.numberWithOptions(decimal: true),
                            decoration: const InputDecoration(labelText: 'Loader Charge ₹'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextField(
                            controller: transChgCtrl,
                            keyboardType: const TextInputType.numberWithOptions(decimal: true),
                            decoration: const InputDecoration(labelText: 'Transport Charge ₹'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                  ],

                  // Payment Direction (Paid vs Received), Amount, Account Type, Status
                  Row(
                    children: [
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          value: flowDir,
                          isExpanded: true,
                          decoration: const InputDecoration(labelText: 'Hisab (Diya / Mila)'),
                          items: const [
                            DropdownMenuItem(value: 'Paid', child: Text('Paid (Diya)')),
                            DropdownMenuItem(value: 'Received', child: Text('Received (Mila)')),
                          ],
                          onChanged: (v) => setModal(() => flowDir = v ?? 'Paid'),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          value: accType,
                          isExpanded: true,
                          decoration: const InputDecoration(labelText: 'Account Type'),
                          items: accNames.map((a) => DropdownMenuItem(value: a, child: Text(a))).toList(),
                          onChanged: (v) => setModal(() => accType = v ?? accNames.first),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: paidCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: InputDecoration(labelText: paidLabel),
                          onChanged: (_) => setModal(() {}),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          value: statusSel,
                          isExpanded: true,
                          decoration: const InputDecoration(labelText: 'Status'),
                          items: statusOpts
                              .map((s) => DropdownMenuItem(
                                    value: s,
                                    child: Text(s == 'Auto' ? 'Auto (${math.status})' : s),
                                  ))
                              .toList(),
                          onChanged: (v) => setModal(() => statusSel = v ?? 'Auto'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: remCtrl,
                    decoration: const InputDecoration(labelText: 'Remarks'),
                  ),
                  const SizedBox(height: 16),
                  ElevatedButton.icon(
                    onPressed: () async {
                      if (farmerCtrl.text.trim().isEmpty && itemCtrl.text.trim().isEmpty) {
                        ScaffoldMessenger.of(ctx).showSnackBar(
                          SnackBar(content: Text('$partyLabel ya Item enter karein.')),
                        );
                        return;
                      }
                      await DatabaseHelper.instance.saveSheetWork({
                        'sheet_id': _sheetId,
                        'work_type': wt,
                        'farmer_name': farmerCtrl.text.trim(),
                        'item_name': itemCtrl.text.trim(),
                        'unit': itemUnit,
                        'vehicle_no': vehCtrl.text.trim(),
                        'basis': isRent ? rentBasis : '',
                        'qty': toNum(qtyCtrl.text),
                        'rate': toNum(rateCtrl.text),
                        'lumpsum': toNum(lumpCtrl.text),
                        'processed_lot': lotCtrl.text.trim(),
                        'lot_taken_qtl': toNum(lotTakenCtrl.text),
                        'processed_qty': toNum(procQtyCtrl.text),
                        'loader_charge': toNum(loaderChgCtrl.text),
                        'transport_charge': toNum(transChgCtrl.text),
                        'paid_amount': toNum(paidCtrl.text),
                        'flow_dir': flowDir,
                        'account_type': accType,
                        'status': statusSel,
                        'remarks': remCtrl.text.trim(),
                      }, id: existing?['id'] as int?);
                      if (ctx.mounted) Navigator.pop(ctx, 'saved');
                    },
                    icon: const Icon(Icons.save_rounded, size: 18),
                    label: Text('Save $wt'),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );

    if (res != null) {
      _changed = true;
      await _loadAll();
    }
  }

  String _cleanNum(dynamic v) {
    final n = toNum(v);
    if (n == 0) return '';
    return n == n.roundToDouble() ? n.toInt().toString() : n.toString();
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) Navigator.pop(context, _changed);
      },
      child: Scaffold(
        backgroundColor: AppColors.bg,
        appBar: AppBar(
          title: Text(_sheetId == null ? 'New Daily Sheet' : 'Daily Sheet • $_entryDate'),
          leading: IconButton(
            icon: const Icon(Icons.arrow_back_rounded),
            onPressed: () => Navigator.pop(context, _changed),
          ),
          actions: [
            if (_sheetId != null)
              IconButton(
                tooltip: 'Delete Sheet',
                icon: const Icon(Icons.delete_outline_rounded, color: Color(0xFFFCA5A5)),
                onPressed: _deleteSheet,
              ),
          ],
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : Column(
                children: [
                  // ===== 4-STEP NAVIGATION BAR =====
                  Container(
                    color: AppColors.navy900,
                    padding: const EdgeInsets.fromLTRB(10, 6, 10, 10),
                    child: Row(
                      children: [
                        _stepTab(0, '1. Team', _teamNameCtrl.text.isNotEmpty ? '✓' : ''),
                        _stepTab(1, '2. Workers', '${_workers.length}'),
                        _stepTab(2, '3. Equip', '${_equipments.length}'),
                        _stepTab(3, '4. Work', '${_works.length}'),
                      ],
                    ),
                  ),
                  Expanded(
                    child: IndexedStack(
                      index: _step,
                      children: [
                        _buildStepTeam(),
                        _buildStepWorkers(),
                        _buildStepEquipment(),
                        _buildStepWork(),
                      ],
                    ),
                  ),
                ],
              ),
      ),
    );
  }

  Widget _stepTab(int idx, String label, String badge) {
    final active = _step == idx;
    return Expanded(
      child: InkWell(
        onTap: () => _goStep(idx),
        borderRadius: BorderRadius.circular(9),
        child: Container(
          margin: const EdgeInsets.symmetric(horizontal: 3),
          padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 4),
          decoration: BoxDecoration(
            color: active ? Colors.white : Colors.white.withOpacity(0.12),
            borderRadius: BorderRadius.circular(9),
            border: Border.all(
              color: active ? AppColors.goldLight : Colors.white.withOpacity(0.18),
              width: active ? 1.8 : 1,
            ),
          ),
          child: Column(
            children: [
              Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.w800,
                  color: active ? AppColors.navy900 : Colors.white,
                ),
              ),
              if (badge.isNotEmpty)
                Text(
                  badge,
                  style: TextStyle(
                    fontSize: 10,
                    fontWeight: FontWeight.w800,
                    color: active ? AppColors.emerald : AppColors.goldLight,
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  // ==================== STEP 1: DATE & TEAM ====================
  Widget _buildStepTeam() {
    return ListView(
      padding: const EdgeInsets.all(14),
      children: [
        _sectionCard(
          title: '📅 Step 1: Select Date & Assign Team',
          child: Padding(
            padding: const EdgeInsets.all(15),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                InkWell(
                  onTap: _pickDate,
                  child: InputDecorator(
                    decoration: const InputDecoration(
                      labelText: 'Select Date *',
                      suffixIcon: Icon(Icons.calendar_month_rounded, color: AppColors.navy700),
                    ),
                    child: Text(_entryDate, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                  ),
                ),
                const SizedBox(height: 14),
                if (_mTeams.isNotEmpty) ...[
                  const Text('Select from Team Master (ya niche custom likhein):',
                      style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.mut)),
                  const SizedBox(height: 7),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: _mTeams.map((t) {
                      final tn = (t['name'] ?? '').toString();
                      final sel = _teamNameCtrl.text == tn;
                      return ChoiceChip(
                        label: Text(tn),
                        selected: sel,
                        selectedColor: AppColors.navy800,
                        labelStyle: TextStyle(
                          color: sel ? Colors.white : AppColors.navy900,
                          fontWeight: FontWeight.w700,
                          fontSize: 12.5,
                        ),
                        onSelected: (_) => setState(() {
                          _teamNameCtrl.text = tn;
                          if (_teamLabelCtrl.text.isEmpty) _teamLabelCtrl.text = (t['label'] ?? '').toString();
                          if (_teamRemarkCtrl.text.isEmpty) _teamRemarkCtrl.text = (t['remarks'] ?? '').toString();
                        }),
                      );
                    }).toList(),
                  ),
                  const SizedBox(height: 14),
                ],
                TextField(
                  controller: _teamNameCtrl,
                  decoration: const InputDecoration(labelText: 'Team Name *', hintText: 'e.g. Team Alpha'),
                  onChanged: (_) => setState(() {}),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _teamLabelCtrl,
                  decoration: const InputDecoration(labelText: 'Label (Apne hisab se)', hintText: 'e.g. Morning Harvest'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _teamRemarkCtrl,
                  decoration: const InputDecoration(labelText: 'Remarks'),
                  maxLines: 2,
                ),
                const SizedBox(height: 18),
                ElevatedButton.icon(
                  onPressed: () => _goStep(1),
                  icon: const Icon(Icons.arrow_forward_rounded),
                  label: const Text('Save & Next → Workers'),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  // ==================== STEP 2: WORKERS ====================
  Widget _buildStepWorkers() {
    // Group by worker to highlight multi-label tasks per worker!
    final grouped = <String, ({int tasks, double totalWage})>{};
    double grandWage = 0;
    for (final w in _workers) {
      final n = (w['worker_name'] ?? '').toString();
      final wg = toNum(w['wage']);
      grandWage += wg;
      final cur = grouped[n] ?? (tasks: 0, totalWage: 0);
      grouped[n] = (tasks: cur.tasks + 1, totalWage: cur.totalWage + wg);
    }

    return ListView(
      padding: const EdgeInsets.fromLTRB(14, 14, 14, 30),
      children: [
        _sectionCard(
          title: '👷 Step 2: Select Workers & Dynamic Labels',
          trailing: Text(
            'Total: ₹${fmtNum(grandWage)}',
            style: const TextStyle(color: AppColors.goldLight, fontWeight: FontWeight.w800, fontSize: 13),
          ),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                ElevatedButton.icon(
                  onPressed: () => _openWorkerModal(),
                  style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
                  icon: const Icon(Icons.person_add_alt_1_rounded),
                  label: const Text('+ Add Worker (Dynamic Role / Label)'),
                ),
                if (grouped.isNotEmpty || _dayTotals.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(11),
                    decoration: BoxDecoration(
                      color: AppColors.navy50,
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '$_entryDate • Worker-Wise Day Total Wages (All Tags):',
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppColors.mut),
                        ),
                        const SizedBox(height: 7),
                        ...(_dayTotals.isNotEmpty ? _dayTotals.entries : const <MapEntry<String, ({String personId, int tagCount, double dayWage, List<String> tags})>>[])
                            .map((e) => Container(
                                  margin: const EdgeInsets.only(bottom: 5),
                                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
                                  decoration: BoxDecoration(
                                    color: Colors.white,
                                    borderRadius: BorderRadius.circular(8),
                                    border: Border.all(color: AppColors.border),
                                  ),
                                  child: Row(
                                    children: [
                                      Expanded(
                                        child: Column(
                                          crossAxisAlignment: CrossAxisAlignment.start,
                                          children: [
                                            Text(
                                              '${e.value.personId.isNotEmpty ? '${e.value.personId} • ' : ''}${e.key}',
                                              style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800, color: AppColors.navy900),
                                            ),
                                            Text(
                                              e.value.tags.join(' + '),
                                              style: const TextStyle(fontSize: 11, color: AppColors.mut),
                                            ),
                                          ],
                                        ),
                                      ),
                                      Text(
                                        'Day Total: ₹${fmtNum(e.value.dayWage)}',
                                        style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800, color: AppColors.emerald),
                                      ),
                                    ],
                                  ),
                                )),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                if (_workers.isEmpty)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 22),
                    child: Text(
                      'Abhi koi worker add nahi hua.\n"+ Add Worker" dabakar worker aur uska dynamic label add karein.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: AppColors.mut, fontSize: 13),
                    ),
                  )
                else
                  ..._workers.map((w) => Container(
                        margin: const EdgeInsets.only(bottom: 9),
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: AppColors.navy50,
                          borderRadius: BorderRadius.circular(11),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Wrap(
                                    spacing: 6,
                                    runSpacing: 4,
                                    crossAxisAlignment: WrapCrossAlignment.center,
                                    children: [
                                      Text(
                                        (w['worker_name'] ?? '').toString(),
                                        style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14.5, color: AppColors.navy900),
                                      ),
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2.5),
                                        decoration: BoxDecoration(
                                          color: AppColors.navy800,
                                          borderRadius: BorderRadius.circular(999),
                                        ),
                                        child: Text(
                                          (w['role_label'] ?? '').toString(),
                                          style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w700),
                                        ),
                                      ),
                                      _statusPill((w['status'] ?? 'Present').toString()),
                                    ],
                                  ),
                                  const SizedBox(height: 5),
                                  Text(
                                    'Rate: ₹${fmtNum(toNum(w['rate']))}  •  Wage: ₹${fmtNum(toNum(w['wage']))}',
                                    style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: AppColors.emerald),
                                  ),
                                  if ((w['remarks'] ?? '').toString().isNotEmpty)
                                    Padding(
                                      padding: const EdgeInsets.only(top: 3),
                                      child: Text(
                                        'Remark: ${w['remarks']}',
                                        style: const TextStyle(fontSize: 11.5, color: AppColors.mut),
                                      ),
                                    ),
                                ],
                              ),
                            ),
                            IconButton(
                              icon: const Icon(Icons.edit_rounded, size: 19, color: AppColors.navy700),
                              onPressed: () => _openWorkerModal(existing: w),
                            ),
                            IconButton(
                              icon: const Icon(Icons.delete_outline_rounded, size: 19, color: AppColors.rose),
                              onPressed: () async {
                                await DatabaseHelper.instance.deleteSheetWorker(w['id'] as int);
                                _changed = true;
                                await _loadAll();
                              },
                            ),
                          ],
                        ),
                      )),
                const SizedBox(height: 8),
                ElevatedButton.icon(
                  onPressed: () => _goStep(2),
                  icon: const Icon(Icons.arrow_forward_rounded),
                  label: const Text('Next → Equipment'),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  // ==================== STEP 3: EQUIPMENT ====================
  Widget _buildStepEquipment() {
    final grandEq = _equipments.fold<double>(0, (s, e) => s + toNum(e['total_amount']));

    return ListView(
      padding: const EdgeInsets.fromLTRB(14, 14, 14, 30),
      children: [
        _sectionCard(
          title: '🚜 Step 3: Select Equipment (Din / Hr)',
          trailing: Text(
            'Total: ₹${fmtNum(grandEq)}',
            style: const TextStyle(color: AppColors.goldLight, fontWeight: FontWeight.w800, fontSize: 13),
          ),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                ElevatedButton.icon(
                  onPressed: () => _openEquipmentModal(),
                  style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
                  icon: const Icon(Icons.add_rounded),
                  label: const Text('+ Add Equipment'),
                ),
                const SizedBox(height: 12),
                if (_equipments.isEmpty)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 22),
                    child: Text(
                      'Abhi koi equipment add nahi hua.\nParty Name, Din/Hr, Equipment Type aur rate add karein.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: AppColors.mut, fontSize: 13),
                    ),
                  )
                else
                  ..._equipments.map((e) => Container(
                        margin: const EdgeInsets.only(bottom: 9),
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: AppColors.navy50,
                          borderRadius: BorderRadius.circular(11),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Wrap(
                                    spacing: 6,
                                    runSpacing: 4,
                                    crossAxisAlignment: WrapCrossAlignment.center,
                                    children: [
                                      Text(
                                        (e['equipment_name'] ?? '').toString(),
                                        style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14.5, color: AppColors.navy900),
                                      ),
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2.5),
                                        decoration: BoxDecoration(
                                          color: AppColors.navy100,
                                          borderRadius: BorderRadius.circular(999),
                                        ),
                                        child: Text(
                                          '${e['equipment_type']} • ${e['basis']}',
                                          style: const TextStyle(color: AppColors.navy800, fontSize: 11, fontWeight: FontWeight.w800),
                                        ),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 4),
                                  if ((e['party_name'] ?? '').toString().isNotEmpty)
                                    Text('Party: ${e['party_name']}', style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
                                  Text(
                                    '${fmtNum(toNum(e['qty']))} ${e['basis']} × ₹${fmtNum(toNum(e['rate']))} = ₹${fmtNum(toNum(e['total_amount']))}'
                                    '${toNum(e['diesel_ltr']) > 0 ? '  •  Diesel: ${fmtNum(toNum(e['diesel_ltr']))} L' : ''}',
                                    style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: AppColors.emerald),
                                  ),
                                  if ((e['extra_info'] ?? '').toString().isNotEmpty)
                                    Text('Info: ${e['extra_info']}', style: const TextStyle(fontSize: 11.5, color: AppColors.tx2)),
                                  if ((e['remarks'] ?? '').toString().isNotEmpty)
                                    Text('Remark: ${e['remarks']}', style: const TextStyle(fontSize: 11.5, color: AppColors.mut)),
                                ],
                              ),
                            ),
                            IconButton(
                              icon: const Icon(Icons.edit_rounded, size: 19, color: AppColors.navy700),
                              onPressed: () => _openEquipmentModal(existing: e),
                            ),
                            IconButton(
                              icon: const Icon(Icons.delete_outline_rounded, size: 19, color: AppColors.rose),
                              onPressed: () async {
                                await DatabaseHelper.instance.deleteSheetEquipment(e['id'] as int);
                                _changed = true;
                                await _loadAll();
                              },
                            ),
                          ],
                        ),
                      )),
                const SizedBox(height: 8),
                ElevatedButton.icon(
                  onPressed: () => _goStep(3),
                  icon: const Icon(Icons.arrow_forward_rounded),
                  label: const Text('Next → Work Selection'),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  // ==================== STEP 4: WORK (6 BRANCHES) ====================
  Widget _buildStepWork() {
    final grandWork = _works.fold<double>(0, (s, w) => s + toNum(w['total_amount']));

    return ListView(
      padding: const EdgeInsets.fromLTRB(14, 14, 14, 34),
      children: [
        _sectionCard(
          title: '🌾 Step 4: Select Work Type & Add Entry',
          trailing: Text(
            'Total: ₹${fmtNum(grandWork)}',
            style: const TextStyle(color: AppColors.goldLight, fontWeight: FontWeight.w800, fontSize: 13),
          ),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text(
                  'Work Type select karein (Image flow ke mutabik 6 options):',
                  style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.mut),
                ),
                const SizedBox(height: 10),
                GridView.count(
                  crossAxisCount: 2,
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  mainAxisSpacing: 8,
                  crossAxisSpacing: 8,
                  childAspectRatio: 2.75,
                  children: WorkTypes.all.map((wt) {
                    return InkWell(
                      onTap: () => _openWorkModal(workType: wt),
                      borderRadius: BorderRadius.circular(10),
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                        decoration: BoxDecoration(
                          gradient: const LinearGradient(colors: [AppColors.navy800, AppColors.navy700]),
                          borderRadius: BorderRadius.circular(10),
                          boxShadow: [
                            BoxShadow(color: AppColors.navy900.withOpacity(0.14), blurRadius: 6, offset: const Offset(0, 2)),
                          ],
                        ),
                        child: Row(
                          children: [
                            Icon(WorkTypes.iconFor(wt), color: AppColors.goldLight, size: 19),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                '+ $wt',
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 12.5),
                              ),
                            ),
                          ],
                        ),
                      ),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 14),
                if (_works.isEmpty)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 22),
                    child: Text(
                      'Abhi koi work entry nahi hai.\nUpar kisi bhi Work Type button par tap karke entry add karein.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: AppColors.mut, fontSize: 13),
                    ),
                  )
                else
                  ..._works.map(_workCard),
                const SizedBox(height: 10),
                ElevatedButton.icon(
                  onPressed: () => Navigator.pop(context, _changed),
                  style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
                  icon: const Icon(Icons.check_circle_rounded),
                  label: const Text('Done — Save & Close Sheet'),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _workCard(Map<String, dynamic> w) {
    final wt = (w['work_type'] ?? '').toString();
    final tot = toNum(w['total_amount']);
    final paid = toNum(w['paid_amount']);
    final bal = toNum(w['balance_amount']);
    final unitStr = (w['unit'] ?? 'Qtl').toString().trim().isEmpty ? 'Qtl' : (w['unit'] ?? 'Qtl').toString().trim();
    final isRecv = (w['flow_dir'] ?? '').toString() == 'Received' || wt == WorkTypes.sale;
    final paidText = isRecv ? 'Received: ₹${fmtNum(paid)}' : 'Paid: ₹${fmtNum(paid)}';

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.navy50,
        borderRadius: BorderRadius.circular(11),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: 6,
                  runSpacing: 4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(color: AppColors.navy800, borderRadius: BorderRadius.circular(7)),
                      child: Text(wt, style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w800)),
                    ),
                    _statusPill((w['status'] ?? 'Pending').toString()),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  '${w['farmer_name']}${(w['item_name'] ?? '').toString().isNotEmpty ? ' • ${w['item_name']}' : ''}',
                  style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14, color: AppColors.navy900),
                ),
                const SizedBox(height: 3),
                Text(
                  'Qty: ${fmtNum(toNum(w['qty']))} $unitStr  •  Rate: ₹${fmtNum(toNum(w['rate']))}'
                  '${toNum(w['lumpsum']) > 0 ? '  •  Lumpsum: ₹${fmtNum(toNum(w['lumpsum']))}' : ''}',
                  style: const TextStyle(fontSize: 12, color: AppColors.tx2, fontWeight: FontWeight.w600),
                ),
                if ((w['processed_lot'] ?? '').toString().isNotEmpty || toNum(w['lot_taken_qtl']) > 0)
                  Text(
                    'Lot: ${w['processed_lot']}  •  Lot se liya: ${fmtNum(toNum(w['lot_taken_qtl']))} Qtl',
                    style: const TextStyle(fontSize: 12, color: AppColors.navy700, fontWeight: FontWeight.w700),
                  ),
                if (toNum(w['processed_qty']) > 0)
                  Text(
                    'Processed Qty: ${fmtNum(toNum(w['processed_qty']))} $unitStr',
                    style: const TextStyle(fontSize: 12, color: AppColors.navy700, fontWeight: FontWeight.w700),
                  ),
                if ((w['vehicle_no'] ?? '').toString().isNotEmpty)
                  Text('Vehicle: ${w['vehicle_no']}', style: const TextStyle(fontSize: 12, color: AppColors.tx2)),
                const SizedBox(height: 4),
                Text(
                  'Total: ₹${fmtNum(tot)}  •  $paidText (${w['account_type']})  •  Bal: ₹${fmtNum(bal)}',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                    color: bal > 0 ? (isRecv ? AppColors.navy700 : AppColors.rose) : AppColors.emerald,
                  ),
                ),
                if ((w['remarks'] ?? '').toString().isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 3),
                    child: Text('Remark: ${w['remarks']}', style: const TextStyle(fontSize: 11.5, color: AppColors.mut)),
                  ),
              ],
            ),
          ),
          Column(
            children: [
              IconButton(
                icon: const Icon(Icons.edit_rounded, size: 19, color: AppColors.navy700),
                onPressed: () => _openWorkModal(workType: wt, existing: w),
              ),
              IconButton(
                icon: const Icon(Icons.delete_outline_rounded, size: 19, color: AppColors.rose),
                onPressed: () async {
                  await DatabaseHelper.instance.deleteSheetWork(w['id'] as int);
                  _changed = true;
                  await _loadAll();
                },
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _sectionCard({required String title, Widget? trailing, required Widget child}) {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.border),
        boxShadow: [
          BoxShadow(color: AppColors.navy900.withOpacity(0.08), blurRadius: 12, offset: const Offset(0, 4)),
        ],
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(13),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
              decoration: const BoxDecoration(
                gradient: LinearGradient(colors: [AppColors.navy900, AppColors.navy800]),
              ),
              child: Row(
                children: [
                  Expanded(
                    child: Text(title, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 14.5)),
                  ),
                  if (trailing != null) trailing,
                ],
              ),
            ),
            child,
          ],
        ),
      ),
    );
  }

  Widget _modalHeader(String title, String sub) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Center(
          child: Container(
            width: 40,
            height: 4,
            margin: const EdgeInsets.only(bottom: 12),
            decoration: BoxDecoration(color: AppColors.border, borderRadius: BorderRadius.circular(99)),
          ),
        ),
        Text(title, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: AppColors.navy900)),
        Text(sub, style: const TextStyle(fontSize: 12, color: AppColors.mut)),
      ],
    );
  }

  Widget _statusPill(String st) {
    Color bg = AppColors.navy100;
    Color fg = AppColors.navy800;
    if (st == 'Paid' || st == 'Present') {
      bg = AppColors.emeraldSoft;
      fg = AppColors.emeraldDark;
    } else if (st == 'Partial' || st == 'Half Day') {
      bg = AppColors.amberSoft;
      fg = AppColors.amberDark;
    } else if (st == 'Pending' || st == 'Absent') {
      bg = AppColors.roseSoft;
      fg = AppColors.roseDark;
    }
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8.5, vertical: 3),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(999)),
      child: Text(st, style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w800, color: fg)),
    );
  }
}
