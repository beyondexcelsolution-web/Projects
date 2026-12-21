import 'package:flutter/material.dart';
import '../services/firebase_sync_service.dart';
import '../models/product.dart';
import '../database/db_helper.dart';
import 'add_edit_product_screen.dart';
import 'barcode_label_screen.dart';
import 'purchase_bill_scanner_screen.dart';
import 'backup_screen.dart';

class InventoryScreen extends StatefulWidget {
  final bool isStaffReadOnly;
  const InventoryScreen({super.key, this.isStaffReadOnly = false});

  @override
  State<InventoryScreen> createState() => _InventoryScreenState();
}

class _InventoryScreenState extends State<InventoryScreen> with SingleTickerProviderStateMixin {
  late TabController _tabController;
  List<Product> _products = [];
  Map<String, List<Product>> _partyMap = {};
  bool _isLoading = true;

  String _searchQuery = '';
  String _selectedCategory = 'All';
  String _stockFilter = 'All'; // 'All', 'In Stock', 'Low Stock', 'Out of Stock'
  String _partySearchQuery = '';

  final List<String> _categories = [
    'All',
    'Grocery & Staples',
    'Flour, Rice & Pulses',
    'Oil & Spices',
    'Biscuits & Snacks',
    'Dairy & Bakery',
    'Personal Care & Soaps',
    'Beverages & Cold Drinks',
    'General',
  ];

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
    _loadData(showSpinner: true);
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _loadData({bool showSpinner = false}) async {
    if (showSpinner && _products.isEmpty) {
      setState(() => _isLoading = true);
    }
    // 1. FAST LOCAL LOAD: Instantly query local SQLite (0 buffering delay, instant display!)
    final list = await DatabaseHelper.instance.getAllProducts();
    final partyData = await DatabaseHelper.instance.getPartyWiseProducts();

    if (mounted) {
      setState(() {
        _products = list;
        _partyMap = partyData;
        _isLoading = false;
      });
    }

    // 2. Background silent cloud sync: update stock deductions without blocking UI
    FirebaseSyncService.downloadAllProductsFromFirebase().then((_) async {
      if (!mounted) return;
      final updatedList = await DatabaseHelper.instance.getAllProducts();
      final updatedPartyData = await DatabaseHelper.instance.getPartyWiseProducts();
      if (mounted) {
        setState(() {
          _products = updatedList;
          _partyMap = updatedPartyData;
        });
      }
    });
  }

