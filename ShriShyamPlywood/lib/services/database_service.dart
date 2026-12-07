import 'dart:convert';
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';
import '../models/models.dart';
import 'db_factory_io.dart'
    if (dart.library.html) 'db_factory_web.dart';

class DatabaseService {
  static final DatabaseService instance = DatabaseService._();
  DatabaseService._();

  Database? _db;
  String? customDbPath; // Useful for unit tests

  Future<Database> get database async {
    if (_db != null) return _db!;
    _db = await _initDb();
    return _db!;
  }

  Future<Database> _initDb() async {
    if (kIsWeb) {
      ensureWebDbFactory();
    }
    final dbPath = customDbPath ??
        (kIsWeb
            ? 'plystock_godown.db'
            : p.join(await getDatabasesPath(), 'plystock_godown.db'));
    return openDatabase(
      dbPath,
      version: 7,
      onCreate: (db, version) async {
        await _createTables(db);
        await _seedInitialData(db);
      },
      onUpgrade: (db, oldVersion, newVersion) async {
        if (oldVersion < 2) {
          await _createCategoriesTable(db);
          await _seedDefaultCategories(db);
        }
        if (oldVersion < 3) {
          const productCols = [
            "ALTER TABLE products ADD COLUMN sub_category TEXT DEFAULT ''",
            "ALTER TABLE products ADD COLUMN hsn_code TEXT DEFAULT ''",
            "ALTER TABLE products ADD COLUMN colour TEXT DEFAULT ''",
            "ALTER TABLE products ADD COLUMN design TEXT DEFAULT ''",
            "ALTER TABLE products ADD COLUMN material_name TEXT DEFAULT ''",
            "ALTER TABLE products ADD COLUMN unit_label TEXT DEFAULT 'Sheets'",
            "ALTER TABLE products ADD COLUMN custom_fields_json TEXT DEFAULT '{}'",
          ];
          for (final sql in productCols) {
            try {
              await db.execute(sql);
            } catch (_) {}
          }
          const catCols = [
            "ALTER TABLE categories ADD COLUMN sub_categories_json TEXT DEFAULT '[]'",
            "ALTER TABLE categories ADD COLUMN field_keys_json TEXT DEFAULT '[]'",
          ];
          for (final sql in catCols) {
            try {
              await db.execute(sql);
            } catch (_) {}
          }
        }
        if (oldVersion < 4) {
          await _createBrandsTable(db);
          await _seedDefaultBrands(db);
        }
        if (oldVersion < 5) {
          try {
            await db.execute(
                "ALTER TABLE users ADD COLUMN staff_id TEXT DEFAULT ''");
          } catch (_) {}
        }
        if (oldVersion < 6) {
          const hardwareSubs = ['Intech', '3D Kabja', 'Channel', 'Quadro'];
          for (final sub in hardwareSubs) {
            await db.update(
              'products',
              {'category': 'Hardware', 'sub_category': sub},
              where: 'category = ?',
              whereArgs: [sub],
            );
            await db.delete(
              'categories',
              where: 'name = ?',
              whereArgs: [sub],
            );
          }
          for (final schema in PlywoodConstants.defaultCategorySchemas) {
            await db.update(
              'categories',
              {
                'description': schema.description,
                'sub_categories_json': jsonEncode(schema.subCategories),
                'field_keys_json': jsonEncode(schema.fieldKeys),
              },
              where: 'name = ?',
              whereArgs: [schema.name],
            );
          }
        }
        if (oldVersion < 7) {
          final admins = await db.query(
            'users',
            where: 'role = ?',
            whereArgs: ['admin'],
          );
          var hasCustomAdmin = false;
          for (final row in admins) {
            final pin = (row['pin'] as String? ?? '').trim();
            if (pin == '1234' || pin.isEmpty) {
              await db.update(
                'users',
                {'staff_id': 'admin', 'pin': 'admin@1234'},
                where: 'id = ?',
                whereArgs: [row['id']],
              );
            } else if (pin != 'admin@1234') {
              hasCustomAdmin = true;
            }
          }
          await db.insert(
            'app_settings',
            {'key': 'admin_setup_done', 'value': hasCustomAdmin ? '1' : '0'},
            conflictAlgorithm: ConflictAlgorithm.replace,
          );
        }
      },
    );
  }

  Future<void> close() async {
    await _db?.close();
    _db = null;
  }

  Future<void> _createTables(Database db) async {
    await db.execute('''
      CREATE TABLE users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        staff_id TEXT DEFAULT '',
        name TEXT NOT NULL,
        phone TEXT,
        role TEXT NOT NULL,
        designation TEXT,
        pin TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        can_view_profit INTEGER NOT NULL DEFAULT 0,
        permissions_json TEXT NOT NULL,
        created_at TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        sku TEXT,
        category TEXT NOT NULL,
        sub_category TEXT DEFAULT '',
        brand TEXT NOT NULL,
        hsn_code TEXT DEFAULT '',
        colour TEXT DEFAULT '',
        design TEXT DEFAULT '',
        material_name TEXT DEFAULT '',
        thickness TEXT NOT NULL,
        sheet_size TEXT NOT NULL,
        length_ft REAL NOT NULL,
        width_ft REAL NOT NULL,
        grade TEXT NOT NULL,
        godown_location TEXT NOT NULL,
        rack_bay TEXT NOT NULL,
        unit_label TEXT DEFAULT 'Sheets',
        stock_qty INTEGER NOT NULL DEFAULT 0,
        min_stock_alert INTEGER NOT NULL DEFAULT 15,
        purchase_rate REAL NOT NULL DEFAULT 0,
        selling_rate REAL NOT NULL DEFAULT 0,
        custom_fields_json TEXT DEFAULT '{}',
        notes TEXT,
        updated_at TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE stock_movements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        product_name TEXT NOT NULL,
        type TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        sqft_total REAL NOT NULL,
        godown_location TEXT NOT NULL,
        reference_type TEXT NOT NULL,
        reference_id INTEGER,
        reference_code TEXT,
        party_name TEXT,
        notes TEXT,
        created_by TEXT NOT NULL,
        created_at TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE clients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        business_name TEXT,
        phone TEXT NOT NULL,
        email TEXT,
        gstin TEXT,
        address TEXT,
        client_type TEXT NOT NULL,
        credit_limit REAL NOT NULL DEFAULT 100000,
        outstanding_balance REAL NOT NULL DEFAULT 0,
        notes TEXT,
        created_at TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE vendors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_name TEXT NOT NULL,
        contact_person TEXT,
        phone TEXT NOT NULL,
        gstin TEXT,
        address TEXT,
        brands_supplied TEXT,
        payable_balance REAL NOT NULL DEFAULT 0,
        notes TEXT,
        created_at TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_no TEXT NOT NULL,
        client_id INTEGER,
        client_name TEXT NOT NULL,
        sale_date TEXT NOT NULL,
        subtotal REAL NOT NULL,
        discount REAL NOT NULL DEFAULT 0,
        gst_percent REAL NOT NULL DEFAULT 0,
        gst_amount REAL NOT NULL DEFAULT 0,
        transport_charges REAL NOT NULL DEFAULT 0,
        total_amount REAL NOT NULL,
        paid_amount REAL NOT NULL,
        payment_mode TEXT NOT NULL,
        payment_status TEXT NOT NULL,
        vehicle_no TEXT,
        notes TEXT,
        created_by TEXT NOT NULL,
        items_json TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE purchases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bill_no TEXT NOT NULL,
        vendor_id INTEGER,
        vendor_name TEXT NOT NULL,
        purchase_date TEXT NOT NULL,
        subtotal REAL NOT NULL,
        gst_amount REAL NOT NULL DEFAULT 0,
        freight_charges REAL NOT NULL DEFAULT 0,
        total_amount REAL NOT NULL,
        paid_amount REAL NOT NULL,
        payment_status TEXT NOT NULL,
        godown_location TEXT NOT NULL,
        notes TEXT,
        created_by TEXT NOT NULL,
        items_json TEXT NOT NULL
      )
    ''');

    await db.execute('''
      CREATE TABLE app_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
      )
    ''');

    await _createCategoriesTable(db);
    await _createBrandsTable(db);
  }

