import 'dart:io';
import 'dart:math';
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';
import 'costing_engine.dart';
import 'firebase_sync_service.dart';

class DbHelper {
  DbHelper._();
  static final DbHelper instance = DbHelper._();

  Database? _db;

  Future<String> getDbPath() async {
    final dir = await getDatabasesPath();
    return p.join(dir, 'papercup.db');
  }

  Future<Database> get database async {
    if (_db != null && _db!.isOpen) return _db!;
    final dbPath = await getDbPath();
    _db = await openDatabase(
      dbPath,
      version: 2,
      onCreate: (db, version) async {
        await _createSchema(db);
      },
      onUpgrade: (db, oldVersion, newVersion) async {
        await _ensureAllColumns(db);
      },
      onOpen: (db) async {
        await _ensureAllColumns(db);
      },
    );
    return _db!;
  }

  Future<void> closeDb() async {
    if (_db != null && _db!.isOpen) {
      await _db!.close();
      _db = null;
    }
  }

  static String generateUuid() {
    final rng = Random.secure();
    final bytes = List<int>.generate(16, (_) => rng.nextInt(256));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    final hex = bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
    return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-${hex.substring(12, 16)}-${hex.substring(16, 20)}-${hex.substring(20)}';
  }

  Future<void> _createSchema(Database db) async {
    await db.execute('''
      CREATE TABLE IF NOT EXISTS paper_masters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        gsm REAL NOT NULL,
        paper_rate_kg REAL NOT NULL DEFAULT 104.0,
        gst_rate_kg REAL NOT NULL DEFAULT 10.0,
        freight_rate_kg REAL NOT NULL DEFAULT 2.0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        sync_uuid TEXT,
        updated_at_ms INTEGER DEFAULT 0
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS polybag_masters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        length REAL NOT NULL,
        width REAL NOT NULL,
        line_type TEXT NOT NULL DEFAULT 'Single Line',
        packing_qty INTEGER NOT NULL DEFAULT 50,
        packet_qty INTEGER NOT NULL DEFAULT 100,
        cup_id INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        sync_uuid TEXT,
        updated_at_ms INTEGER DEFAULT 0
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS carton_masters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        length REAL NOT NULL,
        breadth REAL NOT NULL,
        height REAL NOT NULL,
        polybag_sleeves INTEGER NOT NULL DEFAULT 80,
        cups_per_packet INTEGER NOT NULL DEFAULT 50,
        packing_qty INTEGER NOT NULL DEFAULT 4000,
        capacity_pieces INTEGER NOT NULL DEFAULT 4000,
        rate REAL NOT NULL DEFAULT 25.0,
        extra_space_note TEXT DEFAULT '',
        cup_id INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        sync_uuid TEXT,
        updated_at_ms INTEGER DEFAULT 0
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS cup_sizes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        gsm REAL NOT NULL,
        sample_pcs INTEGER NOT NULL DEFAULT 50,
        sample_weight_kg REAL NOT NULL,
        production_per_day INTEGER NOT NULL DEFAULT 90000,
        working_days_month INTEGER NOT NULL DEFAULT 25,
        paper_rate_kg REAL NOT NULL DEFAULT 104.0,
        gst_rate_kg REAL NOT NULL DEFAULT 10.0,
        freight_rate_kg REAL NOT NULL DEFAULT 2.0,
        conversion_cost REAL NOT NULL DEFAULT 0.12,
        selected_selling_rate REAL DEFAULT 0.32,
        finished_cup_weight_gm REAL DEFAULT 1.85,
        bottom_gross_weight_gm REAL DEFAULT 0.0,
        bottom_rate_kg REAL DEFAULT 0.0,
        polybag_id INTEGER,
        carton_id INTEGER,
        paper_id INTEGER,
        min_selling_margin REAL DEFAULT 0.010,
        max_selling_margin REAL DEFAULT 0.090,
        min_margin_paise INTEGER DEFAULT 1,
        max_margin_paise INTEGER DEFAULT 9,
        margin_step_paise INTEGER DEFAULT 1,
        hidden_rate_tiers TEXT DEFAULT '',
        polybag_size TEXT DEFAULT '6 x 18 inch',
        polybag_packing_qty INTEGER DEFAULT 50,
        master_carton_size TEXT DEFAULT '15 x 16 x 23 inch',
        carton_packing_qty INTEGER DEFAULT 4000,
        carton_rate REAL DEFAULT 25.0,
        sync_uuid TEXT,
        updated_at_ms INTEGER DEFAULT 0
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS saved_costings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cup_id INTEGER,
        cup_name TEXT NOT NULL,
        paper_name TEXT DEFAULT '',
        gsm REAL DEFAULT 150.0,
        blank_pcs INTEGER DEFAULT 50,
        blank_weight_kg REAL DEFAULT 0.077,
        per_piece_weight_gm REAL DEFAULT 1.540,
        finished_cup_weight_gm REAL DEFAULT 1.850,
        bottom_gross_weight_gm REAL DEFAULT 0.0,
        bottom_rate_kg REAL DEFAULT 0.0,
        production_per_day INTEGER DEFAULT 90000,
        working_days_month INTEGER DEFAULT 25,
        monthly_production INTEGER DEFAULT 2250000,
        paper_rate_kg REAL DEFAULT 104.0,
        gst_rate_kg REAL DEFAULT 10.0,
        freight_rate_kg REAL DEFAULT 2.0,
        total_landed_rate_kg REAL DEFAULT 116.0,
        blank_cost REAL DEFAULT 0.0,
        conversion_cost REAL DEFAULT 0.120,
        base_cost REAL DEFAULT 0.0,
        selling_rate REAL DEFAULT 0.0,
        profit_per_piece REAL DEFAULT 0.0,
        monthly_profit REAL DEFAULT 0.0,
        min_selling_margin REAL DEFAULT 0.010,
        max_selling_margin REAL DEFAULT 0.090,
        min_margin_paise INTEGER DEFAULT 1,
        max_margin_paise INTEGER DEFAULT 9,
        margin_step_paise INTEGER DEFAULT 1,
        hidden_rate_tiers TEXT DEFAULT '',
        raw_material_pct REAL DEFAULT 0.0,
        conversion_pct REAL DEFAULT 0.0,
        profit_pct REAL DEFAULT 0.0,
        polybag_name TEXT DEFAULT '',
        carton_name TEXT DEFAULT '',
        notes TEXT DEFAULT '',
        saved_date TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        sync_uuid TEXT,
        updated_at_ms INTEGER DEFAULT 0
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS sync_tombstones (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        table_name TEXT NOT NULL,
        sync_uuid TEXT NOT NULL,
        deleted_at_ms INTEGER NOT NULL
      )
    ''');
  }

