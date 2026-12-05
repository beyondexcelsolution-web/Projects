import 'dart:convert';
import 'dart:io';
import '../database/db_helper.dart';
import '../models/product.dart';
import '../models/invoice.dart';
import '../models/invoice_item.dart';

class FirebaseSyncResult {
  final bool success;
  final int count;
  final String message;

  FirebaseSyncResult({
    required this.success,
    required this.count,
    required this.message,
  });
}

class FirebaseSyncService {
  static const String databaseUrl = 'https://kirana-pos-live-default-rtdb.firebaseio.com';
  static const String keyLastCloudSync = 'firebase_last_cloud_sync';

  /// Get Store Key (Sanitized phone number or fallback store key)
  static Future<String> getStoreKey() async {
    final explicitKey = await DatabaseHelper.instance.getSetting('firebase_store_key', defaultValue: '');
    if (explicitKey.isNotEmpty) return explicitKey;
    final phone = await DatabaseHelper.instance.getSetting('store_phone', defaultValue: '9876543210');
    final clean = phone.replaceAll(RegExp(r'[^a-zA-Z0-9]'), '').trim();
    return clean.isNotEmpty ? clean : '9876543210';
  }

  /// 1. OWNER: Upload entire local inventory to Firebase Cloud
  static Future<FirebaseSyncResult> uploadAllProductsToFirebase() async {
    HttpClient? client;
    try {
      final storeKey = await getStoreKey();
      final products = await DatabaseHelper.instance.getAllProducts();
      final storeName = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Kirana Store');
      final storePhone = await DatabaseHelper.instance.getSetting('store_phone', defaultValue: '9876543210');

      final Map<String, dynamic> productsMap = {};
      for (final p in products) {
        // Sanitize barcode as Firebase key
        final key = p.barcode.replaceAll(RegExp(r'[\.\#\$\/\[\]]'), '_');
        productsMap[key] = {
          'barcode': p.barcode,
          'name': p.name,
          'costPrice': p.costPrice,
          'sellingPrice': p.sellingPrice,
          'sksPrice': p.sksPrice,
          'billingRateType': p.billingRateType,
          'stockQuantity': p.stockQuantity,
          'unit': p.unit,
          'category': p.category,
          'partyName': p.partyName,
          'minStockAlert': p.minStockAlert,
          'updatedAt': DateTime.now().toIso8601String(),
        };
      }

      client = HttpClient()..connectionTimeout = const Duration(seconds: 8);
      
      // Upload store info
      final infoUri = Uri.parse('$databaseUrl/stores/$storeKey/info.json');
      final infoReq = await client.putUrl(infoUri);
      infoReq.headers.contentType = ContentType.json;
      infoReq.write(jsonEncode({
        'storeName': storeName,
        'storePhone': storePhone,
        'totalProducts': products.length,
        'lastUpdated': DateTime.now().toIso8601String(),
      }));
      await infoReq.close();

      // Upload products map
      final prodUri = Uri.parse('$databaseUrl/stores/$storeKey/products.json');
      final prodReq = await client.putUrl(prodUri);
      prodReq.headers.contentType = ContentType.json;
      prodReq.write(jsonEncode(productsMap));
      final prodResp = await prodReq.close();

      if (prodResp.statusCode == HttpStatus.ok) {
        final nowStr = DateTime.now().toLocal().toString().substring(0, 19);
        await DatabaseHelper.instance.setSetting(keyLastCloudSync, nowStr);
        return FirebaseSyncResult(
          success: true,
          count: products.length,
          message: '✓ ${products.length} Products Synced Live to Firebase Cloud! ($nowStr)',
        );
      } else {
        return FirebaseSyncResult(
          success: false,
          count: 0,
          message: 'Firebase Error: HTTP ${prodResp.statusCode}',
        );
      }
    } catch (e) {
      return FirebaseSyncResult(
        success: false,
        count: 0,
        message: 'Firebase Sync Error: $e',
      );
    } finally {
      client?.close(force: true);
    }
  }

