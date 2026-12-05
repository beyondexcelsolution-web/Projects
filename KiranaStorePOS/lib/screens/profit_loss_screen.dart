import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../database/db_helper.dart';
import '../models/invoice.dart';
import '../services/pdf_report_service.dart';
import '../services/firebase_sync_service.dart';
import 'edit_bill_screen.dart';
import 'receipt_screen.dart';

enum ReportPeriod { today, yesterday, thisWeek, thisMonth, allTime }

class ProfitLossScreen extends StatefulWidget {
  const ProfitLossScreen({super.key});

  @override
  State<ProfitLossScreen> createState() => _ProfitLossScreenState();
}

class _ProfitLossScreenState extends State<ProfitLossScreen> with SingleTickerProviderStateMixin {
  late TabController _tabController;

  ReportPeriod _selectedPeriod = ReportPeriod.today;
  String _periodTitle = 'Today';
  String? _startDate;
  String? _endDate;

  Map<String, dynamic> _summaryStats = {'sales': 0.0, 'cost': 0.0, 'profit': 0.0, 'billCount': 0};
  List<Map<String, dynamic>> _topProducts = [];
  List<Map<String, dynamic>> _itemSales = [];
  List<Map<String, dynamic>> _filteredItemSales = [];
  List<Invoice> _periodInvoices = [];

  String _storeName = 'Shri Kirana Store';
  String _storePhone = '';
  String _storeAddress = '';