  Future<void> _ensureAllColumns(Database db) async {
    await _createSchema(db);
    await _addColumnIfMissing(db, 'paper_masters', 'sync_uuid', 'TEXT');
    await _addColumnIfMissing(db, 'paper_masters', 'updated_at_ms', 'INTEGER DEFAULT 0');

    await _addColumnIfMissing(db, 'polybag_masters', 'packet_qty', 'INTEGER DEFAULT 100');
    await _addColumnIfMissing(db, 'polybag_masters', 'cup_id', 'INTEGER');
    await _addColumnIfMissing(db, 'polybag_masters', 'sync_uuid', 'TEXT');
    await _addColumnIfMissing(db, 'polybag_masters', 'updated_at_ms', 'INTEGER DEFAULT 0');

    await _addColumnIfMissing(db, 'carton_masters', 'polybag_sleeves', 'INTEGER DEFAULT 80');
    await _addColumnIfMissing(db, 'carton_masters', 'cups_per_packet', 'INTEGER DEFAULT 50');
    await _addColumnIfMissing(db, 'carton_masters', 'capacity_pieces', 'INTEGER DEFAULT 4000');
    await _addColumnIfMissing(db, 'carton_masters', 'extra_space_note', "TEXT DEFAULT ''");
    await _addColumnIfMissing(db, 'carton_masters', 'cup_id', 'INTEGER');
    await _addColumnIfMissing(db, 'carton_masters', 'sync_uuid', 'TEXT');
    await _addColumnIfMissing(db, 'carton_masters', 'updated_at_ms', 'INTEGER DEFAULT 0');

    await _addColumnIfMissing(db, 'cup_sizes', 'bottom_gross_weight_gm', 'REAL DEFAULT 0.0');
    await _addColumnIfMissing(db, 'cup_sizes', 'bottom_rate_kg', 'REAL DEFAULT 0.0');
    await _addColumnIfMissing(db, 'cup_sizes', 'min_margin_paise', 'INTEGER DEFAULT 1');
    await _addColumnIfMissing(db, 'cup_sizes', 'max_margin_paise', 'INTEGER DEFAULT 9');
    await _addColumnIfMissing(db, 'cup_sizes', 'margin_step_paise', 'INTEGER DEFAULT 1');
    await _addColumnIfMissing(db, 'cup_sizes', 'hidden_rate_tiers', "TEXT DEFAULT ''");
    await _addColumnIfMissing(db, 'cup_sizes', 'sync_uuid', 'TEXT');
    await _addColumnIfMissing(db, 'cup_sizes', 'updated_at_ms', 'INTEGER DEFAULT 0');

    await _addColumnIfMissing(db, 'saved_costings', 'bottom_gross_weight_gm', 'REAL DEFAULT 0.0');
    await _addColumnIfMissing(db, 'saved_costings', 'bottom_rate_kg', 'REAL DEFAULT 0.0');
    await _addColumnIfMissing(db, 'saved_costings', 'sync_uuid', 'TEXT');
    await _addColumnIfMissing(db, 'saved_costings', 'updated_at_ms', 'INTEGER DEFAULT 0');

    // Ensure every existing row has a sync_uuid (important when importing Desktop papercup.db)
    final nowMs = DateTime.now().millisecondsSinceEpoch;
    for (final tbl in [
      'paper_masters',
      'polybag_masters',
      'carton_masters',
      'cup_sizes',
      'saved_costings',
    ]) {
      final rows = await db.query(tbl, where: "sync_uuid IS NULL OR sync_uuid = ''");
      for (final r in rows) {
        await db.update(
          tbl,
          {'sync_uuid': generateUuid(), 'updated_at_ms': nowMs},
          where: 'id = ?',
          whereArgs: [r['id']],
        );
      }
    }
  }