  /// 2. STAFF / OWNER: Download latest products and stock from Firebase Cloud
  static Future<FirebaseSyncResult> downloadAllProductsFromFirebase() async {
    HttpClient? client;
    try {
      final storeKey = await getStoreKey();
      client = HttpClient()..connectionTimeout = const Duration(seconds: 8);

      final uri = Uri.parse('$databaseUrl/stores/$storeKey/products.json');
      final req = await client.getUrl(uri);
      final resp = await req.close();

      if (resp.statusCode == HttpStatus.ok) {
        final body = await resp.transform(utf8.decoder).join();
        if (body.trim() == 'null' || body.trim().isEmpty) {
          return FirebaseSyncResult(
            success: true,
            count: 0,
            message: 'No products in Cloud yet. Owner can tap "Sync Stock to Cloud".',
          );
        }

        final decoded = jsonDecode(body);
        if (decoded is Map) {
          final List<Product> fetched = [];
          decoded.forEach((key, val) {
            if (val is Map) {
              final sell = ((val['sellingPrice'] ?? val['selling_price'] ?? 0) as num).toDouble();
              final sks = ((val['sksPrice'] ?? val['sks_price'] ?? sell) as num).toDouble();
              final bType = val['billingRateType']?.toString() ?? val['billing_rate_type']?.toString() ?? 'SKS';
              fetched.add(Product(
                barcode: val['barcode']?.toString() ?? key,
                name: val['name']?.toString() ?? 'Product',
                costPrice: ((val['costPrice'] ?? val['cost_price'] ?? 0) as num).toDouble(),
                sellingPrice: sell,
                sksPrice: sks > 0 ? sks : sell,
                billingRateType: bType,
                stockQuantity: ((val['stockQuantity'] ?? val['stock_quantity'] ?? 0) as num).toDouble(),
                unit: val['unit']?.toString() ?? 'Packet',
                category: val['category']?.toString() ?? 'General',
                partyName: val['partyName']?.toString() ?? '',
                minStockAlert: ((val['minStockAlert'] ?? 5) as num).toDouble(),
                createdAt: val['updatedAt']?.toString() ?? DateTime.now().toIso8601String(),
              ));
            }
          });

          if (fetched.isNotEmpty) {
            await DatabaseHelper.instance.upsertProductsBatch(fetched);
            final nowStr = DateTime.now().toLocal().toString().substring(0, 19);
            await DatabaseHelper.instance.setSetting(keyLastCloudSync, nowStr);

            return FirebaseSyncResult(
              success: true,
              count: fetched.length,
              message: '✓ Synced ${fetched.length} Products & Stock Live from Firebase Cloud!',
            );
          }
        }
      }

      return FirebaseSyncResult(
        success: false,
        count: 0,
        message: 'Could not fetch from Cloud: HTTP ${resp.statusCode}',
      );
    } catch (e) {
      return FirebaseSyncResult(
        success: false,
        count: 0,
        message: 'Cloud Sync Error: $e',
      );
    } finally {
      client?.close(force: true);
    }
  }

  /// 3. SINGLE PRODUCT SYNC: When Owner adds or updates a product
  static Future<bool> syncSingleProduct(Product product) async {
    HttpClient? client;
    try {
      final storeKey = await getStoreKey();
      final key = product.barcode.replaceAll(RegExp(r'[\.\#\$\/\[\]]'), '_');

      client = HttpClient()..connectionTimeout = const Duration(seconds: 8);
      final uri = Uri.parse('$databaseUrl/stores/$storeKey/products/$key.json');
      final req = await client.putUrl(uri);
      req.headers.contentType = ContentType.json;
      req.write(jsonEncode({
        'barcode': product.barcode,
        'name': product.name,
        'costPrice': product.costPrice,
        'sellingPrice': product.sellingPrice,
        'sksPrice': product.sksPrice,
        'billingRateType': product.billingRateType,
        'stockQuantity': product.stockQuantity,
        'unit': product.unit,
        'category': product.category,
        'partyName': product.partyName,
        'minStockAlert': product.minStockAlert,
        'updatedAt': DateTime.now().toIso8601String(),
      }));
      final resp = await req.close();
      await resp.drain();
      return resp.statusCode == HttpStatus.ok;
    } catch (_) {
      return false;
    } finally {
      client?.close(force: true);
    }
  }