  Future<void> _createBrandsTable(Database db) async {
    await db.execute('''
      CREATE TABLE IF NOT EXISTS brands (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        notes TEXT DEFAULT '',
        created_at TEXT NOT NULL
      )
    ''');
  }

  Future<void> _seedDefaultBrands(Database db) async {
    final now = DateTime.now().toIso8601String();
    for (final brand in PlywoodConstants.brands) {
      await db.insert(
        'brands',
        {'name': brand, 'notes': '', 'created_at': now},
        conflictAlgorithm: ConflictAlgorithm.ignore,
      );
    }
  }

  Future<void> _createCategoriesTable(Database db) async {
    await db.execute('''
      CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        description TEXT,
        default_gst REAL NOT NULL DEFAULT 18,
        sub_categories_json TEXT NOT NULL DEFAULT '[]',
        field_keys_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL
      )
    ''');
  }

  Future<void> _seedDefaultCategories(Database db) async {
    final now = DateTime.now();
    for (final cat in PlywoodConstants.defaultCategorySchemas) {
      await db.insert(
        'categories',
        cat.copyWith(createdAt: now).toDb(),
        conflictAlgorithm: ConflictAlgorithm.ignore,
      );
    }
  }

  Future<void> _seedInitialData(Database db) async {
    final now = DateTime.now();

    // Settings
    await db.insert('app_settings', {
      'key': 'business_name',
      'value': 'Shri Shyam Plywoods & Tools',
    });
    await db.insert('app_settings', {
      'key': 'business_phone',
      'value': '+91 98765 43210',
    });
    await db.insert('app_settings', {
      'key': 'business_address',
      'value': 'Timber Market, Industrial Area',
    });
    await db.insert('app_settings', {
      'key': 'godowns_json',
      'value': jsonEncode(PlywoodConstants.godowns),
    });
    await db.insert('app_settings', {
      'key': 'sync_godown_id',
      'value': 'SHYAM-01',
    });
    await db.insert('app_settings', {
      'key': 'sync_device_role',
      'value': 'admin',
    });
    await db.insert('app_settings', {
      'key': 'admin_setup_done',
      'value': '0',
    });

    await _seedDefaultCategories(db);
    await _seedDefaultBrands(db);

    // Users (1 Admin + 2 sample Employees with Staff IDs & RBAC permissions)
    final admin = AppUser.adminDefault();
    await db.insert('users', {
      ...admin.toDb()..remove('id'),
    });

    final manager = AppUser(
      staffId: 'EMP-01',
      name: 'Amit Verma',
      phone: '9822001122',
      role: 'employee',
      designation: 'Godown Manager',
      pin: '1111',
      isActive: true,
      canViewCostAndProfit: false,
      permissions: {
        AppModule.dashboard.key: const ModulePermission(view: true),
        AppModule.inventory.key: const ModulePermission(
            view: true, create: true, edit: true, delete: false),
        AppModule.stock.key: const ModulePermission(
            view: true, create: true, edit: true, delete: false),
        AppModule.sales.key: const ModulePermission(
            view: true, create: true, edit: true, delete: false),
        AppModule.reports.key: const ModulePermission(view: true),
        AppModule.backup.key: const ModulePermission(view: false),
      },
      createdAt: now.subtract(const Duration(days: 20)),
    );
    await db.insert('users', manager.toDb());

    final clerk = AppUser(
      staffId: 'EMP-02',
      name: 'Suresh Yadav',
      phone: '9765432109',
      role: 'employee',
      designation: 'Dispatch Clerk',
      pin: '2222',
      isActive: true,
      canViewCostAndProfit: false,
      permissions: {
        AppModule.dashboard.key: const ModulePermission(view: true),
        AppModule.inventory.key: const ModulePermission(view: true),
        AppModule.stock.key: const ModulePermission(
            view: true, create: true, edit: false, delete: false),
        AppModule.sales.key: const ModulePermission(
            view: true, create: true, edit: false, delete: false),
        AppModule.reports.key: const ModulePermission(view: false),
        AppModule.backup.key: const ModulePermission(view: false),
      },
      createdAt: now.subtract(const Duration(days: 10)),
    );
    await db.insert('users', clerk.toDb());

    // Sample Items tailored to Shri Shyam Plywoods & Tools categories
    final sampleProducts = [
      PlywoodProduct(
        name: PlywoodProduct.buildDisplayName(
          category: 'HDHMR',
          brand: 'Action Tesa',
          colour: 'Green',
          grade: 'HDHMR',
          thickness: '18mm',
          sheetSize: '8x4 ft',
        ),
        sku: 'HDH-ACT-18',
        category: 'HDHMR',
        brand: 'Action Tesa',
        colour: 'Green',
        hsnCode: '4411',
        grade: 'HDHMR',
        thickness: '18mm',
        sheetSize: '8x4 ft',
        lengthFt: 8,
        widthFt: 4,
        godownLocation: 'Main Godown',
        rackBay: 'Rack A1',
        unitLabel: 'Sheets',
        stockQty: 95,
        minStockAlert: 25,
        purchaseRate: 1750,
        sellingRate: 2120,
        updatedAt: now.subtract(const Duration(hours: 2)),
      ),
      PlywoodProduct(
        name: PlywoodProduct.buildDisplayName(
          category: 'PLY WOOD',
          brand: 'CenturyPly',
          grade: 'BWP Marine (IS:710)',
          thickness: '18mm',
          sheetSize: '8x4 ft',
          code: 'CEN-710-18',
        ),
        sku: 'CEN-710-18',
        category: 'PLY WOOD',
        brand: 'CenturyPly',
        grade: 'BWP Marine (IS:710)',
        thickness: '18mm',
        sheetSize: '8x4 ft',
        lengthFt: 8,
        widthFt: 4,
        godownLocation: 'Main Godown',
        rackBay: 'Rack A2',
        unitLabel: 'Sheets',
        stockQty: 145,
        minStockAlert: 30,
        purchaseRate: 2650,
        sellingRate: 3150,
        updatedAt: now.subtract(const Duration(hours: 3)),
      ),
      PlywoodProduct(
        name: PlywoodProduct.buildDisplayName(
          category: 'PLY WOOD',
          brand: 'Greenply',
          grade: 'MR (IS:303)',
          thickness: '12mm',
          sheetSize: '8x4 ft',
          code: 'GRN-MR-12',
        ),
        sku: 'GRN-MR-12',
        category: 'PLY WOOD',
        brand: 'Greenply',
        grade: 'MR (IS:303)',
        thickness: '12mm',
        sheetSize: '8x4 ft',
        lengthFt: 8,
        widthFt: 4,
        godownLocation: 'Main Godown',
        rackBay: 'Rack B1',
        unitLabel: 'Sheets',
        stockQty: 210,
        minStockAlert: 40,
        purchaseRate: 1480,
        sellingRate: 1790,
        updatedAt: now.subtract(const Duration(days: 1)),
      ),
      PlywoodProduct(
        name: PlywoodProduct.buildDisplayName(
          category: 'LAMINATE',
          brand: 'Merino',
          thickness: '1mm',
          code: 'MER-LM-104',
        ),
        sku: 'MER-LM-104',
        category: 'LAMINATE',
        brand: 'Merino',
        hsnCode: '4823',
        thickness: '1mm',
        sheetSize: '8x4 ft',
        lengthFt: 8,
        widthFt: 4,
        godownLocation: 'Showroom Front',
        rackBay: 'Lam Rack 2',
        unitLabel: 'Sheets',
        stockQty: 80,
        minStockAlert: 20,
        purchaseRate: 920,
        sellingRate: 1180,
        updatedAt: now.subtract(const Duration(hours: 6)),
      ),
      PlywoodProduct(
        name: PlywoodProduct.buildDisplayName(
          category: 'MOLDING',
          brand: 'Local / Custom',
          materialName: 'Teak Wood',
          design: 'Fluted Beading',
          sheetSize: '10 ft',
        ),
        sku: 'MLD-TK-08',
        category: 'MOLDING',
        brand: 'Local / Custom',
        materialName: 'Teak Wood',
        design: 'Fluted Beading',
        hsnCode: '4409',
        sheetSize: '10 ft',
        godownLocation: 'Godown B (Shed)',
        rackBay: 'Molding Bay 1',
        unitLabel: 'Lengths',
        stockQty: 18,
        minStockAlert: 25,
        purchaseRate: 140,
        sellingRate: 195,
        updatedAt: now.subtract(const Duration(hours: 8)),
      ),
      PlywoodProduct(
        name: PlywoodProduct.buildDisplayName(
          category: 'LAUBER',
          brand: 'Action Tesa',
          thickness: '12mm',
          sheetSize: '8x0.5 ft',
          code: 'LBR-CH-05',
        ),
        sku: 'LBR-CH-05',
        category: 'LAUBER',
        brand: 'Action Tesa',
        hsnCode: '3925',
        thickness: '12mm',
        sheetSize: '8x0.5 ft',
        godownLocation: 'Showroom Front',
        rackBay: 'Lauber Stand 1',
        unitLabel: 'Pieces',
        stockQty: 44,
        minStockAlert: 15,
        purchaseRate: 620,
        sellingRate: 790,
        updatedAt: now.subtract(const Duration(days: 2)),
      ),
      PlywoodProduct(
        name: PlywoodProduct.buildDisplayName(
          category: 'ACP',
          brand: 'Greenlam',
          thickness: '4mm',
          sheetSize: '8x4 ft',
          code: 'ACP-EXT-4',
        ),
        sku: 'ACP-EXT-4',
        category: 'ACP',
        brand: 'Greenlam',
        hsnCode: '7606',
        thickness: '4mm',
        sheetSize: '8x4 ft',
        lengthFt: 8,
        widthFt: 4,
        godownLocation: 'Godown B (Shed)',
        rackBay: 'Bay C2',
        unitLabel: 'Sheets',
        stockQty: 14,
        minStockAlert: 20,
        purchaseRate: 2150,
        sellingRate: 2550,
        updatedAt: now.subtract(const Duration(days: 3)),
      ),
      PlywoodProduct(
        name: PlywoodProduct.buildDisplayName(
          category: 'Hardware',
          subCategory: '3D Kabja',
          brand: 'Intech',
          sheetSize: 'Standard',
        ),
        sku: 'HW-3D-101',
        category: 'Hardware',
        subCategory: '3D Kabja',
        brand: 'Intech',
        hsnCode: '8302',
        sheetSize: 'Standard',
        godownLocation: 'Hardware Rack',
        rackBay: 'Bin H-04',
        unitLabel: 'Pairs',
        stockQty: 180,
        minStockAlert: 40,
        purchaseRate: 135,
        sellingRate: 190,
        updatedAt: now.subtract(const Duration(hours: 4)),
      ),
      PlywoodProduct(
        name: PlywoodProduct.buildDisplayName(
          category: 'Hardware',
          subCategory: 'Channel',
          brand: 'Hettich',
          sheetSize: '18 inch',
        ),
        sku: 'HW-CHN-18',
        category: 'Hardware',
        subCategory: 'Channel',
        brand: 'Hettich',
        hsnCode: '8302',
        sheetSize: '18 inch',
        godownLocation: 'Hardware Rack',
        rackBay: 'Bin H-09',
        unitLabel: 'Sets',
        stockQty: 120,
        minStockAlert: 30,
        purchaseRate: 240,
        sellingRate: 320,
        updatedAt: now.subtract(const Duration(days: 1)),
      ),
    ];

    final productIds = <int>[];
    for (final prod in sampleProducts) {
      productIds.add(await db.insert('products', prod.toDb()));
    }

    // Sample Sales
    final sale1Items = [
      OrderLineItem(
        productId: productIds[1],
        productName: sampleProducts[1].name,
        thickness: '18mm',
        sheetSize: '8x4 ft',
        quantity: 20,
        sqFtPerSheet: 32,
        unitRate: 3150,
        costRate: 2650,
      ),
      OrderLineItem(
        productId: productIds[7],
        productName: sampleProducts[7].name,
        thickness: '',
        sheetSize: 'Standard',
        quantity: 30,
        sqFtPerSheet: 0,
        unitRate: 190,
        costRate: 135,
      ),
    ];
    const sale1Sub = 20 * 3150.0 + 30 * 190.0;
    final sale1Id = await db.insert(
      'sales',
      SaleOrder(
        invoiceNo: 'INV-2026-101',
        clientName: 'Vikram Patel',
        saleDate: now.subtract(const Duration(hours: 4)),
        subtotal: sale1Sub,
        discount: 700,
        gstPercent: 0,
        gstAmount: 0,
        transportCharges: 500,
        totalAmount: sale1Sub - 700 + 500,
        paidAmount: 45000,
        paymentMode: 'UPI',
        paymentStatus: 'Partial',
        vehicleNo: 'RJ-14-AB-4421',
        createdBy: 'Owner (Admin)',
        items: sale1Items,
      ).toDb(),
    );

    final sale2Items = [
      OrderLineItem(
        productId: productIds[2],
        productName: sampleProducts[2].name,
        thickness: '12mm',
        sheetSize: '8x4 ft',
        quantity: 30,
        sqFtPerSheet: 32,
        unitRate: 1790,
        costRate: 1480,
      ),
    ];
    const sale2Sub = 30 * 1790.0;
    final sale2Id = await db.insert(
      'sales',
      SaleOrder(
        invoiceNo: 'INV-2026-102',
        clientName: 'Ramesh Mistri',
        saleDate: now.subtract(const Duration(days: 2)),
        subtotal: sale2Sub,
        discount: 0,
        gstPercent: 18,
        gstAmount: sale2Sub * 0.18,
        transportCharges: 400,
        totalAmount: sale2Sub * 1.18 + 400,
        paidAmount: 47000,
        paymentMode: 'Bank Transfer',
        paymentStatus: 'Partial',
        vehicleNo: 'RJ-14-CD-8910',
        createdBy: 'Amit Verma',
        items: sale2Items,
      ).toDb(),
    );

    final sale3Items = [
      OrderLineItem(
        productId: productIds[0],
        productName: sampleProducts[0].name,
        thickness: '18mm',
        sheetSize: '8x4 ft',
        quantity: 15,
        sqFtPerSheet: 32,
        unitRate: 2120,
        costRate: 1750,
      ),
    ];
    const sale3Sub = 15 * 2120.0;
    final sale3Id = await db.insert(
      'sales',
      SaleOrder(
        invoiceNo: 'INV-2026-103',
        clientName: 'Nikhil Deshmukh',
        saleDate: now.subtract(const Duration(days: 9)),
        subtotal: sale3Sub,
        discount: 800,
        gstPercent: 0,
        gstAmount: 0,
        transportCharges: 400,
        totalAmount: sale3Sub - 800 + 400,
        paidAmount: sale3Sub - 800 + 400,
        paymentMode: 'Bank Transfer',
        paymentStatus: 'Paid',
        vehicleNo: 'RJ-14-XY-2201',
        createdBy: 'Owner (Admin)',
        items: sale3Items,
      ).toDb(),
    );

    // Sample Stock Movements
    final movements = [
      StockMovement(
        productId: productIds[1],
        productName: sampleProducts[1].name,
        type: 'OUT',
        quantity: 20,
        sqFtTotal: 20 * 32,
        godownLocation: 'Main Godown',
        referenceType: 'SALE',
        referenceId: sale1Id,
        referenceCode: 'INV-2026-101',
        partyName: 'Vikram Patel',
        createdBy: 'Owner (Admin)',
        createdAt: now.subtract(const Duration(hours: 4)),
      ),
      StockMovement(
        productId: productIds[7],
        productName: sampleProducts[7].name,
        type: 'OUT',
        quantity: 30,
        sqFtTotal: 0,
        godownLocation: 'Hardware Rack',
        referenceType: 'SALE',
        referenceId: sale1Id,
        referenceCode: 'INV-2026-101',
        partyName: 'Vikram Patel',
        createdBy: 'Owner (Admin)',
        createdAt: now.subtract(const Duration(hours: 4)),
      ),
      StockMovement(
        productId: productIds[0],
        productName: sampleProducts[0].name,
        type: 'IN',
        quantity: 24,
        sqFtTotal: 24 * 32,
        godownLocation: 'Main Godown',
        referenceType: 'MANUAL',
        referenceCode: 'STK-IN-TODAY',
        partyName: 'Godown Restock',
        createdBy: 'Amit Verma',
        createdAt: now.subtract(const Duration(hours: 2)),
      ),
      StockMovement(
        productId: productIds[2],
        productName: sampleProducts[2].name,
        type: 'OUT',
        quantity: 30,
        sqFtTotal: 30 * 32,
        godownLocation: 'Main Godown',
        referenceType: 'SALE',
        referenceId: sale2Id,
        referenceCode: 'INV-2026-102',
        partyName: 'Ramesh Mistri',
        createdBy: 'Amit Verma',
        createdAt: now.subtract(const Duration(days: 2)),
      ),
      StockMovement(
        productId: productIds[1],
        productName: sampleProducts[1].name,
        type: 'IN',
        quantity: 80,
        sqFtTotal: 80 * 32,
        godownLocation: 'Main Godown',
        referenceType: 'MANUAL',
        referenceCode: 'STK-IN-01',
        partyName: 'Stock Inward',
        createdBy: 'Owner (Admin)',
        createdAt: now.subtract(const Duration(days: 3)),
      ),
      StockMovement(
        productId: productIds[0],
        productName: sampleProducts[0].name,
        type: 'OUT',
        quantity: 15,
        sqFtTotal: 15 * 32,
        godownLocation: 'Main Godown',
        referenceType: 'SALE',
        referenceId: sale3Id,
        referenceCode: 'INV-2026-103',
        partyName: 'Nikhil Deshmukh',
        createdBy: 'Owner (Admin)',
        createdAt: now.subtract(const Duration(days: 9)),
      ),
      StockMovement(
        productId: productIds[2],
        productName: sampleProducts[2].name,
        type: 'IN',
        quantity: 100,
        sqFtTotal: 100 * 32,
        godownLocation: 'Main Godown',
        referenceType: 'MANUAL',
        referenceCode: 'STK-IN-02',
        partyName: 'Stock Inward',
        createdBy: 'Amit Verma',
        createdAt: now.subtract(const Duration(days: 12)),
      ),
    ];

    for (final m in movements) {
      await db.insert('stock_movements', m.toDb());
    }
  }