  Future<void> _addColumnIfMissing(Database db, String table, String col, String def) async {
    final info = await db.rawQuery('PRAGMA table_info($table)');
    final cols = info.map((e) => e['name'].toString()).toSet();
    if (!cols.contains(col)) {
      await db.execute('ALTER TABLE $table ADD COLUMN $col $def');
    }
  }

  // ----------------- PAPERS -----------------
  Future<List<Map<String, dynamic>>> getPapers() async {
    final db = await database;
    final rows = await db.query('paper_masters');
    return CostingEngine.sortPapers(rows);
  }

  Future<int> _nextWriteMs(Database db, [String? table, int? id]) async {
    var ts = FirebaseSyncService.serverNowMs();
    if (table != null && id != null) {
      final rows = await db.query(table, columns: ['updated_at_ms'], where: 'id = ?', whereArgs: [id]);
      if (rows.isNotEmpty) {
        final prev = (rows.first['updated_at_ms'] as num?)?.toInt() ?? 0;
        if (ts <= prev) ts = prev + 1;
      }
    }
    return ts;
  }

  Future<int> savePaper(Map<String, dynamic> data, {int? id}) async {
    final db = await database;
    final nowMs = await _nextWriteMs(db, 'paper_masters', id);
    final values = {
      'name': data['name'],
      'gsm': (data['gsm'] as num).toDouble(),
      'paper_rate_kg': (data['paper_rate_kg'] as num).toDouble(),
      'gst_rate_kg': (data['gst_rate_kg'] as num).toDouble(),
      'freight_rate_kg': (data['freight_rate_kg'] as num).toDouble(),
      'updated_at_ms': nowMs,
    };
    if (id != null) {
      await db.update('paper_masters', values, where: 'id = ?', whereArgs: [id]);
      return id;
    } else {
      values['sync_uuid'] = generateUuid();
      return await db.insert('paper_masters', values);
    }
  }