  /// 3B. LIVE CLOUD FALLBACK: When cashier scans a barcode not yet in local SQLite,
  /// fetch immediately from Firebase Cloud so cashier never gets blocked!
  static Future<Product?> fetchSingleProductFromFirebase(String barcode) async {
    HttpClient? client;
    try {
      final storeKey = await getStoreKey();
      final key = barcode.trim().replaceAll(RegExp(r'[\.\#\$\/\[\]]'), '_');

      client = HttpClient()..connectionTimeout = const Duration(seconds: 4);
      final uri = Uri.parse('$databaseUrl/stores/$storeKey/products/$key.json');
      final req = await client.getUrl(uri);
      final resp = await req.close();

      if (resp.statusCode == HttpStatus.ok) {
        final body = await resp.transform(utf8.decoder).join();
        if (body.trim() != 'null' && body.trim().isNotEmpty) {
          final val = jsonDecode(body);
          if (val is Map) {
            final sell = ((val['sellingPrice'] ?? val['selling_price'] ?? 0) as num).toDouble();
            final sks = ((val['sksPrice'] ?? val['sks_price'] ?? sell) as num).toDouble();
            final bType = val['billingRateType']?.toString() ?? val['billing_rate_type']?.toString() ?? 'SKS';
            return Product(
              barcode: val['barcode']?.toString() ?? barcode,
              name: val['name']?.toString() ?? 'Product',
              costPrice: ((val['costPrice'] ?? val['cost_price'] ?? 0) as num).toDouble(),
              sellingPrice: sell,
              sksPrice: sks > 0 ? sks : sell,
              billingRateType: bType,
              stockQuantity: ((val['stockQuantity'] ?? val['stock_quantity'] ?? 0) as num).toDouble(),
              unit: val['unit']?.toString() ?? 'Packet',
              category: val['category']?.toString() ?? 'General',
              partyName: val['partyName']?.toString() ?? '',
              minStockAlert: ((val['minStockAlert'] ?? 5) as num).toDouble(),
              createdAt: val['updatedAt']?.toString() ?? DateTime.now().toIso8601String(),
            );
          }
        }
      }
    } catch (_) {
    } finally {
      client?.close(force: true);
    }
    return null;
  }

  /// 3C. DELETE SINGLE PRODUCT: When Owner deletes a product from inventory
  static Future<void> deleteProductFromFirebase(String barcode) async {
    HttpClient? client;
    try {
      final storeKey = await getStoreKey();
      final key = barcode.replaceAll(RegExp(r'[\.\#\$\/\[\]]'), '_');
      client = HttpClient()..connectionTimeout = const Duration(seconds: 5);
      final uri = Uri.parse('$databaseUrl/stores/$storeKey/products/$key.json');
      final req = await client.deleteUrl(uri);
      final resp = await req.close();
      await resp.drain();
    } catch (_) {
    } finally {
      client?.close(force: true);
    }
  }