  // ===================== USERS / RBAC =====================
  Future<List<AppUser>> getUsers() async {
    final db = await database;
    final rows = await db.query('users', orderBy: 'role ASC, id ASC');
    return rows.map(AppUser.fromDb).toList();
  }

  Future<int> saveUser(AppUser user) async {
    final db = await database;
    if (user.id == null) {
      return db.insert('users', user.toDb());
    }
    return db.update('users', user.toDb(), where: 'id = ?', whereArgs: [user.id]);
  }

  Future<void> deleteUser(int id) async {
    final db = await database;
    await db
        .delete('users', where: 'id = ? AND role != ?', whereArgs: [id, 'admin']);
  }

  // ===================== PRODUCTS =====================
  Future<List<PlywoodProduct>> getProducts() async {
    final db = await database;
    final rows = await db.query('products', orderBy: 'name ASC');
    return rows.map(PlywoodProduct.fromDb).toList();
  }

  Future<int> saveProduct(PlywoodProduct product) async {
    final db = await database;
    if (product.id == null) {
      return db.insert('products', product.toDb());
    }
    return db.update(
      'products',
      product.toDb(),
      where: 'id = ?',
      whereArgs: [product.id],
    );
  }

  Future<void> deleteProduct(int id) async {
    final db = await database;
    await db.delete('products', where: 'id = ?', whereArgs: [id]);
  }