  Future<void> deletePapers(List<int> ids) async {
    if (ids.isEmpty) return;
    final db = await database;
    final nowMs = await _nextWriteMs(db);
    final placeholders = List.filled(ids.length, '?').join(',');
    final rows = await db.query('paper_masters', where: 'id IN ($placeholders)', whereArgs: ids);
    for (final r in rows) {
      if (r['sync_uuid'] != null) {
        final prev = (r['updated_at_ms'] as num?)?.toInt() ?? 0;
        await db.insert('sync_tombstones', {
          'table_name': 'paper_masters',
          'sync_uuid': r['sync_uuid'],
          'deleted_at_ms': max(nowMs, prev + 1),
        });
      }
    }
    await db.delete('paper_masters', where: 'id IN ($placeholders)', whereArgs: ids);
    await db.rawUpdate('UPDATE cup_sizes SET paper_id = NULL, updated_at_ms = ? WHERE paper_id IN ($placeholders)', [nowMs, ...ids]);
  }

  // ----------------- POLYBAGS -----------------
  Future<List<Map<String, dynamic>>> getPolybags() async {
    final db = await database;
    return await db.rawQuery('''
      SELECT pb.*, c.name as cup_name
      FROM polybag_masters pb
      LEFT JOIN cup_sizes c ON pb.cup_id = c.id
      ORDER BY pb.id ASC
    ''');
  }

  Future<int> savePolybag(Map<String, dynamic> data, {int? id}) async {
    final db = await database;
    final nowMs = await _nextWriteMs(db, 'polybag_masters', id);
    final length = (data['length'] as num).toDouble();
    final width = (data['width'] as num).toDouble();
    final lineType = (data['line_type'] ?? 'Single Line').toString();
    final pcs = max(1, (data['packing_qty'] as num).toInt());
    final pkt = max(1, (data['packet_qty'] as num).toInt());
    final total = pcs * pkt;
    final cupId = data['cup_id'] as int?;
    final name = '${_fmtNum(length)} x ${_fmtNum(width)} inch ($lineType - $pcs X $pkt ($total PCS))';

    final values = {
      'name': name,
      'length': length,
      'width': width,
      'line_type': lineType,
      'packing_qty': pcs,
      'packet_qty': pkt,
      'cup_id': cupId,
      'updated_at_ms': nowMs,
    };

    int savedId;
    if (id != null) {
      await db.update('polybag_masters', values, where: 'id = ?', whereArgs: [id]);
      savedId = id;
    } else {
      values['sync_uuid'] = generateUuid();
      savedId = await db.insert('polybag_masters', values);
    }
    if (cupId != null) {
      await db.update('cup_sizes', {'polybag_id': savedId, 'updated_at_ms': nowMs}, where: 'id = ?', whereArgs: [cupId]);
    }
    return savedId;
  }

