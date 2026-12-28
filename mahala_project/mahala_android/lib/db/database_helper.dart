import 'dart:io';
import 'package:intl/intl.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:sqflite/sqflite.dart';

import '../models/entities.dart';

class DailySheetSummary {
  final int id;
  final String entryDate;
  final String teamName;
  final String teamLabel;
  final String remarks;
  final int workerCount;
  final int equipmentCount;
  final int workCount;
  final double totalWages;
  final double totalEquipmentCost;
  final double totalWorkAmount;
  final double totalPaid;

  const DailySheetSummary({
    required this.id,
    required this.entryDate,
    required this.teamName,
    required this.teamLabel,
    required this.remarks,
    required this.workerCount,
    required this.equipmentCount,
    required this.workCount,
    required this.totalWages,
    required this.totalEquipmentCost,
    required this.totalWorkAmount,
    required this.totalPaid,
  });
}

class ItemStockStat {
  final String name;
  final String unit;
  final double opening;
  final double autoIn;
  final double manualIn;
  final double autoOut;
  final double manualOut;
  final double dryingLoss;
  final double closing;

  const ItemStockStat({
    required this.name,
    required this.unit,
    required this.opening,
    required this.autoIn,
    required this.manualIn,
    required this.autoOut,
    required this.manualOut,
    required this.dryingLoss,
    required this.closing,
  });

  double get purchasedQty => autoIn + manualIn;
  double get soldQty => autoOut + manualOut;
}

class WorkerAdvanceSummary {
  final String personId;
  final String workerName;
  final double earnedWages;
  final double totalAdvance;
  final double netBalance;
  final int taskCount;
  final int advanceCount;

  const WorkerAdvanceSummary({
    required this.personId,
    required this.workerName,
    required this.earnedWages,
    required this.totalAdvance,
    required this.netBalance,
    required this.taskCount,
    required this.advanceCount,
  });
}

class RoleWorkerEntry {
  final String roleLabel;
  final String personId;
  final String workerName;
  final int taskCount;
  final double totalWages;
  final List<({String date, String team, double rate, double wage, String status, String remarks})> tasks;

  const RoleWorkerEntry({
    required this.roleLabel,
    required this.personId,
    required this.workerName,
    required this.taskCount,
    required this.totalWages,
    required this.tasks,
  });
}

class PartySectionEntry {
  final String personId;
  final String name;
  final String personType;
  final String village;
  final String phone;
  final String remarks;
  final int workCount;
  final double totalQty;
  final double totalAmount;
  final double paidOrReceived;
  final double balance;

  const PartySectionEntry({
    required this.personId,
    required this.name,
    required this.personType,
    required this.village,
    required this.phone,
    required this.remarks,
    required this.workCount,
    required this.totalQty,
    required this.totalAmount,
    required this.paidOrReceived,
    required this.balance,
  });
}

class SectionsData {
  final List<PartySectionEntry> farmers;
  final List<PartySectionEntry> buyersAndParties;
  final Map<String, List<RoleWorkerEntry>> roleSections;

  const SectionsData({
    required this.farmers,
    required this.buyersAndParties,
    required this.roleSections,
  });
}

class DashboardStats {
  final String month;
  final int totalSheets;
  final double agriWasteQty;
  final double preProcessQty;
  final double salesRevenue;
  final double totalWages;
  final double totalAdvances;
  final double totalEquipmentCost;
  final double totalAgriCost;
  final double totalPreProcCost;
  final double totalRentCost;
  final double totalLoaderCost;
  final double totalBinderCost;
  final double totalPendingPayment;
  final double totalReceivable;
  final double totalExpense;
  final double netProfit;
  final Map<String, ({int count, double qty, double amount, double paid})> byWorkType;
  final List<({String teamName, int sheets, int workerTasks, double wages, double equipCost, double workQty, double workAmount})> byTeam;
  final List<ItemStockStat> inventory;

  const DashboardStats({
    required this.month,
    required this.totalSheets,
    required this.agriWasteQty,
    required this.preProcessQty,
    required this.salesRevenue,
    required this.totalWages,
    required this.totalAdvances,
    required this.totalEquipmentCost,
    required this.totalAgriCost,
    required this.totalPreProcCost,
    required this.totalRentCost,
    required this.totalLoaderCost,
    required this.totalBinderCost,
    required this.totalPendingPayment,
    required this.totalReceivable,
    required this.totalExpense,
    required this.netProfit,
    required this.byWorkType,
    required this.byTeam,
    required this.inventory,
  });
}

class ReportResult {
  final String title;
  final List<String> heads;
  final List<List<dynamic>> rows;
  final List<dynamic> sums;
  final List<({String label, String value, bool isPositive, bool isNegative})> badges;

  const ReportResult({
    required this.title,
    required this.heads,
    required this.rows,
    required this.sums,
    this.badges = const [],
  });
}

class BackupInfo {
  final String path;
  final String name;
  final int sizeBytes;
  final DateTime modified;

  const BackupInfo({
    required this.path,
    required this.name,
    required this.sizeBytes,
    required this.modified,
  });
}

class DatabaseHelper {
  DatabaseHelper._();
  static final DatabaseHelper instance = DatabaseHelper._();

  static const _dbName = 'mahala_erp_v2.db';
  Database? _db;

  Future<String> getDbPath() async {
    final dir = await getDatabasesPath();
    return p.join(dir, _dbName);
  }

  Future<Database> get db async {
    if (_db != null && _db!.isOpen) return _db!;
    final path = await getDbPath();
    _db = await openDatabase(
      path,
      version: 4,
      onCreate: (database, version) async {
        await _ensureTables(database);
      },
      onUpgrade: (database, oldVersion, newVersion) async {
        await _ensureTables(database);
      },
      onOpen: (database) async {
        await _ensureTables(database);
      },
    );
    return _db!;
  }

  Future<void> _ensureTables(Database database) async {
    // 1. Master Tables (people, teams, roles, equipment, items, accounts)
    for (final e in kMasters.values) {
      final defs = <String>['id INTEGER PRIMARY KEY AUTOINCREMENT'];
      for (final f in e.fields) {
        final colType = f.type == FieldType.number ? 'REAL DEFAULT 0' : 'TEXT DEFAULT ""';
        final uniq = e.uniqueCol == f.col ? ' UNIQUE' : '';
        defs.add('${f.col} $colType$uniq');
      }
      await database.execute('CREATE TABLE IF NOT EXISTS ${e.key}(${defs.join(',')})');
    }

    // 2. Date-Wise Daily Team Sheets
    await database.execute('''
      CREATE TABLE IF NOT EXISTS daily_sheets(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entry_date TEXT NOT NULL,
        team_name TEXT NOT NULL,
        team_label TEXT DEFAULT '',
        remarks TEXT DEFAULT ''
      )
    ''');

    // 3. Sheet Workers (Same worker can appear N times with N dynamic tags!)
    await database.execute('''
      CREATE TABLE IF NOT EXISTS sheet_workers(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sheet_id INTEGER NOT NULL,
        worker_code TEXT DEFAULT '',
        worker_name TEXT NOT NULL,
        role_label TEXT NOT NULL,
        rate REAL DEFAULT 0,
        wage REAL DEFAULT 0,
        status TEXT DEFAULT 'Present',
        remarks TEXT DEFAULT ''
      )
    ''');

    // 4. Sheet Equipment
    await database.execute('''
      CREATE TABLE IF NOT EXISTS sheet_equipment(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sheet_id INTEGER NOT NULL,
        equipment_name TEXT NOT NULL,
        equipment_type TEXT DEFAULT '',
        party_name TEXT DEFAULT '',
        basis TEXT DEFAULT 'Din',
        qty REAL DEFAULT 1,
        rate REAL DEFAULT 0,
        total_amount REAL DEFAULT 0,
        diesel_ltr REAL DEFAULT 0,
        extra_info TEXT DEFAULT '',
        remarks TEXT DEFAULT ''
      )
    ''');

    // 5. Sheet Work Entries
    await database.execute('''
      CREATE TABLE IF NOT EXISTS sheet_works(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sheet_id INTEGER NOT NULL,
        work_type TEXT NOT NULL,
        farmer_name TEXT DEFAULT '',
        item_name TEXT DEFAULT '',
        unit TEXT DEFAULT 'Qtl',
        vehicle_no TEXT DEFAULT '',
        basis TEXT DEFAULT '',
        qty REAL DEFAULT 0,
        rate REAL DEFAULT 0,
        lumpsum REAL DEFAULT 0,
        processed_lot TEXT DEFAULT '',
        lot_taken_qtl REAL DEFAULT 0,
        processed_qty REAL DEFAULT 0,
        loader_charge REAL DEFAULT 0,
        transport_charge REAL DEFAULT 0,
        total_amount REAL DEFAULT 0,
        paid_amount REAL DEFAULT 0,
        balance_amount REAL DEFAULT 0,
        flow_dir TEXT DEFAULT 'Paid',
        account_type TEXT DEFAULT 'Cash',
        status TEXT DEFAULT 'Pending',
        remarks TEXT DEFAULT ''
      )
    ''');

    // 6. Worker Advances Ledger
    await database.execute('''
      CREATE TABLE IF NOT EXISTS worker_advances(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        adate TEXT NOT NULL,
        person_id TEXT DEFAULT '',
        worker_name TEXT NOT NULL,
        amount REAL DEFAULT 0,
        advance_type TEXT DEFAULT 'Cash Advance',
        account_type TEXT DEFAULT 'Cash',
        remarks TEXT DEFAULT ''
      )
    ''');

    // 7. Owner Stock Movements (Stock In / Stock Out / Drying Loss)
    await database.execute('''
      CREATE TABLE IF NOT EXISTS stock_movements(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        mdate TEXT NOT NULL,
        item_name TEXT NOT NULL,
        unit TEXT DEFAULT 'Qtl',
        move_type TEXT NOT NULL,
        qty REAL DEFAULT 0,
        rate REAL DEFAULT 0,
        party_or_source TEXT DEFAULT '',
        remarks TEXT DEFAULT ''
      )
    ''');

    // 8. App Meta
    await database.execute('CREATE TABLE IF NOT EXISTS _app_meta(k TEXT PRIMARY KEY, v TEXT)');

    // Safe column migrations for existing DBs
    for (final sql in [
      "ALTER TABLE items ADD COLUMN opening_stock REAL DEFAULT 0",
      "ALTER TABLE sheet_works ADD COLUMN unit TEXT DEFAULT 'Qtl'",
      "ALTER TABLE sheet_works ADD COLUMN flow_dir TEXT DEFAULT ''",
    ]) {
      try {
        await database.execute(sql);
      } catch (_) {}
    }

    try {
      await database.execute(
        "UPDATE sheet_works SET flow_dir = CASE WHEN work_type = ? THEN 'Received' ELSE 'Paid' END WHERE flow_dir IS NULL OR flow_dir = ''",
        [WorkTypes.sale],
      );
    } catch (_) {}

    // Lossless migration of legacy `farmers` and `workers` tables into unified `people` Primary List
    await _migrateLegacyPeople(database);
  }