  // ===================== STOCK MOVEMENTS =====================
  Future<List<StockMovement>> getStockMovements() async {
    final db = await database;
    final rows =
        await db.query('stock_movements', orderBy: 'created_at DESC, id DESC');
    return rows.map(StockMovement.fromDb).toList();
  }

  Future<void> recordManualStockMovement({
    required PlywoodProduct product,
    required String type,
    required int quantity,
    required String godownLocation,
    required String partyName,
    required String notes,
    required String createdBy,
    String? targetGodownForTransfer,
  }) async {
    final db = await database;
    await db.transaction((txn) async {
      final prodRows =
          await txn.query('products', where: 'id = ?', whereArgs: [product.id]);
      if (prodRows.isEmpty) throw Exception('Product not found');
      final current = PlywoodProduct.fromDb(prodRows.first);

      int delta = 0;
      if (type == 'IN') {
        delta = quantity;
      } else if (type == 'OUT' || type == 'DAMAGE') {
        if (current.stockQty < quantity) {
          throw Exception(
              'Insufficient stock for ${current.name}. Available: ${current.stockQty}');
        }
        delta = -quantity;
      }

      final newQty = (current.stockQty + delta).clamp(0, 9999999);
      await txn.update(
        'products',
        {
          'stock_qty': newQty,
          if (type == 'TRANSFER' && targetGodownForTransfer != null)
            'godown_location': targetGodownForTransfer,
          'updated_at': DateTime.now().toIso8601String(),
        },
        where: 'id = ?',
        whereArgs: [product.id],
      );

      final code =
          'STK-${type.substring(0, type.length >= 3 ? 3 : type.length)}-${DateTime.now().millisecondsSinceEpoch.toString().substring(8)}';

      await txn.insert(
        'stock_movements',
        StockMovement(
          productId: product.id!,
          productName: product.name,
          type: type,
          quantity: quantity,
          sqFtTotal: quantity * current.sqFtPerSheet,
          godownLocation: type == 'TRANSFER' && targetGodownForTransfer != null
              ? '$godownLocation -> $targetGodownForTransfer'
              : godownLocation,
          referenceType: type == 'DAMAGE' ? 'DAMAGE' : 'MANUAL',
          referenceCode: code,
          partyName: partyName,
          notes: notes,
          createdBy: createdBy,
          createdAt: DateTime.now(),
        ).toDb(),
      );
    });
  }