  /// 4. LIVE INVOICE & STOCK REDUCTION: When Staff or Owner sells items
  static Future<void> syncSaleInvoiceAndDeductStock({
    required Invoice invoice,
    required List<InvoiceItem> items,
  }) async {
    HttpClient? client;
    try {
      final storeKey = await getStoreKey();
      client = HttpClient()..connectionTimeout = const Duration(seconds: 6);

      // A. Push Invoice record to Firebase
      final invKey = invoice.invoiceNumber.replaceAll(RegExp(r'[\.\#\$\/\[\]]'), '_');
      final invUri = Uri.parse('$databaseUrl/stores/$storeKey/invoices/$invKey.json');
      final invReq = await client.putUrl(invUri);
      invReq.headers.contentType = ContentType.json;
      invReq.write(jsonEncode({
        'invoiceNumber': invoice.invoiceNumber,
        'createdAt': invoice.createdAt,
        'customerName': invoice.customerName,
        'customerPhone': invoice.customerPhone,
        'totalAmount': invoice.totalAmount,
        'totalCost': invoice.totalCost,
        'totalProfit': invoice.totalProfit,
        'discount': invoice.discount,
        'paymentMode': invoice.paymentMode,
        'itemCount': items.length,
        'items': items.map((itm) => {
          'barcode': itm.barcode,
          'productName': itm.productName,
          'quantity': itm.quantity,
          'unit': itm.unit,
          'costPrice': itm.costPrice,
          'sellingPrice': itm.sellingPrice,
          'subtotal': itm.subtotal,
        }).toList(),
      }));
      final invResp = await invReq.close();
      await invResp.drain();

      // B. Deduct stock in Firebase for each sold item
      for (final itm in items) {
        if (itm.barcode.isEmpty) continue;
        final pKey = itm.barcode.replaceAll(RegExp(r'[\.\#\$\/\[\]]'), '_');

        // Fetch current cloud stock
        final stockUri = Uri.parse('$databaseUrl/stores/$storeKey/products/$pKey/stockQuantity.json');
        final getReq = await client.getUrl(stockUri);
        final getResp = await getReq.close();

        if (getResp.statusCode == HttpStatus.ok) {
          final body = await getResp.transform(utf8.decoder).join();
          if (body != 'null' && body.isNotEmpty) {
            final currentStock = (num.tryParse(body) ?? 0).toDouble();
            final newStock = (currentStock - itm.quantity);

            // Update new reduced stock in Cloud
            final patchReq = await client.putUrl(stockUri);
            patchReq.headers.contentType = ContentType.json;
            patchReq.write(newStock.toString());
            final patchResp = await patchReq.close();
            await patchResp.drain();
          }
        }
      }

      // C. Update live_stats in Firebase for instantaneous Owner Dashboard sync
      final todayDateStr = invoice.createdAt.length >= 10 ? invoice.createdAt.substring(0, 10) : DateTime.now().toIso8601String().substring(0, 10);
      final statsUri = Uri.parse('$databaseUrl/stores/$storeKey/live_stats.json');
      final getStatsReq = await client.getUrl(statsUri);
      final getStatsResp = await getStatsReq.close();
      double currentSales = 0.0;
      double currentProfit = 0.0;
      double currentCost = 0.0;
      int currentBills = 0;

      if (getStatsResp.statusCode == HttpStatus.ok) {
        final body = await getStatsResp.transform(utf8.decoder).join();
        if (body.trim() != 'null' && body.trim().isNotEmpty) {
          final statsMap = jsonDecode(body);
          if (statsMap is Map<String, dynamic> && statsMap['date'] == todayDateStr) {
            currentSales = ((statsMap['todaySales'] ?? 0) as num).toDouble();
            currentProfit = ((statsMap['todayProfit'] ?? 0) as num).toDouble();
            currentCost = ((statsMap['todayCost'] ?? 0) as num).toDouble();
            currentBills = (statsMap['billCount'] ?? 0) as int;
          }
        }
      }

      final putStatsReq = await client.putUrl(statsUri);
      putStatsReq.headers.contentType = ContentType.json;
      putStatsReq.write(jsonEncode({
        'date': todayDateStr,
        'todaySales': currentSales + invoice.totalAmount,
        'todayProfit': currentProfit + invoice.totalProfit,
        'todayCost': currentCost + invoice.totalCost,
        'billCount': currentBills + 1,
        'lastUpdated': DateTime.now().toIso8601String(),
      }));
      final putStatsResp = await putStatsReq.close();
      await putStatsResp.drain();
    } catch (_) {
      // Offline-safe: non-blocking, cashier will never be delayed
    } finally {
      client?.close(force: true);
    }
  }

