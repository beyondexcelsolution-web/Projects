import 'dart:convert';
import 'package:sqflite/sqflite.dart';
import 'package:path/path.dart';
import '../models/product.dart';
import '../models/invoice.dart';
import '../models/invoice_item.dart';
import '../models/khata_entry.dart';
import '../models/purchase_bill.dart';
import '../models/staff_user.dart';

class DatabaseHelper {
  static final DatabaseHelper instance = DatabaseHelper._init();
  static Database? _database;

  DatabaseHelper._init();

  Future<Database> get database async {
    if (_database != null) return _database!;
    _database = await _initDB('kirana_store_v2.db');
    return _database!;
  }

  Future<Database> _initDB(String filePath) async {
    final dbPath = await getDatabasesPath();
    final path = join(dbPath, filePath);

    return await openDatabase(
      path,
      version: 1,
      onCreate: _createDB,
      onOpen: (db) async {
        await _ensurePurchaseTables(db);
        await _ensureProductsPartyColumn(db);
        await _ensureProductsSksPriceColumn(db);
        await _ensureStaffTable(db);
        await _removeShadowDuplicateInvoices(db);
      },
    );
  }

  Future<void> _createDB(Database db, int version) async {
    // Products Table
    await db.execute('''
      CREATE TABLE products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        barcode TEXT NOT NULL UNIQUE,
        cost_price REAL NOT NULL,
        selling_price REAL NOT NULL,
        sks_price REAL DEFAULT 0.0,
        billing_rate_type TEXT DEFAULT 'SKS',
        stock_quantity REAL NOT NULL,
        unit TEXT NOT NULL DEFAULT 'Packet',
        category TEXT NOT NULL DEFAULT 'General',
        min_stock_alert REAL NOT NULL DEFAULT 5.0,
        party_name TEXT DEFAULT '',
        created_at TEXT NOT NULL
      )
    ''');

    // Invoices Table
    await db.execute('''
      CREATE TABLE invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_number TEXT NOT NULL UNIQUE,
        customer_name TEXT DEFAULT 'Cash Customer',
        customer_phone TEXT DEFAULT '',
        total_amount REAL NOT NULL,
        total_cost REAL NOT NULL,
        total_profit REAL NOT NULL,
        discount REAL DEFAULT 0.0,
        payment_mode TEXT NOT NULL,
        created_at TEXT NOT NULL
      )
    ''');

    // Invoice Items Table
    await db.execute('''
      CREATE TABLE invoice_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_id INTEGER NOT NULL,
        product_id INTEGER NOT NULL,
        product_name TEXT NOT NULL,
        barcode TEXT DEFAULT '',
        quantity REAL NOT NULL,
        unit TEXT NOT NULL DEFAULT 'Packet',
        cost_price REAL NOT NULL,
        selling_price REAL NOT NULL,
        mrp_price REAL DEFAULT 0.0,
        FOREIGN KEY (invoice_id) REFERENCES invoices (id) ON DELETE CASCADE
      )
    ''');

    // Khata (Credit/Debit) Table
    await db.execute('''
      CREATE TABLE khata_entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT NOT NULL,
        customer_phone TEXT DEFAULT '',
        amount REAL NOT NULL,
        type TEXT NOT NULL,
        note TEXT DEFAULT '',
        date TEXT NOT NULL
      )
    ''');

    // Settings Key-Value Table
    await db.execute('''
      CREATE TABLE settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
      )
    ''');

    // Default Store Settings
    await db.insert('settings', {'key': 'store_name', 'value': 'Shri Kirana Store'});
    await db.insert('settings', {'key': 'store_phone', 'value': '9876543210'});
    await db.insert('settings', {'key': 'store_address', 'value': 'Main Market, City'});
    await db.insert('settings', {'key': 'upi_id', 'value': 'kirana@upi'});
  }

  // ==================== PRODUCT METHODS ====================

  Future<int> insertProduct(Product product) async {
    final db = await database;
    return await db.insert('products', product.toMap(), conflictAlgorithm: ConflictAlgorithm.replace);
  }

  Future<int> updateProduct(Product product) async {
    final db = await database;
    return await db.update(
      'products',
      product.toMap(),
      where: 'id = ?',
      whereArgs: [product.id],
    );
  }

  Future<int> deleteProduct(int id) async {
    final db = await database;
    return await db.delete('products', where: 'id = ?', whereArgs: [id]);
  }

  Future<List<Product>> getAllProducts() async {
    final db = await database;
    final result = await db.query('products', orderBy: 'name ASC');
    return result.map((e) => Product.fromMap(e)).toList();
  }