  Future<void> updateStockMovement(
    StockMovement oldMove,
    StockMovement updatedMove,
  ) async {
    final db = await database;
    await db.transaction((txn) async {
      // Revert old delta on old product if applicable
      final oldProdRows = await txn.query('products',
          where: 'id = ?', whereArgs: [oldMove.productId]);
      if (oldProdRows.isNotEmpty) {
        final oldProd = PlywoodProduct.fromDb(oldProdRows.first);
        final revertDelta = oldMove.type == 'IN'
            ? -oldMove.quantity
            : (oldMove.type == 'OUT' || oldMove.type == 'DAMAGE')
                ? oldMove.quantity
                : 0;
        await txn.update(
          'products',
          {
            'stock_qty': (oldProd.stockQty + revertDelta).clamp(0, 9999999),
            'updated_at': DateTime.now().toIso8601String(),
          },
          where: 'id = ?',
          whereArgs: [oldProd.id],
        );
      }

      // Apply new delta on target product
      final newProdRows = await txn.query('products',
          where: 'id = ?', whereArgs: [updatedMove.productId]);
      if (newProdRows.isNotEmpty) {
        final newProd = PlywoodProduct.fromDb(newProdRows.first);
        final applyDelta = updatedMove.type == 'IN'
            ? updatedMove.quantity
            : (updatedMove.type == 'OUT' || updatedMove.type == 'DAMAGE')
                ? -updatedMove.quantity
                : 0;
        if (newProd.stockQty + applyDelta < 0) {
          throw Exception(
              'Insufficient stock for ${newProd.name}. Available: ${newProd.stockQty}');
        }
        await txn.update(
          'products',
          {
            'stock_qty': (newProd.stockQty + applyDelta).clamp(0, 9999999),
            'updated_at': DateTime.now().toIso8601String(),
          },
          where: 'id = ?',
          whereArgs: [newProd.id],
        );
      }

      await txn.update(
        'stock_movements',
        updatedMove.toDb(),
        where: 'id = ?',
        whereArgs: [oldMove.id],
      );
    });
  }

  Future<void> deleteStockMovement(StockMovement move) async {
    final db = await database;
    await db.transaction((txn) async {
      final prodRows = await txn
          .query('products', where: 'id = ?', whereArgs: [move.productId]);
      if (prodRows.isNotEmpty) {
        final prod = PlywoodProduct.fromDb(prodRows.first);
        final revertDelta = move.type == 'IN'
            ? -move.quantity
            : (move.type == 'OUT' || move.type == 'DAMAGE')
                ? move.quantity
                : 0;
        await txn.update(
          'products',
          {
            'stock_qty': (prod.stockQty + revertDelta).clamp(0, 9999999),
            'updated_at': DateTime.now().toIso8601String(),
          },
          where: 'id = ?',
          whereArgs: [prod.id],
        );
      }
      await txn
          .delete('stock_movements', where: 'id = ?', whereArgs: [move.id]);
    });
  }

  // ===================== CLIENTS =====================
  Future<List<ClientParty>> getClients() async {
    final db = await database;
    final rows = await db.query('clients', orderBy: 'name ASC');
    return rows.map(ClientParty.fromDb).toList();
  }

  Future<int> saveClient(ClientParty client) async {
    final db = await database;
    if (client.id == null) {
      return db.insert('clients', client.toDb());
    }
    return db.update(
      'clients',
      client.toDb(),
      where: 'id = ?',
      whereArgs: [client.id],
    );
  }

  Future<void> deleteClient(int id) async {
    final db = await database;
    await db.delete('clients', where: 'id = ?', whereArgs: [id]);
  }

  Future<void> recordClientPayment(int clientId, double amount) async {
    final db = await database;
    await db.transaction((txn) async {
      final rows =
          await txn.query('clients', where: 'id = ?', whereArgs: [clientId]);
      if (rows.isEmpty) return;
      final client = ClientParty.fromDb(rows.first);
      final updated =
          (client.outstandingBalance - amount).clamp(0.0, double.infinity);
      await txn.update(
        'clients',
        {'outstanding_balance': updated},
        where: 'id = ?',
        whereArgs: [clientId],
      );
    });
  }

  // ===================== VENDORS =====================
  Future<List<VendorParty>> getVendors() async {
    final db = await database;
    final rows = await db.query('vendors', orderBy: 'company_name ASC');
    return rows.map(VendorParty.fromDb).toList();
  }

  Future<int> saveVendor(VendorParty vendor) async {
    final db = await database;
    if (vendor.id == null) {
      return db.insert('vendors', vendor.toDb());
    }
    return db.update(
      'vendors',
      vendor.toDb(),
      where: 'id = ?',
      whereArgs: [vendor.id],
    );
  }