  Future<void> deletePolybags(List<int> ids) async {
    if (ids.isEmpty) return;
    final db = await database;
    final nowMs = await _nextWriteMs(db);
    final placeholders = List.filled(ids.length, '?').join(',');
    final rows = await db.query('polybag_masters', where: 'id IN ($placeholders)', whereArgs: ids);
    for (final r in rows) {
      if (r['sync_uuid'] != null) {
        final prev = (r['updated_at_ms'] as num?)?.toInt() ?? 0;
        await db.insert('sync_tombstones', {
          'table_name': 'polybag_masters',
          'sync_uuid': r['sync_uuid'],
          'deleted_at_ms': max(nowMs, prev + 1),
        });
      }
    }
    await db.delete('polybag_masters', where: 'id IN ($placeholders)', whereArgs: ids);
    await db.rawUpdate('UPDATE cup_sizes SET polybag_id = NULL, updated_at_ms = ? WHERE polybag_id IN ($placeholders)', [nowMs, ...ids]);
  }

  // ----------------- CARTONS -----------------
  Future<List<Map<String, dynamic>>> getCartons() async {
    final db = await database;
    return await db.rawQuery('''
      SELECT ct.*, c.name as cup_name
      FROM carton_masters ct
      LEFT JOIN cup_sizes c ON ct.cup_id = c.id
      ORDER BY ct.id ASC
    ''');
  }

  Future<int> saveCarton(Map<String, dynamic> data, {int? id}) async {
    final db = await database;
    final nowMs = await _nextWriteMs(db, 'carton_masters', id);
    final l = (data['length'] as num).toDouble();
    final b = (data['breadth'] as num).toDouble();
    final h = (data['height'] as num).toDouble();
    final sleeves = max(1, (data['polybag_sleeves'] as num).toInt());
    final cupsPkt = max(1, (data['cups_per_packet'] as num).toInt());
    final cap = sleeves * cupsPkt;
    final rate = (data['rate'] as num).toDouble();
    final note = (data['extra_space_note'] ?? '').toString();
    final cupId = data['cup_id'] as int?;
    final name = '${_fmtNum(l)} x ${_fmtNum(b)} x ${_fmtNum(h)} inch ($cap cups @ Rs ${_fmtNum(rate)})';

    final values = {
      'name': name,
      'length': l,
      'breadth': b,
      'height': h,
      'polybag_sleeves': sleeves,
      'cups_per_packet': cupsPkt,
      'packing_qty': cap,
      'capacity_pieces': cap,
      'rate': rate,
      'extra_space_note': note,
      'cup_id': cupId,
      'updated_at_ms': nowMs,
    };

    int savedId;
    if (id != null) {
      await db.update('carton_masters', values, where: 'id = ?', whereArgs: [id]);
      savedId = id;
    } else {
      values['sync_uuid'] = generateUuid();
      savedId = await db.insert('carton_masters', values);
    }
    if (cupId != null) {
      await db.update('cup_sizes', {'carton_id': savedId, 'updated_at_ms': nowMs}, where: 'id = ?', whereArgs: [cupId]);
    }
    return savedId;
  }

  Future<void> deleteCartons(List<int> ids) async {
    if (ids.isEmpty) return;
    final db = await database;
    final nowMs = await _nextWriteMs(db);
    final placeholders = List.filled(ids.length, '?').join(',');
    final rows = await db.query('carton_masters', where: 'id IN ($placeholders)', whereArgs: ids);
    for (final r in rows) {
      if (r['sync_uuid'] != null) {
        final prev = (r['updated_at_ms'] as num?)?.toInt() ?? 0;
        await db.insert('sync_tombstones', {
          'table_name': 'carton_masters',
          'sync_uuid': r['sync_uuid'],
          'deleted_at_ms': max(nowMs, prev + 1),
        });
      }
    }
    await db.delete('carton_masters', where: 'id IN ($placeholders)', whereArgs: ids);
    await db.rawUpdate('UPDATE cup_sizes SET carton_id = NULL, updated_at_ms = ? WHERE carton_id IN ($placeholders)', [nowMs, ...ids]);
  }

