import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';

class StockMovementScreen extends StatefulWidget {
  const StockMovementScreen({super.key});

  @override
  State<StockMovementScreen> createState() => _StockMovementScreenState();
}

class _StockMovementScreenState extends State<StockMovementScreen> {
  TimePeriod _period = TimePeriod.daily;
  String _typeFilter = 'ALL';
  String _search = '';

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    if (!provider.canView(AppModule.stock)) {
      return const Scaffold(
        body: SafeArea(
            child: PermissionDeniedView(moduleName: 'Stock In / Out')),
      );
    }

    final periodMovements = provider.movementsForPeriod(_period);
    final filtered = periodMovements.where((m) {
      if (_typeFilter != 'ALL' && m.type != _typeFilter) return false;
      if (_search.isNotEmpty) {
        final q = _search.toLowerCase();
        return m.productName.toLowerCase().contains(q) ||
            m.partyName.toLowerCase().contains(q) ||
            m.referenceCode.toLowerCase().contains(q);
      }
      return true;
    }).toList();

    final inSheets = provider.stockInSheetsForPeriod(_period);
    final outSheets = provider.stockOutSheetsForPeriod(_period);
    final inSqFt = provider.stockInSqFtForPeriod(_period);
    final outSqFt = provider.stockOutSqFtForPeriod(_period);
    final net = inSheets - outSheets;

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Stock In & Stock Out'),
        actions: [
          if (provider.canCreate(AppModule.stock))
            PopupMenuButton<String>(
              onSelected: (type) =>
                  showStockEntrySheet(context, initialType: type),
              itemBuilder: (_) => const [
                PopupMenuItem(value: 'IN', child: Text('+ Record Stock In')),
                PopupMenuItem(value: 'OUT', child: Text('- Record Stock Out')),
                PopupMenuItem(
                    value: 'DAMAGE', child: Text('! Record Damage / Wastage')),
                PopupMenuItem(
                    value: 'TRANSFER', child: Text('⇄ Transfer Godown')),
              ],
              child: Padding(
                padding: const EdgeInsets.only(right: 12),
                child: Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
                  decoration: BoxDecoration(
                    color: AppColors.primary,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: const Row(
                    children: [
                      Icon(Icons.add_rounded, color: Colors.white, size: 18),
                      SizedBox(width: 4),
                      Text(
                        'Entry',
                        style: TextStyle(
                            color: Colors.white, fontWeight: FontWeight.w600),
                      ),
                    ],
                  ),
                ),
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
                      child: _summaryPill(
                        label: 'Stock In',
                        sheets: '+$inSheets sh',
                        sqFt: AppFormatters.sqFt(inSqFt),
                        color: AppColors.emerald,
                        bg: AppColors.emeraldSoft,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: _summaryPill(
                        label: 'Stock Out',
                        sheets: '-$outSheets sh',
                        sqFt: AppFormatters.sqFt(outSqFt),
                        color: AppColors.blue,
                        bg: AppColors.blueSoft,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: _summaryPill(
                        label: 'Net Flow',
                        sheets: '${net >= 0 ? '+' : ''}$net sh',
                        sqFt: _period.label,
                        color: net >= 0 ? AppColors.primary : AppColors.red,
                        bg: AppColors.primarySoft,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                TextField(
                  onChanged: (v) => setState(() => _search = v.trim()),
                  decoration: const InputDecoration(
                    hintText: 'Search product, party, or bill ref...',
                    prefixIcon: Icon(Icons.search_rounded),
                  ),
                ),
                const SizedBox(height: 8),
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: ['ALL', 'IN', 'OUT', 'DAMAGE', 'TRANSFER']
                        .map((type) => Padding(
                              padding: const EdgeInsets.only(right: 8),
                              child: ChoiceChip(
                                label: Text(type == 'ALL' ? 'All Entries' : type),
                                selected: _typeFilter == type,
                                onSelected: (_) =>
                                    setState(() => _typeFilter = type),
                              ),
                            ))
                        .toList(),
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: filtered.isEmpty
                ? EmptyStateView(
                    icon: Icons.swap_vert_rounded,
                    title: 'No Stock Entries (${_period.label})',
                    subtitle:
                        'Record daily inward, outward dispatch, damage, or godown transfers.',
                    actionLabel: provider.canCreate(AppModule.stock)
                        ? 'Add Stock Movement'
                        : null,
                    onAction: provider.canCreate(AppModule.stock)
                        ? () => showStockEntrySheet(context)
                        : null,
                  )
                : ListView.separated(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                    itemCount: filtered.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                    itemBuilder: (_, i) {
                      final m = filtered[i];
                      return ClickableCard(
                        onTap: () => showMovementDetailDialog(context, m),
                        child: Row(
                          children: [
                            StatusBadge.movement(m.type),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    m.productName,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      fontWeight: FontWeight.w700,
                                      fontSize: 14,
                                    ),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    '${m.partyName.isNotEmpty ? m.partyName : m.godownLocation} • ${m.referenceCode}',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      fontSize: 12,
                                      color: AppColors.textSecondary,
                                    ),
                                  ),
                                  Text(
                                    '${AppFormatters.dateTime(m.createdAt)} • By ${m.createdBy}',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      fontSize: 11,
                                      color: AppColors.textMuted,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 8),
                            Column(
                              crossAxisAlignment: CrossAxisAlignment.end,
                              children: [
                                Text(
                                  '${m.type == 'IN' ? '+' : m.type == 'TRANSFER' ? '' : '-'}${m.quantity} sh',
                                  style: TextStyle(
                                    fontWeight: FontWeight.w800,
                                    fontSize: 15,
                                    color: m.type == 'IN'
                                        ? AppColors.emerald
                                        : m.type == 'TRANSFER'
                                            ? AppColors.primary
                                            : AppColors.red,
                                  ),
                                ),
                                Text(
                                  AppFormatters.sqFt(m.sqFtTotal),
                                  style: const TextStyle(
                                    fontSize: 11,
                                    color: AppColors.textSecondary,
                                  ),
                                ),
                              ],
                            ),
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

  Widget _summaryPill({
    required String label,
    required String sheets,
    required String sqFt,
    required Color color,
    required Color bg,
  }) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w600,
              color: color,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            sheets,
            style: TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w800,
              color: color,
            ),
          ),
          Text(
            sqFt,
            style: TextStyle(
              fontSize: 10.5,
              color: color.withOpacity(0.85),
            ),
          ),
        ],
      ),
    );
  }
}

void showMovementDetailDialog(BuildContext context, StockMovement m) {
  final provider = context.read<AppProvider>();
  showDialog(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: AppColors.surface,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
      title: Row(
        children: [
          StatusBadge.movement(m.type),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              m.referenceCode.isNotEmpty ? m.referenceCode : 'Stock Entry',
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
            ),
          ),
        ],
      ),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _kv('Product', m.productName),
          _kv('Quantity',
              '${m.quantity} units${m.sqFtTotal > 0 ? ' (${AppFormatters.sqFt(m.sqFtTotal)})' : ''}'),
          _kv('Godown', m.godownLocation),
          _kv('Reference', '${m.referenceType} (${m.referenceCode})'),
          if (m.partyName.isNotEmpty) _kv('Party / Reason', m.partyName),
          _kv('Entered By', m.createdBy),
          _kv('Date & Time', AppFormatters.dateTime(m.createdAt)),
        ],
      ),
      actions: [
        if (provider.canEdit(AppModule.stock))
          TextButton.icon(
            onPressed: () {
              Navigator.pop(ctx);
              showStockEntrySheet(context, existing: m);
            },
            icon: const Icon(Icons.edit_outlined, size: 17),
            label: const Text('Edit'),
          ),
        if (provider.canDelete(AppModule.stock))
          TextButton.icon(
            style: TextButton.styleFrom(foregroundColor: AppColors.red),
            onPressed: () async {
              final ok = await showConfirmDialog(
                context,
                title: 'Delete Stock Entry',
                message:
                    'Deleting this ${m.type} entry (${m.quantity} units) will adjust product stock back. Continue?',
                confirmLabel: 'Delete',
                isDestructive: true,
              );
              if (ok && context.mounted) {
                Navigator.pop(ctx);
                await provider.deleteStockMovement(m);
                if (context.mounted) {
                  showAppSnack(context, 'Stock entry deleted.');
                }
              }
            },
            icon: const Icon(Icons.delete_outline_rounded, size: 17),
            label: const Text('Delete'),
          ),
        ElevatedButton(
          onPressed: () => Navigator.pop(ctx),
          child: const Text('Close'),
        ),
      ],
    ),
  );
}