  Future<void> deleteVendor(int id) async {
    final db = await database;
    await db.delete('vendors', where: 'id = ?', whereArgs: [id]);
  }

  Future<void> recordVendorPayment(int vendorId, double amount) async {
    final db = await database;
    await db.transaction((txn) async {
      final rows =
          await txn.query('vendors', where: 'id = ?', whereArgs: [vendorId]);
      if (rows.isEmpty) return;
      final vendor = VendorParty.fromDb(rows.first);
      final updated =
          (vendor.payableBalance - amount).clamp(0.0, double.infinity);
      await txn.update(
        'vendors',
        {'payable_balance': updated},
        where: 'id = ?',
        whereArgs: [vendorId],
      );
    });
  }

  // ===================== SALES =====================
  Future<List<SaleOrder>> getSales() async {
    final db = await database;
    final rows = await db.query('sales', orderBy: 'sale_date DESC, id DESC');
    return rows.map(SaleOrder.fromDb).toList();
  }

  Future<int> createSaleOrder(SaleOrder order) async {
    final db = await database;
    return db.transaction((txn) => _insertSaleInTxn(txn, order));
  }

  Future<void> updateSaleOrder(SaleOrder oldOrder, SaleOrder newOrder) async {
    final db = await database;
    await db.transaction((txn) async {
      await _revertSaleInTxn(txn, oldOrder);
      await _applySaleInTxn(txn, newOrder, existingId: oldOrder.id!);
    });
  }

  Future<int> _insertSaleInTxn(Transaction txn, SaleOrder order) async {
    for (final item in order.items) {
      final pRows = await txn.query(
        'products',
        where: 'id = ?',
        whereArgs: [item.productId],
      );
      if (pRows.isEmpty) {
        throw Exception('Product "${item.productName}" no longer exists.');
      }
      final prod = PlywoodProduct.fromDb(pRows.first);
      if (prod.stockQty < item.quantity) {
        throw Exception(
            'Insufficient stock for ${prod.name}. Available: ${prod.stockQty}, Requested: ${item.quantity}');
      }
      await txn.update(
        'products',
        {
          'stock_qty': prod.stockQty - item.quantity,
          'updated_at': DateTime.now().toIso8601String(),
        },
        where: 'id = ?',
        whereArgs: [prod.id],
      );
    }

    final saleId = await txn.insert('sales', order.toDb());
    await _recordSaleMovementsAndBalanceInTxn(txn, order, saleId);
    return saleId;
  }

  Future<void> _applySaleInTxn(Transaction txn, SaleOrder order,
      {required int existingId}) async {
    for (final item in order.items) {
      final pRows = await txn.query(
        'products',
        where: 'id = ?',
        whereArgs: [item.productId],
      );
      if (pRows.isEmpty) {
        throw Exception('Product "${item.productName}" no longer exists.');
      }
      final prod = PlywoodProduct.fromDb(pRows.first);
      if (prod.stockQty < item.quantity) {
        throw Exception(
            'Insufficient stock for ${prod.name}. Available: ${prod.stockQty}, Requested: ${item.quantity}');
      }
      await txn.update(
        'products',
        {
          'stock_qty': prod.stockQty - item.quantity,
          'updated_at': DateTime.now().toIso8601String(),
        },
        where: 'id = ?',
        whereArgs: [prod.id],
      );
    }

    final map = order.toDb()..['id'] = existingId;
    await txn.update('sales', map, where: 'id = ?', whereArgs: [existingId]);
    await _recordSaleMovementsAndBalanceInTxn(txn, order, existingId);
  }

  Future<void> _recordSaleMovementsAndBalanceInTxn(
      Transaction txn, SaleOrder order, int saleId) async {
    for (final item in order.items) {
      final pRows = await txn.query(
        'products',
        where: 'id = ?',
        whereArgs: [item.productId],
      );
      final prod = PlywoodProduct.fromDb(pRows.first);
      await txn.insert(
        'stock_movements',
        StockMovement(
          productId: item.productId,
          productName: item.productName,
          type: 'OUT',
          quantity: item.quantity,
          sqFtTotal: item.totalSqFt,
          godownLocation: prod.godownLocation,
          referenceType: 'SALE',
          referenceId: saleId,
          referenceCode: order.invoiceNo,
          partyName: order.clientName,
          notes: 'Sale Invoice ${order.invoiceNo}',
          createdBy: order.createdBy,
          createdAt: order.saleDate,
        ).toDb(),
      );
    }

    if (order.clientId != null && order.dueAmount > 0) {
      final cRows = await txn.query(
        'clients',
        where: 'id = ?',
        whereArgs: [order.clientId],
      );
      if (cRows.isNotEmpty) {
        final client = ClientParty.fromDb(cRows.first);
        await txn.update(
          'clients',
          {'outstanding_balance': client.outstandingBalance + order.dueAmount},
          where: 'id = ?',
          whereArgs: [client.id],
        );
      }
    }
  }

  Future<void> _revertSaleInTxn(Transaction txn, SaleOrder order) async {
    for (final item in order.items) {
      final pRows = await txn.query(
        'products',
        where: 'id = ?',
        whereArgs: [item.productId],
      );
      if (pRows.isNotEmpty) {
        final prod = PlywoodProduct.fromDb(pRows.first);
        await txn.update(
          'products',
          {
            'stock_qty': prod.stockQty + item.quantity,
            'updated_at': DateTime.now().toIso8601String(),
          },
          where: 'id = ?',
          whereArgs: [prod.id],
        );
      }
    }
    if (order.clientId != null && order.dueAmount > 0) {
      final cRows = await txn.query(
        'clients',
        where: 'id = ?',
        whereArgs: [order.clientId],
      );
      if (cRows.isNotEmpty) {
        final client = ClientParty.fromDb(cRows.first);
        await txn.update(
          'clients',
          {
            'outstanding_balance': (client.outstandingBalance - order.dueAmount)
                .clamp(0.0, double.infinity),
          },
          where: 'id = ?',
          whereArgs: [client.id],
        );
      }
    }
    await txn.delete(
      'stock_movements',
      where: 'reference_type = ? AND reference_id = ?',
      whereArgs: ['SALE', order.id],
    );
  }

  Future<void> collectSalePayment(SaleOrder order, double paymentAmount) async {
    final db = await database;
    await db.transaction((txn) async {
      final newPaid =
          (order.paidAmount + paymentAmount).clamp(0.0, order.totalAmount);
      final newStatus = newPaid >= order.totalAmount - 0.01
          ? 'Paid'
          : newPaid > 0
              ? 'Partial'
              : 'Pending';

      await txn.update(
        'sales',
        {
          'paid_amount': newPaid,
          'payment_status': newStatus,
        },
        where: 'id = ?',
        whereArgs: [order.id],
      );

      if (order.clientId != null) {
        final cRows = await txn.query(
          'clients',
          where: 'id = ?',
          whereArgs: [order.clientId],
        );
        if (cRows.isNotEmpty) {
          final client = ClientParty.fromDb(cRows.first);
          final updatedBal = (client.outstandingBalance - paymentAmount)
              .clamp(0.0, double.infinity);
          await txn.update(
            'clients',
            {'outstanding_balance': updatedBal},
            where: 'id = ?',
            whereArgs: [client.id],
          );
        }
      }
    });
  }