  /// Push an edited bill and move today's live totals by the difference only.
  /// Removed lines are already back in local stock; cloud stock is adjusted here.
  static Future<void> syncUpdatedInvoice({
    required Invoice previous,
    required Invoice updated,
    required List<InvoiceItem> previousItems,
    required List<InvoiceItem> updatedItems,
  }) async {
    HttpClient? client;
    try {
      final storeKey = await getStoreKey();
      client = HttpClient()..connectionTimeout = const Duration(seconds: 6);

      final invKey = updated.invoiceNumber.replaceAll(RegExp(r'[\.\#\$\/\[\]]'), '_');
      final invUri = Uri.parse('$databaseUrl/stores/$storeKey/invoices/$invKey.json');

      if (updatedItems.isEmpty) {
        final delReq = await client.deleteUrl(invUri);
        final delResp = await delReq.close();
        await delResp.drain();
        await _applyStockDelta(client, storeKey, _quantityByBarcode(previousItems), const {});
        await _adjustLiveStats(
          client,
          storeKey,
          salesDelta: -previous.totalAmount,
          profitDelta: -previous.totalProfit,
          costDelta: -previous.totalCost,
          billDelta: -1,
          billDay: previous.createdAt,
        );
        return;
      }

      final invReq = await client.putUrl(invUri);
      invReq.headers.contentType = ContentType.json;
      invReq.write(jsonEncode({
        'invoiceNumber': updated.invoiceNumber,
        'createdAt': updated.createdAt,
        'customerName': updated.customerName,
        'customerPhone': updated.customerPhone,
        'totalAmount': updated.totalAmount,
        'totalCost': updated.totalCost,
        'totalProfit': updated.totalProfit,
        'discount': updated.discount,
        'paymentMode': updated.paymentMode,
        'itemCount': updatedItems.length,
        'items': updatedItems.map((itm) => {
          'barcode': itm.barcode,
          'productName': itm.productName,
          'productId': itm.productId,
          'quantity': itm.quantity,
          'unit': itm.unit,
          'costPrice': itm.costPrice,
          'sellingPrice': itm.sellingPrice,
          'subtotal': itm.subtotal,
        }).toList(),
      }));
      final invResp = await invReq.close();
      await invResp.drain();

      await _applyStockDelta(
        client,
        storeKey,
        _quantityByBarcode(previousItems),
        _quantityByBarcode(updatedItems),
      );

      await _adjustLiveStats(
        client,
        storeKey,
        salesDelta: updated.totalAmount - previous.totalAmount,
        profitDelta: updated.totalProfit - previous.totalProfit,
        costDelta: updated.totalCost - previous.totalCost,
        billDelta: 0,
        billDay: updated.createdAt,
      );
    } catch (_) {
    } finally {
      client?.close(force: true);
    }
  }

  static Future<void> _adjustLiveStats(
    HttpClient client,
    String storeKey, {
    required double salesDelta,
    required double profitDelta,
    required double costDelta,
    required int billDelta,
    required String billDay,
  }) async {
    final today = DateTime.now().toIso8601String().substring(0, 10);
    final day = billDay.length >= 10 ? billDay.substring(0, 10) : today;
    if (day != today) return;
    if (salesDelta == 0 && profitDelta == 0 && costDelta == 0 && billDelta == 0) return;

    final statsUri = Uri.parse('$databaseUrl/stores/$storeKey/live_stats.json');
    final getStatsReq = await client.getUrl(statsUri);
    final getStatsResp = await getStatsReq.close();
    if (getStatsResp.statusCode != HttpStatus.ok) return;
    final body = await getStatsResp.transform(utf8.decoder).join();
    if (body.trim() == 'null' || body.trim().isEmpty) return;
    final statsMap = jsonDecode(body);
    if (statsMap is! Map || statsMap['date'] != today) return;

    final nextBills = ((statsMap['billCount'] ?? 0) as num).toInt() + billDelta;
    final putStatsReq = await client.putUrl(statsUri);
    putStatsReq.headers.contentType = ContentType.json;
    putStatsReq.write(jsonEncode({
      'date': today,
      'todaySales': ((statsMap['todaySales'] ?? 0) as num).toDouble() + salesDelta,
      'todayProfit': ((statsMap['todayProfit'] ?? 0) as num).toDouble() + profitDelta,
      'todayCost': ((statsMap['todayCost'] ?? 0) as num).toDouble() + costDelta,
      'billCount': nextBills < 0 ? 0 : nextBills,
      'lastUpdated': DateTime.now().toIso8601String(),
    }));
    final putStatsResp = await putStatsReq.close();
    await putStatsResp.drain();
  }

  static Map<String, double> _quantityByBarcode(List<InvoiceItem> items) {
    final map = <String, double>{};
    for (final item in items) {
      if (item.barcode.isEmpty) continue;
      map[item.barcode] = (map[item.barcode] ?? 0) + item.quantity;
    }
    return map;
  }