  Future<void> _migrateLegacyPeople(Database database) async {
    try {
      final migrated = await database.query(
        '_app_meta',
        where: 'k = ?',
        whereArgs: ['migrated_people_v4'],
        limit: 1,
      );
      if (migrated.isNotEmpty) return;

      final existingNames = <String>{};
      final existingIds = <String>{};
      for (final r in await database.query('people', columns: ['person_id', 'name'])) {
        existingIds.add((r['person_id'] ?? '').toString().toLowerCase());
        existingNames.add((r['name'] ?? '').toString().toLowerCase());
      }

      // Migrate legacy workers
      final hasWorkers = await database.rawQuery("SELECT name FROM sqlite_master WHERE type='table' AND name='workers'");
      if (hasWorkers.isNotEmpty) {
        final wRows = await database.query('workers');
        for (final w in wRows) {
          final name = (w['name'] ?? '').toString().trim();
          final code = (w['code'] ?? '').toString().trim();
          if (name.isEmpty || existingNames.contains(name.toLowerCase())) continue;
          final pid = code.isNotEmpty && !existingIds.contains(code.toLowerCase())
              ? code
              : 'WK-${existingIds.length + 1}';
          await database.insert('people', {
            'person_id': pid,
            'name': name,
            'person_type': 'Worker',
            'default_role': (w['default_role'] ?? '').toString(),
            'default_rate': toNum(w['default_rate']),
            'village': '',
            'phone': (w['phone'] ?? '').toString(),
            'remarks': (w['remarks'] ?? '').toString(),
          });
          existingIds.add(pid.toLowerCase());
          existingNames.add(name.toLowerCase());
        }
      }

      // Migrate legacy farmers
      final hasFarmers = await database.rawQuery("SELECT name FROM sqlite_master WHERE type='table' AND name='farmers'");
      if (hasFarmers.isNotEmpty) {
        final fRows = await database.query('farmers');
        int fIdx = 1;
        for (final f in fRows) {
          final name = (f['name'] ?? '').toString().trim();
          if (name.isEmpty || existingNames.contains(name.toLowerCase())) continue;
          var pid = 'P-${fIdx.toString().padLeft(3, '0')}';
          while (existingIds.contains(pid.toLowerCase())) {
            fIdx++;
            pid = 'P-${fIdx.toString().padLeft(3, '0')}';
          }
          final pt = (f['party_type'] ?? 'Farmer').toString().trim();
          await database.insert('people', {
            'person_id': pid,
            'name': name,
            'person_type': pt == 'Both' ? 'Farmer + Worker' : (kPersonTypes.contains(pt) ? pt : 'Farmer'),
            'default_role': '',
            'default_rate': 0,
            'village': (f['village'] ?? '').toString(),
            'phone': (f['phone'] ?? '').toString(),
            'remarks': (f['remarks'] ?? '').toString(),
          });
          existingIds.add(pid.toLowerCase());
          existingNames.add(name.toLowerCase());
          fIdx++;
        }
      }

      await database.insert(
        '_app_meta',
        {'k': 'migrated_people_v4', 'v': '1'},
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    } catch (_) {}
  }

  Future<void> closeDb() async {
    if (_db != null && _db!.isOpen) {
      await _db!.close();
      _db = null;
    }
  }

  // ---------- Meta helpers ----------
  Future<String?> getMeta(String key) async {
    try {
      final d = await db;
      final rows = await d.query('_app_meta', columns: ['v'], where: 'k = ?', whereArgs: [key], limit: 1);
      return rows.isNotEmpty ? rows.first['v']?.toString() : null;
    } catch (_) {
      return null;
    }
  }

  Future<void> setMeta(String key, String value) async {
    try {
      final d = await db;
      await d.insert('_app_meta', {'k': key, 'v': value}, conflictAlgorithm: ConflictAlgorithm.replace);
    } catch (_) {}
  }

  // ---------- Primary List (People) Helpers ----------
  Future<String> nextPersonId(String personType) async {
    final d = await db;
    final prefix = personType.contains('Worker') && !personType.contains('Farmer') ? 'WK' : 'P';
    final rows = await d.query('people', columns: ['person_id']);
    final existing = rows.map((r) => (r['person_id'] ?? '').toString().toUpperCase()).toSet();
    int idx = 1;
    while (true) {
      final candidate = '$prefix-${idx.toString().padLeft(3, '0')}';
      if (!existing.contains(candidate)) return candidate;
      idx++;
    }
  }

  Future<List<Map<String, dynamic>>> listPeople({String? typeFilter}) async {
    final d = await db;
    final all = await d.query('people', orderBy: 'id DESC');
    if (typeFilter == null || typeFilter.isEmpty || typeFilter == 'All') return all;
    return all.where((p) {
      final pt = (p['person_type'] ?? '').toString();
      if (typeFilter == 'Farmer') return pt == 'Farmer' || pt == 'Farmer + Worker';
      if (typeFilter == 'Worker') return pt == 'Worker' || pt == 'Farmer + Worker';
      return pt == typeFilter;
    }).toList();
  }

  Future<int> savePerson(Map<String, dynamic> raw, {int? id}) async {
    final name = (raw['name'] ?? '').toString().trim();
    final pt = (raw['person_type'] ?? 'Farmer').toString().trim();
    var pid = (raw['person_id'] ?? '').toString().trim();
    if (pid.isEmpty) {
      pid = await nextPersonId(pt);
    }
    final data = {
      'person_id': pid,
      'name': name,
      'person_type': kPersonTypes.contains(pt) ? pt : 'Farmer',
      'default_role': (raw['default_role'] ?? '').toString().trim(),
      'default_rate': toNum(raw['default_rate']),
      'village': (raw['village'] ?? '').toString().trim(),
      'phone': (raw['phone'] ?? '').toString().trim(),
      'remarks': (raw['remarks'] ?? '').toString().trim(),
    };
    final d = await db;
    if (id != null) {
      await d.update('people', data, where: 'id = ?', whereArgs: [id]);
      return id;
    }
    return d.insert('people', data, conflictAlgorithm: ConflictAlgorithm.abort);
  }

  // ---------- Generic Master CRUD ----------
  Future<List<Map<String, dynamic>>> listMaster(String table) async {
    final d = await db;
    return d.query(table, orderBy: 'id DESC');
  }

  Future<Map<String, dynamic>?> getMaster(String table, int id) async {
    final d = await db;
    final rows = await d.query(table, where: 'id = ?', whereArgs: [id], limit: 1);
    return rows.isNotEmpty ? rows.first : null;
  }

  Future<int> insertMaster(String table, Map<String, dynamic> raw) async {
    if (table == 'people') return savePerson(raw);
    final d = await db;
    final e = kMasters[table]!;
    final data = <String, dynamic>{};
    for (final f in e.fields) {
      data[f.col] = f.type == FieldType.number ? toNum(raw[f.col]) : (raw[f.col] ?? '').toString().trim();
    }
    return d.insert(table, data, conflictAlgorithm: ConflictAlgorithm.abort);
  }

  Future<void> updateMaster(String table, int id, Map<String, dynamic> raw) async {
    if (table == 'people') {
      await savePerson(raw, id: id);
      return;
    }
    final d = await db;
    final e = kMasters[table]!;
    final data = <String, dynamic>{};
    for (final f in e.fields) {
      data[f.col] = f.type == FieldType.number ? toNum(raw[f.col]) : (raw[f.col] ?? '').toString().trim();
    }
    await d.update(table, data, where: 'id = ?', whereArgs: [id]);
  }

  Future<void> deleteMaster(String table, int id) async {
    final d = await db;
    await d.delete(table, where: 'id = ?', whereArgs: [id]);
  }

  // ---------- Daily Sheets CRUD (Date-Wise) ----------
  Future<List<DailySheetSummary>> listSheets({String? dateFilter, String? monthFilter}) async {
    final d = await db;
    String where = '1=1';
    final args = <Object?>[];
    if (dateFilter != null && dateFilter.isNotEmpty) {
      where = 'entry_date = ?';
      args.add(dateFilter);
    } else if (monthFilter != null && monthFilter.isNotEmpty) {
      where = 'entry_date LIKE ?';
      args.add('$monthFilter%');
    }

    final rows = await d.query('daily_sheets', where: where, whereArgs: args, orderBy: 'entry_date DESC, id DESC');
    final out = <DailySheetSummary>[];
    for (final r in rows) {
      final sid = r['id'] as int;
      final wAgg = (await d.rawQuery(
        'SELECT COUNT(*) AS c, COALESCE(SUM(wage), 0) AS s FROM sheet_workers WHERE sheet_id = ?',
        [sid],
      ))
          .first;
      final eAgg = (await d.rawQuery(
        'SELECT COUNT(*) AS c, COALESCE(SUM(total_amount), 0) AS s FROM sheet_equipment WHERE sheet_id = ?',
        [sid],
      ))
          .first;
      final wkAgg = (await d.rawQuery(
        'SELECT COUNT(*) AS c, COALESCE(SUM(total_amount), 0) AS s, COALESCE(SUM(paid_amount), 0) AS p FROM sheet_works WHERE sheet_id = ?',
        [sid],
      ))
          .first;

      out.add(DailySheetSummary(
        id: sid,
        entryDate: (r['entry_date'] ?? '').toString(),
        teamName: (r['team_name'] ?? '').toString(),
        teamLabel: (r['team_label'] ?? '').toString(),
        remarks: (r['remarks'] ?? '').toString(),
        workerCount: toNum(wAgg['c']).toInt(),
        equipmentCount: toNum(eAgg['c']).toInt(),
        workCount: toNum(wkAgg['c']).toInt(),
        totalWages: toNum(wAgg['s']),
        totalEquipmentCost: toNum(eAgg['s']),
        totalWorkAmount: toNum(wkAgg['s']),
        totalPaid: toNum(wkAgg['p']),
      ));
    }
    return out;
  }

  Future<Map<String, dynamic>?> getSheet(int sheetId) async {
    final d = await db;
    final rows = await d.query('daily_sheets', where: 'id = ?', whereArgs: [sheetId], limit: 1);
    return rows.isNotEmpty ? rows.first : null;
  }

  Future<int> createSheet({
    required String entryDate,
    required String teamName,
    String teamLabel = '',
    String remarks = '',
  }) async {
    final d = await db;
    return d.insert('daily_sheets', {
      'entry_date': entryDate.trim(),
      'team_name': teamName.trim(),
      'team_label': teamLabel.trim(),
      'remarks': remarks.trim(),
    });
  }

  Future<void> updateSheet(
    int sheetId, {
    required String entryDate,
    required String teamName,
    String teamLabel = '',
    String remarks = '',
  }) async {
    final d = await db;
    await d.update(
      'daily_sheets',
      {
        'entry_date': entryDate.trim(),
        'team_name': teamName.trim(),
        'team_label': teamLabel.trim(),
        'remarks': remarks.trim(),
      },
      where: 'id = ?',
      whereArgs: [sheetId],
    );
  }

  Future<void> deleteSheet(int sheetId) async {
    final d = await db;
    await d.delete('sheet_workers', where: 'sheet_id = ?', whereArgs: [sheetId]);
    await d.delete('sheet_equipment', where: 'sheet_id = ?', whereArgs: [sheetId]);
    await d.delete('sheet_works', where: 'sheet_id = ?', whereArgs: [sheetId]);
    await d.delete('daily_sheets', where: 'id = ?', whereArgs: [sheetId]);
  }

  // ---------- Sheet Workers (Dynamic Multi-Tag per Worker & Day Total) ----------
  Future<List<Map<String, dynamic>>> listSheetWorkers(int sheetId) async {
    final d = await db;
    return d.query('sheet_workers', where: 'sheet_id = ?', whereArgs: [sheetId], orderBy: 'id ASC');
  }

  Future<int> saveSheetWorker(Map<String, dynamic> data, {int? id}) async {
    final d = await db;
    final clean = {
      'sheet_id': data['sheet_id'],
      'worker_code': (data['worker_code'] ?? '').toString().trim(),
      'worker_name': (data['worker_name'] ?? '').toString().trim(),
      'role_label': (data['role_label'] ?? '').toString().trim(),
      'rate': toNum(data['rate']),
      'wage': toNum(data['wage']),
      'status': (data['status'] ?? 'Present').toString().trim(),
      'remarks': (data['remarks'] ?? '').toString().trim(),
    };
    if (id != null) {
      await d.update('sheet_workers', clean, where: 'id = ?', whereArgs: [id]);
      return id;
    }
    return d.insert('sheet_workers', clean);
  }

  Future<void> deleteSheetWorker(int id) async {
    final d = await db;
    await d.delete('sheet_workers', where: 'id = ?', whereArgs: [id]);
  }

  /// Compute each worker's total wage for a given date across ALL teams/tags on that day
  Future<Map<String, ({String personId, int tagCount, double dayWage, List<String> tags})>> getDayWorkerTotals(
    String entryDate,
  ) async {
    final d = await db;
    final rows = await d.rawQuery('''
      SELECT sw.worker_code, sw.worker_name, sw.role_label, sw.wage
      FROM sheet_workers sw
      JOIN daily_sheets ds ON ds.id = sw.sheet_id
      WHERE ds.entry_date = ?
      ORDER BY sw.id ASC
    ''', [entryDate]);

    final map = <String, ({String personId, int tagCount, double dayWage, List<String> tags})>{};
    for (final r in rows) {
      final wn = (r['worker_name'] ?? '').toString().trim();
      if (wn.isEmpty) continue;
      final wc = (r['worker_code'] ?? '').toString().trim();
      final tag = (r['role_label'] ?? '').toString().trim();
      final wage = toNum(r['wage']);
      final cur = map[wn] ?? (personId: wc, tagCount: 0, dayWage: 0.0, tags: <String>[]);
      final nextTags = [...cur.tags, if (tag.isNotEmpty) '$tag (₹${fmtNum(wage)})'];
      map[wn] = (
        personId: cur.personId.isNotEmpty ? cur.personId : wc,
        tagCount: cur.tagCount + 1,
        dayWage: cur.dayWage + wage,
        tags: nextTags,
      );
    }
    return map;
  }

  // ---------- Worker Advances & Net Payable Tracking ----------
  Future<List<Map<String, dynamic>>> listWorkerAdvances({String? workerName}) async {
    final d = await db;
    if (workerName != null && workerName.isNotEmpty) {
      return d.query(
        'worker_advances',
        where: 'worker_name = ?',
        whereArgs: [workerName],
        orderBy: 'adate DESC, id DESC',
      );
    }
    return d.query('worker_advances', orderBy: 'adate DESC, id DESC');
  }

  Future<int> saveWorkerAdvance(Map<String, dynamic> data, {int? id}) async {
    final d = await db;
    final clean = {
      'adate': (data['adate'] ?? todayIso()).toString().trim(),
      'person_id': (data['person_id'] ?? '').toString().trim(),
      'worker_name': (data['worker_name'] ?? '').toString().trim(),
      'amount': toNum(data['amount']),
      'advance_type': (data['advance_type'] ?? 'Cash Advance').toString().trim(),
      'account_type': (data['account_type'] ?? 'Cash').toString().trim(),
      'remarks': (data['remarks'] ?? '').toString().trim(),
    };
    if (id != null) {
      await d.update('worker_advances', clean, where: 'id = ?', whereArgs: [id]);
      return id;
    }
    return d.insert('worker_advances', clean);
  }

  Future<void> deleteWorkerAdvance(int id) async {
    final d = await db;
    await d.delete('worker_advances', where: 'id = ?', whereArgs: [id]);
  }

  Future<List<WorkerAdvanceSummary>> getWorkerAdvanceSummaries() async {
    final d = await db;
    final people = await listPeople(typeFilter: 'Worker');
    final wRows = await d.query('sheet_workers');
    final aRows = await d.query('worker_advances');

    final map = <String, ({String pid, String name, double wages, double adv, int tasks, int advCnt})>{};

    for (final p in people) {
      final nm = (p['name'] ?? '').toString().trim();
      final pid = (p['person_id'] ?? '').toString().trim();
      if (nm.isEmpty) continue;
      map[nm.toLowerCase()] = (pid: pid, name: nm, wages: 0, adv: 0, tasks: 0, advCnt: 0);
    }

    for (final r in wRows) {
      final nm = (r['worker_name'] ?? '').toString().trim();
      if (nm.isEmpty) continue;
      final key = nm.toLowerCase();
      final pid = (r['worker_code'] ?? '').toString().trim();
      final cur = map[key] ?? (pid: pid, name: nm, wages: 0, adv: 0, tasks: 0, advCnt: 0);
      map[key] = (
        pid: cur.pid.isNotEmpty ? cur.pid : pid,
        name: cur.name,
        wages: cur.wages + toNum(r['wage']),
        adv: cur.adv,
        tasks: cur.tasks + 1,
        advCnt: cur.advCnt,
      );
    }

    for (final a in aRows) {
      final nm = (a['worker_name'] ?? '').toString().trim();
      if (nm.isEmpty) continue;
      final key = nm.toLowerCase();
      final pid = (a['person_id'] ?? '').toString().trim();
      final cur = map[key] ?? (pid: pid, name: nm, wages: 0, adv: 0, tasks: 0, advCnt: 0);
      map[key] = (
        pid: cur.pid.isNotEmpty ? cur.pid : pid,
        name: cur.name,
        wages: cur.wages,
        adv: cur.adv + toNum(a['amount']),
        tasks: cur.tasks,
        advCnt: cur.advCnt + 1,
      );
    }

    final list = map.values
        .map((v) => WorkerAdvanceSummary(
              personId: v.pid,
              workerName: v.name,
              earnedWages: v.wages,
              totalAdvance: v.adv,
              netBalance: v.wages - v.adv,
              taskCount: v.tasks,
              advanceCount: v.advCnt,
            ))
        .toList()
      ..sort((a, b) => b.totalAdvance.compareTo(a.totalAdvance));
    return list;
  }

  // ---------- Sheet Equipment ----------
  Future<List<Map<String, dynamic>>> listSheetEquipment(int sheetId) async {
    final d = await db;
    return d.query('sheet_equipment', where: 'sheet_id = ?', whereArgs: [sheetId], orderBy: 'id ASC');
  }

  Future<int> saveSheetEquipment(Map<String, dynamic> data, {int? id}) async {
    final d = await db;
    final qty = toNum(data['qty']);
    final rate = toNum(data['rate']);
    final explicitTotal = toNum(data['total_amount']);
    final total = explicitTotal > 0 ? explicitTotal : (qty * rate);

    final clean = {
      'sheet_id': data['sheet_id'],
      'equipment_name': (data['equipment_name'] ?? '').toString().trim(),
      'equipment_type': (data['equipment_type'] ?? '').toString().trim(),
      'party_name': (data['party_name'] ?? '').toString().trim(),
      'basis': (data['basis'] ?? 'Din').toString().trim(),
      'qty': qty,
      'rate': rate,
      'total_amount': total,
      'diesel_ltr': toNum(data['diesel_ltr']),
      'extra_info': (data['extra_info'] ?? '').toString().trim(),
      'remarks': (data['remarks'] ?? '').toString().trim(),
    };
    if (id != null) {
      await d.update('sheet_equipment', clean, where: 'id = ?', whereArgs: [id]);
      return id;
    }
    return d.insert('sheet_equipment', clean);
  }

  Future<void> deleteSheetEquipment(int id) async {
    final d = await db;
    await d.delete('sheet_equipment', where: 'id = ?', whereArgs: [id]);
  }

  // ---------- Sheet Works ----------
  Future<List<Map<String, dynamic>>> listSheetWorks(int sheetId) async {
    final d = await db;
    return d.query('sheet_works', where: 'sheet_id = ?', whereArgs: [sheetId], orderBy: 'id ASC');
  }

  static ({double rate, double lumpsum, double total, double balance, String status}) computeWorkMath({
    required double qty,
    required double rate,
    required double lumpsum,
    required double paid,
    String? overrideStatus,
  }) {
    double effRate = rate;
    double effLump = lumpsum;
    if (effLump > 0 && effRate == 0 && qty > 0) {
      effRate = double.parse((effLump / qty).toStringAsFixed(2));
    } else if (effRate > 0 && effLump == 0 && qty > 0) {
      effLump = double.parse((qty * effRate).toStringAsFixed(2));
    }
    final total = effLump > 0 ? effLump : (qty * effRate);
    final balance = total - paid;
    String status;
    if (overrideStatus != null && overrideStatus.isNotEmpty && overrideStatus != 'Auto') {
      status = overrideStatus;
    } else if (total > 0 && paid >= total) {
      status = 'Paid';
    } else if (paid > 0) {
      status = 'Partial';
    } else {
      status = 'Pending';
    }
    return (rate: effRate, lumpsum: effLump, total: total, balance: balance, status: status);
  }

  Future<void> ensureItemExists(String name, String unit, {double defaultRate = 0}) async {
    final cleanName = name.trim();
    if (cleanName.isEmpty) return;
    final d = await db;
    final existing = await d.query(
      'items',
      where: 'LOWER(name) = LOWER(?)',
      whereArgs: [cleanName],
      limit: 1,
    );
    if (existing.isEmpty) {
      await d.insert(
        'items',
        {
          'name': cleanName,
          'unit': unit.trim().isEmpty ? 'Qtl' : unit.trim(),
          'default_rate': defaultRate,
          'opening_stock': 0,
          'remarks': '',
        },
        conflictAlgorithm: ConflictAlgorithm.ignore,
      );
    }
  }

  Future<int> saveSheetWork(Map<String, dynamic> data, {int? id}) async {
    final d = await db;
    final wt = (data['work_type'] ?? WorkTypes.agriWaste).toString().trim();
    final qty = toNum(data['qty']);
    final rate = toNum(data['rate']);
    final lumpsum = toNum(data['lumpsum']);
    final paid = toNum(data['paid_amount']);
    final unit = (data['unit'] ?? 'Qtl').toString().trim();
    final flowDir = (data['flow_dir'] ?? (wt == WorkTypes.sale ? 'Received' : 'Paid')).toString().trim();
    final math = computeWorkMath(
      qty: qty,
      rate: rate,
      lumpsum: lumpsum,
      paid: paid,
      overrideStatus: data['status']?.toString(),
    );

    final itemName = (data['item_name'] ?? '').toString().trim();
    if (itemName.isNotEmpty) {
      await ensureItemExists(itemName, unit, defaultRate: math.rate);
    }

    final clean = {
      'sheet_id': data['sheet_id'],
      'work_type': wt,
      'farmer_name': (data['farmer_name'] ?? '').toString().trim(),
      'item_name': itemName,
      'unit': unit.isEmpty ? 'Qtl' : unit,
      'vehicle_no': (data['vehicle_no'] ?? '').toString().trim(),
      'basis': (data['basis'] ?? '').toString().trim(),
      'qty': qty,
      'rate': math.rate,
      'lumpsum': math.lumpsum,
      'processed_lot': (data['processed_lot'] ?? '').toString().trim(),
      'lot_taken_qtl': toNum(data['lot_taken_qtl']),
      'processed_qty': toNum(data['processed_qty']),
      'loader_charge': toNum(data['loader_charge']),
      'transport_charge': toNum(data['transport_charge']),
      'total_amount': math.total,
      'paid_amount': paid,
      'balance_amount': math.balance,
      'flow_dir': flowDir.isEmpty ? (wt == WorkTypes.sale ? 'Received' : 'Paid') : flowDir,
      'account_type': (data['account_type'] ?? 'Cash').toString().trim(),
      'status': math.status,
      'remarks': (data['remarks'] ?? '').toString().trim(),
    };
    if (id != null) {
      await d.update('sheet_works', clean, where: 'id = ?', whereArgs: [id]);
      return id;
    }
    return d.insert('sheet_works', clean);
  }

  Future<void> deleteSheetWork(int id) async {
    final d = await db;
    await d.delete('sheet_works', where: 'id = ?', whereArgs: [id]);
  }

  // ---------- Inventory & Stock Movements (Product-Wise Subtotals!) ----------
  Future<List<Map<String, dynamic>>> listStockMovements({String? itemFilter}) async {
    final d = await db;
    if (itemFilter != null && itemFilter.isNotEmpty) {
      return d.query(
        'stock_movements',
        where: 'LOWER(item_name) = LOWER(?)',
        whereArgs: [itemFilter],
        orderBy: 'mdate DESC, id DESC',
      );
    }
    return d.query('stock_movements', orderBy: 'mdate DESC, id DESC');
  }

  Future<int> saveStockMovement(Map<String, dynamic> data, {int? id}) async {
    final d = await db;
    final itemName = (data['item_name'] ?? '').toString().trim();
    final unit = (data['unit'] ?? 'Qtl').toString().trim();
    await ensureItemExists(itemName, unit, defaultRate: toNum(data['rate']));

    final clean = {
      'mdate': (data['mdate'] ?? todayIso()).toString().trim(),
      'item_name': itemName,
      'unit': unit.isEmpty ? 'Qtl' : unit,
      'move_type': (data['move_type'] ?? 'Stock In').toString().trim(),
      'qty': toNum(data['qty']),
      'rate': toNum(data['rate']),
      'party_or_source': (data['party_or_source'] ?? '').toString().trim(),
      'remarks': (data['remarks'] ?? '').toString().trim(),
    };
    if (id != null) {
      await d.update('stock_movements', clean, where: 'id = ?', whereArgs: [id]);
      return id;
    }
    return d.insert('stock_movements', clean);
  }

  Future<void> deleteStockMovement(int id) async {
    final d = await db;
    await d.delete('stock_movements', where: 'id = ?', whereArgs: [id]);
  }

  Future<List<ItemStockStat>> getItemInventory() async {
    final d = await db;
    final masterItems = await d.query('items', orderBy: 'name ASC');
    final map = <String, ({
      String name,
      String unit,
      double opening,
      double autoIn,
      double manualIn,
      double autoOut,
      double manualOut,
      double loss,
    })>{};

    for (final m in masterItems) {
      final nm = (m['name'] ?? '').toString().trim();
      if (nm.isEmpty) continue;
      final key = nm.toLowerCase();
      final u = (m['unit'] ?? 'Qtl').toString().trim();
      map[key] = (
        name: nm,
        unit: u.isEmpty ? 'Qtl' : u,
        opening: toNum(m['opening_stock']),
        autoIn: 0,
        manualIn: 0,
        autoOut: 0,
        manualOut: 0,
        loss: 0,
      );
    }

    // Auto In/Out from Daily Sheet Work entries
    final works = await d.rawQuery(
      "SELECT item_name, unit, work_type, qty FROM sheet_works WHERE item_name != ''",
    );
    for (final r in works) {
      final nm = (r['item_name'] ?? '').toString().trim();
      if (nm.isEmpty) continue;
      final key = nm.toLowerCase();
      final wt = (r['work_type'] ?? '').toString();
      final q = toNum(r['qty']);
      final u = (r['unit'] ?? 'Qtl').toString().trim();
      final cur = map[key] ??
          (name: nm, unit: u.isEmpty ? 'Qtl' : u, opening: 0, autoIn: 0, manualIn: 0, autoOut: 0, manualOut: 0, loss: 0);

      if (wt == WorkTypes.agriWaste || wt == WorkTypes.preProcessing) {
        map[key] = (
          name: cur.name,
          unit: cur.unit,
          opening: cur.opening,
          autoIn: cur.autoIn + q,
          manualIn: cur.manualIn,
          autoOut: cur.autoOut,
          manualOut: cur.manualOut,
          loss: cur.loss,
        );
      } else if (wt == WorkTypes.sale) {
        map[key] = (
          name: cur.name,
          unit: cur.unit,
          opening: cur.opening,
          autoIn: cur.autoIn,
          manualIn: cur.manualIn,
          autoOut: cur.autoOut + q,
          manualOut: cur.manualOut,
          loss: cur.loss,
        );
      }
    }

    // Manual Owner Stock In / Stock Out / Drying Loss
    final moves = await d.query('stock_movements');
    for (final mv in moves) {
      final nm = (mv['item_name'] ?? '').toString().trim();
      if (nm.isEmpty) continue;
      final key = nm.toLowerCase();
      final mt = (mv['move_type'] ?? 'Stock In').toString();
      final q = toNum(mv['qty']);
      final u = (mv['unit'] ?? 'Qtl').toString().trim();
      final cur = map[key] ??
          (name: nm, unit: u.isEmpty ? 'Qtl' : u, opening: 0, autoIn: 0, manualIn: 0, autoOut: 0, manualOut: 0, loss: 0);

      if (mt == 'Stock In') {
        map[key] = (
          name: cur.name,
          unit: cur.unit,
          opening: cur.opening,
          autoIn: cur.autoIn,
          manualIn: cur.manualIn + q,
          autoOut: cur.autoOut,
          manualOut: cur.manualOut,
          loss: cur.loss,
        );
      } else if (mt == 'Stock Out') {
        map[key] = (
          name: cur.name,
          unit: cur.unit,
          opening: cur.opening,
          autoIn: cur.autoIn,
          manualIn: cur.manualIn,
          autoOut: cur.autoOut,
          manualOut: cur.manualOut + q,
          loss: cur.loss,
        );
      } else {
        map[key] = (
          name: cur.name,
          unit: cur.unit,
          opening: cur.opening,
          autoIn: cur.autoIn,
          manualIn: cur.manualIn,
          autoOut: cur.autoOut,
          manualOut: cur.manualOut,
          loss: cur.loss + q,
        );
      }
    }

    return map.values
        .map((v) => ItemStockStat(
              name: v.name,
              unit: v.unit,
              opening: v.opening,
              autoIn: v.autoIn,
              manualIn: v.manualIn,
              autoOut: v.autoOut,
              manualOut: v.manualOut,
              dryingLoss: v.loss,
              closing: v.opening + v.autoIn + v.manualIn - v.autoOut - v.manualOut - v.loss,
            ))
        .toList()
      ..sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
  }

  // ---------- Role-Wise & Farmer/Party Sections ----------
  Future<SectionsData> getSectionsData() async {
    final d = await db;
    final people = await d.query('people', orderBy: 'name ASC');
    final roles = await d.query('roles', orderBy: 'name ASC');
    final works = await d.query('sheet_works');
    final workerTasks = await d.rawQuery('''
      SELECT ds.entry_date, ds.team_name, sw.worker_code, sw.worker_name, sw.role_label, sw.rate, sw.wage, sw.status, sw.remarks
      FROM sheet_workers sw
      JOIN daily_sheets ds ON ds.id = sw.sheet_id
      ORDER BY ds.entry_date DESC, sw.id DESC
    ''');

    // Aggregate works by farmer_name
    final partyWorkAgg = <String, ({int cnt, double qty, double tot, double paid, double bal})>{};
    for (final w in works) {
      final fn = (w['farmer_name'] ?? '').toString().trim().toLowerCase();
      if (fn.isEmpty) continue;
      final cur = partyWorkAgg[fn] ?? (cnt: 0, qty: 0, tot: 0, paid: 0, bal: 0);
      partyWorkAgg[fn] = (
        cnt: cur.cnt + 1,
        qty: cur.qty + toNum(w['qty']),
        tot: cur.tot + toNum(w['total_amount']),
        paid: cur.paid + toNum(w['paid_amount']),
        bal: cur.bal + toNum(w['balance_amount']),
      );
    }

    final farmers = <PartySectionEntry>[];
    final buyers = <PartySectionEntry>[];
    final peopleByName = <String, Map<String, dynamic>>{};

    for (final p in people) {
      final nm = (p['name'] ?? '').toString().trim();
      if (nm.isEmpty) continue;
      peopleByName[nm.toLowerCase()] = p;
      final pt = (p['person_type'] ?? 'Farmer').toString();
      final agg = partyWorkAgg[nm.toLowerCase()] ?? (cnt: 0, qty: 0.0, tot: 0.0, paid: 0.0, bal: 0.0);
      final entry = PartySectionEntry(
        personId: (p['person_id'] ?? '').toString(),
        name: nm,
        personType: pt,
        village: (p['village'] ?? '').toString(),
        phone: (p['phone'] ?? '').toString(),
        remarks: (p['remarks'] ?? '').toString(),
        workCount: agg.cnt,
        totalQty: agg.qty,
        totalAmount: agg.tot,
        paidOrReceived: agg.paid,
        balance: agg.bal,
      );
      if (pt == 'Farmer' || pt == 'Farmer + Worker') {
        farmers.add(entry);
      }
      if (pt == 'Buyer / Plant' || pt == 'Rent Party') {
        buyers.add(entry);
      }
    }

    // Build Role Sections (every Role from Role Master + any dynamic role used in sheet_workers)
    final roleNames = <String>{};
    for (final r in roles) {
      final rn = (r['name'] ?? '').toString().trim();
      if (rn.isNotEmpty) roleNames.add(rn);
    }
    for (final wt in workerTasks) {
      final rl = (wt['role_label'] ?? '').toString().trim();
      if (rl.isNotEmpty) roleNames.add(rl);
    }

    // Map<roleName, Map<workerNameLower, RoleWorkerEntry builder>>
    final roleSections = <String, List<RoleWorkerEntry>>{};
    for (final rName in roleNames.toList()..sort()) {
      final tasksForRole = workerTasks.where(
        (wt) => (wt['role_label'] ?? '').toString().trim().toLowerCase() == rName.toLowerCase(),
      );

      final byWorker = <String, ({
        String pid,
        String name,
        double wages,
        List<({String date, String team, double rate, double wage, String status, String remarks})> tasks,
      })>{};

      for (final wt in tasksForRole) {
        final wn = (wt['worker_name'] ?? '').toString().trim();
        if (wn.isEmpty) continue;
        final key = wn.toLowerCase();
        var pid = (wt['worker_code'] ?? '').toString().trim();
        if (pid.isEmpty && peopleByName.containsKey(key)) {
          pid = (peopleByName[key]!['person_id'] ?? '').toString();
        }
        final cur = byWorker[key] ?? (pid: pid, name: wn, wages: 0.0, tasks: []);
        final wage = toNum(wt['wage']);
        cur.tasks.add((
          date: (wt['entry_date'] ?? '').toString(),
          team: (wt['team_name'] ?? '').toString(),
          rate: toNum(wt['rate']),
          wage: wage,
          status: (wt['status'] ?? 'Present').toString(),
          remarks: (wt['remarks'] ?? '').toString(),
        ));
        byWorker[key] = (
          pid: cur.pid.isNotEmpty ? cur.pid : pid,
          name: cur.name,
          wages: cur.wages + wage,
          tasks: cur.tasks,
        );
      }

      // Also include Primary List workers whose default_role matches this section even if 0 tasks yet
      for (final p in people) {
        final pt = (p['person_type'] ?? '').toString();
        if (!pt.contains('Worker')) continue;
        final defRole = (p['default_role'] ?? '').toString().trim();
        if (defRole.toLowerCase() == rName.toLowerCase()) {
          final wn = (p['name'] ?? '').toString().trim();
          final key = wn.toLowerCase();
          if (!byWorker.containsKey(key)) {
            byWorker[key] = (
              pid: (p['person_id'] ?? '').toString(),
              name: wn,
              wages: 0.0,
              tasks: [],
            );
          }
        }
      }

      roleSections[rName] = byWorker.values
          .map((v) => RoleWorkerEntry(
                roleLabel: rName,
                personId: v.pid,
                workerName: v.name,
                taskCount: v.tasks.length,
                totalWages: v.wages,
                tasks: v.tasks,
              ))
          .toList()
        ..sort((a, b) => b.totalWages.compareTo(a.totalWages));
    }

    return SectionsData(
      farmers: farmers,
      buyersAndParties: buyers,
      roleSections: roleSections,
    );
  }

  // ---------- Dashboard Stats ----------
  Future<DashboardStats> getDashboardStats(String month) async {
    final d = await db;
    final like = '$month%';

    final sheets = await d.query('daily_sheets', where: 'entry_date LIKE ?', whereArgs: [like]);
    final sheetIds = sheets.map((s) => s['id'] as int).toList();

    final byWork = <String, ({int count, double qty, double amount, double paid})>{
      for (final wt in WorkTypes.all) wt: (count: 0, qty: 0, amount: 0, paid: 0),
    };

    double totalWages = 0;
    double totalEquip = 0;
    double agriQty = 0;
    double preProcQty = 0;
    double salesRev = 0;
    double salesExtras = 0;
    double agriCost = 0;
    double preProcCost = 0;
    double rentCost = 0;
    double loaderCost = 0;
    double binderCost = 0;

    final teamMap = <String, ({int sheets, int workerTasks, double wages, double equipCost, double workQty, double workAmount})>{};

    if (sheetIds.isNotEmpty) {
      final ph = List.filled(sheetIds.length, '?').join(',');
      final wRows = await d.rawQuery('SELECT * FROM sheet_workers WHERE sheet_id IN ($ph)', sheetIds);
      final eRows = await d.rawQuery('SELECT * FROM sheet_equipment WHERE sheet_id IN ($ph)', sheetIds);
      final wkRows = await d.rawQuery('SELECT * FROM sheet_works WHERE sheet_id IN ($ph)', sheetIds);

      final sheetTeam = {for (final s in sheets) s['id'] as int: (s['team_name'] ?? 'Unassigned').toString()};

      for (final s in sheets) {
        final tn = (s['team_name'] ?? 'Unassigned').toString();
        final cur = teamMap[tn] ?? (sheets: 0, workerTasks: 0, wages: 0, equipCost: 0, workQty: 0, workAmount: 0);
        teamMap[tn] = (
          sheets: cur.sheets + 1,
          workerTasks: cur.workerTasks,
          wages: cur.wages,
          equipCost: cur.equipCost,
          workQty: cur.workQty,
          workAmount: cur.workAmount,
        );
      }

      for (final r in wRows) {
        final wage = toNum(r['wage']);
        totalWages += wage;
        final tn = sheetTeam[r['sheet_id'] as int] ?? 'Unassigned';
        final cur = teamMap[tn]!;
        teamMap[tn] = (
          sheets: cur.sheets,
          workerTasks: cur.workerTasks + 1,
          wages: cur.wages + wage,
          equipCost: cur.equipCost,
          workQty: cur.workQty,
          workAmount: cur.workAmount,
        );
      }

      for (final r in eRows) {
        final cost = toNum(r['total_amount']);
        totalEquip += cost;
        final tn = sheetTeam[r['sheet_id'] as int] ?? 'Unassigned';
        final cur = teamMap[tn]!;
        teamMap[tn] = (
          sheets: cur.sheets,
          workerTasks: cur.workerTasks,
          wages: cur.wages,
          equipCost: cur.equipCost + cost,
          workQty: cur.workQty,
          workAmount: cur.workAmount,
        );
      }

      for (final r in wkRows) {
        final wt = (r['work_type'] ?? WorkTypes.agriWaste).toString();
        final qty = toNum(r['qty']);
        final amt = toNum(r['total_amount']);
        final paid = toNum(r['paid_amount']);
        final curWt = byWork[wt] ?? (count: 0, qty: 0, amount: 0, paid: 0);
        byWork[wt] = (
          count: curWt.count + 1,
          qty: curWt.qty + qty,
          amount: curWt.amount + amt,
          paid: curWt.paid + paid,
        );

        if (wt == WorkTypes.agriWaste) {
          agriQty += qty;
          agriCost += amt;
        } else if (wt == WorkTypes.preProcessing) {
          preProcQty += toNum(r['processed_qty']) > 0 ? toNum(r['processed_qty']) : qty;
          preProcCost += amt;
        } else if (wt == WorkTypes.sale) {
          salesRev += amt;
          salesExtras += toNum(r['loader_charge']) + toNum(r['transport_charge']);
        } else if (wt == WorkTypes.rentService) {
          rentCost += amt;
        } else if (wt == WorkTypes.loader) {
          loaderCost += amt;
        } else if (wt == WorkTypes.binder) {
          binderCost += amt;
        }

        final tn = sheetTeam[r['sheet_id'] as int] ?? 'Unassigned';
        final cur = teamMap[tn]!;
        teamMap[tn] = (
          sheets: cur.sheets,
          workerTasks: cur.workerTasks,
          wages: cur.wages,
          equipCost: cur.equipCost,
          workQty: cur.workQty + qty,
          workAmount: cur.workAmount + amt,
        );
      }
    }

    final advRow = await d.rawQuery(
      'SELECT COALESCE(SUM(amount), 0) AS a FROM worker_advances WHERE adate LIKE ?',
      [like],
    );
    final totalAdvances = toNum(advRow.first['a']);

    final pendingRow = await d.rawQuery(
      "SELECT COALESCE(SUM(balance_amount), 0) AS p FROM sheet_works WHERE flow_dir != 'Received' AND work_type != ? AND balance_amount > 0",
      [WorkTypes.sale],
    );
    final totalPending = toNum(pendingRow.first['p']);

    final recvRow = await d.rawQuery(
      "SELECT COALESCE(SUM(balance_amount), 0) AS r FROM sheet_works WHERE (flow_dir = 'Received' OR work_type = ?) AND balance_amount > 0",
      [WorkTypes.sale],
    );
    final totalReceivable = toNum(recvRow.first['r']);

    final inventory = await getItemInventory();

    final totalExpense = totalWages + totalEquip + agriCost + preProcCost + rentCost + loaderCost + binderCost + salesExtras;
    final netProfit = salesRev - totalExpense;

    final byTeam = teamMap.entries
        .map((e) => (
              teamName: e.key,
              sheets: e.value.sheets,
              workerTasks: e.value.workerTasks,
              wages: e.value.wages,
              equipCost: e.value.equipCost,
              workQty: e.value.workQty,
              workAmount: e.value.workAmount,
            ))
        .toList()
      ..sort((a, b) => b.workQty.compareTo(a.workQty));

    return DashboardStats(
      month: month,
      totalSheets: sheets.length,
      agriWasteQty: agriQty,
      preProcessQty: preProcQty,
      salesRevenue: salesRev,
      totalWages: totalWages,
      totalAdvances: totalAdvances,
      totalEquipmentCost: totalEquip,
      totalAgriCost: agriCost,
      totalPreProcCost: preProcCost,
      totalRentCost: rentCost,
      totalLoaderCost: loaderCost + salesExtras,
      totalBinderCost: binderCost,
      totalPendingPayment: totalPending,
      totalReceivable: totalReceivable,
      totalExpense: totalExpense,
      netProfit: netProfit,
      byWorkType: byWork,
      byTeam: byTeam,
      inventory: inventory,
    );
  }

  // ---------- Reports ----------
  Future<Map<String, List<String>>> getReportOptions() async {
    final d = await db;
    Future<List<String>> distinct(String sql) async {
      final rows = await d.rawQuery(sql);
      return rows
          .map((r) => (r.values.first ?? '').toString().trim())
          .where((s) => s.isNotEmpty)
          .toSet()
          .toList()
        ..sort();
    }

    return {
      'Work Type': ['All Work Types', ...WorkTypes.all],
      'Worker (All Labels)': ['All Workers', ...await distinct('SELECT DISTINCT worker_name FROM sheet_workers')],
      'Worker Advances': ['All Workers', ...await distinct('SELECT DISTINCT worker_name FROM worker_advances')],
      'Team': ['All Teams', ...await distinct('SELECT DISTINCT team_name FROM daily_sheets')],
      'Farmer / Party': ['All Parties', ...await distinct('SELECT DISTINCT farmer_name FROM sheet_works')],
      'Equipment': ['All Equipment', ...await distinct('SELECT DISTINCT equipment_name FROM sheet_equipment')],
    };
  }

  Future<ReportResult> getReport({
    required String category,
    required String filterVal,
    required String start,
    required String end,
  }) async {
    final d = await db;
    final isAll = filterVal.isEmpty || filterVal.startsWith('All ');

    if (category == 'Worker (All Labels)') {
      final sql = '''
        SELECT ds.entry_date, ds.team_name, sw.worker_code, sw.worker_name, sw.role_label, sw.rate, sw.wage, sw.status, sw.remarks
        FROM sheet_workers sw
        JOIN daily_sheets ds ON ds.id = sw.sheet_id
        WHERE ds.entry_date >= ? AND ds.entry_date <= ? ${isAll ? '' : 'AND sw.worker_name = ?'}
        ORDER BY ds.entry_date, sw.worker_name, sw.id
      ''';
      final args = isAll ? [start, end] : [start, end, filterVal];
      final res = await d.rawQuery(sql, args);
      final heads = ['Date', 'Team', 'ID', 'Worker', 'Tag / Role', 'Rate ₹', 'Wage ₹', 'Status', 'Remarks'];
      final rows = res
          .map((r) => [
                r['entry_date'],
                r['team_name'],
                r['worker_code'],
                r['worker_name'],
                r['role_label'],
                toNum(r['rate']),
                toNum(r['wage']),
                r['status'],
                r['remarks'],
              ])
          .toList();
      final totalWage = rows.fold<double>(0, (s, r) => s + toNum(r[6]));
      final advSql = '''
        SELECT COALESCE(SUM(amount), 0) AS adv FROM worker_advances
        WHERE adate >= ? AND adate <= ? ${isAll ? '' : 'AND worker_name = ?'}
      ''';
      final advTotal = toNum((await d.rawQuery(advSql, args)).first['adv']);
      return ReportResult(
        title: 'Worker Report - $filterVal ($start to $end)',
        heads: heads,
        rows: rows,
        sums: ['Total (${rows.length} tasks)', '', '', '', '', '', totalWage, '', ''],
        badges: [
          (label: 'Total Tasks', value: '${rows.length}', isPositive: false, isNegative: false),
          (label: 'Total Wages', value: '₹${fmtNum(totalWage)}', isPositive: true, isNegative: false),
          (label: 'Advance Given', value: '₹${fmtNum(advTotal)}', isPositive: false, isNegative: advTotal > 0),
          (label: 'Net Payable', value: '₹${fmtNum(totalWage - advTotal)}', isPositive: (totalWage - advTotal) >= 0, isNegative: (totalWage - advTotal) < 0),
        ],
      );
    }

    if (category == 'Worker Advances') {
      final sql = '''
        SELECT adate, person_id, worker_name, advance_type, amount, account_type, remarks
        FROM worker_advances
        WHERE adate >= ? AND adate <= ? ${isAll ? '' : 'AND worker_name = ?'}
        ORDER BY adate, id
      ''';
      final args = isAll ? [start, end] : [start, end, filterVal];
      final res = await d.rawQuery(sql, args);
      final heads = ['Date', 'Worker ID', 'Worker Name', 'Type', 'Amount ₹', 'Account', 'Remarks'];
      final rows = res
          .map((r) => [
                r['adate'],
                r['person_id'],
                r['worker_name'],
                r['advance_type'],
                toNum(r['amount']),
                r['account_type'],
                r['remarks'],
              ])
          .toList();
      final totalAdv = rows.fold<double>(0, (s, r) => s + toNum(r[4]));
      return ReportResult(
        title: 'Worker Advance Report - $filterVal ($start to $end)',
        heads: heads,
        rows: rows,
        sums: ['Total (${rows.length})', '', '', '', totalAdv, '', ''],
        badges: [
          (label: 'Entries', value: '${rows.length}', isPositive: false, isNegative: false),
          (label: 'Total Advance Given', value: '₹${fmtNum(totalAdv)}', isPositive: false, isNegative: true),
        ],
      );
    }

    if (category == 'Equipment') {
      final sql = '''
        SELECT ds.entry_date, ds.team_name, se.equipment_name, se.equipment_type, se.party_name,
               se.basis, se.qty, se.rate, se.total_amount, se.diesel_ltr, se.remarks
        FROM sheet_equipment se
        JOIN daily_sheets ds ON ds.id = se.sheet_id
        WHERE ds.entry_date >= ? AND ds.entry_date <= ? ${isAll ? '' : 'AND se.equipment_name = ?'}
        ORDER BY ds.entry_date, se.id
      ''';
      final args = isAll ? [start, end] : [start, end, filterVal];
      final res = await d.rawQuery(sql, args);
      final heads = ['Date', 'Team', 'Equipment', 'Type', 'Party', 'Din/Hr', 'Qty', 'Rate ₹', 'Total ₹', 'Diesel L', 'Remarks'];
      final rows = res
          .map((r) => [
                r['entry_date'],
                r['team_name'],
                r['equipment_name'],
                r['equipment_type'],
                r['party_name'],
                r['basis'],
                toNum(r['qty']),
                toNum(r['rate']),
                toNum(r['total_amount']),
                toNum(r['diesel_ltr']),
                r['remarks'],
              ])
          .toList();
      final sumQty = rows.fold<double>(0, (s, r) => s + toNum(r[6]));
      final sumTotal = rows.fold<double>(0, (s, r) => s + toNum(r[8]));
      final sumDiesel = rows.fold<double>(0, (s, r) => s + toNum(r[9]));
      return ReportResult(
        title: 'Equipment Report - $filterVal ($start to $end)',
        heads: heads,
        rows: rows,
        sums: ['Total', '', '', '', '', '', sumQty, '', sumTotal, sumDiesel, ''],
      );
    }

    String extraWhere = '';
    final args = <Object?>[start, end];
    if (!isAll) {
      if (category == 'Work Type') {
        extraWhere = 'AND sw.work_type = ?';
        args.add(filterVal);
      } else if (category == 'Team') {
        extraWhere = 'AND ds.team_name = ?';
        args.add(filterVal);
      } else if (category == 'Farmer / Party') {
        extraWhere = 'AND sw.farmer_name = ?';
        args.add(filterVal);
      }
    }

    final sql = '''
      SELECT ds.entry_date, ds.team_name, sw.work_type, sw.farmer_name, sw.item_name, sw.unit,
             sw.qty, sw.rate, sw.lumpsum, sw.processed_lot, sw.lot_taken_qtl, sw.processed_qty,
             sw.total_amount, sw.paid_amount, sw.balance_amount, sw.flow_dir, sw.account_type, sw.status, sw.remarks
      FROM sheet_works sw
      JOIN daily_sheets ds ON ds.id = sw.sheet_id
      WHERE ds.entry_date >= ? AND ds.entry_date <= ? $extraWhere
      ORDER BY ds.entry_date, sw.id
    ''';
    final res = await d.rawQuery(sql, args);
    final heads = [
      'Date',
      'Team',
      'Work Type',
      'Farmer / Party',
      'Item',
      'Qty',
      'Unit',
      'Rate',
      'Lumpsum',
      'Lot / Proc Qty',
      'Total ₹',
      'Paid (Diya) ₹',
      'Received (Mila) ₹',
      'Balance ₹',
      'A/C Type',
      'Status',
      'Remarks',
    ];

    double inQty = 0;
    double outQty = 0;
    double sumPaid = 0;
    double sumReceived = 0;
    double payableBal = 0;
    double receivableBal = 0;
    double purchaseTotalAmt = 0;
    double saleTotalAmt = 0;
    final productSubtotals = <String, ({String unit, double inQ, double outQ})>{};

    final rows = res.map((r) {
      final wt = (r['work_type'] ?? '').toString();
      final flow = (r['flow_dir'] ?? '').toString();
      final isRecv = flow == 'Received' || wt == WorkTypes.sale;
      final qty = toNum(r['qty']);
      final tot = toNum(r['total_amount']);
      final amtPaidOrRecv = toNum(r['paid_amount']);
      final bal = toNum(r['balance_amount']);
      final itemNm = (r['item_name'] ?? '').toString().trim();
      final unitStr = ((r['unit'] ?? 'Qtl').toString().trim().isEmpty) ? 'Qtl' : (r['unit'] ?? 'Qtl').toString().trim();

      final paidCol = isRecv ? 0.0 : amtPaidOrRecv;
      final recvCol = isRecv ? amtPaidOrRecv : 0.0;

      if (wt == WorkTypes.sale) {
        outQty += qty;
        saleTotalAmt += tot;
        if (itemNm.isNotEmpty) {
          final cur = productSubtotals[itemNm] ?? (unit: unitStr, inQ: 0.0, outQ: 0.0);
          productSubtotals[itemNm] = (unit: cur.unit, inQ: cur.inQ, outQ: cur.outQ + qty);
        }
      } else if (wt == WorkTypes.agriWaste || wt == WorkTypes.preProcessing) {
        inQty += qty;
        purchaseTotalAmt += tot;
        if (itemNm.isNotEmpty) {
          final cur = productSubtotals[itemNm] ?? (unit: unitStr, inQ: 0.0, outQ: 0.0);
          productSubtotals[itemNm] = (unit: cur.unit, inQ: cur.inQ + qty, outQ: cur.outQ);
        }
      } else {
        purchaseTotalAmt += tot;
      }

      sumPaid += paidCol;
      sumReceived += recvCol;
      if (isRecv) {
        receivableBal += bal;
      } else {
        payableBal += bal;
      }

      final lotInfo = (r['processed_lot'] ?? '').toString().isNotEmpty
          ? '${r['processed_lot']} (${fmtNum(toNum(r['lot_taken_qtl']))} Qtl)'
          : (toNum(r['processed_qty']) > 0 ? '${fmtNum(toNum(r['processed_qty']))} Qtl' : '-');

      return [
        r['entry_date'],
        r['team_name'],
        wt,
        r['farmer_name'],
        itemNm,
        qty,
        unitStr,
        toNum(r['rate']),
        toNum(r['lumpsum']),
        lotInfo,
        tot,
        paidCol,
        recvCol,
        bal,
        r['account_type'],
        r['status'],
        r['remarks'],
      ];
    }).toList();

    final double netQty = (inQty > 0 && outQty > 0)
        ? (inQty - outQty)
        : (outQty > 0 ? outQty : inQty);
    final double netBal = receivableBal - payableBal;
    final double sumTot = rows.fold<double>(0, (s, r) => s + toNum(r[10]));

    final badges = <({String label, String value, bool isPositive, bool isNegative})>[
      for (final ps in productSubtotals.entries)
        (
          label: '${ps.key} Subtotal',
          value: '${fmtNum(ps.value.inQ - ps.value.outQ)} ${ps.value.unit}',
          isPositive: (ps.value.inQ - ps.value.outQ) > 0,
          isNegative: (ps.value.inQ - ps.value.outQ) < 0,
        ),
      if (inQty > 0) (label: 'Total In', value: fmtNum(inQty), isPositive: false, isNegative: false),
      if (outQty > 0) (label: 'Total Out', value: fmtNum(outQty), isPositive: false, isNegative: false),
      if (purchaseTotalAmt > 0) (label: 'Purchase / Exp', value: '₹${fmtNum(purchaseTotalAmt)}', isPositive: false, isNegative: false),
      if (saleTotalAmt > 0) (label: 'Sale Total', value: '₹${fmtNum(saleTotalAmt)}', isPositive: true, isNegative: false),
      (label: 'Paid (Diya)', value: '₹${fmtNum(sumPaid)}', isPositive: false, isNegative: false),
      (label: 'Received (Mila)', value: '₹${fmtNum(sumReceived)}', isPositive: true, isNegative: false),
      if (payableBal > 0) (label: 'Dena Baaki', value: '₹${fmtNum(payableBal)}', isPositive: false, isNegative: true),
      if (receivableBal > 0) (label: 'Lena Baaki', value: '₹${fmtNum(receivableBal)}', isPositive: true, isNegative: false),
    ];

    return ReportResult(
      title: '$category Report - $filterVal ($start to $end)',
      heads: heads,
      rows: rows,
      sums: [
        inQty > 0 && outQty > 0 ? 'Net / Total' : 'Total',
        '',
        '',
        '',
        '',
        netQty,
        '',
        '',
        '',
        '',
        sumTot,
        sumPaid,
        sumReceived,
        inQty > 0 && outQty > 0 ? netBal : (receivableBal > 0 ? receivableBal : payableBal),
        '',
        '',
        '',
      ],
      badges: badges,
    );
  }

  // ---------- Backup & Restore ----------
  Future<Directory> getBackupDir() async {
    final docs = await getApplicationDocumentsDirectory();
    final dir = Directory(p.join(docs.path, 'mahala_backups'));
    if (!await dir.exists()) await dir.create(recursive: true);
    return dir;
  }

  Future<BackupInfo> createBackup({String prefix = 'mahala'}) async {
    await db;
    await closeDb();

    final srcPath = await getDbPath();
    final dir = await getBackupDir();
    final ts = DateFormat('yyyyMMdd_HHmmss').format(DateTime.now());
    final destPath = p.join(dir.path, '${prefix}_$ts.db');
    final copied = await File(srcPath).copy(destPath);
    await db;

    final stat = await copied.stat();
    return BackupInfo(path: copied.path, name: p.basename(copied.path), sizeBytes: stat.size, modified: stat.modified);
  }

  Future<List<BackupInfo>> listBackups() async {
    final dir = await getBackupDir();
    final items = <BackupInfo>[];
    await for (final ent in dir.list()) {
      if (ent is File && ent.path.toLowerCase().endsWith('.db')) {
        final stat = await ent.stat();
        items.add(BackupInfo(path: ent.path, name: p.basename(ent.path), sizeBytes: stat.size, modified: stat.modified));
      }
    }
    items.sort((a, b) => b.modified.compareTo(a.modified));
    return items;
  }

  Future<void> restoreBackup(String sourcePath) async {
    final src = File(sourcePath);
    if (!await src.exists()) throw Exception('Backup file nahi mili.');

    final bytes = await src.openRead(0, 16).fold<List<int>>([], (a, b) => a..addAll(b));
    const magic = 'SQLite format 3';
    if (String.fromCharCodes(bytes.take(magic.length)) != magic) {
      throw Exception('Yeh valid SQLite (.db) backup file nahi hai.');
    }

    final testDb = await openReadOnlyDatabase(sourcePath);
    try {
      final tables = await testDb.rawQuery("SELECT name FROM sqlite_master WHERE type='table'");
      final names = tables.map((r) => (r['name'] ?? '').toString()).toSet();
      if (!names.contains('daily_sheets') && !names.contains('people') && !names.contains('workers')) {
        throw Exception('Is database mein Mahala Enterprises ka valid data nahi hai.');
      }
    } finally {
      await testDb.close();
    }

    final currentDbPath = await getDbPath();
    if (await File(currentDbPath).exists()) {
      await createBackup(prefix: 'auto_before_restore');
    }

    await closeDb();
    await src.copy(currentDbPath);
    for (final ext in ['-wal', '-shm']) {
      final f = File('$currentDbPath$ext');
      if (await f.exists()) await f.delete();
    }
    await db;
  }

  Future<void> deleteBackup(String path) async {
    final f = File(path);
    if (await f.exists()) await f.delete();
  }

  Future<Map<String, int>> getSummaryCounts() async {
    final d = await db;
    final tables = [
      'daily_sheets',
      'sheet_workers',
      'sheet_equipment',
      'sheet_works',
      'worker_advances',
      'stock_movements',
      ...kMasters.keys,
    ];
    final out = <String, int>{};
    for (final t in tables) {
      final r = await d.rawQuery('SELECT COUNT(*) FROM $t');
      out[t] = toNum(r.first.values.first).toInt();
    }
    return out;
  }

  // ---------- Seed Sample Data ----------
  Future<void> ensureDemoSeeded() async {
    final seeded = await getMeta('demo_seeded_v4');
    if (seeded == '1') return;
    final counts = await getSummaryCounts();
    if ((counts['daily_sheets'] ?? 0) == 0 && (counts['people'] ?? 0) == 0) {
      await loadDummyData();
    }
    await setMeta('demo_seeded_v4', '1');
  }

  Future<void> loadDummyData() async {
    Future<void> safeMaster(String t, Map<String, dynamic> row) async {
      try {
        await insertMaster(t, row);
      } catch (_) {}
    }

    for (final t in [
      ('Team Alpha', 'Agri Waste Harvest', 'Main Sikar zone team'),
      ('Team Beta', 'Pre-Processing Unit', 'Yard processing & grading'),
      ('Team Gamma', 'Loading & Dispatch', 'Plant dispatch & binder'),
    ]) {
      await safeMaster('teams', {'name': t.$1, 'label': t.$2, 'remarks': t.$3});
    }

    for (final r in [
      ('Tractor Driver', 900, 'Field & trolley driving'),
      ('Cutter Operator', 950, 'Reaper / cutter machine'),
      ('Loader', 350, 'Trolley & truck loading'),
      ('Binder', 250, 'Bale binding & stacking'),
      ('Pre-Processing Helper', 600, 'Yard sorting & drying'),
      ('Supervisor', 1000, 'Site monitoring'),
    ]) {
      await safeMaster('roles', {'name': r.$1, 'default_rate': r.$2, 'remarks': r.$3});
    }

    // Unified Primary List (Farmers, Buyers, Workers with custom IDs)
    for (final pRow in [
      ('WK-01', 'Ramesh Kumar', 'Worker', 'Tractor Driver', 900, 'Sikar', '9829001101', 'Multi-role skilled worker'),
      ('WK-02', 'Vikram Singh', 'Worker', 'Cutter Operator', 950, 'Ringas', '9829001102', 'Experienced reaper operator'),
      ('WK-03', 'Sunil Yadav', 'Worker', 'Loader', 350, 'Shahpura', '9829001103', 'Loading & binding'),
      ('WK-04', 'Dinesh Jat', 'Worker', 'Binder', 250, 'Chomu', '9829001104', 'Baler & yard work'),
      ('WK-05', 'Mukesh Meena', 'Farmer + Worker', 'Supervisor', 1000, 'Dausa', '9829001105', 'Supervisor + local farmer'),
      ('P-001', 'Ramkaran Jat', 'Farmer', '', 0, 'Sikar', '9829011234', 'Regular supplier'),
      ('P-002', 'Mahendra Singh', 'Farmer', '', 0, 'Neem Ka Thana', '9829022345', 'Mustard stalk supplier'),
      ('P-003', 'Suresh Choudhary', 'Farmer', '', 0, 'Ringas', '9829033456', 'Large 40 acre farm'),
      ('B-001', 'Shree Biomass Energy Plant', 'Buyer / Plant', '', 0, 'Jaipur', '9829044567', 'Main plant buyer'),
      ('B-002', 'Aravali Agro Power Ltd', 'Buyer / Plant', '', 0, 'Kotputli', '9829055678', 'Monthly contract buyer'),
    ]) {
      await safeMaster('people', {
        'person_id': pRow.$1,
        'name': pRow.$2,
        'person_type': pRow.$3,
        'default_role': pRow.$4,
        'default_rate': pRow.$5,
        'village': pRow.$6,
        'phone': pRow.$7,
        'remarks': pRow.$8,
      });
    }

    for (final eq in [
      ('TR-01', 'Mahindra Arjun 555 DI', 'Tractor', 'Own Fleet', 'Din', 1800, 'RJ-23-TA-1101'),
      ('TR-02', 'Swaraj 855 FE', 'Tractor', 'Shyam Rental Party', 'Hr', 450, 'Hired with driver'),
      ('CT-01', 'Shaktiman Straw Reaper', 'Cutter', 'Own Fleet', 'Din', 1500, 'Heavy duty 7ft'),
      ('LD-01', 'JCB Front Loader', 'Loader', 'Balaji Earthmovers', 'Hr', 900, 'Yard loading'),
      ('BD-01', 'Automatic Bale Binder', 'Binder', 'Kisan Agro Rent', 'Din', 1200, 'Field binding'),
    ]) {
      await safeMaster('equipment', {
        'code': eq.$1,
        'name': eq.$2,
        'etype': eq.$3,
        'party_name': eq.$4,
        'default_basis': eq.$5,
        'default_rate': eq.$6,
        'remarks': eq.$7,
      });
    }

    for (final it in [
      ('Kuti', 'Qtl', 100, 0, 'Fine chaffed straw'),
      ('Moti', 'Qtl', 85, 0, 'Coarse straw'),
      ('Wheat Straw (Bhusa)', 'Qtl', 80, 0, 'Dry grade A'),
      ('Mustard Stalk (Turi)', 'Qtl', 75, 0, 'High calorific biomass'),
    ]) {
      await safeMaster('items', {
        'name': it.$1,
        'unit': it.$2,
        'default_rate': it.$3,
        'opening_stock': it.$4,
        'remarks': it.$5,
      });
    }

    for (final ac in [
      ('Cash', 'Cash', 'Site petty cash'),
      ('UPI / PhonePe', 'UPI / Online', 'Instant farmer payment'),
      ('HDFC Current A/C', 'Bank', 'Company bank account'),
      ('Udhar / Credit', 'Credit / Udhar', 'Pending settlement'),
    ]) {
      await safeMaster('accounts', {'name': ac.$1, 'acc_group': ac.$2, 'remarks': ac.$3});
    }

    final today = todayIso();
    final sheet1 = await createSheet(
      entryDate: today,
      teamName: 'Team Alpha',
      teamLabel: 'Morning Harvest & Yard Stock',
      remarks: 'Kuti & Moti purchase + Multi-role workers',
    );

    // Worker Ramesh Kumar doing 3 tagged roles -> Day Total ₹1,500
    await saveSheetWorker({
      'sheet_id': sheet1,
      'worker_code': 'WK-01',
      'worker_name': 'Ramesh Kumar',
      'role_label': 'Tractor Driver',
      'rate': 900,
      'wage': 900,
      'status': 'Present',
      'remarks': 'Subah khet se trolley laya',
    });
    await saveSheetWorker({
      'sheet_id': sheet1,
      'worker_code': 'WK-01',
      'worker_name': 'Ramesh Kumar',
      'role_label': 'Loader',
      'rate': 350,
      'wage': 350,
      'status': 'Present',
      'remarks': 'Extra loading shift kiya',
    });
    await saveSheetWorker({
      'sheet_id': sheet1,
      'worker_code': 'WK-01',
      'worker_name': 'Ramesh Kumar',
      'role_label': 'Binder',
      'rate': 250,
      'wage': 250,
      'status': 'Present',
      'remarks': 'Shaam ko bale binding ki',
    });
    await saveSheetWorker({
      'sheet_id': sheet1,
      'worker_code': 'WK-02',
      'worker_name': 'Vikram Singh',
      'role_label': 'Cutter Operator',
      'rate': 950,
      'wage': 950,
      'status': 'Present',
      'remarks': 'Full day cutter chalaya',
    });

    await saveSheetEquipment({
      'sheet_id': sheet1,
      'equipment_name': 'Swaraj 855 FE',
      'equipment_type': 'Tractor',
      'party_name': 'Shyam Rental Party',
      'basis': 'Hr',
      'qty': 6,
      'rate': 450,
      'diesel_ltr': 30,
      'extra_info': '6 hr khet me chala',
      'remarks': 'Smooth',
    });

    // Kuti 5 Qtl + Moti 10 Qtl -> shows separate product subtotals!
    await saveSheetWork({
      'sheet_id': sheet1,
      'work_type': WorkTypes.agriWaste,
      'farmer_name': 'Ramkaran Jat',
      'item_name': 'Kuti',
      'unit': 'Qtl',
      'qty': 5,
      'rate': 100,
      'paid_amount': 500,
      'flow_dir': 'Paid',
      'account_type': 'Cash',
      'status': 'Auto',
      'remarks': '5 Qtl Kuti yard stock me rakha',
    });
    await saveSheetWork({
      'sheet_id': sheet1,
      'work_type': WorkTypes.agriWaste,
      'farmer_name': 'Mahendra Singh',
      'item_name': 'Moti',
      'unit': 'Qtl',
      'qty': 10,
      'rate': 85,
      'paid_amount': 500,
      'flow_dir': 'Paid',
      'account_type': 'UPI / PhonePe',
      'status': 'Auto',
      'remarks': '10 Qtl Moti yard stock me rakha',
    });

    // Sample Worker Advances
    await saveWorkerAdvance({
      'adate': today,
      'person_id': 'WK-01',
      'worker_name': 'Ramesh Kumar',
      'amount': 500,
      'advance_type': 'Cash Advance',
      'account_type': 'Cash',
      'remarks': 'Ghar kharch ke liye advance diya',
    });
    await saveWorkerAdvance({
      'adate': today,
      'person_id': 'WK-02',
      'worker_name': 'Vikram Singh',
      'amount': 300,
      'advance_type': 'UPI / Bank Advance',
      'account_type': 'UPI / PhonePe',
      'remarks': 'Petrol / kharcha advance',
    });
  }
}
