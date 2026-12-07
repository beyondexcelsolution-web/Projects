import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:share_plus/share_plus.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';

class SalesScreen extends StatefulWidget {
  const SalesScreen({super.key});

  @override
  State<SalesScreen> createState() => _SalesScreenState();
}

class _SalesScreenState extends State<SalesScreen> {
  TimePeriod _period = TimePeriod.monthly;
  String _statusFilter = 'All';
  String _search = '';

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    if (!provider.canView(AppModule.sales)) {
      return const Scaffold(
        body: SafeArea(child: PermissionDeniedView(moduleName: 'Sales')),
      );
    }

    final list = provider.salesForPeriod(_period).where((s) {
      if (_statusFilter != 'All' && s.paymentStatus != _statusFilter) {
        return false;
      }
      if (_search.isNotEmpty) {
        final q = _search.toLowerCase();
        return s.invoiceNo.toLowerCase().contains(q) ||
            s.clientName.toLowerCase().contains(q);
      }
      return true;
    }).toList();

    final totalRev = list.fold<double>(0, (s, e) => s + e.totalAmount);
    final totalDue = list.fold<double>(0, (s, e) => s + e.dueAmount);

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Sales & Billing'),
        actions: [
          if (provider.canCreate(AppModule.sales))
            Padding(
              padding: const EdgeInsets.only(right: 10),
              child: FilledButton.icon(
                style: FilledButton.styleFrom(backgroundColor: AppColors.emerald),
                onPressed: () => Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const NewSaleScreen()),
                ),
                icon: const Icon(Icons.add_rounded, size: 18),
                label: const Text('New Sale'),
              ),
            ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 10),
            child: Column(
              children: [
                PeriodFilterBar(
                  selected: _period,
                  onChanged: (p) => setState(() => _period = p),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: AppColors.emeraldSoft,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Total Sales',
                                style: TextStyle(
                                    fontSize: 11.5,
                                    color: AppColors.emerald,
                                    fontWeight: FontWeight.w600)),
                            Text(
                              AppFormatters.currency(totalRev),
                              style: const TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.emerald),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: AppColors.amberSoft,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Pending Dues',
                                style: TextStyle(
                                    fontSize: 11.5,
                                    color: AppColors.amber,
                                    fontWeight: FontWeight.w600)),
                            Text(
                              AppFormatters.currency(totalDue),
                              style: const TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.amber),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                TextField(
                  onChanged: (v) => setState(() => _search = v.trim()),
                  decoration: const InputDecoration(
                    hintText: 'Search invoice no. or client name...',
                    prefixIcon: Icon(Icons.search_rounded),
                  ),
                ),
                const SizedBox(height: 8),
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: ['All', 'Paid', 'Partial', 'Pending']
                        .map((st) => Padding(
                              padding: const EdgeInsets.only(right: 8),
                              child: ChoiceChip(
                                label: Text(st),
                                selected: _statusFilter == st,
                                onSelected: (_) =>
                                    setState(() => _statusFilter = st),
                              ),
                            ))
                        .toList(),
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: list.isEmpty
                ? EmptyStateView(
                    icon: Icons.receipt_long_rounded,
                    title: 'No Sales Found',
                    subtitle: 'Create a plywood sale invoice to track revenue & stock out.',
                    actionLabel: provider.canCreate(AppModule.sales)
                        ? 'Create New Sale'
                        : null,
                    onAction: provider.canCreate(AppModule.sales)
                        ? () => Navigator.push(
                              context,
                              MaterialPageRoute(
                                  builder: (_) => const NewSaleScreen()),
                            )
                        : null,
                  )
                : ListView.separated(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                    itemCount: list.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 10),
                    itemBuilder: (_, i) {
                      final sale = list[i];
                      return ClickableCard(
                        onTap: () => _showSaleDetailSheet(context, provider, sale),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    '${sale.invoiceNo} • ${sale.clientName}',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      fontWeight: FontWeight.w700,
                                      fontSize: 14.5,
                                    ),
                                  ),
                                ),
                                StatusBadge.payment(sale.paymentStatus),
                              ],
                            ),
                            const SizedBox(height: 6),
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Text(
                                  '${sale.totalSheets} sheets • ${AppFormatters.sqFt(sale.totalSqFt)} • ${AppFormatters.date(sale.saleDate)}',
                                  style: const TextStyle(
                                    fontSize: 12,
                                    color: AppColors.textSecondary,
                                  ),
                                ),
                                Text(
                                  AppFormatters.currency(sale.totalAmount),
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w800,
                                    fontSize: 15.5,
                                    color: AppColors.textPrimary,
                                  ),
                                ),
                              ],
                            ),
                            if (sale.dueAmount > 0) ...[
                              const SizedBox(height: 4),
                              Text(
                                'Due Balance: ${AppFormatters.currency(sale.dueAmount)} (${sale.paymentMode})',
                                style: const TextStyle(
                                  fontSize: 11.5,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.red,
                                ),
                              ),
                            ],
                          ],
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }

  void _showSaleDetailSheet(
      BuildContext context, AppProvider provider, SaleOrder sale) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.74,
        maxChildSize: 0.92,
        builder: (_, scrollCtrl) => ListView(
          controller: scrollCtrl,
          padding: const EdgeInsets.all(20),
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      sale.invoiceNo,
                      style: const TextStyle(
                          fontSize: 19, fontWeight: FontWeight.w800),
                    ),
                    Text(
                      '${sale.clientName} • ${AppFormatters.dateTime(sale.saleDate)}',
                      style: const TextStyle(
                          fontSize: 12.5, color: AppColors.textSecondary),
                    ),
                  ],
                ),
                StatusBadge.payment(sale.paymentStatus),
              ],
            ),
            const SizedBox(height: 14),
            const Text('Plywood Items',
                style: TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
            const SizedBox(height: 8),
            ...sale.items.map((item) => Container(
                  margin: const EdgeInsets.only(bottom: 8),
                  padding: const EdgeInsets.all(11),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceAlt,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(item.productName,
                                style: const TextStyle(
                                    fontWeight: FontWeight.w700, fontSize: 13.5)),
                            Text(
                              '${item.thickness} • ${item.sheetSize} • ${item.quantity} sh × ${AppFormatters.currency(item.unitRate)}',
                              style: const TextStyle(
                                  fontSize: 12, color: AppColors.textSecondary),
                            ),
                          ],
                        ),
                      ),
                      Text(
                        AppFormatters.currency(item.lineTotal),
                        style: const TextStyle(
                            fontWeight: FontWeight.w700, fontSize: 14),
                      ),
                    ],
                  ),
                )),
            const Divider(height: 22),
            _billRow('Subtotal', AppFormatters.currency(sale.subtotal)),
            if (sale.discount > 0)
              _billRow('Discount', '-${AppFormatters.currency(sale.discount)}'),
            if (sale.gstAmount > 0)
              _billRow('GST (${sale.gstPercent.toStringAsFixed(0)}%)',
                  AppFormatters.currency(sale.gstAmount)),
            if (sale.transportCharges > 0)
              _billRow('Loading / Transport',
                  AppFormatters.currency(sale.transportCharges)),
            _billRow('Grand Total', AppFormatters.currency(sale.totalAmount),
                isBold: true),
            _billRow('Paid (${sale.paymentMode})',
                AppFormatters.currency(sale.paidAmount),
                color: AppColors.emerald),
            if (sale.dueAmount > 0)
              _billRow('Balance Due', AppFormatters.currency(sale.dueAmount),
                  color: AppColors.red, isBold: true),
            if (provider.canViewProfit)
              _billRow('Est. Margin',
                  AppFormatters.currency(sale.estimatedProfit),
                  color: AppColors.primary),
            const SizedBox(height: 10),
            Text(
              'Entered by: ${sale.createdBy}${sale.vehicleNo.isNotEmpty ? ' • Vehicle: ${sale.vehicleNo}' : ''}',
              style: const TextStyle(
                  fontSize: 12, color: AppColors.textSecondary),
            ),
            const SizedBox(height: 16),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                if (sale.dueAmount > 0 && provider.canEdit(AppModule.sales))
                  ElevatedButton.icon(
                    style: ElevatedButton.styleFrom(
                        backgroundColor: AppColors.emerald),
                    onPressed: () {
                      Navigator.pop(ctx);
                      _showCollectPaymentDialog(context, provider, sale);
                    },
                    icon: const Icon(Icons.payments_rounded, size: 18),
                    label: const Text('Collect Payment'),
                  ),
                if (provider.canEdit(AppModule.sales))
                  OutlinedButton.icon(
                    onPressed: () {
                      Navigator.pop(ctx);
                      Navigator.push(
                        context,
                        MaterialPageRoute(
                            builder: (_) => NewSaleScreen(existing: sale)),
                      );
                    },
                    icon: const Icon(Icons.edit_outlined, size: 18),
                    label: const Text('Edit Bill'),
                  ),
                OutlinedButton.icon(
                  onPressed: () {
                    final summary = _formatInvoiceText(provider, sale);
                    Share.share(summary, subject: 'Invoice ${sale.invoiceNo}');
                  },
                  icon: const Icon(Icons.share_rounded, size: 18),
                  label: const Text('Share Bill'),
                ),
                if (provider.canDelete(AppModule.sales))
                  OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(
                      foregroundColor: AppColors.red,
                      side: const BorderSide(color: AppColors.red),
                    ),
                    onPressed: () async {
                      final ok = await showConfirmDialog(
                        context,
                        title: 'Delete Sale Invoice',
                        message:
                            'Deleting ${sale.invoiceNo} will restore ${sale.totalSheets} sheets back to inventory. Continue?',
                        confirmLabel: 'Delete & Restore',
                        isDestructive: true,
                      );
                      if (ok && context.mounted) {
                        Navigator.pop(ctx);
                        await provider.deleteSale(sale);
                        if (context.mounted) {
                          showAppSnack(
                              context, 'Sale deleted and stock restored.');
                        }
                      }
                    },
                    icon: const Icon(Icons.delete_outline_rounded, size: 18),
                    label: const Text('Delete'),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  String _formatInvoiceText(AppProvider provider, SaleOrder sale) {
    final sb = StringBuffer()
      ..writeln(provider.businessName)
      ..writeln('Invoice: ${sale.invoiceNo}')
      ..writeln('Date: ${AppFormatters.date(sale.saleDate)}')
      ..writeln('Client: ${sale.clientName}')
      ..writeln('---------------------------');
    for (final item in sale.items) {
      sb.writeln(
          '${item.productName} (${item.thickness}, ${item.sheetSize}) x ${item.quantity} = ${AppFormatters.currency(item.lineTotal)}');
    }
    sb
      ..writeln('---------------------------')
      ..writeln('Total: ${AppFormatters.currency(sale.totalAmount)}')
      ..writeln('Paid: ${AppFormatters.currency(sale.paidAmount)}')
      ..writeln('Due: ${AppFormatters.currency(sale.dueAmount)}');
    return sb.toString();
  }

  void _showCollectPaymentDialog(
      BuildContext context, AppProvider provider, SaleOrder sale) {
    final ctrl =
        TextEditingController(text: sale.dueAmount.toStringAsFixed(0));
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.surface,
        title: Text('Collect Payment • ${sale.invoiceNo}'),
        content: TextField(
          controller: ctrl,
          keyboardType: TextInputType.number,
          decoration: InputDecoration(
            labelText: 'Amount Received (₹)',
            helperText: 'Max due: ${AppFormatters.currency(sale.dueAmount)}',
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () async {
              final amt = double.tryParse(ctrl.text.trim()) ?? 0;
              if (amt <= 0) return;
              await provider.collectSalePayment(sale, amt);
              if (ctx.mounted) {
                Navigator.pop(ctx);
                showAppSnack(context, 'Payment recorded!');
              }
            },
            child: const Text('Save Payment'),
          ),
        ],
      ),
    );
  }

  Widget _billRow(String label, String value,
      {bool isBold = false, Color? color}) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label,
              style: TextStyle(
                fontWeight: isBold ? FontWeight.w700 : FontWeight.w500,
                color: AppColors.textSecondary,
              )),
          Text(value,
              style: TextStyle(
                fontWeight: isBold ? FontWeight.w800 : FontWeight.w600,
                fontSize: isBold ? 16 : 14,
                color: color ?? AppColors.textPrimary,
              )),
        ],
      ),
    );
  }
}