  // ----------------- CUPS -----------------
  Future<List<Map<String, dynamic>>> getCups() async {
    final db = await database;
    final rows = await db.rawQuery('''
      SELECT c.*,
             COALESCE(c.gsm, p.gsm, 150) as gsm,
             p.name as paper_name,
             pb.name as polybag_name,
             ct.name as carton_name
      FROM cup_sizes c
      LEFT JOIN paper_masters p ON c.paper_id = p.id
      LEFT JOIN polybag_masters pb ON c.polybag_id = pb.id
      LEFT JOIN carton_masters ct ON c.carton_id = ct.id
    ''');
    return CostingEngine.sortCups(rows);
  }

  Future<CupMetrics?> getCupMetrics(int cupId, {double? customRate}) async {
    final db = await database;
    final cupRows = await db.query('cup_sizes', where: 'id = ?', whereArgs: [cupId]);
    if (cupRows.isEmpty) return null;
    final cup = cupRows.first;

    Map<String, dynamic>? paperRow;
    if (cup['paper_id'] != null) {
      final pr = await db.query('paper_masters', where: 'id = ?', whereArgs: [cup['paper_id']]);
      if (pr.isNotEmpty) paperRow = pr.first;
    }

    Map<String, dynamic>? pbRow;
    if (cup['polybag_id'] != null) {
      final pbr = await db.query('polybag_masters', where: 'id = ?', whereArgs: [cup['polybag_id']]);
      if (pbr.isNotEmpty) pbRow = pbr.first;
    }
    if (pbRow == null) {
      final pbr = await db.query('polybag_masters', where: 'cup_id = ?', whereArgs: [cupId], orderBy: 'id DESC', limit: 1);
      if (pbr.isNotEmpty) pbRow = pbr.first;
    }

    final linkedCid = cup['carton_id'] ?? -1;
    final cupCartons = await db.rawQuery(
      'SELECT * FROM carton_masters WHERE cup_id = ? OR id = ? ORDER BY capacity_pieces ASC, id ASC',
      [cupId, linkedCid],
    );

    Map<String, dynamic>? ctnRow;
    if (cup['carton_id'] != null) {
      final cr = await db.query('carton_masters', where: 'id = ?', whereArgs: [cup['carton_id']]);
      if (cr.isNotEmpty) ctnRow = cr.first;
    }
    if (ctnRow == null && cupCartons.isNotEmpty) {
      ctnRow = cupCartons.last;
    }

    return CostingEngine.calculateMetrics(
      cup: cup,
      paperRow: paperRow,
      polybagRow: pbRow,
      cartonRow: ctnRow,
      cupCartons: cupCartons,
      customRate: customRate,
    );
  }

  Future<int> saveCup(Map<String, dynamic> data, {int? id}) async {
    final db = await database;
    final nowMs = await _nextWriteMs(db, 'cup_sizes', id);

    final int? paperId = data['paper_id'] as int?;
    final int? polybagId = data['polybag_id'] as int?;
    final int? cartonId = data['carton_id'] as int?;

    final minP = max(1, (data['min_margin_paise'] as num?)?.toInt() ?? 1);
    final maxP = max(minP, (data['max_margin_paise'] as num?)?.toInt() ?? 9);
    final stepP = max(1, (data['margin_step_paise'] as num?)?.toInt() ?? 1);
    final minSm = CostingEngine.roundTo((data['min_selling_margin'] as num?)?.toDouble() ?? minP * 0.010, 3);
    final maxSm = CostingEngine.roundTo(maxP * 0.010, 3);

    final values = {
      'name': data['name'],
      'gsm': (data['gsm'] as num).toDouble(),
      'sample_pcs': (data['sample_pcs'] as num).toInt(),
      'sample_weight_kg': (data['sample_weight_kg'] as num).toDouble(),
      'finished_cup_weight_gm': (data['finished_cup_weight_gm'] as num).toDouble(),
      'bottom_gross_weight_gm': (data['bottom_gross_weight_gm'] as num?)?.toDouble() ?? 0.0,
      'bottom_rate_kg': (data['bottom_rate_kg'] as num?)?.toDouble() ?? 0.0,
      'conversion_cost': (data['conversion_cost'] as num).toDouble(),
      'production_per_day': (data['production_per_day'] as num).toInt(),
      'working_days_month': (data['working_days_month'] as num).toInt(),
      'paper_id': paperId,
      'polybag_id': polybagId,
      'carton_id': cartonId,
      'min_margin_paise': minP,
      'max_margin_paise': maxP,
      'margin_step_paise': stepP,
      'min_selling_margin': minSm,
      'max_selling_margin': maxSm,
      'hidden_rate_tiers': (data['hidden_rate_tiers'] ?? '').toString(),
      'updated_at_ms': nowMs,
    };

    int savedId;
    if (id != null) {
      await db.update('cup_sizes', values, where: 'id = ?', whereArgs: [id]);
      savedId = id;
    } else {
      values['selected_selling_rate'] = 0.350;
      values['sync_uuid'] = generateUuid();
      savedId = await db.insert('cup_sizes', values);
    }

    if (polybagId != null) {
      await db.update('polybag_masters', {'cup_id': savedId, 'updated_at_ms': nowMs}, where: 'id = ?', whereArgs: [polybagId]);
    }
    if (cartonId != null) {
      await db.update('carton_masters', {'cup_id': savedId, 'updated_at_ms': nowMs}, where: 'id = ?', whereArgs: [cartonId]);
    }
    return savedId;
  }

