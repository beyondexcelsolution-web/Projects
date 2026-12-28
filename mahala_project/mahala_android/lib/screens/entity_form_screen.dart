import 'package:flutter/material.dart';
import 'package:sqflite/sqflite.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../theme/app_theme.dart';

class EntityFormScreen extends StatefulWidget {
  final String entityKey;
  final int? rowId;

  const EntityFormScreen({
    super.key,
    required this.entityKey,
    this.rowId,
  });

  @override
  State<EntityFormScreen> createState() => _EntityFormScreenState();
}

class _EntityFormScreenState extends State<EntityFormScreen> {
  final Map<String, TextEditingController> _ctrls = {};
  final Map<String, String> _selectVals = {};
  bool _loading = true;
  bool _saving = false;
  bool _changedAny = false;

  EntityDef get _ent => kMasters[widget.entityKey]!;
  bool get _isEdit => widget.rowId != null;

  @override
  void initState() {
    super.initState();
    _initForm();
  }

  @override
  void dispose() {
    for (final c in _ctrls.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _initForm() async {
    setState(() => _loading = true);
    Map<String, dynamic>? row;
    if (_isEdit) {
      row = await DatabaseHelper.instance.getMaster(widget.entityKey, widget.rowId!);
    }

    for (final f in _ent.fields) {
      if (f.type == FieldType.select) {
        final opts = f.options ?? const <String>[];
        final ex = row != null ? (row[f.col] ?? '').toString() : '';
        _selectVals[f.col] = ex.isNotEmpty ? ex : (opts.isNotEmpty ? opts.first : '');
      } else {
        String init = '';
        if (row != null && row[f.col] != null) {
          final v = row[f.col];
          init = v is num ? (v == v.roundToDouble() ? v.toInt().toString() : v.toString()) : v.toString();
        }
        _ctrls[f.col]?.dispose();
        _ctrls[f.col] = TextEditingController(text: init);
      }
    }

    if (!mounted) return;
    setState(() => _loading = false);
  }

  Future<void> _save({bool saveAndNew = false}) async {
    if (_saving) return;
    setState(() => _saving = true);

    final vals = <String, dynamic>{};
    for (final f in _ent.fields) {
      vals[f.col] = f.type == FieldType.select ? (_selectVals[f.col] ?? '') : (_ctrls[f.col]?.text.trim() ?? '');
    }

    try {
      final db = DatabaseHelper.instance;
      if (_isEdit) {
        await db.updateMaster(widget.entityKey, widget.rowId!, vals);
      } else {
        await db.insertMaster(widget.entityKey, vals);
      }
      _changedAny = true;
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Save ho gaya ✔'), backgroundColor: AppColors.emerald),
      );
      if (saveAndNew && !_isEdit) {
        await _initForm();
      } else {
        Navigator.pop(context, true);
      }
    } on DatabaseException catch (e) {
      if (!mounted) return;
      final msg = e.isUniqueConstraintError() ? 'Yeh naam ya ID pehle se hai.' : 'Database error: $e';
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg), backgroundColor: AppColors.rose));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _delete() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Pakka delete?'),
        content: const Text('Yeh master record delete ho jayega.'),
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
    await DatabaseHelper.instance.deleteMaster(widget.entityKey, widget.rowId!);
    if (!mounted) return;
    Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) Navigator.pop(context, _changedAny);
      },
      child: Scaffold(
        backgroundColor: AppColors.bg,
        appBar: AppBar(
          title: Text('${_ent.title} — ${_isEdit ? 'Edit' : 'Naya'}'),
          leading: IconButton(
            icon: const Icon(Icons.arrow_back_rounded),
            onPressed: () => Navigator.pop(context, _changedAny),
          ),
          actions: [
            if (_isEdit)
              IconButton(
                icon: const Icon(Icons.delete_outline_rounded, color: Color(0xFFFCA5A5)),
                onPressed: _delete,
              ),
          ],
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : ListView(
                padding: const EdgeInsets.all(14),
                children: [
                  Container(
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(13),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
                            decoration: const BoxDecoration(
                              gradient: LinearGradient(colors: [AppColors.navy900, AppColors.navy800]),
                            ),
                            child: Row(
                              children: [
                                Icon(_ent.icon, color: AppColors.goldLight, size: 20),
                                const SizedBox(width: 9),
                                Expanded(
                                  child: Text(
                                    '${_ent.title} Details',
                                    style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 15),
                                  ),
                                ),
                              ],
                            ),
                          ),
                          Padding(
                            padding: const EdgeInsets.all(16),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                ..._ent.fields.map(_buildField),
                                const SizedBox(height: 8),
                                Row(
                                  children: [
                                    Expanded(
                                      child: ElevatedButton.icon(
                                        onPressed: _saving ? null : () => _save(saveAndNew: false),
                                        icon: const Icon(Icons.save_rounded, size: 18),
                                        label: const Text('Save'),
                                      ),
                                    ),
                                    if (!_isEdit) ...[
                                      const SizedBox(width: 10),
                                      Expanded(
                                        child: ElevatedButton.icon(
                                          onPressed: _saving ? null : () => _save(saveAndNew: true),
                                          style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
                                          icon: const Icon(Icons.add_circle_outline_rounded, size: 18),
                                          label: const Text('Save + Naya'),
                                        ),
                                      ),
                                    ],
                                  ],
                                ),
                                const SizedBox(height: 10),
                                Row(
                                  children: [
                                    Expanded(
                                      child: OutlinedButton(
                                        onPressed: () => Navigator.pop(context, _changedAny),
                                        child: const Text('Wapas'),
                                      ),
                                    ),
                                    if (_isEdit) ...[
                                      const SizedBox(width: 10),
                                      Expanded(
                                        child: ElevatedButton.icon(
                                          onPressed: _delete,
                                          style: ElevatedButton.styleFrom(backgroundColor: AppColors.rose),
                                          icon: const Icon(Icons.delete_rounded, size: 18),
                                          label: const Text('Delete'),
                                        ),
                                      ),
                                    ],
                                  ],
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
      ),
    );
  }

  Widget _buildField(FieldDef f) {
    Widget input;
    if (f.type == FieldType.select) {
      final opts = f.options ?? const <String>[];
      final cur = _selectVals[f.col];
      final items = opts.contains(cur) ? opts : [if (cur != null && cur.isNotEmpty) cur, ...opts];
      input = DropdownButtonFormField<String>(
        value: items.contains(cur) ? cur : (items.isNotEmpty ? items.first : null),
        isExpanded: true,
        items: items.map((o) => DropdownMenuItem(value: o, child: Text(o))).toList(),
        onChanged: (v) => setState(() => _selectVals[f.col] = v ?? ''),
        decoration: InputDecoration(labelText: f.label),
      );
    } else {
      input = TextField(
        controller: _ctrls[f.col],
        keyboardType: f.type == FieldType.number
            ? const TextInputType.numberWithOptions(decimal: true)
            : TextInputType.text,
        decoration: InputDecoration(labelText: f.label),
      );
    }
    return Padding(padding: const EdgeInsets.only(bottom: 14), child: input);
  }
}