class NewSaleScreen extends StatefulWidget {
  final SaleOrder? existing;
  const NewSaleScreen({super.key, this.existing});

  @override
  State<NewSaleScreen> createState() => _NewSaleScreenState();
}

class _NewSaleScreenState extends State<NewSaleScreen> {
  late List<OrderLineItem> _items;
  late TextEditingController _invoiceNoCtrl;
  late TextEditingController _clientNameCtrl;
  late TextEditingController _discountCtrl;
  late TextEditingController _transportCtrl;
  late TextEditingController _paidCtrl;
  late TextEditingController _vehicleCtrl;
  double _gstPercent = 0;
  String _paymentMode = 'Cash';
  bool _payFull = true;
  bool _submitting = false;

  @override
  void initState() {
    super.initState();
    final provider = context.read<AppProvider>();
    final ex = widget.existing;
    _items = List<OrderLineItem>.from(ex?.items ?? []);
    _invoiceNoCtrl = TextEditingController(
        text: ex?.invoiceNo ?? provider.generateInvoiceNo());
    _clientNameCtrl =
        TextEditingController(text: ex?.clientName ?? 'Walk-in Customer');

    _discountCtrl = TextEditingController(
        text: ex != null ? ex.discount.toStringAsFixed(0) : '0');
    _transportCtrl = TextEditingController(
        text: ex != null ? ex.transportCharges.toStringAsFixed(0) : '0');
    _paidCtrl = TextEditingController(
        text: ex != null ? ex.paidAmount.toStringAsFixed(0) : '');
    _vehicleCtrl = TextEditingController(text: ex?.vehicleNo ?? '');
    _gstPercent = ex?.gstPercent ?? 0;
    _paymentMode = ex?.paymentMode ?? 'Cash';
    _payFull = ex == null ? true : ex.dueAmount <= 0.01;
  }