  Future<void> updateCupPartial(int cupId, Map<String, dynamic> fields) async {
    final db = await database;
    final copy = Map<String, dynamic>.from(fields);
    copy['updated_at_ms'] = await _nextWriteMs(db, 'cup_sizes', cupId);
    await db.update('cup_sizes', copy, where: 'id = ?', whereArgs: [cupId]);
  }

  Future<void> deleteCups(List<int> ids) async {
    if (ids.isEmpty) return;
    final db = await database;
    final nowMs = await _nextWriteMs(db);
    final placeholders = List.filled(ids.length, '?').join(',');
    final rows = await db.query('cup_sizes', where: 'id IN ($placeholders)', whereArgs: ids);
    for (final r in rows) {
      if (r['sync_uuid'] != null) {
        final prev = (r['updated_at_ms'] as num?)?.toInt() ?? 0;
        await db.insert('sync_tombstones', {
          'table_name': 'cup_sizes',
          'sync_uuid': r['sync_uuid'],
          'deleted_at_ms': max(nowMs, prev + 1),
        });
      }
    }
    await db.delete('cup_sizes', where: 'id IN ($placeholders)', whereArgs: ids);
    await db.rawUpdate('UPDATE polybag_masters SET cup_id = NULL, updated_at_ms = ? WHERE cup_id IN ($placeholders)', [nowMs, ...ids]);
    await db.rawUpdate('UPDATE carton_masters SET cup_id = NULL, updated_at_ms = ? WHERE cup_id IN ($placeholders)', [nowMs, ...ids]);
    await db.rawUpdate('UPDATE saved_costings SET cup_id = NULL, updated_at_ms = ? WHERE cup_id IN ($placeholders)', [nowMs, ...ids]);
  }

  // ----------------- SAVED COSTINGS -----------------
  Future<List<Map<String, dynamic>>> getSavedCostings() async {
    final db = await database;
    return await db.query('saved_costings', orderBy: 'id DESC');
  }