  Future<void> deleteSaleOrder(SaleOrder order) async {
    final db = await database;
    await db.transaction((txn) async {
      await _revertSaleInTxn(txn, order);
      await txn.delete('sales', where: 'id = ?', whereArgs: [order.id]);
    });
  }

  // ===================== PURCHASES =====================
  Future<List<PurchaseOrder>> getPurchases() async {
    final db = await database;
    final rows =
        await db.query('purchases', orderBy: 'purchase_date DESC, id DESC');
    return rows.map(PurchaseOrder.fromDb).toList();
  }

  Future<int> createPurchaseOrder(PurchaseOrder order) async {
    final db = await database;
    return db.transaction((txn) async {
      for (final item in order.items) {
        final pRows = await txn.query(
          'products',
          where: 'id = ?',
          whereArgs: [item.productId],
        );
        if (pRows.isEmpty) {
          throw Exception('Product "${item.productName}" not found.');
        }
        final prod = PlywoodProduct.fromDb(pRows.first);
        await txn.update(
          'products',
          {
            'stock_qty': prod.stockQty + item.quantity,
            'purchase_rate':
                item.unitRate > 0 ? item.unitRate : prod.purchaseRate,
            'updated_at': DateTime.now().toIso8601String(),
          },
          where: 'id = ?',
          whereArgs: [prod.id],
        );
      }

      final purchaseId = await txn.insert('purchases', order.toDb());
      await _recordPurchaseMovementsAndBalanceInTxn(txn, order, purchaseId);
      return purchaseId;
    });
  }

  Future<void> updatePurchaseOrder(
      PurchaseOrder oldOrder, PurchaseOrder newOrder) async {
    final db = await database;
    await db.transaction((txn) async {
      await _revertPurchaseInTxn(txn, oldOrder);

      for (final item in newOrder.items) {
        final pRows = await txn.query(
          'products',
          where: 'id = ?',
          whereArgs: [item.productId],
        );
        if (pRows.isEmpty) {
          throw Exception('Product "${item.productName}" not found.');
        }
        final prod = PlywoodProduct.fromDb(pRows.first);
        await txn.update(
          'products',
          {
            'stock_qty': prod.stockQty + item.quantity,
            'purchase_rate':
                item.unitRate > 0 ? item.unitRate : prod.purchaseRate,
            'updated_at': DateTime.now().toIso8601String(),
          },
          where: 'id = ?',
          whereArgs: [prod.id],
        );
      }

      final map = newOrder.toDb()..['id'] = oldOrder.id;
      await txn.update('purchases', map,
          where: 'id = ?', whereArgs: [oldOrder.id]);
      await _recordPurchaseMovementsAndBalanceInTxn(
          txn, newOrder, oldOrder.id!);
    });
  }

  Future<void> _recordPurchaseMovementsAndBalanceInTxn(
      Transaction txn, PurchaseOrder order, int purchaseId) async {
    for (final item in order.items) {
      await txn.insert(
        'stock_movements',
        StockMovement(
          productId: item.productId,
          productName: item.productName,
          type: 'IN',
          quantity: item.quantity,
          sqFtTotal: item.totalSqFt,
          godownLocation: order.godownLocation,
          referenceType: 'PURCHASE',
          referenceId: purchaseId,
          referenceCode: order.billNo,
          partyName: order.vendorName,
          notes: 'Purchase Bill ${order.billNo}',
          createdBy: order.createdBy,
          createdAt: order.purchaseDate,
        ).toDb(),
      );
    }

    if (order.vendorId != null && order.dueAmount > 0) {
      final vRows = await txn.query(
        'vendors',
        where: 'id = ?',
        whereArgs: [order.vendorId],
      );
      if (vRows.isNotEmpty) {
        final vendor = VendorParty.fromDb(vRows.first);
        await txn.update(
          'vendors',
          {'payable_balance': vendor.payableBalance + order.dueAmount},
          where: 'id = ?',
          whereArgs: [vendor.id],
        );
      }
    }
  }

  Future<void> _revertPurchaseInTxn(
      Transaction txn, PurchaseOrder order) async {
    for (final item in order.items) {
      final pRows = await txn.query(
        'products',
        where: 'id = ?',
        whereArgs: [item.productId],
      );
      if (pRows.isNotEmpty) {
        final prod = PlywoodProduct.fromDb(pRows.first);
        await txn.update(
          'products',
          {
            'stock_qty': (prod.stockQty - item.quantity).clamp(0, 9999999),
            'updated_at': DateTime.now().toIso8601String(),
          },
          where: 'id = ?',
          whereArgs: [prod.id],
        );
      }
    }
    if (order.vendorId != null && order.dueAmount > 0) {
      final vRows = await txn.query(
        'vendors',
        where: 'id = ?',
        whereArgs: [order.vendorId],
      );
      if (vRows.isNotEmpty) {
        final vendor = VendorParty.fromDb(vRows.first);
        await txn.update(
          'vendors',
          {
            'payable_balance': (vendor.payableBalance - order.dueAmount)
                .clamp(0.0, double.infinity),
          },
          where: 'id = ?',
          whereArgs: [vendor.id],
        );
      }
    }
    await txn.delete(
      'stock_movements',
      where: 'reference_type = ? AND reference_id = ?',
      whereArgs: ['PURCHASE', order.id],
    );
  }

  Future<void> payPurchaseOrder(
      PurchaseOrder order, double paymentAmount) async {
    final db = await database;
    await db.transaction((txn) async {
      final newPaid =
          (order.paidAmount + paymentAmount).clamp(0.0, order.totalAmount);
      final newStatus = newPaid >= order.totalAmount - 0.01
          ? 'Paid'
          : newPaid > 0
              ? 'Partial'
              : 'Pending';

      await txn.update(
        'purchases',
        {
          'paid_amount': newPaid,
          'payment_status': newStatus,
        },
        where: 'id = ?',
        whereArgs: [order.id],
      );

      if (order.vendorId != null) {
        final vRows = await txn.query(
          'vendors',
          where: 'id = ?',
          whereArgs: [order.vendorId],
        );
        if (vRows.isNotEmpty) {
          final vendor = VendorParty.fromDb(vRows.first);
          final updatedBal = (vendor.payableBalance - paymentAmount)
              .clamp(0.0, double.infinity);
          await txn.update(
            'vendors',
            {'payable_balance': updatedBal},
            where: 'id = ?',
            whereArgs: [vendor.id],
          );
        }
      }
    });
  }

  Future<void> deletePurchaseOrder(PurchaseOrder order) async {
    final db = await database;
    await db.transaction((txn) async {
      await _revertPurchaseInTxn(txn, order);
      await txn.delete('purchases', where: 'id = ?', whereArgs: [order.id]);
    });
  }