  @override
  void dispose() {
    _invoiceNoCtrl.dispose();
    _clientNameCtrl.dispose();
    _discountCtrl.dispose();
    _transportCtrl.dispose();
    _paidCtrl.dispose();
    _vehicleCtrl.dispose();
    super.dispose();
  }

  double get _subtotal => _items.fold(0, (s, e) => s + e.lineTotal);
  double get _discount => double.tryParse(_discountCtrl.text) ?? 0;
  double get _transport => double.tryParse(_transportCtrl.text) ?? 0;
  double get _taxable => (_subtotal - _discount).clamp(0, double.infinity);
  double get _gstAmount => _taxable * (_gstPercent / 100);
  double get _grandTotal => _taxable + _gstAmount + _transport;

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
          title: Text(widget.existing == null
              ? 'New Sale Invoice'
              : 'Edit Sale Invoice')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 30),
        children: [
          ClickableCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('1. Invoice & Customer Details',
                    style:
                        TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                const SizedBox(height: 10),
                TextField(
                  controller: _invoiceNoCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Invoice No.',
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _clientNameCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Customer Name',
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _vehicleCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Delivery Vehicle / Tempo No. (Optional)',
                    hintText: 'e.g. RJ-14-AB-1234',
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          ClickableCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('2. Plywood Items',
                        style: TextStyle(
                            fontWeight: FontWeight.w700, fontSize: 14)),
                    TextButton.icon(
                      onPressed: () => _addItemSheet(context, provider),
                      icon: const Icon(Icons.add_circle_outline_rounded,
                          size: 18),
                      label: const Text('Add Sheet Item'),
                    ),
                  ],
                ),
                if (_items.isEmpty)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 16),
                    child: Center(
                      child: Text(
                        'Tap "Add Sheet Item" to select plywood from godown.',
                        style: TextStyle(
                            color: AppColors.textSecondary, fontSize: 13),
                      ),
                    ),
                  )
                else
                  ..._items.asMap().entries.map((entry) {
                    final idx = entry.key;
                    final item = entry.value;
                    return Container(
                      margin: const EdgeInsets.only(top: 8),
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: AppColors.surfaceAlt,
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(item.productName,
                                    style: const TextStyle(
                                        fontWeight: FontWeight.w700,
                                        fontSize: 13.5)),
                                Text(
                                  '${item.thickness} • ${item.quantity} sh (${AppFormatters.sqFt(item.totalSqFt)}) × ${AppFormatters.currency(item.unitRate)}',
                                  style: const TextStyle(
                                      fontSize: 12,
                                      color: AppColors.textSecondary),
                                ),
                              ],
                            ),
                          ),
                          Text(
                            AppFormatters.currency(item.lineTotal),
                            style: const TextStyle(
                                fontWeight: FontWeight.w700, fontSize: 14),
                          ),
                          IconButton(
                            icon: const Icon(Icons.delete_outline_rounded,
                                color: AppColors.red, size: 20),
                            onPressed: () =>
                                setState(() => _items.removeAt(idx)),
                          ),
                        ],
                      ),
                    );
                  }),
              ],
            ),
          ),
          const SizedBox(height: 12),
          ClickableCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('3. Billing & Payment',
                    style:
                        TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _discountCtrl,
                        keyboardType: TextInputType.number,
                        onChanged: (_) => setState(() {}),
                        decoration:
                            const InputDecoration(labelText: 'Discount (₹)'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: DropdownButtonFormField<double>(
                        value: _gstPercent,
                        decoration: const InputDecoration(labelText: 'GST %'),
                        items: const [
                          DropdownMenuItem(value: 0, child: Text('No GST (0%)')),
                          DropdownMenuItem(value: 12, child: Text('GST 12%')),
                          DropdownMenuItem(value: 18, child: Text('GST 18%')),
                        ],
                        onChanged: (v) => setState(() => _gstPercent = v ?? 0),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _transportCtrl,
                        keyboardType: TextInputType.number,
                        onChanged: (_) => setState(() {}),
                        decoration: const InputDecoration(
                            labelText: 'Transport / Hamali (₹)'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: _paymentMode,
                        decoration:
                            const InputDecoration(labelText: 'Payment Mode'),
                        items: const ['Cash', 'UPI', 'Bank Transfer', 'Credit']
                            .map((m) =>
                                DropdownMenuItem(value: m, child: Text(m)))
                            .toList(),
                        onChanged: (v) =>
                            setState(() => _paymentMode = v ?? 'Cash'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Full Payment Received'),
                  subtitle: Text(
                      'Grand Total: ${AppFormatters.currency(_grandTotal)}'),
                  value: _payFull,
                  activeColor: AppColors.emerald,
                  onChanged: (v) => setState(() {
                    _payFull = v;
                    if (!v && _paidCtrl.text.isEmpty) _paidCtrl.text = '0';
                  }),
                ),
                if (!_payFull)
                  TextField(
                    controller: _paidCtrl,
                    keyboardType: TextInputType.number,
                    onChanged: (_) => setState(() {}),
                    decoration: InputDecoration(
                      labelText: 'Amount Paid Now (₹)',
                      helperText:
                          'Balance Due: ${AppFormatters.currency((_grandTotal - (double.tryParse(_paidCtrl.text) ?? 0)).clamp(0, double.infinity))}',
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 18),
          ElevatedButton.icon(
            style: ElevatedButton.styleFrom(
              backgroundColor: AppColors.emerald,
              padding: const EdgeInsets.symmetric(vertical: 15),
            ),
            onPressed: _submitting ? null : () => _submitSale(provider),
            icon: const Icon(Icons.check_circle_outline_rounded),
            label: Text(
              'Confirm Sale • ${AppFormatters.currency(_grandTotal)}',
              style: const TextStyle(fontSize: 15.5),
            ),
          ),
        ],
      ),
    );
  }

  void _addItemSheet(BuildContext context, AppProvider provider) {
    final availableProducts =
        provider.products.where((p) => p.stockQty > 0).toList();
    if (availableProducts.isEmpty) {
      showAppSnack(context, 'No in-stock plywood items available.',
          isError: true);
      return;
    }

    PlywoodProduct selected = availableProducts.first;
    final qtyCtrl = TextEditingController(text: '10');
    final rateCtrl =
        TextEditingController(text: selected.sellingRate.toStringAsFixed(0));

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModal) => Padding(
          padding: EdgeInsets.fromLTRB(
            20,
            16,
            20,
            MediaQuery.of(ctx).viewInsets.bottom + 20,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text('Add Plywood to Invoice',
                  style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
              const SizedBox(height: 12),
              DropdownButtonFormField<int>(
                value: selected.id,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Plywood Product'),
                items: availableProducts
                    .map((p) => DropdownMenuItem<int>(
                          value: p.id,
                          child: Text(
                            '${p.name} (${p.thickness}) • Stock: ${p.stockQty}',
                            overflow: TextOverflow.ellipsis,
                          ),
                        ))
                    .toList(),
                onChanged: (id) {
                  final match =
                      availableProducts.firstWhere((p) => p.id == id);
                  setModal(() {
                    selected = match;
                    rateCtrl.text = match.sellingRate.toStringAsFixed(0);
                  });
                },
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: qtyCtrl,
                      keyboardType: TextInputType.number,
                      decoration: InputDecoration(
                        labelText: 'Sheets (Max ${selected.stockQty})',
                      ),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: TextField(
                      controller: rateCtrl,
                      keyboardType: TextInputType.number,
                      decoration:
                          const InputDecoration(labelText: 'Rate / Sheet (₹)'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              ElevatedButton(
                onPressed: () {
                  final qty = int.tryParse(qtyCtrl.text.trim()) ?? 0;
                  final rate = double.tryParse(rateCtrl.text.trim()) ?? 0;
                  if (qty <= 0 || qty > selected.stockQty || rate <= 0) {
                    showAppSnack(
                      context,
                      'Check quantity (1-${selected.stockQty}) and rate.',
                      isError: true,
                    );
                    return;
                  }
                  setState(() {
                    _items.add(OrderLineItem(
                      productId: selected.id!,
                      productName: selected.name,
                      thickness: selected.thickness,
                      sheetSize: selected.sheetSize,
                      quantity: qty,
                      sqFtPerSheet: selected.sqFtPerSheet,
                      unitRate: rate,
                      costRate: selected.purchaseRate,
                    ));
                  });
                  Navigator.pop(ctx);
                },
                child: const Text('Add to Bill'),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _submitSale(AppProvider provider) async {
    if (_items.isEmpty) {
      showAppSnack(context, 'Add at least one plywood item.', isError: true);
      return;
    }
    setState(() => _submitting = true);
    try {
      final paid = _payFull
          ? _grandTotal
          : (double.tryParse(_paidCtrl.text.trim()) ?? 0)
              .clamp(0.0, _grandTotal);
      final status = paid >= _grandTotal - 0.01
          ? 'Paid'
          : paid > 0
              ? 'Partial'
              : 'Pending';

      final order = SaleOrder(
        id: widget.existing?.id,
        invoiceNo: _invoiceNoCtrl.text.trim().isEmpty
            ? provider.generateInvoiceNo()
            : _invoiceNoCtrl.text.trim(),
        clientName: _clientNameCtrl.text.trim().isEmpty
            ? 'Walk-in Customer'
            : _clientNameCtrl.text.trim(),
        saleDate: widget.existing?.saleDate ?? DateTime.now(),
        subtotal: _subtotal,
        discount: _discount,
        gstPercent: _gstPercent,
        gstAmount: _gstAmount,
        transportCharges: _transport,
        totalAmount: _grandTotal,
        paidAmount: paid,
        paymentMode: _paymentMode,
        paymentStatus: status,
        vehicleNo: _vehicleCtrl.text.trim(),
        createdBy:
            widget.existing?.createdBy ?? provider.currentUser?.name ?? 'Admin',
        items: _items,
      );
      if (widget.existing != null) {
        await provider.updateSale(widget.existing!, order);
      } else {
        await provider.createSale(order);
      }
      if (mounted) {
        Navigator.pop(context);
        showAppSnack(
          context,
          widget.existing == null
              ? 'Sale ${order.invoiceNo} created & stock updated!'
              : 'Sale ${order.invoiceNo} updated!',
        );
      }
    } catch (e) {
      if (mounted) showAppSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }
}