  /// Cloud stock += (oldQty - newQty) for each barcode.
  static Future<void> _applyStockDelta(
    HttpClient client,
    String storeKey,
    Map<String, double> previousQty,
    Map<String, double> updatedQty,
  ) async {
    final barcodes = {...previousQty.keys, ...updatedQty.keys};
    for (final barcode in barcodes) {
      final delta = (previousQty[barcode] ?? 0) - (updatedQty[barcode] ?? 0);
      if (delta == 0) continue;
      final pKey = barcode.replaceAll(RegExp(r'[\.\#\$\/\[\]]'), '_');
      final stockUri = Uri.parse('$databaseUrl/stores/$storeKey/products/$pKey/stockQuantity.json');
      final getReq = await client.getUrl(stockUri);
      final getResp = await getReq.close();
      if (getResp.statusCode != HttpStatus.ok) continue;
      final body = await getResp.transform(utf8.decoder).join();
      if (body == 'null' || body.isEmpty) continue;
      final currentStock = num.tryParse(body);
      if (currentStock == null) continue;
      final patchReq = await client.putUrl(stockUri);
      patchReq.headers.contentType = ContentType.json;
      patchReq.write((currentStock.toDouble() + delta).toString());
      final patchResp = await patchReq.close();
      await patchResp.drain();
    }
  }

  /// 6. Download live stats from Firebase directly for instantaneous Dashboard card updates
  static Future<Map<String, dynamic>?> downloadLiveStatsFromFirebase() async {
    HttpClient? client;
    try {
      final storeKey = await getStoreKey();
      client = HttpClient()..connectionTimeout = const Duration(seconds: 5);
      final statsUri = Uri.parse('$databaseUrl/stores/$storeKey/live_stats.json');
      final req = await client.getUrl(statsUri);
      final resp = await req.close();
      if (resp.statusCode == HttpStatus.ok) {
        final body = await resp.transform(utf8.decoder).join();
        if (body.trim() != 'null' && body.trim().isNotEmpty) {
          final decoded = jsonDecode(body);
          if (decoded is Map<String, dynamic>) {
            final todayDate = DateTime.now().toIso8601String().substring(0, 10);
            if (decoded['date'] == todayDate) {
              return decoded;
            }
          }
        }
      }
    } catch (_) {} finally {
      client?.close(force: true);
    }
    return null;
  }

  /// 5. OWNER / ADMIN: Download all counter sales/invoices from Firebase Cloud
  static Future<FirebaseSyncResult> downloadAllInvoicesFromFirebase() async {
    HttpClient? client;
    try {
      final storeKey = await getStoreKey();
      client = HttpClient()..connectionTimeout = const Duration(seconds: 8);

      final uri = Uri.parse('$databaseUrl/stores/$storeKey/invoices.json');
      final req = await client.getUrl(uri);
      final resp = await req.close();

      if (resp.statusCode == HttpStatus.ok) {
        final body = await resp.transform(utf8.decoder).join();
        if (body.trim() == 'null' || body.trim().isEmpty) {
          return FirebaseSyncResult(
            success: true,
            count: 0,
            message: 'No counter invoices in Cloud yet.',
          );
        }

        final decoded = jsonDecode(body);
        if (decoded is Map<String, dynamic>) {
          final List<Map<String, dynamic>> invoiceList = [];
          decoded.forEach((key, val) {
            if (val is Map<String, dynamic>) {
              invoiceList.add(val);
            }
          });

          if (invoiceList.isNotEmpty) {
            final importedCount = await DatabaseHelper.instance.upsertInvoicesBatch(invoiceList);
            return FirebaseSyncResult(
              success: true,
              count: importedCount,
              message: '✓ Synced $importedCount new Invoices from Counter Live!',
            );
          }
        }
      }

      return FirebaseSyncResult(
        success: false,
        count: 0,
        message: 'Could not fetch invoices: HTTP ${resp.statusCode}',
      );
    } catch (e) {
      return FirebaseSyncResult(
        success: false,
        count: 0,
        message: 'Cloud Invoice Sync Error: $e',
      );
    } finally {
      client?.close(force: true);
    }
  }
}