  Future<void> _deleteProduct(Product product) async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete Product?'),
        content: Text('Are you sure you want to remove "${product.name}" from inventory?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.red),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );

    if (confirm == true && product.id != null) {
      await DatabaseHelper.instance.deleteProduct(product.id!);
      FirebaseSyncService.deleteProductFromFirebase(product.barcode);
      _loadData();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Product "${product.name}" deleted successfully!'),
          backgroundColor: Colors.red.shade800,
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    // Calculate Store Totals
    double totalPackets = 0;
    double totalCostVal = 0;
    double totalRetailVal = 0;
    int inStockCount = 0;
    int lowStockCount = 0;
    int outOfStockCount = 0;

    for (final p in _products) {
      totalPackets += p.stockQuantity;
      totalCostVal += (p.stockQuantity * p.costPrice);
      totalRetailVal += (p.stockQuantity * p.sellingPrice);

      if (p.stockQuantity <= 0) {
        outOfStockCount++;
      } else if (p.isLowStock) {
        lowStockCount++;
      } else {
        inStockCount++;
      }
    }
    final totalProfitVal = totalRetailVal - totalCostVal;

    // Filter Products for Tab 1
    final filtered = _products.where((p) {
      final matchesSearch = p.name.toLowerCase().contains(_searchQuery.toLowerCase()) ||
          p.barcode.toLowerCase().contains(_searchQuery.toLowerCase()) ||
          p.partyName.toLowerCase().contains(_searchQuery.toLowerCase());
      final matchesCategory = _selectedCategory == 'All' || p.category == _selectedCategory;

      bool matchesStock = true;
      if (_stockFilter == 'In Stock') {
        matchesStock = p.stockQuantity > p.minStockAlert;
      } else if (_stockFilter == 'Low Stock') {
        matchesStock = p.stockQuantity > 0 && p.stockQuantity <= p.minStockAlert;
      } else if (_stockFilter == 'Out of Stock') {
        matchesStock = p.stockQuantity <= 0;
      }

      return matchesSearch && matchesCategory && matchesStock;
    }).toList();

    return Scaffold(
      appBar: AppBar(
        title: Text(widget.isStaffReadOnly ? 'Stock Catalog (Staff)' : 'Inventory & Stock', style: const TextStyle(fontWeight: FontWeight.bold)),
        actions: [
          if (!widget.isStaffReadOnly)
            IconButton(
              icon: const Icon(Icons.cloud_upload_outlined, color: Colors.cyanAccent),
              tooltip: 'Google Drive Backup & Restore',
              onPressed: () async {
                await Navigator.push(context, MaterialPageRoute(builder: (_) => const BackupScreen()));
                _loadData(showSpinner: false);
              },
            ),
          if (!widget.isStaffReadOnly)
            FilledButton.tonalIcon(
              style: FilledButton.styleFrom(
                backgroundColor: Colors.amber.shade400,
                foregroundColor: Colors.brown.shade900,
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              ),
              icon: const Icon(Icons.receipt_long, size: 16),
              label: const Text('Purchase Entry', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
              onPressed: () async {
                await Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const PurchaseBillScannerScreen()),
                );
                _loadData();
              },
            ),
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Refresh',
            onPressed: _loadData,
          ),
        ],
        bottom: TabBar(
          controller: _tabController,
          indicatorColor: Colors.amberAccent,
          indicatorWeight: 4.0,
          labelColor: Colors.amberAccent,
          unselectedLabelColor: Colors.white,
          labelStyle: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
          unselectedLabelStyle: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
          tabs: [
            Tab(
              icon: const Icon(Icons.inventory_2, size: 20),
              text: 'All Stock (${_products.length})',
            ),
            Tab(
              icon: const Icon(Icons.business, size: 20),
              text: 'Party-wise Stock (${_partyMap.length})',
            ),
          ],
        ),
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : Column(
              children: [
                // Top Store Stock Summary Card
                _buildTopStockSummaryCard(
                  totalItems: _products.length,
                  totalPackets: totalPackets,
                  totalCostVal: totalCostVal,
                  totalRetailVal: totalRetailVal,
                  totalProfitVal: totalProfitVal,
                ),

                // Tab Content
                Expanded(
                  child: TabBarView(
                    controller: _tabController,
                    children: [
                      // TAB 1: ALL STOCK (CLEAR PRODUCT CARDS WITH PROMINENT QUANTITY)
                      _buildAllStockTab(
                        filtered: filtered,
                        inStockCount: inStockCount,
                        lowStockCount: lowStockCount,
                        outOfStockCount: outOfStockCount,
                      ),

                      // TAB 2: PARTY-WISE INVENTORY
                      _buildPartyWiseTab(),
                    ],
                  ),
                ),
              ],
            ),
      floatingActionButton: widget.isStaffReadOnly ? null : FloatingActionButton.extended(
        icon: const Icon(Icons.add_box_rounded),
        label: const Text('Add Product', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
        backgroundColor: Colors.teal.shade800,
        foregroundColor: Colors.white,
        onPressed: () async {
          final res = await Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const AddEditProductScreen()),
          );
          if (res == true || res != null) {
            _loadData();
          }
        },
      ),
    );
  }

  // -------------------------------------------------------------
  // TOP STORE STOCK SUMMARY CARD
  // -------------------------------------------------------------
  Widget _buildTopStockSummaryCard({
    required int totalItems,
    required double totalPackets,
    required double totalCostVal,
    required double totalRetailVal,
    required double totalProfitVal,
  }) {
    return Container(
      margin: const EdgeInsets.fromLTRB(12, 10, 12, 6),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: [Colors.teal.shade900, Colors.teal.shade700],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(14),
        boxShadow: [
          BoxShadow(color: Colors.teal.withOpacity(0.2), blurRadius: 6, offset: const Offset(0, 3)),
        ],
      ),
      child: Column(
        children: [
          Row(
            children: [
              // Total Items
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Total Items', style: TextStyle(fontSize: 10, color: Colors.white70)),
                    Text(
                      '$totalItems Products',
                      style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: Colors.white),
                    ),
                  ],
                ),
              ),
              // Big Available Stock Highlight
              Expanded(
                flex: 2,
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  decoration: BoxDecoration(
                    color: Colors.white.withOpacity(0.18),
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: Colors.white30),
                  ),
                  child: Row(
                    children: [
                      const Icon(Icons.inventory, color: Colors.amberAccent, size: 22),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('AVAILABLE STORE STOCK', style: TextStyle(fontSize: 9, fontWeight: FontWeight.bold, color: Colors.amberAccent)),
                            Text(
                              '${totalPackets.toInt()} Packets',
                              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900, color: Colors.white),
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
          const SizedBox(height: 8),
          const Divider(height: 1, color: Colors.white24),
          const SizedBox(height: 8),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                'Wholesale Investment: ₹${totalCostVal.toStringAsFixed(0)}',
                style: const TextStyle(fontSize: 11, color: Colors.white70),
              ),
              Text(
                'Retail Value: ₹${totalRetailVal.toStringAsFixed(0)}',
                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.amberAccent),
              ),
              Text(
                'Profit: +₹${totalProfitVal.toStringAsFixed(0)}',
                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.greenAccent),
              ),
            ],
          ),
        ],
      ),
    );
  }

  // -------------------------------------------------------------
  // TAB 1: ALL STOCK LIST (WITH PROMINENT QUANTITY)
  // -------------------------------------------------------------
  Widget _buildAllStockTab({
    required List<Product> filtered,
    required int inStockCount,
    required int lowStockCount,
    required int outOfStockCount,
  }) {
    return Column(
      children: [
        // Search Bar
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 6, 12, 6),
          child: TextField(
            decoration: InputDecoration(
              hintText: 'Search product name, barcode, or party...',
              prefixIcon: const Icon(Icons.search, size: 20),
              suffixIcon: _searchQuery.isNotEmpty
                  ? IconButton(
                      icon: const Icon(Icons.clear, size: 18),
                      onPressed: () => setState(() => _searchQuery = ''),
                    )
                  : null,
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
              isDense: true,
              contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
            ),
            onChanged: (v) => setState(() => _searchQuery = v),
          ),
        ),

        // Stock Status Filter Chips (In Stock, Low Stock, Out of Stock)
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 12),
          child: Row(
            children: [
              _buildFilterChip('All', 'All (${_products.length})', Colors.grey.shade700),
              const SizedBox(width: 6),
              _buildFilterChip('In Stock', 'In Stock ($inStockCount)', Colors.green.shade800),
              const SizedBox(width: 6),
              _buildFilterChip('Low Stock', 'Low Stock ($lowStockCount)', Colors.orange.shade800),
              const SizedBox(width: 6),
              _buildFilterChip('Out of Stock', 'Out of Stock ($outOfStockCount)', Colors.red.shade800),
            ],
          ),
        ),
        const SizedBox(height: 6),

        // Category Filter Chips
        SizedBox(
          height: 32,
          child: ListView.separated(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            scrollDirection: Axis.horizontal,
            itemCount: _categories.length,
            separatorBuilder: (_, __) => const SizedBox(width: 6),
            itemBuilder: (ctx, i) {
              final cat = _categories[i];
              final isSelected = _selectedCategory == cat;
              return ChoiceChip(
                label: Text(cat, style: TextStyle(fontSize: 11, fontWeight: isSelected ? FontWeight.bold : FontWeight.normal)),
                selected: isSelected,
                visualDensity: VisualDensity.compact,
                onSelected: (val) {
                  if (val) setState(() => _selectedCategory = cat);
                },
              );
            },
          ),
        ),
        const SizedBox(height: 6),

        // Products List
        Expanded(
          child: filtered.isEmpty
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(Icons.inventory_2_outlined, size: 54, color: Colors.grey.shade400),
                      const SizedBox(height: 8),
                      const Text('No products found', style: TextStyle(color: Colors.grey, fontSize: 14)),
                      const SizedBox(height: 8),
                      OutlinedButton.icon(
                        icon: const Icon(Icons.receipt_long, size: 18),
                        label: const Text('Add via Purchase Entry'),
                        onPressed: () async {
                          await Navigator.push(
                            context,
                            MaterialPageRoute(builder: (_) => const PurchaseBillScannerScreen()),
                          );
                          _loadData();
                        },
                      ),
                    ],
                  ),
                )
              : ListView.builder(
                  padding: const EdgeInsets.fromLTRB(12, 4, 12, 80),
                  itemCount: filtered.length,
                  itemBuilder: (ctx, i) {
                    final p = filtered[i];
                    return _buildProductStockCard(p);
                  },
                ),
        ),
      ],
    );
  }

  Widget _buildFilterChip(String value, String label, Color activeColor) {
    final isSelected = _stockFilter == value;
    return InkWell(
      onTap: () => setState(() => _stockFilter = value),
      borderRadius: BorderRadius.circular(20),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: BoxDecoration(
          color: isSelected ? activeColor.withOpacity(0.12) : Colors.grey.shade100,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: isSelected ? activeColor : Colors.grey.shade300, width: isSelected ? 1.5 : 1),
        ),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 11,
            fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
            color: isSelected ? activeColor : Colors.grey.shade700,
          ),
        ),
      ),
    );
  }

  // -------------------------------------------------------------
  // WIDGET: CLEAR PRODUCT STOCK CARD (PROMINENT QUANTITY DISPLAY)
  // -------------------------------------------------------------
  Widget _buildProductStockCard(Product p) {
    final isZeroStock = p.stockQuantity <= 0;
    final isLow = p.isLowStock && !isZeroStock;
    final totalItemStockValue = p.stockQuantity * p.sellingPrice;

    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      elevation: 1,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(
          color: isZeroStock ? Colors.red.shade300 : isLow ? Colors.orange.shade300 : Colors.teal.shade100,
          width: isZeroStock || isLow ? 1.5 : 1,
        ),
      ),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Row 1: Product Name, Party Tag & 3-Dot Actions
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        p.name,
                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Colors.black87),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                      if (p.partyName.trim().isNotEmpty) ...[
                        const SizedBox(height: 2),
                        Row(
                          children: [
                            Icon(Icons.business, size: 12, color: Colors.blueGrey.shade600),
                            const SizedBox(width: 4),
                            Text(
                              p.partyName,
                              style: TextStyle(fontSize: 11, color: Colors.blueGrey.shade700, fontWeight: FontWeight.w600),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ],
                        ),
                      ],
                    ],
                  ),
                ),
                PopupMenuButton<String>(
                  padding: EdgeInsets.zero,
                  icon: const Icon(Icons.more_vert, size: 20),
                  onSelected: (val) async {
                    if (val == 'edit') {
                      final res = await Navigator.push(
                        context,
                        MaterialPageRoute(builder: (_) => AddEditProductScreen(product: p)),
                      );
                      if (res == true) _loadData();
                    } else if (val == 'print') {
                      Navigator.push(
                        context,
                        MaterialPageRoute(builder: (_) => BarcodeLabelScreen(product: p)),
                      );
                    } else if (val == 'delete') {
                      _deleteProduct(p);
                    }
                  },
                  itemBuilder: (_) => const [
                    PopupMenuItem(value: 'edit', child: Row(children: [Icon(Icons.edit, size: 16), SizedBox(width: 8), Text('Edit Product')])),
                    PopupMenuItem(value: 'print', child: Row(children: [Icon(Icons.print, size: 16, color: Colors.teal), SizedBox(width: 8), Text('Print Barcode')])),
                    PopupMenuItem(value: 'delete', child: Row(children: [Icon(Icons.delete, size: 16, color: Colors.red), SizedBox(width: 8), Text('Delete', style: TextStyle(color: Colors.red))])),
                  ],
                ),
              ],
            ),
            const SizedBox(height: 8),

            // Row 2: HERO STOCK QUANTITY BADGE (CENTRAL & UNMISSABLE)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(
                color: isZeroStock
                    ? Colors.red.shade50
                    : isLow
                        ? Colors.orange.shade50
                        : Colors.green.shade50,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(
                  color: isZeroStock
                      ? Colors.red.shade300
                      : isLow
                          ? Colors.orange.shade300
                          : Colors.green.shade300,
                ),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Row(
                    children: [
                      Icon(
                        isZeroStock ? Icons.cancel : isLow ? Icons.warning_amber_rounded : Icons.check_circle,
                        size: 20,
                        color: isZeroStock
                            ? Colors.red.shade800
                            : isLow
                                ? Colors.orange.shade900
                                : Colors.green.shade800,
                      ),
                      const SizedBox(width: 8),
                      Text(
                        isZeroStock
                            ? 'OUT OF STOCK: 0 ${p.unit}'
                            : isLow
                                ? 'LOW STOCK: ${p.stockQuantity.toInt()} ${p.unit} remaining'
                                : 'IN STOCK: ${p.stockQuantity.toInt()} ${p.unit}',
                        style: TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w900,
                          color: isZeroStock
                              ? Colors.red.shade900
                              : isLow
                                  ? Colors.orange.shade900
                                  : Colors.green.shade900,
                        ),
                      ),
                    ],
                  ),
                  Text(
                    'Value: ₹${totalItemStockValue.toStringAsFixed(0)}',
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.bold,
                      color: isZeroStock ? Colors.grey : Colors.black87,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 8),

            // Row 3: Rates Breakdown (Kharid Cost, Bikri MRP, Profit Margin)
            Row(
              children: [
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(6),
                    decoration: BoxDecoration(color: Colors.grey.shade50, borderRadius: BorderRadius.circular(6)),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('Kharid Cost', style: TextStyle(fontSize: 9, color: Colors.grey)),
                        Text('₹${p.costPrice.toStringAsFixed(1)}', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(6),
                    decoration: BoxDecoration(color: Colors.teal.shade50, borderRadius: BorderRadius.circular(6)),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          p.billingRateType == 'MRP' ? 'Bill @ MRP' : 'Bill @ SP\'S',
                          style: TextStyle(
                            fontSize: 9,
                            color: p.billingRateType == 'MRP' ? Colors.brown.shade800 : Colors.teal.shade900,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        Text(
                          p.billingRateType == 'MRP'
                              ? '₹${p.sellingPrice.toStringAsFixed(1)} (MRP)'
                              : '₹${p.sksPrice.toStringAsFixed(1)} (₹${p.sellingPrice.toStringAsFixed(0)})',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: Colors.teal.shade900),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(6),
                    decoration: BoxDecoration(color: Colors.green.shade50, borderRadius: BorderRadius.circular(6)),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('Margin / pc', style: TextStyle(fontSize: 9, color: Colors.green)),
                        Text(
                          '+₹${p.profitPerUnit.toStringAsFixed(1)} (${p.profitMarginPercent.toStringAsFixed(0)}%)',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: Colors.green.shade900),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 6),

            // Row 4: Barcode Tag
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Row(
                  children: [
                    const Icon(Icons.qr_code_2, size: 16, color: Colors.black54),
                    const SizedBox(width: 4),
                    Text(
                      p.barcode,
                      style: const TextStyle(fontFamily: 'monospace', fontSize: 11, color: Colors.black87),
                    ),
                  ],
                ),
                Text(
                  p.category,
                  style: TextStyle(fontSize: 10, color: Colors.grey.shade600),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  // -------------------------------------------------------------
  // TAB 2: PARTY-WISE INVENTORY
  // -------------------------------------------------------------
  Widget _buildPartyWiseTab() {
    final parties = _partyMap.keys.where((name) {
      if (_partySearchQuery.isEmpty) return true;
      return name.toLowerCase().contains(_partySearchQuery.toLowerCase());
    }).toList();

    return Column(
      children: [
        // Party Search Bar
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 6),
          child: TextField(
            decoration: InputDecoration(
              hintText: 'Search Wholesaler Party / Distributor...',
              prefixIcon: const Icon(Icons.business, size: 20),
              suffixIcon: _partySearchQuery.isNotEmpty
                  ? IconButton(
                      icon: const Icon(Icons.clear, size: 18),
                      onPressed: () => setState(() => _partySearchQuery = ''),
                    )
                  : null,
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
              isDense: true,
              contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
            ),
            onChanged: (v) => setState(() => _partySearchQuery = v),
          ),
        ),

        // Party List
        Expanded(
          child: parties.isEmpty
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(Icons.business_outlined, size: 54, color: Colors.grey.shade400),
                      const SizedBox(height: 8),
                      const Text('No parties found', style: TextStyle(color: Colors.grey, fontSize: 14)),
                      const SizedBox(height: 4),
                      const Text(
                        'Record purchase bills with wholesaler parties to view stock by distributor.',
                        style: TextStyle(fontSize: 11, color: Colors.grey),
                        textAlign: TextAlign.center,
                      ),
                    ],
                  ),
                )
              : ListView.builder(
                  padding: const EdgeInsets.fromLTRB(12, 4, 12, 80),
                  itemCount: parties.length,
                  itemBuilder: (ctx, i) {
                    final partyName = parties[i];
                    final partyProducts = _partyMap[partyName] ?? [];
                    return _buildPartyExpansionCard(partyName, partyProducts);
                  },
                ),
        ),
      ],
    );
  }

  // -------------------------------------------------------------
  // WIDGET: PARTY EXPANSION CARD
  // -------------------------------------------------------------
  Widget _buildPartyExpansionCard(String partyName, List<Product> products) {
    double partyStockUnits = 0;
    double partyCostValue = 0;
    double partyRetailValue = 0;

    for (final p in products) {
      partyStockUnits += p.stockQuantity;
      partyCostValue += (p.stockQuantity * p.costPrice);
      partyRetailValue += (p.stockQuantity * p.sellingPrice);
    }
    final partyProfit = partyRetailValue - partyCostValue;

    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      elevation: 1.5,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: BorderSide(color: Colors.teal.shade200),
      ),
      child: ExpansionTile(
        initiallyExpanded: products.length <= 4,
        tilePadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
        leading: CircleAvatar(
          backgroundColor: Colors.teal.shade100,
          radius: 20,
          child: Icon(Icons.business, color: Colors.teal.shade900, size: 22),
        ),
        title: Text(
          partyName,
          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Colors.black87),
        ),
        subtitle: Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                    decoration: BoxDecoration(color: Colors.green.shade50, borderRadius: BorderRadius.circular(6), border: Border.all(color: Colors.green.shade300)),
                    child: Text(
                      '${partyStockUnits.toInt()} Packets in Stock',
                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: Colors.green.shade900),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Text(
                    '${products.length} Products',
                    style: const TextStyle(fontSize: 11, color: Colors.grey, fontWeight: FontWeight.w600),
                  ),
                ],
              ),
              const SizedBox(height: 2),
              Text(
                'Wholesale: ₹${partyCostValue.toStringAsFixed(0)} • Retail: ₹${partyRetailValue.toStringAsFixed(0)} (+₹${partyProfit.toStringAsFixed(0)})',
                style: const TextStyle(fontSize: 10, color: Colors.black54),
              ),
            ],
          ),
        ),
        children: [
          const Divider(height: 1),
          Container(
            color: Colors.grey.shade50,
            padding: const EdgeInsets.all(10),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                ...products.map((p) => _buildPartyProductSubItem(p)),
                const SizedBox(height: 6),
                SizedBox(
                  width: double.infinity,
                  child: OutlinedButton.icon(
                    onPressed: () async {
                      await Navigator.push(
                        context,
                        MaterialPageRoute(builder: (_) => const PurchaseBillScannerScreen()),
                      );
                      _loadData();
                    },
                    icon: const Icon(Icons.edit_note, size: 16),
                    label: const Text('Add Items / Edit Bills for this Party', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11)),
                    style: OutlinedButton.styleFrom(
                      foregroundColor: Colors.teal.shade800,
                      side: BorderSide(color: Colors.teal.shade300),
                      padding: const EdgeInsets.symmetric(vertical: 8),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildPartyProductSubItem(Product p) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: Colors.grey.shade200),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  p.name,
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 2),
                Row(
                  children: [
                    Text('Cost: ₹${p.costPrice.toStringAsFixed(0)}', style: const TextStyle(fontSize: 11, color: Colors.grey)),
                    const SizedBox(width: 8),
                    Text('MRP: ₹${p.sellingPrice.toStringAsFixed(0)}', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.teal)),
                    const SizedBox(width: 8),
                    Text('Barcode: ${p.barcode}', style: const TextStyle(fontSize: 10, fontFamily: 'monospace', color: Colors.black54)),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(width: 10),
          // Big Stock Badge for Party Item
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
            decoration: BoxDecoration(
              color: p.stockQuantity <= 0
                  ? Colors.red.shade50
                  : p.isLowStock
                      ? Colors.orange.shade50
                      : Colors.green.shade50,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(
                color: p.stockQuantity <= 0 ? Colors.red.shade300 : p.isLowStock ? Colors.orange.shade300 : Colors.green.shade300,
              ),
            ),
            child: Column(
              children: [
                const Text('STOCK', style: TextStyle(fontSize: 8, fontWeight: FontWeight.bold, color: Colors.grey)),
                Text(
                  '${p.stockQuantity.toInt()} ${p.unit}',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w900,
                    color: p.stockQuantity <= 0 ? Colors.red.shade900 : p.isLowStock ? Colors.orange.shade900 : Colors.green.shade900,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