Widget _kv(String k, String v) {
  return Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 105,
          child: Text(
            k,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 12.5,
            ),
          ),
        ),
        Expanded(
          child: Text(
            v,
            style: const TextStyle(
              fontWeight: FontWeight.w600,
              fontSize: 13,
              color: AppColors.textPrimary,
            ),
          ),
        ),
      ],
    ),
  );
}

void showStockEntrySheet(
  BuildContext context, {
  String initialType = 'IN',
  PlywoodProduct? preselectedProduct,
  StockMovement? existing,
}) {
  final provider = context.read<AppProvider>();
  if (provider.products.isEmpty) {
    showAppSnack(context, 'Please add a product first.', isError: true);
    return;
  }

  String movementType = existing?.type ?? initialType;
  PlywoodProduct selectedProduct = preselectedProduct ??
      (existing != null
          ? provider.products.firstWhere(
              (p) => p.id == existing.productId,
              orElse: () => provider.products.first,
            )
          : provider.products.first);
  final targetGodownCtrl = TextEditingController(
      text: existing?.godownLocation ?? selectedProduct.godownLocation);
  final qtyCtrl = TextEditingController(
      text: existing != null ? existing.quantity.toString() : '');
  final partyCtrl = TextEditingController(text: existing?.partyName ?? '');
  final formKey = GlobalKey<FormState>();

  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppColors.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
    ),
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setModalState) => Padding(
        padding: EdgeInsets.fromLTRB(
          20,
          16,
          20,
          MediaQuery.of(ctx).viewInsets.bottom + 20,
        ),
        child: Form(
          key: formKey,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  existing == null
                      ? 'Record Stock Movement'
                      : 'Edit Stock Movement',
                  style: const TextStyle(
                      fontSize: 18, fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  children: ['IN', 'OUT', 'DAMAGE', 'TRANSFER']
                      .map((t) => ChoiceChip(
                            label: Text(t),
                            selected: movementType == t,
                            onSelected: (_) =>
                                setModalState(() => movementType = t),
                          ))
                      .toList(),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<int>(
                  value: selectedProduct.id,
                  isExpanded: true,
                  decoration:
                      const InputDecoration(labelText: 'Select Product *'),
                  items: provider.products
                      .map((p) => DropdownMenuItem<int>(
                            value: p.id,
                            child: Text(
                              '${p.name} • Avail: ${p.stockQty} ${p.unitLabel}',
                              overflow: TextOverflow.ellipsis,
                            ),
                          ))
                      .toList(),
                  onChanged: (id) {
                    final match =
                        provider.products.firstWhere((p) => p.id == id);
                    setModalState(() {
                      selectedProduct = match;
                      if (existing == null) {
                        targetGodownCtrl.text = match.godownLocation;
                      }
                    });
                  },
                ),
                const SizedBox(height: 10),
                TextFormField(
                  controller: qtyCtrl,
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(
                    labelText: 'Quantity (${selectedProduct.unitLabel}) *',
                    helperText:
                        'Current Stock: ${selectedProduct.stockQty} ${selectedProduct.unitLabel}',
                  ),
                  validator: (v) {
                    final q = int.tryParse(v ?? '') ?? 0;
                    if (q <= 0) return 'Enter valid quantity';
                    if (existing == null &&
                        (movementType == 'OUT' || movementType == 'DAMAGE') &&
                        q > selectedProduct.stockQty) {
                      return 'Exceeds available stock (${selectedProduct.stockQty})';
                    }
                    return null;
                  },
                ),
                const SizedBox(height: 10),
                ManualSuggestField(
                  controller: targetGodownCtrl,
                  label: movementType == 'TRANSFER'
                      ? 'Move To Godown *'
                      : 'Godown Location',
                  suggestions: provider.godownLocations,
                ),
                const SizedBox(height: 10),
                TextFormField(
                  controller: partyCtrl,
                  decoration: InputDecoration(
                    labelText: movementType == 'DAMAGE'
                        ? 'Reason (e.g. Rain / Edge Chip)'
                        : 'Party / Slip Ref (Optional)',
                  ),
                ),
                const SizedBox(height: 16),
                ElevatedButton(
                  style: ElevatedButton.styleFrom(
                    backgroundColor: movementType == 'IN'
                        ? AppColors.emerald
                        : movementType == 'DAMAGE'
                            ? AppColors.red
                            : AppColors.primary,
                  ),
                  onPressed: () async {
                    if (!formKey.currentState!.validate()) return;
                    try {
                      final qty = int.parse(qtyCtrl.text.trim());
                      if (existing != null) {
                        await provider.updateStockMovement(
                          existing,
                          StockMovement(
                            id: existing.id,
                            productId: selectedProduct.id!,
                            productName: selectedProduct.name,
                            type: movementType,
                            quantity: qty,
                            sqFtTotal: qty * selectedProduct.sqFtPerSheet,
                            godownLocation: targetGodownCtrl.text.trim(),
                            referenceType: existing.referenceType,
                            referenceId: existing.referenceId,
                            referenceCode: existing.referenceCode,
                            partyName: partyCtrl.text.trim(),
                            createdBy: existing.createdBy,
                            createdAt: existing.createdAt,
                          ),
                        );
                      } else {
                        await provider.recordStockMovement(
                          product: selectedProduct,
                          type: movementType,
                          quantity: qty,
                          godownLocation: targetGodownCtrl.text.trim().isEmpty
                              ? selectedProduct.godownLocation
                              : targetGodownCtrl.text.trim(),
                          partyName: partyCtrl.text.trim(),
                          notes: '',
                          targetGodown: movementType == 'TRANSFER'
                              ? targetGodownCtrl.text.trim()
                              : null,
                        );
                      }
                      if (ctx.mounted) {
                        Navigator.pop(ctx);
                        showAppSnack(
                          context,
                          existing == null
                              ? 'Stock $movementType recorded!'
                              : 'Stock entry updated!',
                        );
                      }
                    } catch (e) {
                      if (ctx.mounted) {
                        showAppSnack(context, e.toString(), isError: true);
                      }
                    }
                  },
                  child: Text(existing == null
                      ? 'Confirm Stock $movementType'
                      : 'Update Stock Entry'),
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}
