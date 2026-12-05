import 'dart:convert';
import 'dart:io';
import 'package:file_picker/file_picker.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import '../database/db_helper.dart';
import '../models/product.dart';

class P2PSyncResult {
  final bool success;
  final int count;
  final String message;

  P2PSyncResult({
    required this.success,
    required this.count,
    required this.message,
  });
}

class P2PSyncService {
  static const int defaultPort = 8080;
  static HttpServer? _server;
  static bool _isServerRunning = false;

  /// Get Wi-Fi or Mobile Hotspot IP of this device
  static Future<String?> getLocalIp() async {
    try {
      final interfaces = await NetworkInterface.list(
        includeLoopback: false,
        type: InternetAddressType.IPv4,
      );
      for (final iface in interfaces) {
        for (final addr in iface.addresses) {
          if (!addr.isLoopback && !addr.isLinkLocal) {
            return addr.address;
          }
        }
      }
    } catch (_) {}
    return null;
  }

  /// Start Local HTTP Server on Owner Phone to serve inventory to Staff phone
  static Future<void> startOwnerServer() async {
    if (_isServerRunning && _server != null) return;
    try {
      _server = await HttpServer.bind(InternetAddress.anyIPv4, defaultPort, shared: true);
      _isServerRunning = true;

      _server!.listen((HttpRequest request) async {
        // Enable CORS
        request.response.headers.add('Access-Control-Allow-Origin', '*');
        request.response.headers.add('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
        request.response.headers.add('Access-Control-Allow-Headers', '*');

        if (request.method == 'OPTIONS') {
          request.response.statusCode = HttpStatus.ok;
          await request.response.close();
          return;
        }

        if (request.uri.path == '/sync_catalog') {
          final products = await DatabaseHelper.instance.getAllProducts();
          final storeName = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Kirana Store');
          final storePhone = await DatabaseHelper.instance.getSetting('store_phone', defaultValue: '');

          final jsonBody = jsonEncode({
            'storeName': storeName,
            'storePhone': storePhone,
            'count': products.length,
            'timestamp': DateTime.now().toIso8601String(),
            'products': products.map((p) => p.toMap()).toList(),
          });

          request.response.headers.contentType = ContentType.json;
          request.response.write(jsonBody);
          await request.response.close();
        } else if (request.uri.path == '/ping') {
          request.response.headers.contentType = ContentType.json;
          request.response.write(jsonEncode({'status': 'ONLINE', 'role': 'OWNER'}));
          await request.response.close();
        } else {
          request.response.statusCode = HttpStatus.notFound;
          await request.response.close();
        }
      });
    } catch (_) {
      _isServerRunning = false;
    }
  }

  /// Stop the Local Server
  static Future<void> stopOwnerServer() async {
    try {
      await _server?.close(force: true);
      _server = null;
      _isServerRunning = false;
    } catch (_) {}
  }

  /// Sync Staff Phone from Owner Phone over Local Wi-Fi / Hotspot
  static Future<P2PSyncResult> syncFromOwner({String? overrideIp}) async {
    final targetIp = overrideIp?.trim().isNotEmpty == true
        ? overrideIp!.trim()
        : await DatabaseHelper.instance.getSetting('owner_sync_ip');

    if (targetIp.isEmpty) {
      return P2PSyncResult(
        success: false,
        count: 0,
        message: 'Owner Wi-Fi IP not configured. Scan Owner QR or enter IP manually.',
      );
    }

    HttpClient? client;
    try {
      client = HttpClient();
      client.connectionTimeout = const Duration(seconds: 4);

      final uri = Uri.parse('http://$targetIp:$defaultPort/sync_catalog');
      final request = await client.getUrl(uri).timeout(const Duration(seconds: 5));
      final response = await request.close().timeout(const Duration(seconds: 5));

      if (response.statusCode == HttpStatus.ok) {
        final content = await response.transform(utf8.decoder).join();
        final decoded = jsonDecode(content);

        if (decoded is Map<String, dynamic> && decoded['products'] is List) {
          final rawItems = decoded['products'] as List;
          final products = rawItems.map((e) => parseProductMap(e as Map<String, dynamic>)).toList();

          if (products.isNotEmpty) {
            await DatabaseHelper.instance.upsertProductsBatch(products);
            return P2PSyncResult(
              success: true,
              count: products.length,
              message: '✓ Synced ${products.length} products directly from Owner device over Wi-Fi!',
            );
          }
        }
      }

      return P2PSyncResult(
        success: false,
        count: 0,
        message: 'Could not connect to Owner Phone at $targetIp:$defaultPort. Make sure both phones are on same Wi-Fi / Shop Hotspot.',
      );
    } catch (e) {
      return P2PSyncResult(
        success: false,
        count: 0,
        message: 'Wi-Fi Sync Error: $e. You can also share the catalog file via WhatsApp.',
      );
    } finally {
      client?.close(force: true);
    }
  }

  /// Share inventory file directly via WhatsApp / Bluetooth / QuickShare
  static Future<bool> exportCatalogToShareFile() async {
    try {
      final products = await DatabaseHelper.instance.getAllProducts();
      final storeName = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Kirana Store');
      final dateStr = DateTime.now().toLocal().toString().substring(0, 10);

      final payload = {
        'type': 'KIRANA_CATALOG_EXPORT',
        'storeName': storeName,
        'exportDate': dateStr,
        'count': products.length,
        'products': products.map((p) => p.toMap()).toList(),
      };

      final dir = await getApplicationDocumentsDirectory();
      final file = File('${dir.path}/kirana_stock_catalog.json');
      await file.writeAsString(jsonEncode(payload));

      await Share.shareXFiles(
        [XFile(file.path)],
        text: '🛒 $storeName - Current Stock Catalog (${products.length} items) for Staff Counter Mobile',
        subject: 'Kirana Store Stock Catalog',
      );
      return true;
    } catch (_) {
      return false;
    }
  }

  /// Import inventory from a shared file (WhatsApp / Drive / Downloads)
  static Future<P2PSyncResult> importCatalogFromFile() async {
    try {
      final result = await FilePicker.platform.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['json'],
      );

      if (result == null || result.files.single.path == null) {
        return P2PSyncResult(success: false, count: 0, message: 'No catalog file selected.');
      }

      final file = File(result.files.single.path!);
      final content = await file.readAsString();
      final decoded = jsonDecode(content);

      List<dynamic> rawItems = [];
      if (decoded is Map<String, dynamic> && decoded['products'] is List) {
        rawItems = decoded['products'] as List<dynamic>;
      } else if (decoded is List) {
        rawItems = decoded;
      }

      final products = rawItems.map((e) => parseProductMap(e as Map<String, dynamic>)).toList();
      if (products.isEmpty) {
        return P2PSyncResult(success: false, count: 0, message: 'No valid products found in the selected file.');
      }

      await DatabaseHelper.instance.upsertProductsBatch(products);
      return P2PSyncResult(
        success: true,
        count: products.length,
        message: '✓ Successfully imported ${products.length} products into Counter Database!',
      );
    } catch (e) {
      return P2PSyncResult(
        success: false,
        count: 0,
        message: 'Import Error: $e',
      );
    }
  }

  /// Helper to parse product map safely with backwards compatibility
  static Product parseProductMap(Map<String, dynamic> map) {
    return Product(
      barcode: (map['barcode'] ?? map['b'] ?? '').toString(),
      name: (map['name'] ?? map['n'] ?? 'Product').toString(),
      costPrice: ((map['cost_price'] ?? map['costPrice'] ?? map['c'] ?? 0) as num).toDouble(),
      sellingPrice: ((map['selling_price'] ?? map['sellingPrice'] ?? map['m'] ?? 0) as num).toDouble(),
      stockQuantity: ((map['stock_quantity'] ?? map['stockQuantity'] ?? map['s'] ?? 0) as num).toDouble(),
      unit: (map['unit'] ?? map['u'] ?? 'Packet').toString(),
      category: (map['category'] ?? map['cat'] ?? 'General').toString(),
      partyName: (map['party_name'] ?? map['partyName'] ?? map['pty'] ?? '').toString(),
      minStockAlert: ((map['min_stock_alert'] ?? map['minStockAlert'] ?? 5) as num).toDouble(),
      createdAt: map['created_at']?.toString() ?? DateTime.now().toIso8601String(),
    );
  }
}
