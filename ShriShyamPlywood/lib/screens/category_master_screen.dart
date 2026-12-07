import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';
import 'inventory_screen.dart';

class CategoryMasterScreen extends StatefulWidget {
  const CategoryMasterScreen({super.key});

  @override
  State<CategoryMasterScreen> createState() => _CategoryMasterScreenState();
}

class _CategoryMasterScreenState extends State<CategoryMasterScreen> {
  String _search = '';

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    if (!provider.canView(AppModule.inventory)) {
      return Scaffold(
        appBar: AppBar(title: const Text('Category Master')),
        body: const PermissionDeniedView(moduleName: 'Category Master'),
      );
    }

    final list = provider.categories.where((c) {
      if (_search.isEmpty) return true;
      final q = _search.toLowerCase();
      return c.name.toLowerCase().contains(q) ||
          c.subCategories.any((s) => s.toLowerCase().contains(q));
    }).toList();

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Category Master'),
        actions: [
          if (provider.canCreate(AppModule.inventory))
            Padding(
              padding: const EdgeInsets.only(right: 10),
              child: FilledButton.icon(
                style: FilledButton.styleFrom(backgroundColor: AppColors.primary),
                onPressed: () => showCategoryFormSheet(context, provider),
                icon: const Icon(Icons.add_rounded, size: 18),
                label: const Text('Add'),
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
                    hintText: 'Search category or sub-category...',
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
                        '${list.length} Categories',
                        style: const TextStyle(
                            fontWeight: FontWeight.w700, fontSize: 12.5),
                      ),
                      const Text(
                        'Tap to open, edit fields or delete',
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
                    icon: Icons.category_rounded,
                    title: 'No Categories Found',
                    subtitle:
                        'Add your categories (HDHMR, PLY WOOD, LAMINATE, Hardware, etc.).',
                    actionLabel: provider.canCreate(AppModule.inventory)
                        ? 'Add Category'
                        : null,
                    onAction: provider.canCreate(AppModule.inventory)
                        ? () => showCategoryFormSheet(context, provider)
                        : null,
                  )
                : ListView.separated(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                    itemCount: list.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 10),
                    itemBuilder: (_, i) {
                      final cat = list[i];
                      final linkedProducts = provider.products
                          .where((p) => p.category == cat.name)
                          .toList();
                      final totalQty = linkedProducts.fold<int>(
                          0, (s, p) => s + p.stockQty);

                      return ClickableCard(
                        onTap: () => _showCategoryDetail(
                            context, provider, cat, linkedProducts),
                        child: Row(
                          children: [
                            Container(
                              padding: const EdgeInsets.all(10),
                              decoration: BoxDecoration(
                                color: AppColors.primarySoft,
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: const Icon(Icons.category_rounded,
                                  color: AppColors.primary),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    cat.name,
                                    style: const TextStyle(
                                        fontWeight: FontWeight.w800,
                                        fontSize: 15),
                                  ),
                                  Text(
                                    cat.subCategories.isNotEmpty
                                        ? 'Sub: ${cat.subCategories.join(', ')}'
                                        : '${cat.fieldKeys.length} form fields • GST ${cat.defaultGstPercent.toStringAsFixed(0)}%',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                        fontSize: 12,
                                        color: AppColors.textSecondary),
                                  ),
                                ],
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

  void _showCategoryDetail(
    BuildContext context,
    AppProvider provider,
    ProductCategory cat,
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
        initialChildSize: 0.65,
        maxChildSize: 0.9,
        builder: (_, scrollCtrl) => ListView(
          controller: scrollCtrl,
          padding: const EdgeInsets.all(20),
          children: [
            Text(cat.name,
                style:
                    const TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
            if (cat.subCategories.isNotEmpty) ...[
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: cat.subCategories
                    .map((s) => Chip(
                          label: Text(s, style: const TextStyle(fontSize: 12)),
                          backgroundColor: AppColors.primarySoft,
                          side: BorderSide.none,
                        ))
                    .toList(),
              ),
            ],
            const SizedBox(height: 10),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: cat.fieldKeys.map((k) {
                final label = PlywoodConstants.standardFieldLabels[k] ?? k;
                return Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceAlt,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: Text(label, style: const TextStyle(fontSize: 11.5)),
                );
              }).toList(),
            ),
            const SizedBox(height: 14),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                ElevatedButton.icon(
                  onPressed: () {
                    Navigator.pop(ctx);
                    Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) =>
                            CategoryItemsScreen(categoryName: cat.name),
                      ),
                    );
                  },
                  icon: const Icon(Icons.open_in_new_rounded, size: 18),
                  label: Text('Open ${cat.name} Page'),
                ),
                if (provider.canEdit(AppModule.inventory))
                  OutlinedButton.icon(
                    onPressed: () {
                      Navigator.pop(ctx);
                      showCategoryFormSheet(context, provider, existing: cat);
                    },
                    icon: const Icon(Icons.edit_outlined, size: 18),
                    label: const Text('Edit Category & Fields'),
                  ),
                if (provider.canDelete(AppModule.inventory))
                  OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(
                      foregroundColor: AppColors.red,
                      side: const BorderSide(color: AppColors.red),
                    ),
                    onPressed: () async {
                      final otherCats = provider.categories
                          .where((c) => c.id != cat.id)
                          .map((c) => c.name)
                          .toList();
                      final ok = await showConfirmDialog(
                        context,
                        title: 'Delete Category',
                        message: linkedProducts.isNotEmpty
                            ? '"${cat.name}" has ${linkedProducts.length} item(s). Deleting it will move them to "${otherCats.isNotEmpty ? otherCats.first : 'Uncategorized'}". Continue?'
                            : 'Delete category "${cat.name}"?',
                        confirmLabel: 'Delete',
                        isDestructive: true,
                      );
                      if (ok && context.mounted) {
                        Navigator.pop(ctx);
                        await provider.deleteCategory(
                          cat.id!,
                          reassignCategoryName: linkedProducts.isNotEmpty
                              ? (otherCats.isNotEmpty
                                  ? otherCats.first
                                  : 'Uncategorized')
                              : null,
                        );
                        if (context.mounted) {
                          showAppSnack(context, 'Category deleted.');
                        }
                      }
                    },
                    icon: const Icon(Icons.delete_outline_rounded, size: 18),
                    label: const Text('Delete'),
                  ),
              ],
            ),
            const SizedBox(height: 18),
            Text('Items in ${cat.name} (${linkedProducts.length})',
                style: const TextStyle(
                    fontWeight: FontWeight.w700, fontSize: 15)),
            const SizedBox(height: 8),
            if (linkedProducts.isEmpty)
              const Text('No items in this category yet.',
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
                                  [
                                    if (p.subCategory.isNotEmpty) p.subCategory,
                                    if (p.brand.isNotEmpty) p.brand,
                                    if (p.thickness.isNotEmpty) p.thickness,
                                    if (p.sheetSize.isNotEmpty) p.sheetSize,
                                  ].join(' • '),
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
}

void showCategoryFormSheet(
  BuildContext context,
  AppProvider provider, {
  ProductCategory? existing,
}) {
  final formKey = GlobalKey<FormState>();
  final nameCtrl = TextEditingController(text: existing?.name ?? '');
  final subCtrl = TextEditingController();
  double gst = existing?.defaultGstPercent ?? 18;
  final List<String> subCategories = List.of(existing?.subCategories ?? const []);
  final List<String> selectedFields = List.of(
    existing?.fieldKeys ??
        const ['brand', 'code', 'size', 'thickness', 'godown', 'rack', 'pRate', 'sRate'],
  );

  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppColors.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
    ),
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setModal) => Padding(
        padding: EdgeInsets.fromLTRB(
            20, 16, 20, MediaQuery.of(ctx).viewInsets.bottom + 20),
        child: Form(
          key: formKey,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  existing == null ? 'Add Category' : 'Edit Category',
                  style: const TextStyle(
                      fontSize: 18, fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Category Name *',
                    hintText: 'e.g. HDHMR, PLY WOOD, LAMINATE, Hardware',
                  ),
                  validator: (v) {
                    final trimmed = v?.trim() ?? '';
                    if (trimmed.isEmpty) return 'Enter category name';
                    final dup = provider.categories.any((c) =>
                        c.name.toLowerCase() == trimmed.toLowerCase() &&
                        c.id != existing?.id);
                    if (dup) return 'Category already exists';
                    return null;
                  },
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<double>(
                  value: [0.0, 5.0, 12.0, 18.0, 28.0].contains(gst) ? gst : 18.0,
                  decoration: const InputDecoration(labelText: 'Default GST %'),
                  items: const [
                    DropdownMenuItem(value: 0, child: Text('0%')),
                    DropdownMenuItem(value: 5, child: Text('5%')),
                    DropdownMenuItem(value: 12, child: Text('12%')),
                    DropdownMenuItem(value: 18, child: Text('18%')),
                    DropdownMenuItem(value: 28, child: Text('28%')),
                  ],
                  onChanged: (v) => setModal(() => gst = v ?? 18),
                ),
                const SizedBox(height: 14),
                const Text(
                  'Sub-Categories (e.g. Intech, 3D Kabja, Channel, Quadro)',
                  style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
                ),
                const SizedBox(height: 6),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: subCtrl,
                        decoration: const InputDecoration(
                          hintText: 'Add sub-category...',
                          isDense: true,
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    FilledButton(
                      onPressed: () {
                        final val = subCtrl.text.trim();
                        if (val.isEmpty) return;
                        if (!subCategories
                            .any((s) => s.toLowerCase() == val.toLowerCase())) {
                          setModal(() {
                            subCategories.add(val);
                            if (!selectedFields.contains('subCategory')) {
                              selectedFields.insert(0, 'subCategory');
                            }
                          });
                        }
                        subCtrl.clear();
                      },
                      child: const Text('Add'),
                    ),
                  ],
                ),
                if (subCategories.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: subCategories
                        .map((sub) => InputChip(
                              label: Text(sub),
                              onDeleted: () => setModal(
                                  () => subCategories.remove(sub)),
                            ))
                        .toList(),
                  ),
                ],
                const SizedBox(height: 14),
                const Text(
                  'Fields Shown on This Category Page',
                  style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
                ),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: PlywoodConstants.standardFieldLabels.entries.map((e) {
                    final selected = selectedFields.contains(e.key);
                    return FilterChip(
                      label: Text(e.value, style: const TextStyle(fontSize: 12)),
                      selected: selected,
                      onSelected: (v) {
                        setModal(() {
                          if (v) {
                            selectedFields.add(e.key);
                          } else {
                            selectedFields.remove(e.key);
                          }
                        });
                      },
                    );
                  }).toList(),
                ),
                const SizedBox(height: 16),
                ElevatedButton(
                  onPressed: () async {
                    if (!formKey.currentState!.validate()) return;
                    await provider.saveCategory(
                      ProductCategory(
                        id: existing?.id,
                        name: nameCtrl.text.trim(),
                        defaultGstPercent: gst,
                        subCategories: subCategories,
                        fieldKeys: selectedFields.isEmpty
                            ? const ['brand', 'size', 'pRate', 'sRate']
                            : selectedFields,
                        createdAt: existing?.createdAt ?? DateTime.now(),
                      ),
                      previousName: existing?.name,
                    );
                    if (ctx.mounted) {
                      Navigator.pop(ctx);
                      showAppSnack(
                        context,
                        existing == null
                            ? 'Category added!'
                            : 'Category updated!',
                      );
                    }
                  },
                  child: Text(
                      existing == null ? 'Save Category' : 'Update Category'),
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}
