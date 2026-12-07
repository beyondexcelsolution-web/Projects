import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../services/backup_service.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';

enum ReportKind {
  sales('Sales Report', Icons.point_of_sale_rounded, AppColors.emerald),
  stockFlow('Stock In / Out', Icons.swap_vert_rounded, AppColors.blue),
  valuation('Stock Valuation', Icons.inventory_2_rounded, AppColors.primary),
  lowStock('Low Stock Reorder', Icons.warning_amber_rounded, AppColors.amber),
  profitMargin('Profit & Margin', Icons.trending_up_rounded, AppColors.primary);

  final String title;
  final IconData icon;
  final Color color;
  const ReportKind(this.title, this.icon, this.color);
}

class ReportsScreen extends StatefulWidget {
  const ReportsScreen({super.key});

  @override
  State<ReportsScreen> createState() => _ReportsScreenState();
}

class _ReportsScreenState extends State<ReportsScreen> {
  ReportKind _selected = ReportKind.sales;
  TimePeriod _period = TimePeriod.monthly;

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    if (!provider.canView(AppModule.reports)) {
      return Scaffold(
        appBar: AppBar(title: const Text('Reports & Analytics')),
        body: const PermissionDeniedView(moduleName: 'Reports'),
      );
    }

    final availableReports = ReportKind.values
        .where((r) => r != ReportKind.profitMargin || provider.canViewProfit)
        .toList();