  bool _isLoading = true;
  final TextEditingController _itemSearchController = TextEditingController();

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 3, vsync: this);
    _itemSearchController.addListener(_onSearchChanged);
    _loadStoreInfo();
    _applyPeriod(ReportPeriod.today);
  }

  @override
  void dispose() {
    _tabController.dispose();
    _itemSearchController.dispose();
    super.dispose();
  }

  void _onSearchChanged() {
    final query = _itemSearchController.text.trim().toLowerCase();
    setState(() {
      if (query.isEmpty) {
        _filteredItemSales = List.from(_itemSales);
      } else {
        _filteredItemSales = _itemSales.where((item) {
          final name = (item['product_name'] as String? ?? '').toLowerCase();
          final barcode = (item['barcode'] as String? ?? '').toLowerCase();
          return name.contains(query) || barcode.contains(query);
        }).toList();
      }
    });
  }

  Future<void> _loadStoreInfo() async {
    final name = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Shri Kirana Store');
    final phone = await DatabaseHelper.instance.getSetting('store_phone', defaultValue: '');
    final addr = await DatabaseHelper.instance.getSetting('store_address', defaultValue: '');
    if (mounted) {
      setState(() {
        _storeName = name;
        _storePhone = phone;
        _storeAddress = addr;
      });
    }
  }

  void _applyPeriod(ReportPeriod period) {
    final now = DateTime.now();
    final fmt = DateFormat('yyyy-MM-dd');

    String? start;
    String? end;
    String title = '';

    switch (period) {
      case ReportPeriod.today:
        start = fmt.format(now);
        end = fmt.format(now);
        title = 'Today (${DateFormat('d MMM yyyy').format(now)})';
        break;
      case ReportPeriod.yesterday:
        final yest = now.subtract(const Duration(days: 1));
        start = fmt.format(yest);
        end = fmt.format(yest);
        title = 'Yesterday (${DateFormat('d MMM yyyy').format(yest)})';
        break;
      case ReportPeriod.thisWeek:
        final weekStart = now.subtract(Duration(days: now.weekday - 1));
        start = fmt.format(weekStart);
        end = fmt.format(now);
        title = 'This Week (${DateFormat('d MMM').format(weekStart)} - ${DateFormat('d MMM').format(now)})';
        break;
      case ReportPeriod.thisMonth:
        final monthStart = DateTime(now.year, now.month, 1);
        start = fmt.format(monthStart);
        end = fmt.format(now);
        title = 'This Month (${DateFormat('MMMM yyyy').format(now)})';
        break;
      case ReportPeriod.allTime:
        start = null;
        end = null;
        title = 'All Time Performance';
        break;
    }

    setState(() {
      _selectedPeriod = period;
      _startDate = start;
      _endDate = end;
      _periodTitle = title;
    });

    _loadAnalytics();
  }

  Future<void> _loadAnalytics() async {
    setState(() => _isLoading = true);

    // Pull latest counter sales from Firebase Cloud so all tabs reflect live sales
    await FirebaseSyncService.downloadAllInvoicesFromFirebase();

    final stats = await DatabaseHelper.instance.getPeriodStats(
      startDate: _startDate,
      endDate: _endDate,
    );

    final top = await DatabaseHelper.instance.getPeriodTopProducts(
      startDate: _startDate,
      endDate: _endDate,
      limit: 15,
    );

    final items = await DatabaseHelper.instance.getItemWiseSales(
      startDate: _startDate,
      endDate: _endDate,
    );

    final invoices = await DatabaseHelper.instance.getPeriodInvoices(
      startDate: _startDate,
      endDate: _endDate,
    );

    if (mounted) {
      setState(() {
        _summaryStats = stats;
        _topProducts = top;
        _itemSales = items;
        _filteredItemSales = List.from(items);
        _periodInvoices = invoices;
        _isLoading = false;
      });
      _onSearchChanged();
    }
  }

  Future<void> _exportPdfReport() async {
    await PdfReportService.printProfitLossReport(
      storeName: _storeName,
      storePhone: _storePhone,
      storeAddress: _storeAddress,
      periodTitle: _periodTitle,
      summaryStats: _summaryStats,
      topProducts: _topProducts,
      itemSales: _itemSales,
    );
  }

  Future<void> _sharePdfReport() async {
    await PdfReportService.shareProfitLossPdf(
      storeName: _storeName,
      storePhone: _storePhone,
      storeAddress: _storeAddress,
      periodTitle: _periodTitle,
      summaryStats: _summaryStats,
      topProducts: _topProducts,
      itemSales: _itemSales,
    );
  }

  @override
  Widget build(BuildContext context) {
    final sales = (_summaryStats['sales'] as num?)?.toDouble() ?? 0.0;
    final cost = (_summaryStats['cost'] as num?)?.toDouble() ?? 0.0;
    final profit = (_summaryStats['profit'] as num?)?.toDouble() ?? 0.0;
    final bills = (_summaryStats['billCount'] as int?) ?? 0;
    final margin = cost > 0 ? (profit / cost) * 100 : 0.0;
    final isProfitable = profit >= 0;

    return Scaffold(
      backgroundColor: const Color(0xFFF8FAFC),
      appBar: AppBar(
        title: const Text('Profit & Loss Reports'),
        actions: [
          IconButton(
            icon: const Icon(Icons.picture_as_pdf),
            tooltip: 'Export PDF Report',
            onPressed: _exportPdfReport,
          ),
          IconButton(
            icon: const Icon(Icons.share),
            tooltip: 'Share on WhatsApp',
            onPressed: _sharePdfReport,
          ),
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Refresh',
            onPressed: _loadAnalytics,
          ),
        ],
      ),
      body: Column(
        children: [
          // 1. DATE / PERIOD SELECTOR CHIPS
          Container(
            color: Colors.white,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  _buildPeriodChip('Today (Aaj)', ReportPeriod.today),
                  const SizedBox(width: 6),
                  _buildPeriodChip('Yesterday (Kal)', ReportPeriod.yesterday),
                  const SizedBox(width: 6),
                  _buildPeriodChip('This Week (Is Hafte)', ReportPeriod.thisWeek),
                  const SizedBox(width: 6),
                  _buildPeriodChip('This Month (Is Mahine)', ReportPeriod.thisMonth),
                  const SizedBox(width: 6),
                  _buildPeriodChip('All Time (Sabhi)', ReportPeriod.allTime),
                ],
              ),
            ),
          ),

          Expanded(
            child: _isLoading
                ? const Center(child: CircularProgressIndicator())
                : RefreshIndicator(
                    onRefresh: _loadAnalytics,
                    child: ListView(
                      padding: const EdgeInsets.all(12),
                      children: [
                        // Selected Period Header Tag
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(
                              _periodTitle,
                              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Color(0xFF0F766E)),
                            ),
                            Text(
                              '$bills Bills generated',
                              style: const TextStyle(fontSize: 11, color: Colors.black54),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),

                        // 2. EXECUTIVE 4-METRIC SUMMARY CARDS
                        Row(
                          children: [
                            // Total Sales Card
                            Expanded(
                              child: Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: Colors.white,
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(color: Colors.teal.shade200),
                                  boxShadow: [
                                    BoxShadow(color: Colors.teal.shade50.withOpacity(0.5), blurRadius: 4, offset: const Offset(0, 2)),
                                  ],
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(
                                      children: [
                                        Icon(Icons.point_of_sale, size: 16, color: Colors.teal.shade800),
                                        const SizedBox(width: 4),
                                        const Text('Total Sales (Bikri)', style: TextStyle(fontSize: 11, color: Colors.black54)),
                                      ],
                                    ),
                                    const SizedBox(height: 6),
                                    Text(
                                      '₹${sales.toStringAsFixed(2)}',
                                      style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: Colors.teal.shade900),
                                    ),
                                    const Text('Cash + UPI + Credit', style: TextStyle(fontSize: 9, color: Colors.grey)),
                                  ],
                                ),
                              ),
                            ),
                            const SizedBox(width: 8),

                            // Total Cost Card
                            Expanded(
                              child: Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: Colors.white,
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(color: Colors.blueGrey.shade200),
                                  boxShadow: [
                                    BoxShadow(color: Colors.blueGrey.shade50.withOpacity(0.5), blurRadius: 4, offset: const Offset(0, 2)),
                                  ],
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(
                                      children: [
                                        Icon(Icons.inventory_2_outlined, size: 16, color: Colors.blueGrey.shade800),
                                        const SizedBox(width: 4),
                                        const Text('Wholesale Cost', style: TextStyle(fontSize: 11, color: Colors.black54)),
                                      ],
                                    ),
                                    const SizedBox(height: 6),
                                    Text(
                                      '₹${cost.toStringAsFixed(2)}',
                                      style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: Colors.blueGrey.shade900),
                                    ),
                                    const Text('Purchase Laagat', style: TextStyle(fontSize: 9, color: Colors.grey)),
                                  ],
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),

                        // Net Profit / Loss Banner
                        Container(
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            color: isProfitable ? const Color(0xFFF0FDF4) : const Color(0xFFFEF2F2),
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: isProfitable ? Colors.green.shade300 : Colors.red.shade300),
                          ),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    isProfitable ? 'NET PROFIT (Shuddh Munaafa)' : 'NET LOSS (Nuksan)',
                                    style: TextStyle(
                                      fontSize: 11,
                                      fontWeight: FontWeight.bold,
                                      color: isProfitable ? Colors.green.shade800 : Colors.red.shade800,
                                    ),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    '${isProfitable ? "+" : ""}₹${profit.toStringAsFixed(2)}',
                                    style: TextStyle(
                                      fontSize: 20,
                                      fontWeight: FontWeight.w900,
                                      color: isProfitable ? Colors.green.shade900 : Colors.red.shade900,
                                    ),
                                  ),
                                ],
                              ),
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                                decoration: BoxDecoration(
                                  color: isProfitable ? Colors.green.shade100 : Colors.red.shade100,
                                  borderRadius: BorderRadius.circular(20),
                                ),
                                child: Text(
                                  '${margin.toStringAsFixed(1)}% Margin',
                                  style: TextStyle(
                                    fontWeight: FontWeight.bold,
                                    fontSize: 12,
                                    color: isProfitable ? Colors.green.shade900 : Colors.red.shade900,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 12),

                        // PDF Export & WhatsApp Quick Action Bar
                        Row(
                          children: [
                            Expanded(
                              child: ElevatedButton.icon(
                                style: ElevatedButton.styleFrom(
                                  backgroundColor: const Color(0xFF00796B),
                                  foregroundColor: Colors.white,
                                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                                  padding: const EdgeInsets.symmetric(vertical: 11),
                                ),
                                icon: const Icon(Icons.picture_as_pdf, size: 18),
                                label: const Text('Export PDF Report', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                                onPressed: _exportPdfReport,
                              ),
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: ElevatedButton.icon(
                                style: ElevatedButton.styleFrom(
                                  backgroundColor: const Color(0xFF25D366), // WhatsApp Green
                                  foregroundColor: Colors.white,
                                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                                  padding: const EdgeInsets.symmetric(vertical: 11),
                                ),
                                icon: const Icon(Icons.share, size: 18),
                                label: const Text('Share WhatsApp', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                                onPressed: _sharePdfReport,
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 16),

                        // 3. TABS: Top Selling | Kya-Kya Bika Hai | Invoices
                        Container(
                          decoration: BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: Colors.grey.shade300),
                          ),
                          child: TabBar(
                            controller: _tabController,
                            indicatorColor: const Color(0xFF00796B),
                            labelColor: const Color(0xFF00796B),
                            unselectedLabelColor: Colors.black54,
                            labelStyle: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11),
                            tabs: [
                              Tab(text: '🏆 Top Selling (${_topProducts.length})'),
                              Tab(text: '📦 Kya-Kya Bika (${_itemSales.length})'),
                              Tab(text: '🧾 Bills ($bills)'),
                            ],
                          ),
                        ),
                        const SizedBox(height: 10),

                        // Tab Contents
                        SizedBox(
                          height: 480,
                          child: TabBarView(
                            controller: _tabController,
                            children: [
                              // TAB 1: TOP SELLING PRODUCTS
                              _buildTopSellingTab(),

                              // TAB 2: KYA-KYA BIKA HAI (ITEM-WISE BREAKDOWN)
                              _buildItemWiseSalesTab(),

                              // TAB 3: BILLS / INVOICES
                              _buildInvoicesTab(),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
          ),
        ],
      ),
    );
  }

  Widget _buildPeriodChip(String label, ReportPeriod period) {
    final isSelected = _selectedPeriod == period;
    return ChoiceChip(
      label: Text(label, style: TextStyle(fontSize: 11, fontWeight: isSelected ? FontWeight.bold : FontWeight.normal)),
      selected: isSelected,
      selectedColor: const Color(0xFF00796B),
      labelStyle: TextStyle(color: isSelected ? Colors.white : Colors.black87),
      backgroundColor: Colors.grey.shade100,
      onSelected: (val) {
        if (val) _applyPeriod(period);
      },
    );
  }

  // ==================== TAB 1: TOP SELLING PRODUCTS ====================
  Widget _buildTopSellingTab() {
    if (_topProducts.isEmpty) {
      return const Center(
        child: Text('No product sales recorded in this period', style: TextStyle(color: Colors.grey, fontSize: 12)),
      );
    }

    return ListView.builder(
      itemCount: _topProducts.length,
      itemBuilder: (ctx, i) {
        final p = _topProducts[i];
        final qty = (p['total_qty'] as num?)?.toDouble() ?? 0.0;
        final revenue = (p['total_revenue'] as num?)?.toDouble() ?? 0.0;
        final itemProfit = (p['item_profit'] as num?)?.toDouble() ?? 0.0;

        Color badgeColor = Colors.teal.shade700;
        if (i == 0) badgeColor = const Color(0xFFD97706); // Gold
        if (i == 1) badgeColor = const Color(0xFF64748B); // Silver
        if (i == 2) badgeColor = const Color(0xFFB45309); // Bronze

        return Card(
          elevation: 1,
          margin: const EdgeInsets.only(bottom: 8),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          child: ListTile(
            leading: CircleAvatar(
              backgroundColor: badgeColor.withOpacity(0.15),
              child: Text(
                '#${i + 1}',
                style: TextStyle(fontWeight: FontWeight.bold, color: badgeColor, fontSize: 12),
              ),
            ),
            title: Text(
              p['product_name'] as String? ?? 'Product',
              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
            ),
            subtitle: Text(
              'Sold: ${qty % 1 == 0 ? qty.toInt() : qty} packets • Revenue: ₹${revenue.toStringAsFixed(1)}',
              style: const TextStyle(fontSize: 11, color: Colors.black54),
            ),
            trailing: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(
                  '+₹${itemProfit.toStringAsFixed(1)}',
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.green),
                ),
                const Text('Profit', style: TextStyle(fontSize: 10, color: Colors.grey)),
              ],
            ),
          ),
        );
      },
    );
  }

  // ==================== TAB 2: KYA-KYA BIKA HAI ====================
  Widget _buildItemWiseSalesTab() {
    return Column(
      children: [
        // Search Input
        Container(
          margin: const EdgeInsets.only(bottom: 8),
          child: TextField(
            controller: _itemSearchController,
            decoration: InputDecoration(
              hintText: 'Search sold items (e.g. Parle-G, Maggi)...',
              hintStyle: const TextStyle(fontSize: 11),
              prefixIcon: const Icon(Icons.search, size: 18),
              suffixIcon: _itemSearchController.text.isNotEmpty
                  ? IconButton(icon: const Icon(Icons.clear, size: 16), onPressed: () => _itemSearchController.clear())
                  : null,
              contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              filled: true,
              fillColor: Colors.white,
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(10), borderSide: BorderSide(color: Colors.grey.shade300)),
            ),
          ),
        ),

        // List of sold items
        Expanded(
          child: _filteredItemSales.isEmpty
              ? const Center(
                  child: Text('No matching items found', style: TextStyle(color: Colors.grey, fontSize: 12)),
                )
              : ListView.builder(
                  itemCount: _filteredItemSales.length,
                  itemBuilder: (ctx, i) {
                    final it = _filteredItemSales[i];
                    final qty = (it['total_qty'] as num?)?.toDouble() ?? 0.0;
                    final costPrice = (it['avg_cost'] as num?)?.toDouble() ?? 0.0;
                    final mrp = (it['avg_price'] as num?)?.toDouble() ?? 0.0;
                    final totalRevenue = (it['total_revenue'] as num?)?.toDouble() ?? 0.0;
                    final itemProfit = (it['item_profit'] as num?)?.toDouble() ?? 0.0;
                    final unit = it['unit'] as String? ?? 'Packet';

                    return Card(
                      elevation: 1,
                      margin: const EdgeInsets.only(bottom: 8),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                      child: Padding(
                        padding: const EdgeInsets.all(10),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Expanded(
                                  child: Text(
                                    it['product_name'] as String? ?? 'Item',
                                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                                  ),
                                ),
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                  decoration: BoxDecoration(
                                    color: Colors.teal.shade50,
                                    borderRadius: BorderRadius.circular(6),
                                  ),
                                  child: Text(
                                    'Sold: ${qty % 1 == 0 ? qty.toInt() : qty} $unit',
                                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: Colors.teal.shade900),
                                  ),
                                ),
                              ],
                            ),
                            const Divider(height: 14),
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    const Text('Wholesale Cost', style: TextStyle(fontSize: 10, color: Colors.grey)),
                                    Text('₹${costPrice.toStringAsFixed(2)}', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
                                  ],
                                ),
                                Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    const Text('Retail MRP', style: TextStyle(fontSize: 10, color: Colors.grey)),
                                    Text('₹${mrp.toStringAsFixed(2)}', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
                                  ],
                                ),
                                Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    const Text('Total Sale', style: TextStyle(fontSize: 10, color: Colors.grey)),
                                    Text('₹${totalRevenue.toStringAsFixed(2)}', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.teal)),
                                  ],
                                ),
                                Column(
                                  crossAxisAlignment: CrossAxisAlignment.end,
                                  children: [
                                    const Text('Net Profit', style: TextStyle(fontSize: 10, color: Colors.grey)),
                                    Text(
                                      '${itemProfit >= 0 ? "+" : ""}₹${itemProfit.toStringAsFixed(2)}',
                                      style: TextStyle(
                                        fontSize: 12,
                                        fontWeight: FontWeight.bold,
                                        color: itemProfit >= 0 ? Colors.green.shade800 : Colors.red.shade800,
                                      ),
                                    ),
                                  ],
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }

  Future<void> _editInvoice(Invoice inv) async {
    if (inv.id == null) return;
    final items = await DatabaseHelper.instance.getInvoiceItems(inv.id!);
    if (!mounted) return;
    final result = await Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => EditBillScreen(invoice: inv, items: items)),
    );
    if (!mounted || result == null) return;
    await _loadAnalytics();
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          result == 'deleted'
              ? 'Bill cancel ho gaya. Stock inventory me wapas add ho gaya.'
              : 'Bill update ho gaya. Hataya hua product stock me wapas aa gaya.',
        ),
        backgroundColor: Colors.teal.shade800,
      ),
    );
  }

  // ==================== TAB 3: BILLS & INVOICES ====================
  Widget _buildInvoicesTab() {
    if (_periodInvoices.isEmpty) {
      return const Center(
        child: Text('No bills recorded in this period', style: TextStyle(color: Colors.grey, fontSize: 12)),
      );
    }

    return ListView.builder(
      itemCount: _periodInvoices.length,
      itemBuilder: (ctx, i) {
        final inv = _periodInvoices[i];
        final timeStr = inv.createdAt.length >= 16 ? inv.createdAt.substring(11, 16) : '';

        return Card(
          elevation: 1,
          margin: const EdgeInsets.only(bottom: 8),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          child: ListTile(
            leading: CircleAvatar(
              backgroundColor: inv.paymentMode == 'CREDIT' ? Colors.orange.shade100 : Colors.teal.shade50,
              child: Icon(
                inv.paymentMode == 'CREDIT' ? Icons.book : Icons.receipt,
                color: inv.paymentMode == 'CREDIT' ? Colors.orange.shade800 : Colors.teal.shade800,
                size: 20,
              ),
            ),
            title: Row(
              children: [
                Text(inv.invoiceNumber, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                if (timeStr.isNotEmpty) ...[
                  const SizedBox(width: 6),
                  Text('($timeStr)', style: const TextStyle(fontSize: 10, color: Colors.grey)),
                ],
              ],
            ),
            subtitle: Text(
              '${inv.customerName} • ${inv.paymentMode} • Profit: ₹${inv.totalProfit.toStringAsFixed(1)}',
              style: const TextStyle(fontSize: 11, color: Colors.black54),
            ),
            trailing: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  '₹${inv.totalAmount.toStringAsFixed(2)}',
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Colors.teal),
                ),
                IconButton(
                  tooltip: 'Edit Bill',
                  icon: const Icon(Icons.edit_note, color: Colors.orange),
                  onPressed: () => _editInvoice(inv),
                ),
              ],
            ),
            onTap: () async {
              final items = await DatabaseHelper.instance.getInvoiceItems(inv.id!);
              if (!mounted) return;
              Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => ReceiptScreen(invoice: inv, items: items)),
              );
            },
          ),
        );
      },
    );
  }
}
