import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';
import 'inventory_screen.dart';

class BrandMasterScreen extends StatefulWidget {
  const BrandMasterScreen({super.key});

  @override
  State<BrandMasterScreen> createState() => _BrandMasterScreenState();
}

class _BrandMasterScreenState extends State<BrandMasterScreen> {
  String _search = '';

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    if (!provider.canView(AppModule.inventory)) {
      return Scaffold(
        appBar: AppBar(title: const Text('Brand Master')),
        body: const PermissionDeniedView(moduleName: 'Brand Master'),
      );
    }

    final list = provider.brands.where((b) {
      if (_search.isEmpty) return true;
      return b.name.toLowerCase().contains(_search.toLowerCase());
    }).toList();

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Brand Master'),
        actions: [
          if (provider.canCreate(AppModule.inventory))
            Padding(
              padding: const EdgeInsets.only(right: 10),
              child: FilledButton.icon(
                style: FilledButton.styleFrom(backgroundColor: AppColors.primary),
                onPressed: () => _showBrandForm(context, provider),
                icon: const Icon(Icons.add_rounded, size: 18),
                label: const Text('Add Brand'),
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
                TextField(
                  onChanged: (v) => setState(() => _search = v.trim()),
                  decoration: const InputDecoration(
                    hintText: 'Search brand name...',
                    prefixIcon: Icon(Icons.search_rounded),
                  ),
                ),
                const SizedBox(height: 8),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceAlt,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        '${list.length} Brands',
                        style: const TextStyle(
                            fontWeight: FontWeight.w700, fontSize: 12.5),
                      ),
                      const Text(
                        'Tap any brand to edit or delete',
                        style: TextStyle(
                            fontSize: 11.5, color: AppColors.textSecondary),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: list.isEmpty
                ? EmptyStateView(
                    icon: Icons.verified_outlined,
                    title: 'No Brands Found',
                    subtitle:
                        'Add your plywood, laminate, HDHMR, or hardware brands.',
                    actionLabel: provider.canCreate(AppModule.inventory)
                        ? 'Add Brand'
                        : null,
                    onAction: provider.canCreate(AppModule.inventory)
                        ? () => _showBrandForm(context, provider)
                        : null,
                  )
                : ListView.separated(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                    itemCount: list.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 10),
                    itemBuilder: (_, i) {
                      final brand = list[i];
                      final linkedProducts = provider.products
                          .where((p) => p.brand == brand.name)
                          .toList();
                      final totalQty = linkedProducts.fold<int>(
                          0, (s, p) => s + p.stockQty);

                      return ClickableCard(
                        onTap: () => _showBrandDetail(
                            context, provider, brand, linkedProducts),
                        child: Row(
                          children: [
                            Container(
                              padding: const EdgeInsets.all(10),
                              decoration: BoxDecoration(
                                color: AppColors.primarySoft,
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: const Icon(Icons.verified_outlined,
                                  color: AppColors.primary),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Text(
                                brand.name,
                                style: const TextStyle(
                                    fontWeight: FontWeight.w700, fontSize: 15),
                              ),
                            ),
                            Column(
                              crossAxisAlignment: CrossAxisAlignment.end,
                              children: [
                                Text(
                                  '${linkedProducts.length} items',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w800,
                                    color: AppColors.emerald,
                                    fontSize: 13.5,
                                  ),
                                ),
                                Text(
                                  '$totalQty units',
                                  style: const TextStyle(
                                      fontSize: 11.5,
                                      color: AppColors.textSecondary),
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

  void _showBrandDetail(
    BuildContext context,
    AppProvider provider,
    BrandItem brand,
    List<PlywoodProduct> linkedProducts,
  ) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.6,
        maxChildSize: 0.88,
        builder: (_, scrollCtrl) => ListView(
          controller: scrollCtrl,
          padding: const EdgeInsets.all(20),
          children: [
            Text(brand.name,
                style:
                    const TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
            const SizedBox(height: 14),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                if (provider.canEdit(AppModule.inventory))
                  ElevatedButton.icon(
                    onPressed: () {
                      Navigator.pop(ctx);
                      _showBrandForm(context, provider, existing: brand);
                    },
                    icon: const Icon(Icons.edit_outlined, size: 18),
                    label: const Text('Edit Brand'),
                  ),
                if (provider.canDelete(AppModule.inventory))
                  OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(
                      foregroundColor: AppColors.red,
                      side: const BorderSide(color: AppColors.red),
                    ),
                    onPressed: () async {
                      final ok = await showConfirmDialog(
                        context,
                        title: 'Delete Brand',
                        message: linkedProducts.isNotEmpty
                            ? '"${brand.name}" is used by ${linkedProducts.length} item(s). Deleting it will clear the brand on those items. Continue?'
                            : 'Delete brand "${brand.name}"?',
                        confirmLabel: 'Delete',
                        isDestructive: true,
                      );
                      if (ok && context.mounted) {
                        Navigator.pop(ctx);
                        await provider.deleteBrand(
                          brand.id!,
                          reassignBrandName:
                              linkedProducts.isNotEmpty ? '' : null,
                        );
                        if (context.mounted) {
                          showAppSnack(context, 'Brand deleted.');
                        }
                      }
                    },
                    icon: const Icon(Icons.delete_outline_rounded, size: 18),
                    label: const Text('Delete'),
                  ),
              ],
            ),
            const SizedBox(height: 18),
            Text('Items under ${brand.name} (${linkedProducts.length})',
                style: const TextStyle(
                    fontWeight: FontWeight.w700, fontSize: 15)),
            const SizedBox(height: 8),
            if (linkedProducts.isEmpty)
              const Text('No items assigned to this brand yet.',
                  style: TextStyle(color: AppColors.textSecondary))
            else
              ...linkedProducts.map((p) => Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: ClickableCard(
                      padding: const EdgeInsets.all(11),
                      onTap: () {
                        Navigator.pop(ctx);
                        showProductDetailSheet(context, p);
                      },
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
                                  '${p.category}${p.thickness.isNotEmpty ? ' • ${p.thickness}' : ''}',
                                  style: const TextStyle(
                                      fontSize: 12,
                                      color: AppColors.textSecondary),
                                ),
                              ],
                            ),
                          ),
                          Text('${p.stockQty} ${p.unitLabel}',
                              style: const TextStyle(
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.emerald)),
                        ],
                      ),
                    ),
                  )),
          ],
        ),
      ),
    );
  }

  void _showBrandForm(BuildContext context, AppProvider provider,
      {BrandItem? existing}) {
    final formKey = GlobalKey<FormState>();
    final nameCtrl = TextEditingController(text: existing?.name ?? '');

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => Padding(
        padding: EdgeInsets.fromLTRB(
            20, 16, 20, MediaQuery.of(ctx).viewInsets.bottom + 20),
        child: Form(
          key: formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                existing == null ? 'Add Brand' : 'Edit Brand',
                style:
                    const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: nameCtrl,
                decoration: const InputDecoration(
                  labelText: 'Brand Name *',
                  hintText: 'e.g. CenturyPly, Greenply, Merino, Intech',
                ),
                validator: (v) {
                  final trimmed = v?.trim() ?? '';
                  if (trimmed.isEmpty) return 'Enter brand name';
                  final dup = provider.brands.any((b) =>
                      b.name.toLowerCase() == trimmed.toLowerCase() &&
                      b.id != existing?.id);
                  if (dup) return 'Brand already exists';
                  return null;
                },
              ),
              const SizedBox(height: 16),
              ElevatedButton(
                onPressed: () async {
                  if (!formKey.currentState!.validate()) return;
                  await provider.saveBrand(
                    BrandItem(
                      id: existing?.id,
                      name: nameCtrl.text.trim(),
                      createdAt: existing?.createdAt ?? DateTime.now(),
                    ),
                    previousName: existing?.name,
                  );
                  if (ctx.mounted) {
                    Navigator.pop(ctx);
                    showAppSnack(
                      context,
                      existing == null ? 'Brand added!' : 'Brand updated!',
                    );
                  }
                },
                child: Text(existing == null ? 'Save Brand' : 'Update Brand'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