  // ===================== CATEGORIES =====================
  Future<List<ProductCategory>> getCategories() async {
    final db = await database;
    final rows = await db.query('categories', orderBy: 'id ASC');
    return rows.map(ProductCategory.fromDb).toList();
  }

  Future<int> saveCategory(ProductCategory category,
      {String? previousName}) async {
    final db = await database;
    return db.transaction((txn) async {
      if (category.id == null) {
        return txn.insert('categories', category.toDb());
      }
      final updated = await txn.update(
        'categories',
        category.toDb(),
        where: 'id = ?',
        whereArgs: [category.id],
      );
      if (previousName != null && previousName != category.name) {
        await txn.update(
          'products',
          {'category': category.name},
          where: 'category = ?',
          whereArgs: [previousName],
        );
      }
      return updated;
    });
  }

  Future<void> deleteCategory(int id, {String? reassignCategoryName}) async {
    final db = await database;
    await db.transaction((txn) async {
      final rows =
          await txn.query('categories', where: 'id = ?', whereArgs: [id]);
      if (rows.isNotEmpty && reassignCategoryName != null) {
        final oldName = rows.first['name'] as String;
        await txn.update(
          'products',
          {'category': reassignCategoryName},
          where: 'category = ?',
          whereArgs: [oldName],
        );
      }
      await txn.delete('categories', where: 'id = ?', whereArgs: [id]);
    });
  }

  // ===================== BRANDS =====================
  Future<List<BrandItem>> getBrands() async {
    final db = await database;
    final rows = await db.query('brands', orderBy: 'name ASC');
    return rows.map(BrandItem.fromDb).toList();
  }

  Future<int> saveBrand(BrandItem brand, {String? previousName}) async {
    final db = await database;
    return db.transaction((txn) async {
      if (brand.id == null) {
        return txn.insert('brands', brand.toDb());
      }
      final updated = await txn.update(
        'brands',
        brand.toDb(),
        where: 'id = ?',
        whereArgs: [brand.id],
      );
      if (previousName != null && previousName != brand.name) {
        await txn.update(
          'products',
          {'brand': brand.name},
          where: 'brand = ?',
          whereArgs: [previousName],
        );
      }
      return updated;
    });
  }

  Future<void> deleteBrand(int id, {String? reassignBrandName}) async {
    final db = await database;
    await db.transaction((txn) async {
      final rows = await txn.query('brands', where: 'id = ?', whereArgs: [id]);
      if (rows.isNotEmpty && reassignBrandName != null) {
        final oldName = rows.first['name'] as String;
        await txn.update(
          'products',
          {'brand': reassignBrandName},
          where: 'brand = ?',
          whereArgs: [oldName],
        );
      }
      await txn.delete('brands', where: 'id = ?', whereArgs: [id]);
    });
  }

  // ===================== SETTINGS =====================
  Future<Map<String, String>> getSettings() async {
    final db = await database;
    final rows = await db.query('app_settings');
    return {
      for (final row in rows) row['key'] as String: row['value'] as String,
    };
  }

  Future<void> saveSetting(String key, String value) async {
    final db = await database;
    await db.insert(
      'app_settings',
      {'key': key, 'value': value},
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  // ===================== BACKUP & RESTORE =====================
  Future<Map<String, dynamic>> exportFullSnapshot() async {
    final db = await database;
    return {
      'app': 'PlyStock Pro',
      'schema_version': 4,
      'exported_at': DateTime.now().toIso8601String(),
      'data': {
        'users': await db.query('users'),
        'categories': await db.query('categories'),
        'brands': await db.query('brands'),
        'products': await db.query('products'),
        'stock_movements': await db.query('stock_movements'),
        'clients': await db.query('clients'),
        'vendors': await db.query('vendors'),
        'sales': await db.query('sales'),
        'purchases': await db.query('purchases'),
        'app_settings': await db.query('app_settings'),
      },
    };
  }

  Future<void> restoreFullSnapshot(Map<String, dynamic> snapshot) async {
    if (snapshot['app'] != 'PlyStock Pro' || snapshot['data'] is! Map) {
      throw Exception('Invalid PlyStock Pro backup file.');
    }
    final data = snapshot['data'] as Map<String, dynamic>;
    final db = await database;

    await db.transaction((txn) async {
      const tables = [
        'users',
        'categories',
        'brands',
        'products',
        'stock_movements',
        'clients',
        'vendors',
        'sales',
        'purchases',
        'app_settings',
      ];
      for (final table in tables) {
        await txn.delete(table);
        final rows = data[table] as List<dynamic>? ?? [];
        for (final row in rows) {
          await txn.insert(table, Map<String, dynamic>.from(row as Map));
        }
      }
    });
  }

  Future<void> clearBusinessDataKeepUsers() async {
    final db = await database;
    await db.transaction((txn) async {
      await txn.delete('stock_movements');
      await txn.delete('sales');
      await txn.delete('purchases');
      await txn.delete('products');
      await txn.delete('clients');
      await txn.delete('vendors');
    });
  }

  // ===================== CLOUD SYNC HELPERS =====================
  Future<Map<String, dynamic>> exportCloudState() async {
    final db = await database;
    final allSettings = await db.query('app_settings');
    final sharedSettings = allSettings.where((row) {
      final k = row['key'] as String? ?? '';
      return !k.startsWith('demo_') && !k.startsWith('sync_');
    }).toList();

    return {
      'users': await db.query('users'),
      'categories': await db.query('categories'),
      'brands': await db.query('brands'),
      'products': await db.query('products'),
      'stock_movements': await db.query('stock_movements'),
      'sales': await db.query('sales'),
      'shared_settings': sharedSettings,
    };
  }

  Future<void> applyCloudState(Map<String, dynamic> data) async {
    final db = await database;
    await db.transaction((txn) async {
      const tables = [
        'users',
        'categories',
        'brands',
        'products',
        'stock_movements',
        'sales',
      ];
      for (final table in tables) {
        if (data.containsKey(table)) {
          await txn.delete(table);
          final raw = data[table];
          final List<dynamic> rows = raw is List
              ? raw
              : raw is Map
                  ? raw.values.toList()
                  : [];
          for (final row in rows) {
            if (row is Map) {
              await txn.insert(
                table,
                Map<String, dynamic>.from(
                  row.map((k, v) => MapEntry(k.toString(), v)),
                ),
                conflictAlgorithm: ConflictAlgorithm.replace,
              );
            }
          }
        }
      }
      final sharedSettings = data['shared_settings'];
      if (sharedSettings is List) {
        for (final row in sharedSettings) {
          if (row is Map) {
            final k = row['key']?.toString() ?? '';
            if (k.isNotEmpty && !k.startsWith('demo_') && !k.startsWith('sync_')) {
              await txn.insert(
                'app_settings',
                {'key': k, 'value': row['value']?.toString() ?? ''},
                conflictAlgorithm: ConflictAlgorithm.replace,
              );
            }
          }
        }
      }
    });
  }
}