  /// Bulk upsert products downloaded from Cloud Google Drive Sync
  Future<int> upsertProductsBatch(List<Product> products) async {
    if (products.isEmpty) return 0;
    final db = await database;
    final batch = db.batch();
    for (final p in products) {
      final map = p.toMap();
      map.remove('id'); // let SQLite handle local ID or replace based on unique barcode
      batch.insert(
        'products',
        map,
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    }
    await batch.commit(noResult: true);
    return products.length;
  }

  Future<Product?> getProductByBarcode(String barcode) async {
    final db = await database;
    final cleanBarcode = barcode.trim().replaceAll(' ', '');
    final rawBarcode = barcode.trim();

    // Check clean barcode, raw barcode, or trimmed without spaces
    final result = await db.rawQuery('''
      SELECT * FROM products 
      WHERE barcode = ? OR REPLACE(barcode, ' ', '') = ? OR barcode = ?
      LIMIT 1
    ''', [cleanBarcode, cleanBarcode, rawBarcode]);

    if (result.isNotEmpty) {
      return Product.fromMap(result.first);
    }

    return null;
  }

  Future<List<Product>> searchProducts(String query) async {
    final db = await database;
    final result = await db.query(
      'products',
      where: 'name LIKE ? OR barcode LIKE ? OR category LIKE ?',
      whereArgs: ['%$query%', '%$query%', '%$query%'],
      orderBy: 'name ASC',
    );
    return result.map((e) => Product.fromMap(e)).toList();
  }

  Future<List<Product>> getLowStockProducts() async {
    final db = await database;
    final result = await db.rawQuery('''
      SELECT * FROM products WHERE stock_quantity <= min_stock_alert ORDER BY stock_quantity ASC
    ''');
    return result.map((e) => Product.fromMap(e)).toList();
  }

  // ==================== INVOICE & BILLING METHODS ====================

  /// Generates a guaranteed unique sequential invoice number based on today's count
  /// Supports counter prefix (e.g. CTR for staff counter, OWN for owner)
  Future<String> generateNextInvoiceNumber({String prefix = ''}) async {
    final db = await database;
    final now = DateTime.now();
    final datePrefix = '${now.year}${now.month.toString().padLeft(2, '0')}${now.day.toString().padLeft(2, '0')}';
    final cleanPrefix = prefix.isNotEmpty ? '$prefix-' : '';

    // 1. Check all invoices for today to find highest sequence
    final res = await db.rawQuery(
      "SELECT invoice_number FROM invoices WHERE invoice_number LIKE ? ORDER BY id DESC",
      ['INV-$datePrefix-$cleanPrefix%'],
    );

    int maxSeq = 0;
    for (final row in res) {
      final invNum = row['invoice_number'] as String? ?? '';
      final parts = invNum.split('-');
      if (parts.isNotEmpty) {
        final lastPart = parts.last;
        final seq = int.tryParse(lastPart) ?? 0;
        if (seq > maxSeq) {
          maxSeq = seq;
        }
      }
    }

    // Fallback if no invoices match today's date pattern
    if (maxSeq == 0) {
      final totalRes = await db.rawQuery("SELECT COUNT(*) as count FROM invoices");
      final total = Sqflite.firstIntValue(totalRes) ?? 0;
      maxSeq = total;
    }

    final nextSeq = maxSeq + 1;
    return 'INV-$datePrefix-$cleanPrefix${nextSeq.toString().padLeft(4, '0')}';
  }

  Future<int> createInvoice({
    required Invoice invoice,
    required List<InvoiceItem> items,
  }) async {
    final db = await database;

    return await db.transaction<int>((txn) async {
      // 1. Ensure Invoice Number is 100% Unique
      String safeInvoiceNumber = invoice.invoiceNumber;
      final existingCheck = await txn.query(
        'invoices',
        where: 'invoice_number = ?',
        whereArgs: [safeInvoiceNumber],
        limit: 1,
      );

      if (existingCheck.isNotEmpty) {
        // Fallback with unique timestamp suffix to guarantee zero duplicate collisions
        final now = DateTime.now();
        final datePrefix = '${now.year}${now.month.toString().padLeft(2, '0')}${now.day.toString().padLeft(2, '0')}';
        final millis = now.millisecondsSinceEpoch.toString();
        final suffix = millis.substring(millis.length > 4 ? millis.length - 4 : 0);
        safeInvoiceNumber = 'INV-$datePrefix-$suffix';
      }

      final invoiceMap = invoice.toMap();
      invoiceMap['invoice_number'] = safeInvoiceNumber;

      // 2. Insert Invoice Master
      final invoiceId = await txn.insert('invoices', invoiceMap);

      // 3. Insert Items & Deduct Stock
      for (final item in items) {
        final itemMap = item.toMap();
        itemMap['invoice_id'] = invoiceId;
        await txn.insert('invoice_items', itemMap);

        // Deduct Inventory Stock (if valid product id)
        if (item.productId > 0) {
          await txn.rawUpdate('''
            UPDATE products 
            SET stock_quantity = stock_quantity - ? 
            WHERE id = ?
          ''', [item.quantity, item.productId]);
        }
      }

      // 4. If Payment is Udhar / Credit, add to Khata
      if (invoice.paymentMode.toUpperCase() == 'UDHAR' || invoice.paymentMode.toUpperCase() == 'CREDIT') {
        await txn.insert('khata_entries', {
          'customer_name': invoice.customerName.isEmpty ? 'Credit Customer' : invoice.customerName,
          'customer_phone': invoice.customerPhone,
          'amount': invoice.totalAmount,
          'type': 'GIVE', // Shopkeeper gave goods on credit
          'note': 'Bill #$safeInvoiceNumber',
          'date': invoice.createdAt,
        });
      }

      return invoiceId;
    });
  }

  /// Bulk upsert / import invoices downloaded from Cloud (Firebase)
  Future<int> upsertInvoicesBatch(List<Map<String, dynamic>> cloudInvoices) async {
    if (cloudInvoices.isEmpty) return 0;
    final db = await database;
    int importedCount = 0;

    for (final invMap in cloudInvoices) {
      final invNum = (invMap['invoiceNumber'] ?? invMap['invoice_number'] ?? '').toString();
      if (invNum.isEmpty) continue;

      String insertInvNum = invNum;
      final createdAt = (invMap['createdAt'] ?? invMap['created_at'] ?? DateTime.now().toIso8601String()).toString();

      // Same invoice number is the same bill. Never insert a second copy
      // (the old "-CTR" copy doubled sales, profit, and stock deduction).
      final existing = await db.query(
        'invoices',
        columns: ['id', 'created_at', 'total_amount', 'total_profit'],
        where: 'invoice_number = ?',
        whereArgs: [invNum],
        limit: 1,
      );

      final totalAmount = ((invMap['totalAmount'] ?? invMap['total_amount'] ?? 0) as num).toDouble();
      final totalCost = ((invMap['totalCost'] ?? invMap['total_cost'] ?? 0) as num).toDouble();
      final totalProfit = ((invMap['totalProfit'] ?? invMap['total_profit'] ?? (totalAmount - totalCost)) as num).toDouble();
      final discount = ((invMap['discount'] ?? 0) as num).toDouble();
      final paymentMode = (invMap['paymentMode'] ?? invMap['payment_mode'] ?? 'CASH').toString();
      final customerName = (invMap['customerName'] ?? invMap['customer_name'] ?? 'Cash Customer').toString();
      final customerPhone = (invMap['customerPhone'] ?? invMap['customer_phone'] ?? '').toString();

      if (existing.isNotEmpty) {
        final existingId = existing.first['id'] as int;
        final existingAmount = (existing.first['total_amount'] as num?)?.toDouble() ?? 0.0;
        final existingProfit = (existing.first['total_profit'] as num?)?.toDouble() ?? 0.0;
        final localItemRows = await db.query(
          'invoice_items',
          columns: ['id'],
          where: 'invoice_id = ?',
          whereArgs: [existingId],
        );
        final cloudItems = invMap['items'];
        final cloudCount = cloudItems is List
            ? cloudItems.length
            : (invMap['itemCount'] is num ? (invMap['itemCount'] as num).toInt() : -1);
        final sameMoney = (existingAmount - totalAmount).abs() < 0.01 &&
            (existingProfit - totalProfit).abs() < 0.01;
        final sameCount = cloudCount < 0 || cloudCount == localItemRows.length;
        if (sameMoney && sameCount) {
          continue;
        }
        if (cloudItems is! List || cloudItems.isEmpty) {
          continue;
        }
        // Bill was edited on another phone. Update this copy in place.
        await _replaceExistingInvoice(
          db: db,
          invoiceId: existingId,
          invoiceNumber: invNum,
          customerName: customerName,
          customerPhone: customerPhone,
          totalAmount: totalAmount,
          totalCost: totalCost,
          totalProfit: totalProfit,
          discount: discount,
          paymentMode: paymentMode,
          createdAt: (existing.first['created_at'] ?? createdAt).toString(),
          items: cloudItems,
        );
        continue;
      }

      final invoiceId = await db.insert('invoices', {
        'invoice_number': insertInvNum,
        'customer_name': customerName,
        'customer_phone': customerPhone,
        'total_amount': totalAmount,
        'total_cost': totalCost,
        'total_profit': totalProfit,
        'discount': discount,
        'payment_mode': paymentMode,
        'created_at': createdAt,
      });

      // Insert line items if present
      if (invMap['items'] is List) {
        final itemsList = invMap['items'] as List;
        for (final itemRaw in itemsList) {
          if (itemRaw is Map<String, dynamic>) {
            final barcode = (itemRaw['barcode'] ?? '').toString();
            final name = (itemRaw['productName'] ?? itemRaw['product_name'] ?? 'Item').toString();
            final qty = ((itemRaw['quantity'] ?? 1) as num).toDouble();
            final sellingPrice = ((itemRaw['sellingPrice'] ?? itemRaw['selling_price'] ?? 0) as num).toDouble();
            final mrpPrice = ((itemRaw['mrpPrice'] ?? itemRaw['mrp_price'] ?? sellingPrice) as num).toDouble();
            final costPrice = ((itemRaw['costPrice'] ?? itemRaw['cost_price'] ?? 0) as num).toDouble();
            final unit = (itemRaw['unit'] ?? 'Packet').toString();

            await db.insert('invoice_items', {
              'invoice_id': invoiceId,
              'product_id': 0,
              'product_name': name,
              'barcode': barcode,
              'quantity': qty,
              'unit': unit,
              'cost_price': costPrice,
              'selling_price': sellingPrice,
              'mrp_price': mrpPrice > 0 ? mrpPrice : sellingPrice,
            });

            // Also deduct stock locally for this product if barcode exists
            if (barcode.isNotEmpty) {
              await db.rawUpdate('''
                UPDATE products 
                SET stock_quantity = stock_quantity - ? 
                WHERE barcode = ?
              ''', [qty, barcode]);
            }
          }
        }
      }

      // If Payment is Udhar / Credit, add to Khata locally if not already present
      if (paymentMode.toUpperCase() == 'UDHAR' || paymentMode.toUpperCase() == 'CREDIT') {
        final existingKhata = await db.query(
          'khata_entries',
          where: 'note = ?',
          whereArgs: ['Bill #$invNum'],
          limit: 1,
        );
        if (existingKhata.isEmpty) {
          await db.insert('khata_entries', {
            'customer_name': customerName,
            'customer_phone': customerPhone,
            'amount': totalAmount,
            'type': 'GIVE',
            'note': 'Bill #$invNum',
            'date': createdAt,
          });
        }
      }

      importedCount++;
    }
    return importedCount;
  }

  /// Old cloud sync saved the same bill twice as `INV-...-CTR`.
  /// Drop that shadow copy and put its stock back, once.
  Future<void> _removeShadowDuplicateInvoices(Database db) async {
    final dupes = await db.query(
      'invoices',
      where: "invoice_number LIKE '%-CTR'",
    );
    for (final dupe in dupes) {
      final dupeNumber = (dupe['invoice_number'] as String?) ?? '';
      if (!dupeNumber.endsWith('-CTR')) continue;
      final baseNumber = dupeNumber.substring(0, dupeNumber.length - 4);
      final baseRows = await db.query(
        'invoices',
        where: 'invoice_number = ?',
        whereArgs: [baseNumber],
        limit: 1,
      );
      if (baseRows.isEmpty) continue;

      final dupeAmount = (dupe['total_amount'] as num?)?.toDouble() ?? 0.0;
      final baseAmount = (baseRows.first['total_amount'] as num?)?.toDouble() ?? -1.0;
      if ((dupeAmount - baseAmount).abs() > 0.01) continue;

      final dupeAt = DateTime.tryParse((dupe['created_at'] ?? '').toString());
      final baseAt = DateTime.tryParse((baseRows.first['created_at'] ?? '').toString());
      if (dupeAt != null && baseAt != null && dupeAt.difference(baseAt).inSeconds.abs() > 15) {
        continue;
      }

      final dupeId = dupe['id'] as int;
      await db.transaction((txn) async {
        final items = await txn.query(
          'invoice_items',
          where: 'invoice_id = ?',
          whereArgs: [dupeId],
        );
        for (final row in items) {
          await _adjustStockTxn(
            txn,
            productId: (row['product_id'] as num?)?.toInt() ?? 0,
            barcode: (row['barcode'] as String?) ?? '',
            delta: (row['quantity'] as num?)?.toDouble() ?? 0,
          );
        }
        await txn.delete('invoice_items', where: 'invoice_id = ?', whereArgs: [dupeId]);
        await txn.delete('invoices', where: 'id = ?', whereArgs: [dupeId]);
        await txn.delete('khata_entries', where: 'note = ?', whereArgs: ['Bill #$dupeNumber']);
      });
    }
  }

  Future<void> _adjustStockTxn(
    Transaction txn, {
    required int productId,
    required String barcode,
    required double delta,
  }) async {
    if (delta == 0) return;
    var changed = 0;
    if (productId > 0) {
      changed = await txn.rawUpdate(
        'UPDATE products SET stock_quantity = stock_quantity + ? WHERE id = ?',
        [delta, productId],
      );
    }
    if (changed == 0 && barcode.isNotEmpty) {
      await txn.rawUpdate(
        'UPDATE products SET stock_quantity = stock_quantity + ? WHERE barcode = ?',
        [delta, barcode],
      );
    }
  }

  Future<void> _syncKhataForBill(
    Transaction txn, {
    required String invoiceNumber,
    required String customerName,
    required String customerPhone,
    required double totalAmount,
    required String paymentMode,
    required String date,
    required bool wasCredit,
  }) async {
    final isCredit = paymentMode.toUpperCase() == 'UDHAR' || paymentMode.toUpperCase() == 'CREDIT';
    final note = 'Bill #$invoiceNumber';
    if (!isCredit) {
      if (wasCredit) {
        await txn.delete('khata_entries', where: 'note = ?', whereArgs: [note]);
      }
      return;
    }
    final existing = await txn.query(
      'khata_entries',
      where: 'note = ?',
      whereArgs: [note],
      limit: 1,
    );
    if (existing.isEmpty) {
      await txn.insert('khata_entries', {
        'customer_name': customerName.isEmpty ? 'Credit Customer' : customerName,
        'customer_phone': customerPhone,
        'amount': totalAmount,
        'type': 'GIVE',
        'note': note,
        'date': date,
      });
    } else {
      await txn.update(
        'khata_entries',
        {
          'customer_name': customerName.isEmpty ? 'Credit Customer' : customerName,
          'customer_phone': customerPhone,
          'amount': totalAmount,
        },
        where: 'id = ?',
        whereArgs: [existing.first['id']],
      );
    }
  }

  Future<void> _replaceExistingInvoice({
    required Database db,
    required int invoiceId,
    required String invoiceNumber,
    required String customerName,
    required String customerPhone,
    required double totalAmount,
    required double totalCost,
    required double totalProfit,
    required double discount,
    required String paymentMode,
    required String createdAt,
    required List<dynamic> items,
  }) async {
    await db.transaction((txn) async {
      final oldInv = await txn.query('invoices', where: 'id = ?', whereArgs: [invoiceId], limit: 1);
      final oldMode = oldInv.isEmpty ? '' : (oldInv.first['payment_mode'] as String? ?? '');
      final wasCredit = oldMode.toUpperCase() == 'UDHAR' || oldMode.toUpperCase() == 'CREDIT';

      final oldItems = await txn.query('invoice_items', where: 'invoice_id = ?', whereArgs: [invoiceId]);
      for (final row in oldItems) {
        await _adjustStockTxn(
          txn,
          productId: (row['product_id'] as num?)?.toInt() ?? 0,
          barcode: (row['barcode'] as String?) ?? '',
          delta: (row['quantity'] as num?)?.toDouble() ?? 0,
        );
      }
      await txn.delete('invoice_items', where: 'invoice_id = ?', whereArgs: [invoiceId]);

      await txn.update(
        'invoices',
        {
          'customer_name': customerName,
          'customer_phone': customerPhone,
          'total_amount': totalAmount,
          'total_cost': totalCost,
          'total_profit': totalProfit,
          'discount': discount,
          'payment_mode': paymentMode,
        },
        where: 'id = ?',
        whereArgs: [invoiceId],
      );

      for (final itemRaw in items) {
        if (itemRaw is! Map) continue;
        final barcode = (itemRaw['barcode'] ?? '').toString();
        final name = (itemRaw['productName'] ?? itemRaw['product_name'] ?? 'Item').toString();
        final qty = ((itemRaw['quantity'] ?? 1) as num).toDouble();
        final sellingPrice = ((itemRaw['sellingPrice'] ?? itemRaw['selling_price'] ?? 0) as num).toDouble();
        final mrpPrice = ((itemRaw['mrpPrice'] ?? itemRaw['mrp_price'] ?? sellingPrice) as num).toDouble();
        final costPrice = ((itemRaw['costPrice'] ?? itemRaw['cost_price'] ?? 0) as num).toDouble();
        final unit = (itemRaw['unit'] ?? 'Packet').toString();
        final productId = (itemRaw['productId'] ?? itemRaw['product_id'] ?? 0) as num;
        await txn.insert('invoice_items', {
          'invoice_id': invoiceId,
          'product_id': productId.toInt(),
          'product_name': name,
          'barcode': barcode,
          'quantity': qty,
          'unit': unit,
          'cost_price': costPrice,
          'selling_price': sellingPrice,
          'mrp_price': mrpPrice > 0 ? mrpPrice : sellingPrice,
        });
        await _adjustStockTxn(
          txn,
          productId: productId.toInt(),
          barcode: barcode,
          delta: -qty,
        );
      }

      await _syncKhataForBill(
        txn,
        invoiceNumber: invoiceNumber,
        customerName: customerName,
        customerPhone: customerPhone,
        totalAmount: totalAmount,
        paymentMode: paymentMode,
        date: createdAt,
        wasCredit: wasCredit,
      );
    });
  }

  /// Edit a saved bill. Removed quantity is added back to inventory.
  /// Returns false when the bill no longer exists.
  Future<bool> updateSavedInvoice({
    required int invoiceId,
    required List<InvoiceItem> items,
  }) async {
    final db = await database;
    if (items.isEmpty) return false;

    final totalAmount = items.fold<double>(0, (sum, item) => sum + item.subtotal);
    final totalCost = items.fold<double>(0, (sum, item) => sum + item.totalCost);

    return db.transaction<bool>((txn) async {
      final oldInvRows = await txn.query('invoices', where: 'id = ?', whereArgs: [invoiceId], limit: 1);
      if (oldInvRows.isEmpty) return false;
      final oldInv = oldInvRows.first;
      final oldMode = (oldInv['payment_mode'] as String?) ?? 'CASH';
      final wasCredit = oldMode.toUpperCase() == 'UDHAR' || oldMode.toUpperCase() == 'CREDIT';
      final invoiceNumber = (oldInv['invoice_number'] as String?) ?? '';
      final createdAt = (oldInv['created_at'] as String?) ?? DateTime.now().toIso8601String();

      final oldItems = await txn.query('invoice_items', where: 'invoice_id = ?', whereArgs: [invoiceId]);
      for (final row in oldItems) {
        await _adjustStockTxn(
          txn,
          productId: (row['product_id'] as num?)?.toInt() ?? 0,
          barcode: (row['barcode'] as String?) ?? '',
          delta: (row['quantity'] as num?)?.toDouble() ?? 0,
        );
      }
      await txn.delete('invoice_items', where: 'invoice_id = ?', whereArgs: [invoiceId]);

      for (final item in items) {
        final itemMap = item.toMap();
        itemMap.remove('id');
        itemMap['invoice_id'] = invoiceId;
        await txn.insert('invoice_items', itemMap);
        await _adjustStockTxn(
          txn,
          productId: item.productId,
          barcode: item.barcode,
          delta: -item.quantity,
        );
      }

      await txn.update(
        'invoices',
        {
          'total_amount': totalAmount,
          'total_cost': totalCost,
          'total_profit': totalAmount - totalCost,
        },
        where: 'id = ?',
        whereArgs: [invoiceId],
      );

      await _syncKhataForBill(
        txn,
        invoiceNumber: invoiceNumber,
        customerName: (oldInv['customer_name'] as String?) ?? 'Cash Customer',
        customerPhone: (oldInv['customer_phone'] as String?) ?? '',
        totalAmount: totalAmount,
        paymentMode: oldMode,
        date: createdAt,
        wasCredit: wasCredit,
      );
      return true;
    });
  }

  /// Cancel a saved bill and put every sold unit back into inventory.
  Future<bool> deleteSavedInvoice(int invoiceId) async {
    final db = await database;
    return db.transaction<bool>((txn) async {
      final oldInvRows = await txn.query('invoices', where: 'id = ?', whereArgs: [invoiceId], limit: 1);
      if (oldInvRows.isEmpty) return false;
      final invoiceNumber = (oldInvRows.first['invoice_number'] as String?) ?? '';
      final oldItems = await txn.query('invoice_items', where: 'invoice_id = ?', whereArgs: [invoiceId]);
      for (final row in oldItems) {
        await _adjustStockTxn(
          txn,
          productId: (row['product_id'] as num?)?.toInt() ?? 0,
          barcode: (row['barcode'] as String?) ?? '',
          delta: (row['quantity'] as num?)?.toDouble() ?? 0,
        );
      }
      await txn.delete('invoice_items', where: 'invoice_id = ?', whereArgs: [invoiceId]);
      await txn.delete('invoices', where: 'id = ?', whereArgs: [invoiceId]);
      if (invoiceNumber.isNotEmpty) {
        await txn.delete('khata_entries', where: 'note = ?', whereArgs: ['Bill #$invoiceNumber']);
      }
      return true;
    });
  }

  Future<Invoice?> getInvoiceById(int invoiceId) async {
    final db = await database;
    final rows = await db.query('invoices', where: 'id = ?', whereArgs: [invoiceId], limit: 1);
    if (rows.isEmpty) return null;
    final items = await getInvoiceItems(invoiceId);
    return Invoice.fromMap(rows.first, items: items);
  }

  Future<List<Invoice>> getAllInvoices({int limit = 50}) async {
    final db = await database;
    final result = await db.query(
      'invoices',
      orderBy: 'created_at DESC',
      limit: limit,
    );
    return result.map((e) => Invoice.fromMap(e)).toList();
  }

  Future<List<InvoiceItem>> getInvoiceItems(int invoiceId) async {
    final db = await database;
    final result = await db.rawQuery('''
      SELECT
        it.*,
        COALESCE(NULLIF(it.mrp_price, 0), p.selling_price, it.selling_price) AS resolved_mrp
      FROM invoice_items it
      LEFT JOIN products p ON (it.product_id > 0 AND it.product_id = p.id)
        OR (it.barcode != '' AND it.barcode = p.barcode)
      WHERE it.invoice_id = ?
    ''', [invoiceId]);
    return result.map((e) {
      final m = Map<String, dynamic>.from(e);
      if ((m['mrp_price'] as num?)?.toDouble() == null || ((m['mrp_price'] as num?)?.toDouble() ?? 0) <= 0) {
        m['mrp_price'] = m['resolved_mrp'];
      }
      return InvoiceItem.fromMap(m);
    }).toList();
  }

  // ==================== DASHBOARD & PROFIT/LOSS ====================

  Future<Map<String, dynamic>> getTodayStats() async {
    final db = await database;
    final today = DateTime.now().toIso8601String().substring(0, 10); // YYYY-MM-DD

    final result = await db.rawQuery('''
      SELECT 
        COUNT(id) as bill_count,
        COALESCE(SUM(total_amount), 0.0) as total_sales,
        COALESCE(SUM(total_cost), 0.0) as total_cost,
        COALESCE(SUM(total_profit), 0.0) as total_profit
      FROM invoices
      WHERE substr(created_at, 1, 10) = ?
    ''', [today]);

    if (result.isNotEmpty) {
      return {
        'billCount': result.first['bill_count'] as int? ?? 0,
        'sales': (result.first['total_sales'] as num?)?.toDouble() ?? 0.0,
        'cost': (result.first['total_cost'] as num?)?.toDouble() ?? 0.0,
        'profit': (result.first['total_profit'] as num?)?.toDouble() ?? 0.0,
      };
    }
    return {'billCount': 0, 'sales': 0.0, 'cost': 0.0, 'profit': 0.0};
  }

  Future<Map<String, dynamic>> getMonthStats() async {
    final db = await database;
    final thisMonth = DateTime.now().toIso8601String().substring(0, 7); // YYYY-MM

    final result = await db.rawQuery('''
      SELECT 
        COUNT(id) as bill_count,
        COALESCE(SUM(total_amount), 0.0) as total_sales,
        COALESCE(SUM(total_cost), 0.0) as total_cost,
        COALESCE(SUM(total_profit), 0.0) as total_profit
      FROM invoices
      WHERE substr(created_at, 1, 7) = ?
    ''', [thisMonth]);

    if (result.isNotEmpty) {
      return {
        'billCount': result.first['bill_count'] as int? ?? 0,
        'sales': (result.first['total_sales'] as num?)?.toDouble() ?? 0.0,
        'cost': (result.first['total_cost'] as num?)?.toDouble() ?? 0.0,
        'profit': (result.first['total_profit'] as num?)?.toDouble() ?? 0.0,
      };
    }
    return {'billCount': 0, 'sales': 0.0, 'cost': 0.0, 'profit': 0.0};
  }

  Future<List<Map<String, dynamic>>> getTopSellingProducts({int limit = 5}) async {
    final db = await database;
    final result = await db.rawQuery('''
      SELECT 
        product_name,
        SUM(quantity) as total_qty,
        SUM(quantity * selling_price) as total_revenue,
        SUM((quantity * selling_price) - (quantity * cost_price)) as item_profit
      FROM invoice_items
      GROUP BY product_name
      ORDER BY total_qty DESC
      LIMIT ?
    ''', [limit]);
    return result;
  }

  /// Get financial stats for any period (today, yesterday, this week, this month, or custom)
  Future<Map<String, dynamic>> getPeriodStats({String? startDate, String? endDate}) async {
    final db = await database;
    String whereClause = '';
    List<dynamic> args = [];
    if (startDate != null && endDate != null) {
      whereClause = 'WHERE substr(created_at, 1, 10) >= ? AND substr(created_at, 1, 10) <= ?';
      args = [startDate, endDate];
    } else if (startDate != null) {
      whereClause = 'WHERE substr(created_at, 1, 10) = ?';
      args = [startDate];
    }

    final result = await db.rawQuery('''
      SELECT 
        COUNT(id) as bill_count,
        COALESCE(SUM(total_amount), 0.0) as total_sales,
        COALESCE(SUM(total_cost), 0.0) as total_cost,
        COALESCE(SUM(total_profit), 0.0) as total_profit
      FROM invoices
      $whereClause
    ''', args);

    if (result.isNotEmpty) {
      return {
        'billCount': result.first['bill_count'] as int? ?? 0,
        'sales': (result.first['total_sales'] as num?)?.toDouble() ?? 0.0,
        'cost': (result.first['total_cost'] as num?)?.toDouble() ?? 0.0,
        'profit': (result.first['total_profit'] as num?)?.toDouble() ?? 0.0,
      };
    }
    return {'billCount': 0, 'sales': 0.0, 'cost': 0.0, 'profit': 0.0};
  }

  /// Top selling products for a specific time period
  Future<List<Map<String, dynamic>>> getPeriodTopProducts({String? startDate, String? endDate, int limit = 10}) async {
    final db = await database;
    String whereClause = '';
    List<dynamic> args = [];
    if (startDate != null && endDate != null) {
      whereClause = 'WHERE substr(inv.created_at, 1, 10) >= ? AND substr(inv.created_at, 1, 10) <= ?';
      args = [startDate, endDate];
    } else if (startDate != null) {
      whereClause = 'WHERE substr(inv.created_at, 1, 10) = ?';
      args = [startDate];
    }
    args.add(limit);

    final result = await db.rawQuery('''
      SELECT 
        it.product_name,
        it.barcode,
        SUM(it.quantity) as total_qty,
        SUM(it.quantity * it.selling_price) as total_revenue,
        SUM(it.quantity * it.cost_price) as total_cost,
        SUM((it.quantity * it.selling_price) - (it.quantity * it.cost_price)) as item_profit
      FROM invoice_items it
      INNER JOIN invoices inv ON it.invoice_id = inv.id
      $whereClause
      GROUP BY it.product_name
      ORDER BY total_qty DESC
      LIMIT ?
    ''', args);
    return result;
  }

  /// Complete item-wise sales breakdown for a specific period ("Kya kya bika hai")
  Future<List<Map<String, dynamic>>> getItemWiseSales({String? startDate, String? endDate}) async {
    final db = await database;
    String whereClause = '';
    List<dynamic> args = [];
    if (startDate != null && endDate != null) {
      whereClause = 'WHERE substr(inv.created_at, 1, 10) >= ? AND substr(inv.created_at, 1, 10) <= ?';
      args = [startDate, endDate];
    } else if (startDate != null) {
      whereClause = 'WHERE substr(inv.created_at, 1, 10) = ?';
      args = [startDate];
    }

    final result = await db.rawQuery('''
      SELECT 
        it.product_name,
        it.barcode,
        it.unit,
        AVG(it.cost_price) as avg_cost,
        AVG(it.selling_price) as avg_price,
        SUM(it.quantity) as total_qty,
        SUM(it.quantity * it.selling_price) as total_revenue,
        SUM(it.quantity * it.cost_price) as total_cost,
        SUM((it.quantity * it.selling_price) - (it.quantity * it.cost_price)) as item_profit
      FROM invoice_items it
      INNER JOIN invoices inv ON it.invoice_id = inv.id
      $whereClause
      GROUP BY it.product_name
      ORDER BY item_profit DESC, total_qty DESC
    ''', args);
    return result;
  }

  /// Invoices for a specific time period
  Future<List<Invoice>> getPeriodInvoices({String? startDate, String? endDate}) async {
    final db = await database;
    String whereClause = '';
    List<dynamic> args = [];
    if (startDate != null && endDate != null) {
      whereClause = 'WHERE substr(created_at, 1, 10) >= ? AND substr(created_at, 1, 10) <= ?';
      args = [startDate, endDate];
    } else if (startDate != null) {
      whereClause = 'WHERE substr(created_at, 1, 10) = ?';
      args = [startDate];
    }

    final result = await db.rawQuery('''
      SELECT * FROM invoices
      $whereClause
      ORDER BY id DESC
    ''', args);
    return result.map((e) => Invoice.fromMap(e)).toList();
  }

  // ==================== KHATA METHODS ====================

  Future<int> insertKhataEntry(KhataEntry entry) async {
    final db = await database;
    return await db.insert('khata_entries', entry.toMap());
  }

  Future<List<KhataEntry>> getAllKhataEntries() async {
    final db = await database;
    final result = await db.query('khata_entries', orderBy: 'date DESC');
    return result.map((e) => KhataEntry.fromMap(e)).toList();
  }

  Future<double> getTotalUdharGiven() async {
    final db = await database;
    final result = await db.rawQuery('''
      SELECT 
        COALESCE(SUM(CASE WHEN type = 'GIVE' THEN amount ELSE -amount END), 0.0) as balance
      FROM khata_entries
    ''');
    return (result.first['balance'] as num?)?.toDouble() ?? 0.0;
  }

  /// Get distinct Khata customers with their calculated pending balance
  Future<List<KhataCustomerSummary>> getKhataCustomerSummaries({String query = ''}) async {
    final db = await database;
    String sql = '''
      SELECT 
        customer_name,
        COALESCE(customer_phone, '') as customer_phone,
        COALESCE(SUM(CASE WHEN type = 'GIVE' THEN amount ELSE 0 END), 0.0) as total_given,
        COALESCE(SUM(CASE WHEN type = 'GOT' THEN amount ELSE 0 END), 0.0) as total_received,
        COALESCE(SUM(CASE WHEN type = 'GIVE' THEN amount ELSE -amount END), 0.0) as balance,
        COUNT(id) as entry_count,
        MAX(date) as last_date
      FROM khata_entries
    ''';

    List<dynamic> args = [];
    final cleanQ = query.trim();
    if (cleanQ.isNotEmpty) {
      sql += ' WHERE customer_name LIKE ? OR customer_phone LIKE ?';
      args.addAll(['%$cleanQ%', '%$cleanQ%']);
    }

    sql += ' GROUP BY customer_name, customer_phone ORDER BY balance DESC, last_date DESC';

    final result = await db.rawQuery(sql, args);
    return result.map((row) => KhataCustomerSummary.fromMap(row)).toList();
  }

  /// Get all ledger transaction entries for a specific customer
  Future<List<KhataEntry>> getKhataEntriesForCustomer(String name, String phone) async {
    final db = await database;
    List<Map<String, dynamic>> result;
    if (phone.isNotEmpty) {
      result = await db.query(
        'khata_entries',
        where: 'customer_name = ? AND customer_phone = ?',
        whereArgs: [name, phone],
        orderBy: 'date DESC, id DESC',
      );
    } else {
      result = await db.query(
        'khata_entries',
        where: 'customer_name = ?',
        whereArgs: [name],
        orderBy: 'date DESC, id DESC',
      );
    }
    return result.map((e) => KhataEntry.fromMap(e)).toList();
  }

  /// Get current outstanding pending balance for a customer
  Future<double> getCustomerPendingBalance(String name, String phone) async {
    final db = await database;
    List<Map<String, dynamic>> result;
    if (phone.isNotEmpty) {
      result = await db.rawQuery('''
        SELECT 
          COALESCE(SUM(CASE WHEN type = 'GIVE' THEN amount ELSE -amount END), 0.0) as balance
        FROM khata_entries
        WHERE customer_name = ? AND customer_phone = ?
      ''', [name, phone]);
    } else {
      result = await db.rawQuery('''
        SELECT 
          COALESCE(SUM(CASE WHEN type = 'GIVE' THEN amount ELSE -amount END), 0.0) as balance
        FROM khata_entries
        WHERE customer_name = ?
      ''', [name]);
    }
    return (result.first['balance'] as num?)?.toDouble() ?? 0.0;
  }

  /// Record a payment received (Udhar Vasooli / Settlement)
  Future<int> recordKhataPayment({
    required String customerName,
    required String customerPhone,
    required double amount,
    String note = 'Payment Received',
  }) async {
    final entry = KhataEntry(
      customerName: customerName,
      customerPhone: customerPhone,
      amount: amount,
      type: 'GOT', // Payment received
      note: note,
      date: DateTime.now().toIso8601String(),
    );
    return await insertKhataEntry(entry);
  }

  // ==================== SETTINGS METHODS ====================

  Future<String> getSetting(String key, {String defaultValue = ''}) async {
    final db = await database;
    final result = await db.query('settings', where: 'key = ?', whereArgs: [key], limit: 1);
    if (result.isNotEmpty) {
      return result.first['value'] as String;
    }
    return defaultValue;
  }

  Future<void> setSetting(String key, String value) async {
    final db = await database;
    await db.insert(
      'settings',
      {'key': key, 'value': value},
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  // ==================== BACKUP & RESTORE ====================

  Future<String> exportToJson() async {
    final db = await database;
    await _ensurePartyTable(db);
    await _ensurePurchaseTables(db);

    final products = await db.query('products');
    final invoices = await db.query('invoices');
    final invoiceItems = await db.query('invoice_items');
    final khata = await db.query('khata_entries');
    final settings = await db.query('settings');
    final parties = await db.query('parties');
    final purchases = await db.query('purchases');
    final purchaseItems = await db.query('purchase_items');
    List<Map<String, dynamic>> staff = [];
    try {
      staff = await db.query('staff_users');
    } catch (_) {}

    final storeName = await getSetting('store_name', defaultValue: 'Shri Kirana Store');

    final data = {
      'version': 3,
      'app': 'Kirana Store POS',
      'store_name': storeName,
      'exported_at': DateTime.now().toIso8601String(),
      'products': products,
      'invoices': invoices,
      'invoice_items': invoiceItems,
      'khata_entries': khata,
      'settings': settings,
      'parties': parties,
      'purchases': purchases,
      'purchase_items': purchaseItems,
      'staff_users': staff,
    };

    return jsonEncode(data);
  }

  Future<BackupRestoreResult> restoreDatabaseFromJson(String jsonString) async {
    try {
      final decoded = jsonDecode(jsonString);
      if (decoded is! Map<String, dynamic>) {
        return BackupRestoreResult(
          success: false,
          message: 'Invalid backup file format.',
        );
      }
      final data = decoded;
      final db = await database;
      await _ensurePartyTable(db);
      await _ensurePurchaseTables(db);

      int prodCount = 0;
      int invCount = 0;
      int khataCount = 0;
      int partyCount = 0;
      int purchaseCount = 0;

      await db.transaction((txn) async {
        // Clear old business tables
        await txn.delete('invoice_items');
        await txn.delete('invoices');
        await txn.delete('khata_entries');
        await txn.delete('products');
        await txn.delete('settings');
        try {
          await txn.delete('purchase_items');
          await txn.delete('purchases');
          await txn.delete('parties');
          await txn.delete('staff_users');
        } catch (_) {}

        // Restore products
        if (data['products'] != null && data['products'] is List) {
          for (final row in data['products']) {
            await txn.insert('products', Map<String, dynamic>.from(row));
            prodCount++;
          }
        }

        // Restore invoices
        if (data['invoices'] != null && data['invoices'] is List) {
          for (final row in data['invoices']) {
            await txn.insert('invoices', Map<String, dynamic>.from(row));
            invCount++;
          }
        }

        // Restore invoice items
        if (data['invoice_items'] != null && data['invoice_items'] is List) {
          for (final row in data['invoice_items']) {
            await txn.insert('invoice_items', Map<String, dynamic>.from(row));
          }
        }

        // Restore khata
        if (data['khata_entries'] != null && data['khata_entries'] is List) {
          for (final row in data['khata_entries']) {
            await txn.insert('khata_entries', Map<String, dynamic>.from(row));
            khataCount++;
          }
        }

        // Restore parties
        if (data['parties'] != null && data['parties'] is List) {
          for (final row in data['parties']) {
            await txn.insert('parties', Map<String, dynamic>.from(row), conflictAlgorithm: ConflictAlgorithm.ignore);
            partyCount++;
          }
        }

        // Restore purchases
        if (data['purchases'] != null && data['purchases'] is List) {
          for (final row in data['purchases']) {
            await txn.insert('purchases', Map<String, dynamic>.from(row), conflictAlgorithm: ConflictAlgorithm.replace);
            purchaseCount++;
          }
        }

        // Restore purchase items
        if (data['purchase_items'] != null && data['purchase_items'] is List) {
          for (final row in data['purchase_items']) {
            await txn.insert('purchase_items', Map<String, dynamic>.from(row), conflictAlgorithm: ConflictAlgorithm.replace);
          }
        }

        // Restore staff users
        if (data['staff_users'] != null && data['staff_users'] is List) {
          for (final row in data['staff_users']) {
            try {
              await txn.insert('staff_users', Map<String, dynamic>.from(row), conflictAlgorithm: ConflictAlgorithm.replace);
            } catch (_) {}
          }
        }

        // Restore settings (CRITICAL FIX: Do NOT restore expired trial dates from old backup!)
        bool wasTrialActivated = false;
        if (data['settings'] != null && data['settings'] is List) {
          for (final row in data['settings']) {
            final key = row['key']?.toString() ?? '';
            final val = row['value']?.toString() ?? '';

            if (key == 'trial_activated' && val.toLowerCase() == 'true') {
              wasTrialActivated = true;
            }

            // Exclude trial timestamps from overwriting the fresh app trial
            if (key.startsWith('trial_')) {
              continue;
            }

            await txn.insert('settings', Map<String, dynamic>.from(row), conflictAlgorithm: ConflictAlgorithm.replace);
          }
        }

        if (wasTrialActivated) {
          // If the previous backup had paid/unlocked license, keep it activated
          await txn.insert('settings', {
            'key': 'trial_activated',
            'value': 'true',
          }, conflictAlgorithm: ConflictAlgorithm.replace);
        } else {
          // Fresh 7-day trial timer for restored data on demo version!
          final now = DateTime.now();
          final expiry = now.add(const Duration(days: 7));
          await txn.insert('settings', {
            'key': 'trial_first_launch',
            'value': now.toIso8601String(),
          }, conflictAlgorithm: ConflictAlgorithm.replace);
          await txn.insert('settings', {
            'key': 'trial_expiry_date',
            'value': expiry.toIso8601String(),
          }, conflictAlgorithm: ConflictAlgorithm.replace);
          await txn.insert('settings', {
            'key': 'trial_last_active',
            'value': now.toIso8601String(),
          }, conflictAlgorithm: ConflictAlgorithm.replace);
          await txn.insert('settings', {
            'key': 'trial_activated',
            'value': 'false',
          }, conflictAlgorithm: ConflictAlgorithm.replace);
        }
      });

      return BackupRestoreResult(
        success: true,
        productsCount: prodCount,
        invoicesCount: invCount,
        khataCount: khataCount,
        partiesCount: partyCount,
        purchasesCount: purchaseCount,
        message: '✓ Successfully restored $prodCount products, $invCount invoices, $khataCount khata entries, and $partyCount parties!',
      );
    } catch (e) {
      return BackupRestoreResult(
        success: false,
        message: 'Failed to restore database: $e',
      );
    }
  }

  Future<bool> restoreFromJson(String jsonString) async {
    final result = await restoreDatabaseFromJson(jsonString);
    return result.success;
  }

  // ==================== PURCHASE INWARD METHODS ====================

  Future<void> _ensurePartyTable(Database db) async {
    await db.execute('''
      CREATE TABLE IF NOT EXISTS parties (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        phone TEXT DEFAULT '',
        created_at TEXT NOT NULL
      )
    ''');
  }

  Future<int> insertParty(String name, {String phone = ''}) async {
    final cleanName = name.trim();
    if (cleanName.isEmpty) return 0;
    final db = await database;
    await _ensurePartyTable(db);
    try {
      return await db.insert(
        'parties',
        {
          'name': cleanName,
          'phone': phone.trim(),
          'created_at': DateTime.now().toIso8601String(),
        },
        conflictAlgorithm: ConflictAlgorithm.ignore,
      );
    } catch (_) {
      return 0;
    }
  }

  Future<List<String>> getAllPartyNames() async {
    final db = await database;
    await _ensurePartyTable(db);
    await _ensurePurchaseTables(db);

    final List<String> partyNames = [];

    // 1. From parties table
    final partyRows = await db.query('parties', columns: ['name'], orderBy: 'name ASC');
    for (final r in partyRows) {
      final n = (r['name'] as String?)?.trim();
      if (n != null && n.isNotEmpty && !partyNames.contains(n)) {
        partyNames.add(n);
      }
    }

    // 2. From purchases table
    final purchaseRows = await db.rawQuery('SELECT DISTINCT party_name FROM purchases WHERE party_name IS NOT NULL AND party_name != ""');
    for (final r in purchaseRows) {
      final n = (r['party_name'] as String?)?.trim();
      if (n != null && n.isNotEmpty && !partyNames.contains(n)) {
        partyNames.add(n);
      }
    }

    // 3. Fallback default wholesale parties if list is empty
    if (partyNames.isEmpty) {
      final defaults = [
        'Shree Ganesh FMCG Wholesalers',
        'Balaji Food & Provision Distributors',
        'Kalka Provision Agency',
        'Mahaveer Grain & Oil Suppliers',
      ];
      for (final d in defaults) {
        await insertParty(d);
        partyNames.add(d);
      }
    }

    return partyNames;
  }

  Future<void> _ensurePurchaseTables(Database db) async {
    await db.execute('''
      CREATE TABLE IF NOT EXISTS purchases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        party_name TEXT NOT NULL,
        bill_number TEXT DEFAULT '',
        bill_date TEXT NOT NULL,
        total_amount REAL NOT NULL,
        total_items INTEGER NOT NULL,
        created_at TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE IF NOT EXISTS purchase_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        purchase_id INTEGER NOT NULL,
        product_id INTEGER,
        product_name TEXT NOT NULL,
        barcode TEXT DEFAULT '',
        quantity REAL NOT NULL,
        unit TEXT NOT NULL DEFAULT 'Packet',
        cost_price REAL NOT NULL,
        selling_price REAL NOT NULL,
        sks_price REAL DEFAULT 0.0,
        billing_rate_type TEXT DEFAULT 'SKS',
        FOREIGN KEY (purchase_id) REFERENCES purchases (id) ON DELETE CASCADE
      )
    ''');
  }

  Future<void> _ensureProductsPartyColumn(Database db) async {
    try {
      await db.execute('ALTER TABLE products ADD COLUMN party_name TEXT DEFAULT ""');
    } catch (_) {
      // Column already exists
    }
  }

  Future<void> _ensureProductsSksPriceColumn(Database db) async {
    try {
      await db.execute('ALTER TABLE products ADD COLUMN sks_price REAL DEFAULT 0.0');
    } catch (_) {
      // Column already exists
    }
    try {
      await db.execute("ALTER TABLE products ADD COLUMN billing_rate_type TEXT DEFAULT 'SKS'");
    } catch (_) {
      // Column already exists
    }
    try {
      await db.execute('ALTER TABLE purchase_items ADD COLUMN sks_price REAL DEFAULT 0.0');
    } catch (_) {
      // Column already exists
    }
    try {
      await db.execute("ALTER TABLE purchase_items ADD COLUMN billing_rate_type TEXT DEFAULT 'SKS'");
    } catch (_) {
      // Column already exists
    }
    try {
      await db.execute('ALTER TABLE invoice_items ADD COLUMN mrp_price REAL DEFAULT 0.0');
    } catch (_) {
      // Column already exists
    }

    // Auto-heal existing products: If sks_price is 0 or null, set it to selling_price
    try {
      await db.execute('UPDATE products SET sks_price = selling_price WHERE sks_price IS NULL OR sks_price <= 0.0');
      await db.execute("UPDATE products SET billing_rate_type = 'SKS' WHERE billing_rate_type IS NULL OR billing_rate_type = ''");
    } catch (_) {
      // Non-fatal
    }
  }

  Future<int> insertPurchaseBill(PurchaseBill bill) async {
    final db = await database;
    await _ensurePurchaseTables(db);
    await _ensureProductsPartyColumn(db);
    await _ensureProductsSksPriceColumn(db);

    return await db.transaction((txn) async {
      // 1. Insert Purchase Record
      final purchaseId = await txn.insert('purchases', bill.toMap());

      // 2. Process each item: update/insert product and save purchase item
      for (final item in bill.items) {
        int? productId;
        final cleanBarcode = item.barcode.trim().replaceAll(' ', '');

        if (cleanBarcode.isNotEmpty) {
          final existing = await txn.query(
            'products',
            where: 'barcode = ?',
            whereArgs: [cleanBarcode],
            limit: 1,
          );

          if (existing.isNotEmpty) {
            productId = existing.first['id'] as int;
            final currentStock = (existing.first['stock_quantity'] as num).toDouble();
            final updatedStock = currentStock + item.quantity;

            // Update product with new selling price set by shopkeeper, cost price from bill, added stock, and party name
            await txn.update(
              'products',
              {
                'name': item.productName,
                'cost_price': item.costPrice,
                'selling_price': item.sellingPrice,
                'sks_price': item.sksPrice,
                'billing_rate_type': item.billingRateType,
                'stock_quantity': updatedStock,
                'unit': item.unit,
                'category': item.category,
                'party_name': bill.partyName,
              },
              where: 'id = ?',
              whereArgs: [productId],
            );
          }
        }

        // If not found by barcode, also check by product name (e.g. from inbuilt catalog or earlier entry)
        if (productId == null && item.productName.trim().isNotEmpty) {
          final existingByName = await txn.query(
            'products',
            where: 'LOWER(name) = ?',
            whereArgs: [item.productName.trim().toLowerCase()],
            limit: 1,
          );

          if (existingByName.isNotEmpty) {
            productId = existingByName.first['id'] as int;
            final currentStock = (existingByName.first['stock_quantity'] as num).toDouble();
            final updatedStock = currentStock + item.quantity;

            await txn.update(
              'products',
              {
                if (cleanBarcode.isNotEmpty) 'barcode': cleanBarcode,
                'cost_price': item.costPrice,
                'selling_price': item.sellingPrice,
                'sks_price': item.sksPrice,
                'billing_rate_type': item.billingRateType,
                'stock_quantity': updatedStock,
                'unit': item.unit,
                'category': item.category,
                'party_name': bill.partyName,
              },
              where: 'id = ?',
              whereArgs: [productId],
            );
          }
        }

        if (productId == null) {
          // Insert new product
          final newProduct = Product(
            name: item.productName,
            barcode: cleanBarcode.isNotEmpty ? cleanBarcode : 'PUR${DateTime.now().millisecondsSinceEpoch}',
            costPrice: item.costPrice,
            sellingPrice: item.sellingPrice,
            sksPrice: item.sksPrice,
            billingRateType: item.billingRateType,
            stockQuantity: item.quantity,
            unit: item.unit,
            category: item.category,
            partyName: bill.partyName,
          );

          productId = await txn.insert(
            'products',
            newProduct.toMap(),
            conflictAlgorithm: ConflictAlgorithm.replace,
          );
        }

        // Insert purchase item record
        final itemMap = item.toMap();
        itemMap['purchase_id'] = purchaseId;
        itemMap['product_id'] = productId;
        await txn.insert('purchase_items', itemMap);
      }

      return purchaseId;
    });
  }

  Future<List<PurchaseBill>> getAllPurchaseBills() async {
    final db = await database;
    await _ensurePurchaseTables(db);
    final result = await db.query('purchases', orderBy: 'created_at DESC');
    return result.map((e) => PurchaseBill.fromMap(e)).toList();
  }

  Future<List<PurchaseBillItem>> getPurchaseBillItems(int purchaseId) async {
    final db = await database;
    await _ensurePurchaseTables(db);
    final result = await db.query(
      'purchase_items',
      where: 'purchase_id = ?',
      whereArgs: [purchaseId],
    );
    return result.map((e) => PurchaseBillItem.fromMap(e)).toList();
  }

  Future<PurchaseBill?> getPurchaseBillWithItems(int purchaseId) async {
    final db = await database;
    await _ensurePurchaseTables(db);
    final billRows = await db.query('purchases', where: 'id = ?', whereArgs: [purchaseId], limit: 1);
    if (billRows.isEmpty) return null;
    final items = await getPurchaseBillItems(purchaseId);
    return PurchaseBill.fromMap(billRows.first, items: items);
  }

  Future<void> updatePurchaseBill(PurchaseBill bill) async {
    if (bill.id == null) return;
    final db = await database;
    await _ensurePurchaseTables(db);
    await _ensureProductsPartyColumn(db);
    await _ensureProductsSksPriceColumn(db);

    await db.transaction((txn) async {
      // 1. Fetch old purchase items to roll back their stock
      final oldItemRows = await txn.query(
        'purchase_items',
        where: 'purchase_id = ?',
        whereArgs: [bill.id],
      );

      for (final r in oldItemRows) {
        final prodId = r['product_id'] as int?;
        final oldQty = (r['quantity'] as num).toDouble();
        if (prodId != null) {
          final prodRows = await txn.query('products', where: 'id = ?', whereArgs: [prodId], limit: 1);
          if (prodRows.isNotEmpty) {
            final curStock = (prodRows.first['stock_quantity'] as num).toDouble();
            final revertedStock = (curStock - oldQty).clamp(0.0, double.infinity);
            await txn.update(
              'products',
              {'stock_quantity': revertedStock},
              where: 'id = ?',
              whereArgs: [prodId],
            );
          }
        }
      }

      // 2. Delete existing purchase items for this bill
      await txn.delete(
        'purchase_items',
        where: 'purchase_id = ?',
        whereArgs: [bill.id],
      );

      // 3. Update purchases record
      await txn.update(
        'purchases',
        bill.toMap(),
        where: 'id = ?',
        whereArgs: [bill.id],
      );

      // 4. Process each new/updated item: update/insert product and add new stock
      for (final item in bill.items) {
        int? productId;
        final cleanBarcode = item.barcode.trim().replaceAll(' ', '');

        if (cleanBarcode.isNotEmpty) {
          final existing = await txn.query(
            'products',
            where: 'barcode = ?',
            whereArgs: [cleanBarcode],
            limit: 1,
          );

          if (existing.isNotEmpty) {
            productId = existing.first['id'] as int;
            final currentStock = (existing.first['stock_quantity'] as num).toDouble();
            final updatedStock = currentStock + item.quantity;

            await txn.update(
              'products',
              {
                'name': item.productName,
                'cost_price': item.costPrice,
                'selling_price': item.sellingPrice,
                'sks_price': item.sksPrice,
                'billing_rate_type': item.billingRateType,
                'stock_quantity': updatedStock,
                'unit': item.unit,
                'category': item.category,
                'party_name': bill.partyName,
              },
              where: 'id = ?',
              whereArgs: [productId],
            );
          }
        }

        if (productId == null && item.productName.trim().isNotEmpty) {
          final existingByName = await txn.query(
            'products',
            where: 'LOWER(name) = ?',
            whereArgs: [item.productName.trim().toLowerCase()],
            limit: 1,
          );

          if (existingByName.isNotEmpty) {
            productId = existingByName.first['id'] as int;
            final currentStock = (existingByName.first['stock_quantity'] as num).toDouble();
            final updatedStock = currentStock + item.quantity;

            await txn.update(
              'products',
              {
                if (cleanBarcode.isNotEmpty) 'barcode': cleanBarcode,
                'cost_price': item.costPrice,
                'selling_price': item.sellingPrice,
                'sks_price': item.sksPrice,
                'billing_rate_type': item.billingRateType,
                'stock_quantity': updatedStock,
                'unit': item.unit,
                'category': item.category,
                'party_name': bill.partyName,
              },
              where: 'id = ?',
              whereArgs: [productId],
            );
          }
        }

        if (productId == null) {
          final newProduct = Product(
            name: item.productName,
            barcode: cleanBarcode.isNotEmpty ? cleanBarcode : 'PUR${DateTime.now().millisecondsSinceEpoch}',
            costPrice: item.costPrice,
            sellingPrice: item.sellingPrice,
            sksPrice: item.sksPrice,
            billingRateType: item.billingRateType,
            stockQuantity: item.quantity,
            unit: item.unit,
            category: item.category,
            partyName: bill.partyName,
          );

          productId = await txn.insert(
            'products',
            newProduct.toMap(),
            conflictAlgorithm: ConflictAlgorithm.replace,
          );
        }

        final itemMap = item.toMap();
        itemMap['purchase_id'] = bill.id;
        itemMap['product_id'] = productId;
        await txn.insert('purchase_items', itemMap);
      }
    });
  }

  Future<void> deletePurchaseBill(int purchaseId) async {
    final db = await database;
    await _ensurePurchaseTables(db);

    await db.transaction((txn) async {
      final oldItemRows = await txn.query(
        'purchase_items',
        where: 'purchase_id = ?',
        whereArgs: [purchaseId],
      );

      for (final r in oldItemRows) {
        final prodId = r['product_id'] as int?;
        final oldQty = (r['quantity'] as num).toDouble();
        if (prodId != null) {
          final prodRows = await txn.query('products', where: 'id = ?', whereArgs: [prodId], limit: 1);
          if (prodRows.isNotEmpty) {
            final curStock = (prodRows.first['stock_quantity'] as num).toDouble();
            final revertedStock = (curStock - oldQty).clamp(0.0, double.infinity);
            await txn.update(
              'products',
              {'stock_quantity': revertedStock},
              where: 'id = ?',
              whereArgs: [prodId],
            );
          }
        }
      }

      await txn.delete('purchase_items', where: 'purchase_id = ?', whereArgs: [purchaseId]);
      await txn.delete('purchases', where: 'id = ?', whereArgs: [purchaseId]);
    });
  }

  Future<Map<String, List<Product>>> getPartyWiseProducts() async {
    final db = await database;
    await _ensureProductsPartyColumn(db);
    final allProducts = await getAllProducts();

    // Map of partyName -> List<Product>
    final Map<String, List<Product>> partyMap = {};

    for (final p in allProducts) {
      String party = p.partyName.trim();
      if (party.isEmpty) {
        // Fallback: check if recorded in any purchase bill
        final pRows = await db.rawQuery('''
          SELECT pu.party_name 
          FROM purchase_items pi 
          JOIN purchases pu ON pu.id = pi.purchase_id 
          WHERE pi.product_name = ? OR pi.barcode = ? 
          ORDER BY pu.id DESC LIMIT 1
        ''', [p.name, p.barcode]);

        if (pRows.isNotEmpty && pRows.first['party_name'] != null && (pRows.first['party_name'] as String).trim().isNotEmpty) {
          party = (pRows.first['party_name'] as String).trim();
        } else {
          party = 'Store Master Stock';
        }
      }
      if (!partyMap.containsKey(party)) {
        partyMap[party] = [];
      }
      partyMap[party]!.add(p);
    }

    return partyMap;
  }

  // ==================== STAFF MANAGEMENT METHODS ====================

  Future<void> _ensureStaffTable(Database db) async {
    await db.execute('''
      CREATE TABLE IF NOT EXISTS staff_users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        username TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL,
        phone TEXT DEFAULT '',
        role TEXT NOT NULL DEFAULT 'STAFF',
        is_active INTEGER NOT NULL DEFAULT 1,
        can_bill INTEGER NOT NULL DEFAULT 1,
        can_inventory INTEGER NOT NULL DEFAULT 0,
        can_credit INTEGER NOT NULL DEFAULT 0,
        can_reports INTEGER NOT NULL DEFAULT 0,
        can_inward INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
      )
    ''');

    // Add columns dynamically if table already existed from previous version
    try {
      final columns = await db.rawQuery('PRAGMA table_info(staff_users)');
      final colNames = columns.map((c) => c['name'] as String).toList();
      if (!colNames.contains('phone')) {
        await db.execute("ALTER TABLE staff_users ADD COLUMN phone TEXT DEFAULT ''");
      }
      if (!colNames.contains('role')) {
        await db.execute("ALTER TABLE staff_users ADD COLUMN role TEXT NOT NULL DEFAULT 'STAFF'");
      }
      if (!colNames.contains('is_active')) {
        await db.execute('ALTER TABLE staff_users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1');
      }
      if (!colNames.contains('can_bill')) {
        await db.execute('ALTER TABLE staff_users ADD COLUMN can_bill INTEGER NOT NULL DEFAULT 1');
      }
      if (!colNames.contains('can_inventory')) {
        await db.execute('ALTER TABLE staff_users ADD COLUMN can_inventory INTEGER NOT NULL DEFAULT 0');
      }
      if (!colNames.contains('can_credit')) {
        await db.execute('ALTER TABLE staff_users ADD COLUMN can_credit INTEGER NOT NULL DEFAULT 0');
      }
      if (!colNames.contains('can_reports')) {
        await db.execute('ALTER TABLE staff_users ADD COLUMN can_reports INTEGER NOT NULL DEFAULT 0');
      }
      if (!colNames.contains('can_inward')) {
        await db.execute('ALTER TABLE staff_users ADD COLUMN can_inward INTEGER NOT NULL DEFAULT 0');
      }
      if (!colNames.contains('created_at')) {
        await db.execute("ALTER TABLE staff_users ADD COLUMN created_at TEXT NOT NULL DEFAULT ''");
      }
    } catch (_) {}

    final countRes = await db.rawQuery('SELECT COUNT(*) as count FROM staff_users');
    final count = Sqflite.firstIntValue(countRes) ?? 0;
    if (count == 0) {
      await db.insert('staff_users', {
        'name': 'Billing Counter 1',
        'username': 'staff',
        'password': 'staff123',
        'phone': '',
        'role': 'STAFF',
        'is_active': 1,
        'can_bill': 1,
        'can_inventory': 0,
        'can_credit': 0,
        'can_reports': 0,
        'can_inward': 0,
        'created_at': DateTime.now().toIso8601String(),
      });
    }
  }

  Future<int> insertStaff(StaffUser staff) async {
    final db = await database;
    await _ensureStaffTable(db);

    final cleanUsername = staff.username.trim();
    final existing = await getStaffByUsername(cleanUsername);
    if (existing != null) {
      throw FormatException(
        'Username "$cleanUsername" pehle se "${existing.name}" ke liye use ho raha hai. Kripya alag username daalein (jaise ${cleanUsername}2).',
      );
    }

    final map = staff.copyWith(username: cleanUsername).toMap();
    map.remove('id'); // Always let SQLite AUTOINCREMENT assign a fresh unique ID

    return await db.insert(
      'staff_users',
      map,
      conflictAlgorithm: ConflictAlgorithm.fail,
    );
  }

  Future<int> updateStaff(StaffUser staff) async {
    if (staff.id == null) return 0;
    final db = await database;
    await _ensureStaffTable(db);

    final cleanUsername = staff.username.trim();
    final existing = await getStaffByUsername(cleanUsername);
    if (existing != null && existing.id != staff.id) {
      throw FormatException(
        'Username "$cleanUsername" pehle se "${existing.name}" ke liye use ho raha hai. Kripya alag username daalein.',
      );
    }

    return await db.update(
      'staff_users',
      staff.copyWith(username: cleanUsername).toMap(),
      where: 'id = ?',
      whereArgs: [staff.id],
    );
  }

  Future<int> deleteStaff(int id) async {
    final db = await database;
    await _ensureStaffTable(db);
    return await db.delete(
      'staff_users',
      where: 'id = ?',
      whereArgs: [id],
    );
  }

  Future<List<StaffUser>> getAllStaff() async {
    final db = await database;
    await _ensureStaffTable(db);
    final rows = await db.query('staff_users', orderBy: 'id ASC');
    return rows.map((e) => StaffUser.fromMap(e)).toList();
  }

  Future<StaffUser?> getStaffByUsername(String username) async {
    final db = await database;
    await _ensureStaffTable(db);
    final rows = await db.query(
      'staff_users',
      where: 'LOWER(username) = ?',
      whereArgs: [username.trim().toLowerCase()],
      limit: 1,
    );
    if (rows.isEmpty) return null;
    return StaffUser.fromMap(rows.first);
  }
}

class BackupRestoreResult {
  final bool success;
  final int productsCount;
  final int invoicesCount;
  final int khataCount;
  final int partiesCount;
  final int purchasesCount;
  final String message;

  BackupRestoreResult({
    required this.success,
    this.productsCount = 0,
    this.invoicesCount = 0,
    this.khataCount = 0,
    this.partiesCount = 0,
    this.purchasesCount = 0,
    required this.message,
  });
}
