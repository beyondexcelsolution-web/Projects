import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../models/salon_models.dart';
import '../services/salon_repository.dart';
import '../theme/app_theme.dart';

class InventoryScreen extends StatefulWidget {
  final SalonRepository repo;
  final int initialTab;
  final VoidCallback? onDataChanged;

  const InventoryScreen({super.key, required this.repo, this.initialTab = 0, this.onDataChanged});

  @override
  State<InventoryScreen> createState() => _InventoryScreenState();
}

class _InventoryScreenState extends State<InventoryScreen> with SingleTickerProviderStateMixin {
  late TabController _tabCtrl;
  List<InventoryProduct> _items = [];
  List<InventoryLogEntry> _logs = [];
  List<StockRequisitionItem> _requests = [];
  List<UserAccount> _staff = [];
  bool _loading = true;
  bool _lowStockOnly = false;
  String _search = '';

  @override
  void initState() {
    super.initState();
    final isOwner = widget.repo.currentUser?.isOwner ?? false;
    _tabCtrl = TabController(
      length: isOwner ? 4 : 2,
      vsync: this,
      initialIndex: widget.initialTab.clamp(0, isOwner ? 3 : 1),
    );
    _load();
  }

  @override
  void dispose() {
    _tabCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final isOwner = widget.repo.currentUser?.isOwner ?? false;
      final items = (widget.repo.currentUser?.hasPerm('can_view_inventory') ?? false)
          ? await widget.repo.getInventory()
          : <InventoryProduct>[];
      final reqs = await widget.repo.getStockRequests();
      final logs = isOwner ? await widget.repo.getInventoryLogs() : <InventoryLogEntry>[];
      final staff = isOwner ? await widget.repo.getStaff() : <UserAccount>[];
      if (mounted) {
        setState(() {
          _items = items;
          _requests = reqs;
          _logs = logs;
          _staff = staff;
          _loading = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _openAddProductDialog() {
    final nameCtrl = TextEditingController();
    final brandCtrl = TextEditingController();
    final supCtrl = TextEditingController(text: 'Direct Distributor');
    final qtyCtrl = TextEditingController(text: '10');
    final minCtrl = TextEditingController(text: '4');
    final buyCtrl = TextEditingController(text: '450');
    final sellCtrl = TextEditingController(text: '950');
    String cat = 'Hair Care';
    bool isRetail = true;

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModal) => Container(
          decoration: const BoxDecoration(color: Colors.white, borderRadius: BorderRadius.vertical(top: Radius.circular(26))),
          padding: EdgeInsets.fromLTRB(20, 16, 20, MediaQuery.of(ctx).viewInsets.bottom + 20),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Add Inventory Product', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
                const SizedBox(height: 10),
                TextField(controller: nameCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Product Name')),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(child: TextField(controller: brandCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Brand'))),
                    const SizedBox(width: 8),
                    Expanded(child: TextField(controller: supCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Supplier'))),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: cat,
                        decoration: const InputDecoration(isDense: true, labelText: 'Category'),
                        items: ['Hair Care', 'Spa Care', 'Skin Care', 'Nails', 'Grooming']
                            .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                            .toList(),
                        onChanged: (v) => setModal(() => cat = v ?? 'Hair Care'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: TextField(controller: qtyCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(isDense: true, labelText: 'Opening Qty')),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: TextField(controller: minCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(isDense: true, labelText: 'Alert Qty')),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(child: TextField(controller: buyCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(isDense: true, labelText: 'Buy Cost (₹)'))),
                    const SizedBox(width: 8),
                    Expanded(child: TextField(controller: sellCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(isDense: true, labelText: 'Sell MRP (₹)'))),
                  ],
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  title: const Text('Available for Retail Sale', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
                  value: isRetail,
                  onChanged: (v) => setModal(() => isRetail = v),
                ),
                ElevatedButton(
                  onPressed: () async {
                    if (nameCtrl.text.trim().isEmpty) return;
                    await widget.repo.addInventoryProduct(
                      name: nameCtrl.text.trim(),
                      brand: brandCtrl.text.trim(),
                      category: cat,
                      unit: 'pcs',
                      stockQty: double.tryParse(qtyCtrl.text) ?? 0,
                      minStockAlert: double.tryParse(minCtrl.text) ?? 4,
                      purchasePrice: double.tryParse(buyCtrl.text) ?? 0,
                      sellingPrice: double.tryParse(sellCtrl.text) ?? 0,
                      supplierName: supCtrl.text.trim(),
                      isRetail: isRetail,
                    );
                    if (ctx.mounted) Navigator.pop(ctx);
                    await _load();
                    widget.onDataChanged?.call();
                  },
                  child: const Text('Save & Log Stock In'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  void _openRestockDialog(InventoryProduct item) {
    final qtyCtrl = TextEditingController(text: '5');
    final supCtrl = TextEditingController(text: item.supplierName ?? '');
    final refCtrl = TextEditingController();

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
        title: Text('Stock In • ${item.name}', style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 16)),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: qtyCtrl, keyboardType: TextInputType.number, decoration: InputDecoration(isDense: true, labelText: 'Quantity Received (${item.unit})')),
            const SizedBox(height: 8),
            TextField(controller: supCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Supplier Name')),
            const SizedBox(height: 8),
            TextField(controller: refCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Invoice / Batch No.')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
            onPressed: () async {
              final qty = double.tryParse(qtyCtrl.text) ?? 0;
              if (qty <= 0) return;
              await widget.repo.restockInventory(item.id, qty, supplier: supCtrl.text.trim(), refNo: refCtrl.text.trim());
              if (ctx.mounted) Navigator.pop(ctx);
              await _load();
              widget.onDataChanged?.call();
            },
            child: const Text('Add Stock In'),
          ),
        ],
      ),
    );
  }

  void _openReissueDialog(InventoryProduct item) {
    final qtyCtrl = TextEditingController(text: '1');
    final noteCtrl = TextEditingController();
    String issuedTo = _staff.isNotEmpty ? _staff.first.name : 'Spa Cabin';

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlg) => AlertDialog(
          backgroundColor: Colors.white,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
          title: Text('Reissue Stock • ${item.name}', style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 16)),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text('Available: ${item.stockQty.toInt()} ${item.unit}', style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.primary)),
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                value: issuedTo,
                decoration: const InputDecoration(isDense: true, labelText: 'Issue To (Staff / Station)'),
                items: [
                  ..._staff.map((u) => DropdownMenuItem(value: u.name, child: Text(u.name))),
                  const DropdownMenuItem(value: 'Spa Cabin', child: Text('Spa Cabin')),
                  const DropdownMenuItem(value: 'Hair Station', child: Text('Hair Station')),
                ],
                onChanged: (v) => setDlg(() => issuedTo = v ?? 'Spa Cabin'),
              ),
              const SizedBox(height: 8),
              TextField(controller: qtyCtrl, keyboardType: TextInputType.number, decoration: InputDecoration(isDense: true, labelText: 'Qty to Issue (${item.unit})')),
              const SizedBox(height: 8),
              TextField(controller: noteCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Note (Optional)')),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.amber),
              onPressed: () async {
                final qty = double.tryParse(qtyCtrl.text) ?? 0;
                if (qty <= 0) return;
                await widget.repo.reissueInventory(item.id, qty, issuedTo: issuedTo, note: noteCtrl.text.trim());
                if (ctx.mounted) Navigator.pop(ctx);
                await _load();
                widget.onDataChanged?.call();
              },
              child: const Text('Confirm Reissue'),
            ),
          ],
        ),
      ),
    );
  }

  void _openReconcileDialog(InventoryProduct item) {
    final physCtrl = TextEditingController(text: '${item.stockQty.toInt()}');
    final noteCtrl = TextEditingController(text: 'Physical shelf count verified');

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlg) {
          final phys = double.tryParse(physCtrl.text) ?? item.stockQty;
          final variance = phys - item.stockQty;
          return AlertDialog(
            backgroundColor: Colors.white,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
            title: Text('Stock Reconcile • ${item.name}', style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 16)),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('System Stock:', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
                    Text('${item.stockQty.toInt()} ${item.unit}', style: const TextStyle(fontWeight: FontWeight.w800)),
                  ],
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: physCtrl,
                  keyboardType: TextInputType.number,
                  onChanged: (_) => setDlg(() {}),
                  decoration: const InputDecoration(isDense: true, labelText: 'Actual Physical Count'),
                ),
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                    color: variance == 0 ? AppColors.emeraldSoft : AppColors.roseSoft,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Text(
                    variance == 0 ? 'Perfect Match (0 variance)' : 'Variance: ${variance > 0 ? '+' : ''}${variance.toStringAsFixed(0)} ${item.unit}',
                    style: TextStyle(fontWeight: FontWeight.w800, fontSize: 12, color: variance == 0 ? AppColors.emerald : AppColors.rose),
                  ),
                ),
                const SizedBox(height: 8),
                TextField(controller: noteCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Audit Note')),
              ],
            ),
            actions: [
              TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
              ElevatedButton(
                onPressed: () async {
                  final p = double.tryParse(physCtrl.text) ?? item.stockQty;
                  await widget.repo.reconcileInventory(item.id, p, note: noteCtrl.text.trim());
                  if (ctx.mounted) Navigator.pop(ctx);
                  await _load();
                  widget.onDataChanged?.call();
                },
                child: const Text('Save Reconciliation'),
              ),
            ],
          );
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isOwner = widget.repo.currentUser?.isOwner ?? false;
    final pendingReqCount = _requests.where((r) => r.status == 'pending').length;

    return Scaffold(
      appBar: AppBar(
        title: Text(isOwner ? 'Detailed Inventory & Audit' : 'Daily Stock Issue'),
        actions: [
          if (isOwner)
            Padding(
              padding: const EdgeInsets.only(right: 12),
              child: ElevatedButton.icon(
                style: ElevatedButton.styleFrom(padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8)),
                onPressed: _openAddProductDialog,
                icon: const Icon(Icons.add_rounded, size: 18),
                label: const Text('Add Item'),
              ),
            ),
        ],
        bottom: TabBar(
          controller: _tabCtrl,
          isScrollable: true,
          labelColor: AppColors.primary,
          unselectedLabelColor: AppColors.textMuted,
          indicatorColor: AppColors.primary,
          labelStyle: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12),
          tabs: isOwner
              ? [
                  Tab(text: 'Stock (${_items.length})'),
                  Tab(text: 'Staff Requests ($pendingReqCount)'),
                  const Tab(text: 'In/Out Ledger'),
                  const Tab(text: 'Reconcile'),
                ]
              : [
                  const Tab(text: 'Raise Daily Issue'),
                  Tab(text: 'Stock Qty (${_items.length})'),
                ],
        ),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : TabBarView(
              controller: _tabCtrl,
              children: isOwner
                  ? [
                      _buildStockList(isOwner: true),
                      _buildOwnerRequestsInbox(),
                      _buildLedgerTab(),
                      _buildReconcileTab(),
                    ]
                  : [
                      _buildEmployeeRequestScreen(),
                      _buildStockList(isOwner: false),
                    ],
            ),
    );
  }

  Widget _buildStockList({required bool isOwner}) {
    final lowCount = _items.where((i) => i.isLowStock).length;
    final totalValuation = _items.fold<double>(0, (s, i) => s + (i.stockQty * (i.purchasePrice ?? 0)));
    final visible = _items.where((i) {
      if (_lowStockOnly && !i.isLowStock) return false;
      if (_search.isNotEmpty && !i.name.toLowerCase().contains(_search.toLowerCase())) return false;
      return true;
    }).toList();

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(14),
        children: [
          Row(
            children: [
              Expanded(
                child: _MetricPill(label: 'Products', value: '${_items.length}', color: AppColors.primary, bg: AppColors.primaryLight),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _MetricPill(
                  label: 'Low Stock',
                  value: '$lowCount',
                  color: lowCount > 0 ? AppColors.rose : AppColors.emerald,
                  bg: lowCount > 0 ? AppColors.roseSoft : AppColors.emeraldSoft,
                  onTap: () => setState(() => _lowStockOnly = !_lowStockOnly),
                ),
              ),
              if (isOwner) ...[
                const SizedBox(width: 8),
                Expanded(
                  child: _MetricPill(label: 'Value', value: formatRupee(totalValuation), color: AppColors.emerald, bg: AppColors.emeraldSoft),
                ),
              ],
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: TextField(
                  onChanged: (v) => setState(() => _search = v),
                  decoration: const InputDecoration(isDense: true, hintText: 'Search stock...', prefixIcon: Icon(Icons.search_rounded)),
                ),
              ),
              const SizedBox(width: 8),
              FilterChip(
                label: const Text('Low Only'),
                selected: _lowStockOnly,
                selectedColor: AppColors.roseSoft,
                onSelected: (v) => setState(() => _lowStockOnly = v),
              ),
            ],
          ),
          const SizedBox(height: 10),
          ...visible.map(
            (item) => Card(
              margin: const EdgeInsets.only(bottom: 10),
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: item.isLowStock ? AppColors.roseSoft : AppColors.skySoft,
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Icon(
                            item.isLowStock ? Icons.warning_amber_rounded : Icons.inventory_2_rounded,
                            color: item.isLowStock ? AppColors.rose : AppColors.sky,
                            size: 20,
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(item.name, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
                              Text(
                                isOwner
                                    ? '${item.brand} • Supplier: ${item.supplierName ?? 'Direct'}'
                                    : '${item.brand} • ${item.category}',
                                style: const TextStyle(fontSize: 11, color: AppColors.textMuted),
                              ),
                            ],
                          ),
                        ),
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            Text(
                              '${item.stockQty.toInt()} ${item.unit}',
                              style: TextStyle(fontWeight: FontWeight.w900, fontSize: 15, color: item.isLowStock ? AppColors.rose : AppColors.emerald),
                            ),
                            if (isOwner && item.purchasePrice != null)
                              Text('Cost ${formatRupee(item.purchasePrice!)}', style: const TextStyle(fontSize: 10, color: AppColors.textMuted)),
                          ],
                        ),
                      ],
                    ),
                    if (isOwner) ...[
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          if (item.lastRestockedAt != null)
                            Expanded(
                              child: Text(
                                'In: ${DateFormat('dd MMM').format(item.lastRestockedAt!)}',
                                style: const TextStyle(fontSize: 10, color: AppColors.textMuted, fontWeight: FontWeight.w600),
                              ),
                            ),
                          TextButton.icon(
                            onPressed: () => _openRestockDialog(item),
                            icon: const Icon(Icons.add_box_rounded, size: 15, color: AppColors.emerald),
                            label: const Text('Stock In', style: TextStyle(fontSize: 11, color: AppColors.emerald, fontWeight: FontWeight.w800)),
                          ),
                          TextButton.icon(
                            onPressed: () => _openReissueDialog(item),
                            icon: const Icon(Icons.assignment_ind_rounded, size: 15, color: AppColors.amber),
                            label: const Text('Reissue', style: TextStyle(fontSize: 11, color: AppColors.amber, fontWeight: FontWeight.w800)),
                          ),
                          TextButton.icon(
                            onPressed: () => _openReconcileDialog(item),
                            icon: const Icon(Icons.fact_check_rounded, size: 15, color: AppColors.primary),
                            label: const Text('Reconcile', style: TextStyle(fontSize: 11, color: AppColors.primary, fontWeight: FontWeight.w800)),
                          ),
                        ],
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildOwnerRequestsInbox() {
    if (_requests.isEmpty) {
      return const Center(child: Text('No daily inventory requests from staff.', style: TextStyle(color: AppColors.textMuted)));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(14),
      itemCount: _requests.length,
      itemBuilder: (_, i) {
        final r = _requests[i];
        final pending = r.status == 'pending';
        return Card(
          margin: const EdgeInsets.only(bottom: 10),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    CircleAvatar(
                      backgroundColor: r.urgency == 'urgent' ? AppColors.roseSoft : AppColors.amberSoft,
                      child: Icon(Icons.campaign_rounded, color: r.urgency == 'urgent' ? AppColors.rose : AppColors.amber),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('${r.itemName} (${r.requestedQty.toInt()} ${r.unit})',
                              style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
                          Text('Requested by ${r.requestedByName} • ${DateFormat('dd MMM, hh:mm a').format(r.createdAt)}',
                              style: const TextStyle(fontSize: 11, color: AppColors.textMuted)),
                        ],
                      ),
                    ),
                    Chip(
                      backgroundColor: pending ? AppColors.roseSoft : AppColors.emeraldSoft,
                      label: Text(
                        pending ? r.urgency.toUpperCase() : r.status.replaceAll('_', ' ').toUpperCase(),
                        style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: pending ? AppColors.rose : AppColors.emerald),
                      ),
                    ),
                  ],
                ),
                if (r.note.isNotEmpty) ...[
                  const SizedBox(height: 6),
                  Text('Note: ${r.note}', style: const TextStyle(fontSize: 12)),
                ],
                if (pending) ...[
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton(
                          onPressed: () async {
                            await widget.repo.resolveStockRequest(r.id, action: 'mark_ordered');
                            await _load();
                            widget.onDataChanged?.call();
                          },
                          child: const Text('Mark Ordered', style: TextStyle(fontSize: 12)),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: ElevatedButton.icon(
                          style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
                          onPressed: () async {
                            await widget.repo.resolveStockRequest(r.id, action: 'approve_restock', restockQty: r.requestedQty);
                            await _load();
                            widget.onDataChanged?.call();
                          },
                          icon: const Icon(Icons.check_rounded, size: 16),
                          label: const Text('Approve & Restock', style: TextStyle(fontSize: 12)),
                        ),
                      ),
                    ],
                  ),
                ],
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildLedgerTab() {
    if (_logs.isEmpty) {
      return const Center(child: Text('No stock movement logged yet.', style: TextStyle(color: AppColors.textMuted)));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(14),
      itemCount: _logs.length,
      itemBuilder: (_, i) {
        final l = _logs[i];
        final color = l.actionType == 'stock_in'
            ? AppColors.emerald
            : (l.actionType == 'reissue' ? AppColors.amber : (l.actionType == 'reconcile' ? AppColors.primary : AppColors.sky));
        final label = l.actionType == 'stock_in'
            ? 'STOCK IN'
            : (l.actionType == 'reissue' ? 'REISSUED' : (l.actionType == 'reconcile' ? 'RECONCILE' : 'RETAIL SALE'));

        return Card(
          margin: const EdgeInsets.only(bottom: 8),
          child: ListTile(
            leading: CircleAvatar(
              backgroundColor: color.withOpacity(0.15),
              child: Text(
                '${l.changeQty >= 0 ? '+' : ''}${l.changeQty.toInt()}',
                style: TextStyle(fontWeight: FontWeight.w900, fontSize: 12, color: color),
              ),
            ),
            title: Text(l.itemName, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
            subtitle: Text(
              '$label • ${l.issuedTo} • Ref: ${l.referenceNo}\n${DateFormat('dd MMM, hh:mm a').format(l.createdAt)} • ${l.note}',
              style: const TextStyle(fontSize: 11),
            ),
            isThreeLine: true,
            trailing: Text('Bal: ${l.balanceAfter.toInt()}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12)),
          ),
        );
      },
    );
  }

  Widget _buildReconcileTab() {
    return ListView.builder(
      padding: const EdgeInsets.all(14),
      itemCount: _items.length,
      itemBuilder: (_, i) {
        final item = _items[i];
        return Card(
          margin: const EdgeInsets.only(bottom: 8),
          child: ListTile(
            title: Text(item.name, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
            subtitle: Text(
              'Expected: ${item.stockQty.toInt()} ${item.unit} • Last Audit: ${item.lastReconciledAt != null ? DateFormat('dd MMM').format(item.lastReconciledAt!) : 'Never'}',
              style: const TextStyle(fontSize: 11),
            ),
            trailing: ElevatedButton(
              onPressed: () => _openReconcileDialog(item),
              child: const Text('Audit Count', style: TextStyle(fontSize: 12)),
            ),
          ),
        );
      },
    );
  }

  Widget _buildEmployeeRequestScreen() {
    return _DailyStockRequestForm(
      repo: widget.repo,
      items: _items,
      myRequests: _requests,
      onSubmitted: _load,
    );
  }
}

class _DailyStockRequestForm extends StatefulWidget {
  final SalonRepository repo;
  final List<InventoryProduct> items;
  final List<StockRequisitionItem> myRequests;
  final VoidCallback onSubmitted;

  const _DailyStockRequestForm({required this.repo, required this.items, required this.myRequests, required this.onSubmitted});

  @override
  State<_DailyStockRequestForm> createState() => _DailyStockRequestFormState();
}

class _DailyStockRequestFormState extends State<_DailyStockRequestForm> {
  InventoryProduct? _selectedItem;
  final _customItemCtrl = TextEditingController();
  final _qtyCtrl = TextEditingController(text: '2');
  final _noteCtrl = TextEditingController();
  String _urgency = 'urgent';
  bool _sending = false;

  @override
  void initState() {
    super.initState();
    if (widget.items.isNotEmpty) _selectedItem = widget.items.first;
  }

  @override
  void dispose() {
    _customItemCtrl.dispose();
    _qtyCtrl.dispose();
    _noteCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(14),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Daily Stock Needed? Alert Owner!', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 16)),
                const SizedBox(height: 10),
                if (widget.items.isNotEmpty)
                  DropdownButtonFormField<InventoryProduct>(
                    value: _selectedItem,
                    decoration: const InputDecoration(isDense: true, labelText: 'Select Salon Item'),
                    items: widget.items
                        .map((i) => DropdownMenuItem(value: i, child: Text('${i.name} (Left: ${i.stockQty.toInt()})')))
                        .toList(),
                    onChanged: (v) => setState(() => _selectedItem = v),
                  ),
                const SizedBox(height: 8),
                TextField(
                  controller: _customItemCtrl,
                  decoration: const InputDecoration(isDense: true, labelText: 'Or Type Other Item Needed (Optional)'),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextField(controller: _qtyCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(isDense: true, labelText: 'Qty Needed')),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: _urgency,
                        decoration: const InputDecoration(isDense: true, labelText: 'Urgency'),
                        items: const [
                          DropdownMenuItem(value: 'urgent', child: Text('Urgent Today')),
                          DropdownMenuItem(value: 'normal', child: Text('Normal')),
                        ],
                        onChanged: (v) => setState(() => _urgency = v ?? 'urgent'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                TextField(controller: _noteCtrl, decoration: const InputDecoration(isDense: true, labelText: 'Reason / Station Note')),
                const SizedBox(height: 12),
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(backgroundColor: AppColors.coral, padding: const EdgeInsets.symmetric(vertical: 14)),
                  onPressed: _sending
                      ? null
                      : () async {
                          setState(() => _sending = true);
                          final itemName = _customItemCtrl.text.trim().isNotEmpty
                              ? _customItemCtrl.text.trim()
                              : (_selectedItem?.name ?? 'Salon Item');
                          final qty = double.tryParse(_qtyCtrl.text) ?? 1;
                          final waUrl = await widget.repo.createStockRequest(
                            inventoryItemId: _customItemCtrl.text.trim().isEmpty ? _selectedItem?.id : null,
                            itemName: itemName,
                            qty: qty,
                            unit: _selectedItem?.unit ?? 'pcs',
                            urgency: _urgency,
                            note: _noteCtrl.text.trim(),
                          );
                          _customItemCtrl.clear();
                          _noteCtrl.clear();
                          widget.onSubmitted();
                          if (context.mounted) {
                            setState(() => _sending = false);
                            ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(
                                content: const Text('Stock alert sent to Owner Dashboard!'),
                                backgroundColor: AppColors.emerald,
                                action: SnackBarAction(
                                  label: 'WhatsApp Owner',
                                  textColor: Colors.white,
                                  onPressed: () {
                                    final msg = Uri.decodeComponent(waUrl.split('text=').last);
                                    SalonRepository.openWhatsAppChat(context, widget.repo.salon.phone, msg);
                                  },
                                ),
                              ),
                            );
                          }
                        },
                  icon: const Icon(Icons.notifications_active_rounded),
                  label: const Text('Send Stock Alert to Admin'),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),
        const Text('My Recent Stock Requests', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
        const SizedBox(height: 8),
        ...widget.myRequests.map(
          (r) => Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              title: Text('${r.itemName} (${r.requestedQty.toInt()} ${r.unit})', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
              subtitle: Text('${DateFormat('dd MMM, hh:mm a').format(r.createdAt)} • ${r.note}', style: const TextStyle(fontSize: 11)),
              trailing: Chip(
                backgroundColor: r.status == 'pending' ? AppColors.amberSoft : AppColors.emeraldSoft,
                label: Text(r.status.replaceAll('_', ' ').toUpperCase(), style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800)),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _MetricPill extends StatelessWidget {
  final String label;
  final String value;
  final Color color;
  final Color bg;
  final VoidCallback? onTap;

  const _MetricPill({required this.label, required this.value, required this.color, required this.bg, this.onTap});

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Ink(
        padding: const EdgeInsets.all(10),
        decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(16)),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(value, style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900, color: color)),
            Text(label, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.textDark)),
          ],
        ),
      ),
    );
  }
}