    if (!availableReports.contains(_selected)) {
      _selected = ReportKind.sales;
    }

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Multiple Reports'),
        actions: [
          IconButton(
            tooltip: 'Export CSV Report',
            icon: const Icon(Icons.download_rounded),
            onPressed: () => _exportCurrentCsv(context, provider),
          ),
        ],
      ),
      body: Column(
        children: [
          SizedBox(
            height: 52,
            child: ListView.separated(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
              scrollDirection: Axis.horizontal,
              itemCount: availableReports.length,
              separatorBuilder: (_, __) => const SizedBox(width: 8),
              itemBuilder: (_, i) {
                final kind = availableReports[i];
                final isSel = kind == _selected;
                return ChoiceChip(
                  avatar: Icon(
                    kind.icon,
                    size: 16,
                    color: isSel ? Colors.white : kind.color,
                  ),
                  label: Text(kind.title),
                  selected: isSel,
                  onSelected: (_) => setState(() => _selected = kind),
                );
              },
            ),
          ),
          if (_selected == ReportKind.sales ||
              _selected == ReportKind.stockFlow ||
              _selected == ReportKind.profitMargin)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
              child: PeriodFilterBar(
                selected: _period,
                onChanged: (p) => setState(() => _period = p),
              ),
            ),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 6, 16, 28),
              children: [
                _buildReportBody(provider),
                const SizedBox(height: 16),
                OutlinedButton.icon(
                  onPressed: () => _exportCurrentCsv(context, provider),
                  icon: const Icon(Icons.ios_share_rounded, size: 18),
                  label: Text('Export & Share ${_selected.title} (CSV)'),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildReportBody(AppProvider provider) {
    switch (_selected) {
      case ReportKind.sales:
        return _salesReport(provider);
      case ReportKind.stockFlow:
        return _stockFlowReport(provider);
      case ReportKind.valuation:
        return _valuationReport(provider);
      case ReportKind.lowStock:
        return _lowStockReport(provider);
      case ReportKind.profitMargin:
        return _profitReport(provider);
    }
  }

  Widget _salesReport(AppProvider provider) {
    final list = provider.salesForPeriod(_period);
    final total = list.fold<double>(0, (s, e) => s + e.totalAmount);
    final paid = list.fold<double>(0, (s, e) => s + e.paidAmount);
    final due = list.fold<double>(0, (s, e) => s + e.dueAmount);
    final sheets = list.fold<int>(0, (s, e) => s + e.totalSheets);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _reportSummaryBox([
          _Metric('Invoices', '${list.length}'),
          _Metric('Sheets Sold', '$sheets'),
          _Metric('Total Revenue', AppFormatters.currency(total)),
          _Metric('Collected / Due',
              '${AppFormatters.currency(paid)} / ${AppFormatters.currency(due)}'),
        ]),
        const SizedBox(height: 12),
        if (list.isEmpty)
          const ClickableCard(
            child: Text('No sales in this period.',
                style: TextStyle(color: AppColors.textSecondary)),
          )
        else
          ...list.map((s) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: ClickableCard(
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('${s.invoiceNo} • ${s.clientName}',
                                style: const TextStyle(
                                    fontWeight: FontWeight.w700)),
                            Text(
                                '${s.totalSheets} sheets • ${AppFormatters.date(s.saleDate)}',
                                style: const TextStyle(
                                    fontSize: 12,
                                    color: AppColors.textSecondary)),
                          ],
                        ),
                      ),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          Text(AppFormatters.currency(s.totalAmount),
                              style:
                                  const TextStyle(fontWeight: FontWeight.w800)),
                          StatusBadge.payment(s.paymentStatus),
                        ],
                      ),
                    ],
                  ),
                ),
              )),
      ],
    );
  }

  Widget _stockFlowReport(AppProvider provider) {
    final list = provider.movementsForPeriod(_period);
    final inQty = provider.stockInSheetsForPeriod(_period);
    final outQty = provider.stockOutSheetsForPeriod(_period);
    final dmgQty = list
        .where((m) => m.type == 'DAMAGE')
        .fold<int>(0, (s, e) => s + e.quantity);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _reportSummaryBox([
          _Metric('Stock In', '+$inQty sheets'),
          _Metric('Stock Out', '-$outQty sheets'),
          _Metric('Damage/Loss', '$dmgQty sheets'),
          _Metric('Net Change', '${inQty - outQty} sheets'),
        ]),
        const SizedBox(height: 12),
        ...list.map((m) => Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: ClickableCard(
                child: Row(
                  children: [
                    StatusBadge.movement(m.type),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(m.productName,
                              style:
                                  const TextStyle(fontWeight: FontWeight.w700)),
                          Text(
                              '${AppFormatters.dateTime(m.createdAt)} • ${m.referenceCode}',
                              style: const TextStyle(
                                  fontSize: 11.5,
                                  color: AppColors.textSecondary)),
                        ],
                      ),
                    ),
                    Text('${m.type == 'IN' ? '+' : '-'}${m.quantity} sh',
                        style: TextStyle(
                            fontWeight: FontWeight.w800,
                            color: m.type == 'IN'
                                ? AppColors.emerald
                                : AppColors.red)),
                  ],
                ),
              ),
            )),
      ],
    );
  }

  Widget _valuationReport(AppProvider provider) {
    final products = provider.products;
    final costVal = provider.totalInventoryCostValue;
    final retailVal = provider.totalInventoryRetailValue;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _reportSummaryBox([
          _Metric('Total Varieties', '${products.length}'),
          _Metric('Total Sheets', '${provider.totalSheetsInStock}'),
          _Metric('Total Sq.Ft.', AppFormatters.sqFt(provider.totalSqFtInStock)),
          if (provider.canViewProfit)
            _Metric('Cost / Retail Value',
                '${AppFormatters.currency(costVal)} / ${AppFormatters.currency(retailVal)}')
          else
            _Metric('Retail Value', AppFormatters.currency(retailVal)),
        ]),
        const SizedBox(height: 12),
        ...products.map((p) => Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: ClickableCard(
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(p.name,
                              style:
                                  const TextStyle(fontWeight: FontWeight.w700)),
                          Text(
                              '${p.thickness} • ${p.stockQty} sh (${AppFormatters.sqFt(p.totalSqFt)})',
                              style: const TextStyle(
                                  fontSize: 12,
                                  color: AppColors.textSecondary)),
                        ],
                      ),
                    ),
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Text(
                          AppFormatters.currency(provider.canViewProfit
                              ? p.stockCostValue
                              : p.stockRetailValue),
                          style: const TextStyle(fontWeight: FontWeight.w800),
                        ),
                        Text(
                          provider.canViewProfit
                              ? 'Cost Val'
                              : 'Retail Val',
                          style: const TextStyle(
                              fontSize: 11, color: AppColors.textMuted),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            )),
      ],
    );
  }

  Widget _lowStockReport(AppProvider provider) {
    final low = provider.lowStockProducts;
    if (low.isEmpty) {
      return const ClickableCard(
        child: Text('All plywood products are above minimum stock levels!'),
      );
    }
    return Column(
      children: low
          .map((p) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: ClickableCard(
                  borderColor: AppColors.amber,
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(p.name,
                                style: const TextStyle(
                                    fontWeight: FontWeight.w700)),
                            Text(
                                '${p.brand} • ${p.thickness} • ${p.godownLocation}',
                                style: const TextStyle(
                                    fontSize: 12,
                                    color: AppColors.textSecondary)),
                          ],
                        ),
                      ),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          Text('Left: ${p.stockQty} sh',
                              style: const TextStyle(
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.red)),
                          Text(
                              'Suggest Order: ${(p.minStockAlert * 2 - p.stockQty).clamp(10, 500)} sh',
                              style: const TextStyle(
                                  fontSize: 11.5, color: AppColors.amber)),
                        ],
                      ),
                    ],
                  ),
                ),
              ))
          .toList(),
    );
  }

  Widget _profitReport(AppProvider provider) {
    final list = provider.salesForPeriod(_period);
    final revenue = list.fold<double>(0, (s, e) => s + e.subtotal - e.discount);
    final cost = list.fold<double>(0, (s, e) => s + e.estimatedCost);
    final profit = revenue - cost;
    final marginPct = revenue > 0 ? (profit / revenue) * 100 : 0.0;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _reportSummaryBox([
          _Metric('Net Sales', AppFormatters.currency(revenue)),
          _Metric('Est. COGS', AppFormatters.currency(cost)),
          _Metric('Gross Profit', AppFormatters.currency(profit)),
          _Metric('Margin %', '${marginPct.toStringAsFixed(1)}%'),
        ]),
        const SizedBox(height: 12),
        ...list.map((s) => Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: ClickableCard(
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${s.invoiceNo} • ${s.clientName}',
                            style:
                                const TextStyle(fontWeight: FontWeight.w700)),
                        Text(AppFormatters.date(s.saleDate),
                            style: const TextStyle(
                                fontSize: 12, color: AppColors.textSecondary)),
                      ],
                    ),
                    Text(
                      '+${AppFormatters.currency(s.estimatedProfit)}',
                      style: const TextStyle(
                          fontWeight: FontWeight.w800,
                          color: AppColors.emerald),
                    ),
                  ],
                ),
              ),
            )),
      ],
    );
  }

  Widget _reportSummaryBox(List<_Metric> metrics) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Wrap(
        spacing: 16,
        runSpacing: 10,
        children: metrics
            .map((m) => SizedBox(
                  width: 140,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(m.label,
                          style: const TextStyle(
                              fontSize: 11.5, color: AppColors.textSecondary)),
                      Text(m.value,
                          style: const TextStyle(
                              fontSize: 15, fontWeight: FontWeight.w800)),
                    ],
                  ),
                ))
            .toList(),
      ),
    );
  }

  Future<void> _exportCurrentCsv(
      BuildContext context, AppProvider provider) async {
    final rows = <List<String>>[];
    switch (_selected) {
      case ReportKind.sales:
        rows.add(['Invoice', 'Date', 'Client', 'Sheets', 'Total', 'Paid', 'Due', 'Status']);
        for (final s in provider.salesForPeriod(_period)) {
          rows.add([
            s.invoiceNo,
            AppFormatters.date(s.saleDate),
            s.clientName,
            '${s.totalSheets}',
            s.totalAmount.toStringAsFixed(0),
            s.paidAmount.toStringAsFixed(0),
            s.dueAmount.toStringAsFixed(0),
            s.paymentStatus,
          ]);
        }
        break;
      case ReportKind.stockFlow:
        rows.add(['Date', 'Type', 'Product', 'Qty', 'SqFt', 'Godown', 'Ref', 'By']);
        for (final m in provider.movementsForPeriod(_period)) {
          rows.add([
            AppFormatters.dateTime(m.createdAt),
            m.type,
            m.productName,
            '${m.quantity}',
            m.sqFtTotal.toStringAsFixed(0),
            m.godownLocation,
            m.referenceCode,
            m.createdBy,
          ]);
        }
        break;
      case ReportKind.valuation:
        rows.add(['Name', 'Brand', 'Thickness', 'Size', 'Stock Qty', 'SqFt', 'Selling Rate']);
        for (final p in provider.products) {
          rows.add([
            p.name,
            p.brand,
            p.thickness,
            p.sheetSize,
            '${p.stockQty}',
            p.totalSqFt.toStringAsFixed(0),
            p.sellingRate.toStringAsFixed(0),
          ]);
        }
        break;
      case ReportKind.lowStock:
        rows.add(['Name', 'Brand', 'Thickness', 'Godown', 'Available', 'Min Alert']);
        for (final p in provider.lowStockProducts) {
          rows.add([
            p.name,
            p.brand,
            p.thickness,
            p.godownLocation,
            '${p.stockQty}',
            '${p.minStockAlert}',
          ]);
        }
        break;
      case ReportKind.profitMargin:
        rows.add(['Invoice', 'Date', 'Client', 'Net Sales', 'Cost', 'Est Profit']);
        for (final s in provider.salesForPeriod(_period)) {
          rows.add([
            s.invoiceNo,
            AppFormatters.date(s.saleDate),
            s.clientName,
            (s.subtotal - s.discount).toStringAsFixed(0),
            s.estimatedCost.toStringAsFixed(0),
            s.estimatedProfit.toStringAsFixed(0),
          ]);
        }
        break;
    }

    final filePath = await BackupService.instance.exportCsvReport(
      reportKey: _selected.name,
      rows: rows,
    );
    await BackupService.instance.shareFile(
      filePath,
      subject: 'PlyStock Pro - ${_selected.title}',
    );
    if (context.mounted) {
      showAppSnack(context, 'CSV exported to $filePath');
    }
  }
}

class _Metric {
  final String label;
  final String value;
  const _Metric(this.label, this.value);
}