  Future<int> saveCostingSnapshot({
    required CupMetrics metrics,
    required double sellingRate,
    required String savedDate,
    required String notes,
    int? editId,
  }) async {
    final db = await database;
    final nowMs = await _nextWriteMs(db, 'saved_costings', editId);
    final updated = metrics.copyWithSellingRate(sellingRate);
    final values = {
      'cup_id': updated.id,
      'cup_name': updated.name,
      'paper_name': updated.paperName,
      'gsm': updated.gsm,
      'blank_pcs': updated.blankPcs,
      'blank_weight_kg': updated.blankWeightKg,
      'per_piece_weight_gm': updated.perPieceWeightGm,
      'finished_cup_weight_gm': updated.finishedCupWeightGm,
      'bottom_gross_weight_gm': updated.bottomGrossWeightGm,
      'bottom_rate_kg': updated.bottomRateKg,
      'production_per_day': updated.productionPerDay,
      'working_days_month': updated.workingDaysMonth,
      'monthly_production': updated.monthlyProduction,
      'paper_rate_kg': updated.paperRateKg,
      'gst_rate_kg': updated.gstRateKg,
      'freight_rate_kg': updated.freightRateKg,
      'total_landed_rate_kg': updated.totalLandedRateKg,
      'blank_cost': updated.blankCost,
      'conversion_cost': updated.conversionCost,
      'base_cost': updated.baseCost,
      'selling_rate': updated.sellingRate,
      'profit_per_piece': updated.profitPerPiece,
      'monthly_profit': updated.monthlyProfit,
      'min_selling_margin': updated.minSellingMargin,
      'max_selling_margin': updated.maxSellingMargin,
      'min_margin_paise': updated.minMarginPaise,
      'max_margin_paise': updated.maxMarginPaise,
      'margin_step_paise': updated.marginStepPaise,
      'hidden_rate_tiers': updated.hiddenRateTiers,
      'raw_material_pct': updated.rawMaterialPct,
      'conversion_pct': updated.conversionPct,
      'profit_pct': updated.profitPct,
      'polybag_name': updated.hasPolybag ? (updated.polybag['name'] ?? 'Attached') : 'Not Attached',
      'carton_name': updated.hasCarton ? (updated.carton['name'] ?? 'Attached') : 'Not Attached',
      'notes': notes,
      'saved_date': savedDate,
      'updated_at': savedDate,
      'updated_at_ms': nowMs,
    };

    if (updated.id != null) {
      await db.update('cup_sizes', {'selected_selling_rate': updated.sellingRate, 'updated_at_ms': nowMs}, where: 'id = ?', whereArgs: [updated.id]);
    }

    if (editId != null) {
      await db.update('saved_costings', values, where: 'id = ?', whereArgs: [editId]);
      return editId;
    } else {
      values['sync_uuid'] = generateUuid();
      return await db.insert('saved_costings', values);
    }
  }

  Future<void> deleteSavedCostings(List<int> ids) async {
    if (ids.isEmpty) return;
    final db = await database;
    final nowMs = await _nextWriteMs(db);
    final placeholders = List.filled(ids.length, '?').join(',');
    final rows = await db.query('saved_costings', where: 'id IN ($placeholders)', whereArgs: ids);
    for (final r in rows) {
      if (r['sync_uuid'] != null) {
        final prev = (r['updated_at_ms'] as num?)?.toInt() ?? 0;
        await db.insert('sync_tombstones', {
          'table_name': 'saved_costings',
          'sync_uuid': r['sync_uuid'],
          'deleted_at_ms': max(nowMs, prev + 1),
        });
      }
    }
    await db.delete('saved_costings', where: 'id IN ($placeholders)', whereArgs: ids);
  }

  // ----------------- DIRECT SQLITE FILE IMPORT / EXPORT -----------------
  Future<File> exportDbCopy(String destPath) async {
    final db = await database;
    await db.rawQuery('PRAGMA wal_checkpoint(FULL)');
    final srcPath = await getDbPath();
    return await File(srcPath).copy(destPath);
  }

  Future<bool> importDbFile(String sourcePath) async {
    final src = File(sourcePath);
    if (!await src.exists()) return false;
    // Validate SQLite header before replacing active DB
    final header = await src.openRead(0, 16).first;
    final headerStr = String.fromCharCodes(header);
    if (!headerStr.startsWith('SQLite format 3')) {
      return false;
    }
    await closeDb();
    final dbPath = await getDbPath();
    await src.copy(dbPath);
    await database;
    return true;
  }

  static String _fmtNum(double v) {
    return v == v.roundToDouble() ? v.toInt().toString() : v.toString();
  }
}
