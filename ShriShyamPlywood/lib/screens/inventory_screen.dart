import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';
import 'brand_master_screen.dart';
import 'category_master_screen.dart';
import 'stock_movement_screen.dart';

class InventoryScreen extends StatefulWidget {
  final bool initialLowStockOnly;
  const InventoryScreen({super.key, this.initialLowStockOnly = false});

  @override
  State<InventoryScreen> createState() => _InventoryScreenState();
}

class _InventoryScreenState extends State<InventoryScreen> {
  String _search = '';
  String _selectedCategory = 'All';
  String _selectedGodown = 'All';
  late bool _lowStockOnly;
  late bool _showAllItems;

  @override
  void initState() {
    super.initState();
    _lowStockOnly = widget.initialLowStockOnly;
    _showAllItems = widget.initialLowStockOnly;
  }

  @override
  void didUpdateWidget(covariant InventoryScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.initialLowStockOnly != oldWidget.initialLowStockOnly) {
      _lowStockOnly = widget.initialLowStockOnly;
      if (widget.initialLowStockOnly) {
        _showAllItems = true;
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    if (!provider.canView(AppModule.inventory)) {
      return const Scaffold(
        body: SafeArea(child: PermissionDeniedView(moduleName: 'Inventory')),
      );
    }

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Stock & Categories'),
        actions: [
          IconButton(
            tooltip: 'Brand Master',
            icon: const Icon(Icons.verified_outlined),
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const BrandMasterScreen()),
            ),
          ),
          IconButton(
            tooltip: 'Category Master',
            icon: const Icon(Icons.category_outlined),
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const CategoryMasterScreen()),
            ),
          ),
          if (provider.canCreate(AppModule.inventory))
            Padding(
              padding: const EdgeInsets.only(right: 10),
              child: FilledButton.icon(
                style: FilledButton.styleFrom(
                  backgroundColor: AppColors.primary,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                ),
                onPressed: () => showProductFormSheet(
                  context,
                  initialCategory: _showAllItems && _selectedCategory != 'All'
                      ? _selectedCategory
                      : null,
                ),
                icon: const Icon(Icons.add_rounded, size: 18),
                label: const Text('Add Item'),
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
                // View Mode Switch: Category Pages vs All Items
                Container(
                  padding: const EdgeInsets.all(4),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceAlt,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: _modeTab(
                          label: 'Category Pages (${provider.categories.length})',
                          icon: Icons.grid_view_rounded,
                          selected: !_showAllItems,
                          onTap: () => setState(() => _showAllItems = false),
                        ),
                      ),
                      const SizedBox(width: 4),
                      Expanded(
                        child: _modeTab(
                          label: 'All Items (${provider.products.length})',
                          icon: Icons.list_alt_rounded,
                          selected: _showAllItems,
                          onTap: () => setState(() => _showAllItems = true),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  onChanged: (v) => setState(() => _search = v.trim()),
                  decoration: InputDecoration(
                    hintText: _showAllItems
                        ? 'Search brand, code, colour, size, HSN, rack...'
                        : 'Search category or Hardware sub-category...',
                    prefixIcon: const Icon(Icons.search_rounded),
                    suffixIcon: _search.isNotEmpty
                        ? IconButton(
                            icon: const Icon(Icons.clear_rounded),
                            onPressed: () => setState(() => _search = ''),
                          )
                        : null,
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: _showAllItems
                ? _buildAllItemsView(context, provider)
                : _buildCategoryGrid(context, provider),
          ),
        ],
      ),
    );
  }

  Widget _modeTab({
    required String label,
    required IconData icon,
    required bool selected,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(10),
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 9, horizontal: 8),
        decoration: BoxDecoration(
          color: selected ? AppColors.primary : Colors.transparent,
          borderRadius: BorderRadius.circular(10),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              icon,
              size: 16,
              color: selected ? Colors.white : AppColors.textSecondary,
            ),
            const SizedBox(width: 6),
            Flexible(
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 12.5,
                  fontWeight: FontWeight.w700,
                  color: selected ? Colors.white : AppColors.textSecondary,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildCategoryGrid(BuildContext context, AppProvider provider) {
    final cats = provider.categories.where((c) {
      if (_search.isEmpty) return true;
      final q = _search.toLowerCase();
      return c.name.toLowerCase().contains(q) ||
          c.subCategories.any((s) => s.toLowerCase().contains(q));
    }).toList();

    if (cats.isEmpty) {
      return EmptyStateView(
        icon: Icons.category_outlined,
        title: 'No Categories Found',
        subtitle: 'Tap below to create a new category page.',
        actionLabel:
            provider.canCreate(AppModule.inventory) ? 'Add Category' : null,
        onAction: provider.canCreate(AppModule.inventory)
            ? () => showCategoryFormSheet(context, provider)
            : null,
      );
    }

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 24),
      children: [
        GridView.builder(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: 2,
            crossAxisSpacing: 10,
            mainAxisSpacing: 10,
            childAspectRatio: 1.08,
          ),
          itemCount: cats.length,
          itemBuilder: (context, idx) {
            final cat = cats[idx];
            final items =
                provider.products.where((p) => p.category == cat.name).toList();
            final totalQty = items.fold<int>(0, (s, p) => s + p.stockQty);
            final lowCount = items.where((p) => p.isLowStock).length;
            final style = _categoryVisual(cat.name);

            return ClickableCard(
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute(
                  builder: (_) => CategoryItemsScreen(categoryName: cat.name),
                ),
              ),
              padding: const EdgeInsets.all(13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Container(
                        padding: const EdgeInsets.all(9),
                        decoration: BoxDecoration(
                          color: style.bg,
                          borderRadius: BorderRadius.circular(11),
                        ),
                        child: Icon(style.icon, color: style.color, size: 22),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 8, vertical: 3),
                        decoration: BoxDecoration(
                          color: AppColors.surfaceAlt,
                          borderRadius: BorderRadius.circular(20),
                        ),
                        child: Text(
                          '${items.length} items',
                          style: const TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                            color: AppColors.textPrimary,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const Spacer(),
                  Text(
                    cat.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 15.5,
                      fontWeight: FontWeight.w800,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    cat.subCategories.isNotEmpty
                        ? cat.subCategories.join(' • ')
                        : '$totalQty Units in stock',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.w600,
                      color: cat.subCategories.isNotEmpty
                          ? AppColors.primary
                          : AppColors.textSecondary,
                    ),
                  ),
                  if (lowCount > 0) ...[
                    const SizedBox(height: 4),
                    Text(
                      '$lowCount low stock',
                      style: const TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                        color: AppColors.amber,
                      ),
                    ),
                  ],
                ],
              ),
            );
          },
        ),
        if (provider.canCreate(AppModule.inventory)) ...[
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: () => showCategoryFormSheet(context, provider),
            icon: const Icon(Icons.add_circle_outline_rounded),
            label: const Text('Add New Category Page'),
          ),
        ],
      ],
    );
  }

  Widget _buildAllItemsView(BuildContext context, AppProvider provider) {
    final filtered = provider.products.where((p) {
      if (_lowStockOnly && !p.isLowStock) return false;
      if (_selectedCategory != 'All' && p.category != _selectedCategory) {
        return false;
      }
      if (_selectedGodown != 'All' && p.godownLocation != _selectedGodown) {
        return false;
      }
      return _matchesSearch(p, _search);
    }).toList();

    final totalQty = filtered.fold<int>(0, (s, p) => s + p.stockQty);
    final totalSqFt = filtered.fold<double>(0, (s, p) => s + p.totalSqFt);

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
          child: Column(
            children: [
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    FilterChip(
                      label: Text(
                          'Low Stock (${provider.lowStockProducts.length})'),
                      selected: _lowStockOnly,
                      selectedColor: AppColors.amberSoft,
                      checkmarkColor: AppColors.amber,
                      labelStyle: TextStyle(
                        color: _lowStockOnly
                            ? AppColors.amber
                            : AppColors.textPrimary,
                        fontWeight: FontWeight.w600,
                      ),
                      onSelected: (v) => setState(() => _lowStockOnly = v),
                    ),
                    const SizedBox(width: 8),
                    ...['All', ...provider.categoryNames].map(
                      (cat) => Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: ChoiceChip(
                          label: Text(cat),
                          selected: _selectedCategory == cat,
                          onSelected: (_) =>
                              setState(() => _selectedCategory = cat),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 12, vertical: 9),
                      decoration: BoxDecoration(
                        color: AppColors.surfaceAlt,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: AppColors.border),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(
                            '${filtered.length} Items',
                            style: const TextStyle(
                                fontWeight: FontWeight.w700, fontSize: 12.5),
                          ),
                          Text(
                            '$totalQty Units${totalSqFt > 0 ? ' • ${AppFormatters.sqFt(totalSqFt)}' : ''}',
                            style: const TextStyle(
                                fontWeight: FontWeight.w600,
                                fontSize: 12.5,
                                color: AppColors.primary),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  PopupMenuButton<String>(
                    onSelected: (g) => setState(() => _selectedGodown = g),
                    itemBuilder: (_) => ['All', ...provider.godownLocations]
                        .map((g) => PopupMenuItem(value: g, child: Text(g)))
                        .toList(),
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 11, vertical: 9),
                      decoration: BoxDecoration(
                        color: AppColors.surface,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: AppColors.border),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.warehouse_outlined,
                              size: 16, color: AppColors.primary),
                          const SizedBox(width: 5),
                          Text(
                            _selectedGodown == 'All'
                                ? 'Godown'
                                : _selectedGodown,
                            style: const TextStyle(
                                fontSize: 12, fontWeight: FontWeight.w600),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        Expanded(
          child: filtered.isEmpty
              ? EmptyStateView(
                  icon: Icons.layers_clear_rounded,
                  title: 'No Items Found',
                  subtitle: 'Tap Add Item to enter stock manually.',
                  actionLabel: provider.canCreate(AppModule.inventory)
                      ? 'Add Item'
                      : null,
                  onAction: provider.canCreate(AppModule.inventory)
                      ? () => showProductFormSheet(context)
                      : null,
                )
              : ListView.separated(
                  padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                  itemCount: filtered.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 10),
                  itemBuilder: (context, index) => _ProductEntryCard(
                    product: filtered[index],
                    provider: provider,
                  ),
                ),
        ),
      ],
    );
  }
}

/// Dedicated page for a single Category (e.g. HDHMR, PLY WOOD, LAMINATE,
/// MOLDING, LAUBER, ACP, HPL, or Hardware with Intech/3D Kabja/Channel/Quadro).
class CategoryItemsScreen extends StatefulWidget {
  final String categoryName;
  const CategoryItemsScreen({super.key, required this.categoryName});

  @override
  State<CategoryItemsScreen> createState() => _CategoryItemsScreenState();
}

class _CategoryItemsScreenState extends State<CategoryItemsScreen> {
  String _search = '';
  String _selectedSubCategory = 'All';

  Future<void> _addSubCategoryDialog(
    BuildContext context,
    AppProvider provider,
    ProductCategory cat,
  ) async {
    final ctrl = TextEditingController();
    final added = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Add Sub-Category in ${cat.name}'),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          decoration: const InputDecoration(
            labelText: 'Sub-Category Name',
            hintText: 'e.g. Intech, 3D Kabja, Channel, Quadro',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.pop(ctx, ctrl.text.trim()),
            child: const Text('Add'),
          ),
        ],
      ),
    );
    if (added == null || added.isEmpty) return;
    if (cat.subCategories.any((s) => s.toLowerCase() == added.toLowerCase())) {
      return;
    }
    final nextSubs = [...cat.subCategories, added];
    final nextFields = cat.fieldKeys.contains('subCategory')
        ? cat.fieldKeys
        : ['subCategory', ...cat.fieldKeys];
    await provider.saveCategory(
      cat.copyWith(subCategories: nextSubs, fieldKeys: nextFields),
    );
    if (mounted) {
      setState(() => _selectedSubCategory = added);
    }
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    final category = provider.categoryByName(widget.categoryName);
    final subs = category?.subCategories ?? const <String>[];

    final items = provider.products.where((p) {
      if (p.category != widget.categoryName) return false;
      if (_selectedSubCategory != 'All' &&
          p.subCategory.toLowerCase() != _selectedSubCategory.toLowerCase()) {
        return false;
      }
      return _matchesSearch(p, _search);
    }).toList();

    final totalQty = items.fold<int>(0, (s, p) => s + p.stockQty);

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: Text(widget.categoryName),
        actions: [
          if (category != null && provider.canEdit(AppModule.inventory))
            IconButton(
              tooltip: 'Customize Fields & Sub-Categories',
              icon: const Icon(Icons.tune_rounded),
              onPressed: () =>
                  showCategoryFormSheet(context, provider, existing: category),
            ),
          if (provider.canCreate(AppModule.inventory))
            Padding(
              padding: const EdgeInsets.only(right: 10),
              child: FilledButton.icon(
                style: FilledButton.styleFrom(
                  backgroundColor: AppColors.primary,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                ),
                onPressed: () => showProductFormSheet(
                  context,
                  initialCategory: widget.categoryName,
                  initialSubCategory:
                      _selectedSubCategory == 'All' ? null : _selectedSubCategory,
                ),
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
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextField(
                  onChanged: (v) => setState(() => _search = v.trim()),
                  decoration: InputDecoration(
                    hintText: 'Search inside ${widget.categoryName}...',
                    prefixIcon: const Icon(Icons.search_rounded),
                    suffixIcon: _search.isNotEmpty
                        ? IconButton(
                            icon: const Icon(Icons.clear_rounded),
                            onPressed: () => setState(() => _search = ''),
                          )
                        : null,
                  ),
                ),
                if (subs.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: [
                        ...['All', ...subs].map(
                          (sub) => Padding(
                            padding: const EdgeInsets.only(right: 8),
                            child: ChoiceChip(
                              label: Text(sub),
                              selected: _selectedSubCategory == sub,
                              onSelected: (_) =>
                                  setState(() => _selectedSubCategory = sub),
                            ),
                          ),
                        ),
                        if (category != null &&
                            provider.canEdit(AppModule.inventory))
                          ActionChip(
                            avatar: const Icon(Icons.add_rounded, size: 16),
                            label: const Text('Add Sub'),
                            onPressed: () =>
                                _addSubCategoryDialog(context, provider, category),
                          ),
                      ],
                    ),
                  ),
                ],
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
                        '${items.length} Entries',
                        style: const TextStyle(
                            fontWeight: FontWeight.w700, fontSize: 12.5),
                      ),
                      Text(
                        '$totalQty Units • Tap Edit / Delete anytime',
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                          color: AppColors.primary,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: items.isEmpty
                ? EmptyStateView(
                    icon: Icons.layers_clear_rounded,
                    title: 'No ${widget.categoryName} Entries',
                    subtitle:
                        'Tap Add to enter your ${widget.categoryName} items manually.',
                    actionLabel: provider.canCreate(AppModule.inventory)
                        ? 'Add ${widget.categoryName}'
                        : null,
                    onAction: provider.canCreate(AppModule.inventory)
                        ? () => showProductFormSheet(
                              context,
                              initialCategory: widget.categoryName,
                              initialSubCategory: _selectedSubCategory == 'All'
                                  ? null
                                  : _selectedSubCategory,
                            )
                        : null,
                  )
                : ListView.separated(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                    itemCount: items.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 10),
                    itemBuilder: (context, index) => _ProductEntryCard(
                      product: items[index],
                      provider: provider,
                    ),
                  ),
          ),
        ],
      ),
    );
  }
}

bool _matchesSearch(PlywoodProduct p, String search) {
  if (search.isEmpty) return true;
  final q = search.toLowerCase();
  final matchesCustom = p.customFields.entries.any(
    (e) =>
        e.key.toLowerCase().contains(q) || e.value.toLowerCase().contains(q),
  );
  return p.name.toLowerCase().contains(q) ||
      p.brand.toLowerCase().contains(q) ||
      p.category.toLowerCase().contains(q) ||
      p.subCategory.toLowerCase().contains(q) ||
      p.sku.toLowerCase().contains(q) ||
      p.hsnCode.toLowerCase().contains(q) ||
      p.colour.toLowerCase().contains(q) ||
      p.materialName.toLowerCase().contains(q) ||
      p.design.toLowerCase().contains(q) ||
      p.grade.toLowerCase().contains(q) ||
      p.thickness.toLowerCase().contains(q) ||
      p.sheetSize.toLowerCase().contains(q) ||
      p.rackBay.toLowerCase().contains(q) ||
      matchesCustom;
}

class _CategoryVisual {
  final IconData icon;
  final Color color;
  final Color bg;
  const _CategoryVisual(this.icon, this.color, this.bg);
}

_CategoryVisual _categoryVisual(String name) {
  switch (name.toUpperCase()) {
    case 'HDHMR':
      return const _CategoryVisual(
          Icons.view_module_rounded, AppColors.emerald, AppColors.emeraldSoft);
    case 'PLY WOOD':
      return const _CategoryVisual(
          Icons.layers_rounded, AppColors.primary, AppColors.primarySoft);
    case 'LAMINATE':
      return const _CategoryVisual(
          Icons.style_rounded, AppColors.blue, AppColors.blueSoft);
    case 'MOLDING':
      return const _CategoryVisual(
          Icons.architecture_rounded, AppColors.amber, AppColors.amberSoft);
    case 'LAUBER':
      return const _CategoryVisual(
          Icons.view_week_rounded, AppColors.primary, AppColors.primarySoft);
    case 'ACP':
      return const _CategoryVisual(
          Icons.shield_outlined, AppColors.blue, AppColors.blueSoft);
    case 'HPL':
      return const _CategoryVisual(
          Icons.grid_on_rounded, AppColors.emerald, AppColors.emeraldSoft);
    case 'HARDWARE':
      return const _CategoryVisual(
          Icons.handyman_rounded, AppColors.red, AppColors.redSoft);
    default:
      return const _CategoryVisual(
          Icons.category_rounded, AppColors.primary, AppColors.primarySoft);
  }
}

class _ProductEntryCard extends StatelessWidget {
  final PlywoodProduct product;
  final AppProvider provider;
  const _ProductEntryCard({
    required this.product,
    required this.provider,
  });

  @override
  Widget build(BuildContext context) {
    final p = product;
    final title = [
      if (p.subCategory.isNotEmpty) p.subCategory,
      if (p.brand.isNotEmpty) p.brand,
      if (p.subCategory.isEmpty && p.brand.isEmpty) p.category,
    ].join(' • ');

    final specs = [
      if (p.materialName.isNotEmpty) p.materialName,
      if (p.design.isNotEmpty) 'Design: ${p.design}',
      if (p.colour.isNotEmpty) 'Colour: ${p.colour}',
      if (p.grade.isNotEmpty) 'Grade: ${p.grade}',
      if (p.sheetSize.isNotEmpty) 'Size: ${p.sheetSize}',
      if (p.thickness.isNotEmpty) p.thickness,
      if (p.sku.isNotEmpty) 'Code: ${p.sku}',
      if (p.hsnCode.isNotEmpty) 'HSN: ${p.hsnCode}',
    ].join(' • ');

    return ClickableCard(
      onTap: () => showProductDetailSheet(context, p),
      borderColor:
          p.isLowStock ? AppColors.amber.withOpacity(0.6) : AppColors.border,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title.isEmpty ? p.category : title,
                      style: const TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 15,
                        color: AppColors.textPrimary,
                      ),
                    ),
                    if (specs.isNotEmpty) ...[
                      const SizedBox(height: 3),
                      Text(
                        specs,
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    '${p.stockQty} ${p.unitLabel}',
                    style: TextStyle(
                      fontSize: 14.5,
                      fontWeight: FontWeight.w800,
                      color: p.isLowStock ? AppColors.red : AppColors.emerald,
                    ),
                  ),
                  if (p.totalSqFt > 0)
                    Text(
                      AppFormatters.sqFt(p.totalSqFt),
                      style: const TextStyle(
                        fontSize: 11,
                        color: AppColors.textSecondary,
                      ),
                    ),
                ],
              ),
            ],
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              _miniTag(
                Icons.warehouse_outlined,
                '${p.godownLocation}${p.rackBay.isNotEmpty ? ' • Rack ${p.rackBay}' : ''}',
              ),
              if (provider.canViewProfit && p.purchaseRate > 0)
                _miniTag(
                  Icons.shopping_bag_outlined,
                  'P: ${AppFormatters.currency(p.purchaseRate)}',
                ),
              if (p.sellingRate > 0)
                _miniTag(
                  Icons.sell_outlined,
                  'S: ${AppFormatters.currency(p.sellingRate)}/${p.unitLabel.isNotEmpty ? p.unitLabel : 'unit'}',
                ),
              if (p.isLowStock)
                const StatusBadge(
                  label: 'LOW STOCK',
                  color: AppColors.amber,
                  bgColor: AppColors.amberSoft,
                ),
            ],
          ),
          if (provider.canCreate(AppModule.stock) ||
              provider.canEdit(AppModule.inventory) ||
              provider.canDelete(AppModule.inventory)) ...[
            const Divider(height: 16),
            Row(
              children: [
                if (provider.canCreate(AppModule.stock))
                  TextButton.icon(
                    style: TextButton.styleFrom(
                      padding: const EdgeInsets.symmetric(horizontal: 8),
                      visualDensity: VisualDensity.compact,
                      foregroundColor: AppColors.emerald,
                    ),
                    onPressed: () => showStockEntrySheet(
                      context,
                      initialType: 'IN',
                      preselectedProduct: p,
                    ),
                    icon: const Icon(Icons.swap_vert_rounded, size: 17),
                    label: const Text('Stock +/-'),
                  ),
                const Spacer(),
                if (provider.canEdit(AppModule.inventory))
                  TextButton.icon(
                    style: TextButton.styleFrom(
                      padding: const EdgeInsets.symmetric(horizontal: 10),
                      visualDensity: VisualDensity.compact,
                      foregroundColor: AppColors.primary,
                    ),
                    onPressed: () => showProductFormSheet(context, existing: p),
                    icon: const Icon(Icons.edit_outlined, size: 17),
                    label: const Text('Edit'),
                  ),
                if (provider.canDelete(AppModule.inventory))
                  TextButton.icon(
                    style: TextButton.styleFrom(
                      padding: const EdgeInsets.symmetric(horizontal: 8),
                      visualDensity: VisualDensity.compact,
                      foregroundColor: AppColors.red,
                    ),
                    onPressed: () async {
                      final ok = await showConfirmDialog(
                        context,
                        title: 'Delete Entry',
                        message: 'Delete "${p.name}"?',
                        confirmLabel: 'Delete',
                        isDestructive: true,
                      );
                      if (ok && context.mounted) {
                        await provider.deleteProduct(p.id!);
                        if (context.mounted) {
                          showAppSnack(context, 'Entry deleted.');
                        }
                      }
                    },
                    icon: const Icon(Icons.delete_outline_rounded, size: 17),
                    label: const Text('Delete'),
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }

  Widget _miniTag(IconData icon, String text) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: AppColors.surfaceAlt,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 12.5, color: AppColors.textSecondary),
          const SizedBox(width: 4),
          Text(
            text,
            style: const TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w500,
              color: AppColors.textPrimary,
            ),
          ),
        ],
      ),
    );
  }
}

void showProductDetailSheet(BuildContext context, PlywoodProduct product) {
  final provider = context.read<AppProvider>();
  final productMoves = provider.movements
      .where((m) => m.productId == product.id)
      .take(6)
      .toList();

  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppColors.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
    ),
    builder: (ctx) => DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.72,
      maxChildSize: 0.92,
      minChildSize: 0.45,
      builder: (_, scrollController) => ListView(
        controller: scrollController,
        padding: const EdgeInsets.all(20),
        children: [
          Center(
            child: Container(
              width: 40,
              height: 4,
              decoration: BoxDecoration(
                color: AppColors.border,
                borderRadius: BorderRadius.circular(2),
              ),
            ),
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      product.name,
                      style: const TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      [
                        product.category,
                        if (product.subCategory.isNotEmpty) product.subCategory,
                        if (product.brand.isNotEmpty) product.brand,
                      ].join(' • '),
                      style: const TextStyle(
                          color: AppColors.textSecondary, fontSize: 13),
                    ),
                  ],
                ),
              ),
              if (product.isLowStock)
                const StatusBadge(
                  label: 'LOW STOCK',
                  color: AppColors.amber,
                  bgColor: AppColors.amberSoft,
                ),
            ],
          ),
          const SizedBox(height: 16),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: AppColors.surfaceAlt,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.border),
            ),
            child: Column(
              children: [
                _detailRow('Category', product.category),
                if (product.subCategory.isNotEmpty)
                  _detailRow('Sub Category', product.subCategory),
                if (product.brand.isNotEmpty)
                  _detailRow('Brand Name', product.brand),
                if (product.colour.isNotEmpty)
                  _detailRow('Colour', product.colour),
                if (product.materialName.isNotEmpty)
                  _detailRow('Material Name', product.materialName),
                if (product.design.isNotEmpty)
                  _detailRow('Design', product.design),
                if (product.sku.isNotEmpty) _detailRow('Code No.', product.sku),
                if (product.hsnCode.isNotEmpty)
                  _detailRow('HSN Code', product.hsnCode),
                if (product.grade.isNotEmpty)
                  _detailRow('Grade', product.grade),
                if (product.sheetSize.isNotEmpty)
                  _detailRow('Size', product.sheetSize),
                if (product.thickness.isNotEmpty)
                  _detailRow('Thickness', product.thickness),
                if (product.godownLocation.isNotEmpty)
                  _detailRow('Godown', product.godownLocation),
                if (product.rackBay.isNotEmpty)
                  _detailRow('Rack No.', product.rackBay),
                _detailRow('Unit', product.unitLabel),
                _detailRow(
                  'Stock Available',
                  '${product.stockQty} ${product.unitLabel}${product.totalSqFt > 0 ? ' (${AppFormatters.sqFt(product.totalSqFt)})' : ''}',
                ),
                if (provider.canViewProfit && product.purchaseRate > 0)
                  _detailRow('P Rate',
                      '${AppFormatters.currency(product.purchaseRate)}/${product.unitLabel}'),
                if (product.sellingRate > 0)
                  _detailRow('S Rate',
                      '${AppFormatters.currency(product.sellingRate)}/${product.unitLabel}'),
                ...product.customFields.entries
                    .map((e) => _detailRow(e.key, e.value)),
              ],
            ),
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              if (provider.canCreate(AppModule.stock)) ...[
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(
                      backgroundColor: AppColors.emerald),
                  onPressed: () {
                    Navigator.pop(ctx);
                    showStockEntrySheet(context,
                        initialType: 'IN', preselectedProduct: product);
                  },
                  icon: const Icon(Icons.add_rounded, size: 18),
                  label: const Text('Stock In'),
                ),
                OutlinedButton.icon(
                  onPressed: () {
                    Navigator.pop(ctx);
                    showStockEntrySheet(context,
                        initialType: 'OUT', preselectedProduct: product);
                  },
                  icon: const Icon(Icons.remove_rounded, size: 18),
                  label: const Text('Stock Out'),
                ),
              ],
              if (provider.canEdit(AppModule.inventory))
                OutlinedButton.icon(
                  onPressed: () {
                    Navigator.pop(ctx);
                    showProductFormSheet(context, existing: product);
                  },
                  icon: const Icon(Icons.edit_outlined, size: 18),
                  label: const Text('Edit'),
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
                      title: 'Delete Item',
                      message:
                          'Are you sure you want to delete "${product.name}"?',
                      confirmLabel: 'Delete',
                      isDestructive: true,
                    );
                    if (ok && context.mounted) {
                      Navigator.pop(ctx);
                      await provider.deleteProduct(product.id!);
                      if (context.mounted) {
                        showAppSnack(context, 'Item deleted.');
                      }
                    }
                  },
                  icon: const Icon(Icons.delete_outline_rounded, size: 18),
                  label: const Text('Delete'),
                ),
            ],
          ),
          const SizedBox(height: 20),
          const Text(
            'Recent Stock Movements',
            style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15),
          ),
          const SizedBox(height: 8),
          if (productMoves.isEmpty)
            const Text('No stock movements yet for this item.',
                style: TextStyle(color: AppColors.textSecondary, fontSize: 13))
          else
            ...productMoves.map((m) => Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: ClickableCard(
                    padding: const EdgeInsets.all(10),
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
                                m.partyName.isNotEmpty
                                    ? m.partyName
                                    : m.referenceCode,
                                style: const TextStyle(
                                    fontWeight: FontWeight.w600, fontSize: 13),
                              ),
                              Text(
                                AppFormatters.dateTime(m.createdAt),
                                style: const TextStyle(
                                    fontSize: 11,
                                    color: AppColors.textSecondary),
                              ),
                            ],
                          ),
                        ),
                        Text(
                          '${m.type == 'IN' ? '+' : '-'}${m.quantity}',
                          style: TextStyle(
                            fontWeight: FontWeight.w800,
                            color: m.type == 'IN'
                                ? AppColors.emerald
                                : AppColors.red,
                          ),
                        ),
                      ],
                    ),
                  ),
                )),
        ],
      ),
    ),
  );
}

Widget _detailRow(String label, String value) {
  return Padding(
    padding: const EdgeInsets.symmetric(vertical: 5),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 125,
          child: Text(
            label,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 12.5,
            ),
          ),
        ),
        Expanded(
          child: Text(
            value,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontWeight: FontWeight.w600,
              fontSize: 13,
            ),
          ),
        ),
      ],
    ),
  );
}

List<double> _parseSizeDimensions(String sizeText) {
  if (PlywoodConstants.sheetSizes.containsKey(sizeText)) {
    return PlywoodConstants.sheetSizes[sizeText]!;
  }
  final match =
      RegExp(r'(\d+(?:\.\d+)?)\s*[xX*]\s*(\d+(?:\.\d+)?)').firstMatch(sizeText);
  if (match != null) {
    final l = double.tryParse(match.group(1) ?? '') ?? 0;
    final w = double.tryParse(match.group(2) ?? '') ?? 0;
    return [l, w];
  }
  return [0, 0];
}

void showProductFormSheet(
  BuildContext context, {
  PlywoodProduct? existing,
  String? initialCategory,
  String? initialSubCategory,
}) {
  final provider = context.read<AppProvider>();
  final formKey = GlobalKey<FormState>();

  final categoryCtrl = TextEditingController(
    text: existing?.category ??
        initialCategory ??
        (provider.categoryNames.isNotEmpty
            ? provider.categoryNames.first
            : 'HDHMR'),
  );
  final subCatCtrl = TextEditingController(
    text: existing?.subCategory ?? initialSubCategory ?? '',
  );
  final brandCtrl = TextEditingController(text: existing?.brand ?? '');
  final colourCtrl = TextEditingController(text: existing?.colour ?? '');
  final materialCtrl = TextEditingController(text: existing?.materialName ?? '');
  final designCtrl = TextEditingController(text: existing?.design ?? '');
  final codeCtrl = TextEditingController(text: existing?.sku ?? '');
  final hsnCtrl = TextEditingController(text: existing?.hsnCode ?? '');
  final gradeCtrl = TextEditingController(text: existing?.grade ?? '');
  final thicknessCtrl = TextEditingController(text: existing?.thickness ?? '');
  final sizeCtrl = TextEditingController(
      text: existing?.sheetSize ??
          (categoryCtrl.text.toUpperCase() == 'HARDWARE' ? '' : '8x4 ft'));
  final godownCtrl = TextEditingController(
      text: existing?.godownLocation ??
          (provider.godownLocations.isNotEmpty
              ? provider.godownLocations.first
              : 'Main Godown'));
  final rackCtrl = TextEditingController(text: existing?.rackBay ?? '');
  final unitCtrl =
      TextEditingController(text: existing?.unitLabel ?? 'Sheets');
  final qtyCtrl =
      TextEditingController(text: (existing?.stockQty ?? 0).toString());
  final minAlertCtrl =
      TextEditingController(text: (existing?.minStockAlert ?? 15).toString());
  final purchaseCtrl = TextEditingController(
      text: existing != null && existing.purchaseRate > 0
          ? existing.purchaseRate.toStringAsFixed(0)
          : '');
  final sellingCtrl = TextEditingController(
      text: existing != null && existing.sellingRate > 0
          ? existing.sellingRate.toStringAsFixed(0)
          : '');

  final List<MapEntry<TextEditingController, TextEditingController>>
      customFieldRows = (existing?.customFields ?? {}).entries
          .map((e) => MapEntry(
                TextEditingController(text: e.key),
                TextEditingController(text: e.value),
              ))
          .toList();

  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppColors.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
    ),
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setModalState) {
        final activeCat = provider.categoryByName(categoryCtrl.text.trim());
        final fieldKeys = activeCat?.fieldKeys ??
            const [
              'brand',
              'code',
              'size',
              'thickness',
              'godown',
              'rack',
              'pRate',
              'sRate',
            ];
        final subOptions = activeCat?.subCategories ?? const <String>[];
        final dims = _parseSizeDimensions(sizeCtrl.text.trim());
        final sqFt = dims[0] * dims[1];
        final sellVal = double.tryParse(sellingCtrl.text) ?? 0;

        Widget buildFieldForKey(String key, int stepNum) {
          switch (key) {
            case 'subCategory':
              return Row(
                children: [
                  Expanded(
                    child: ManualSuggestField(
                      controller: subCatCtrl,
                      label: '$stepNum. Sub Category',
                      hint: subOptions.isNotEmpty
                          ? subOptions.join(', ')
                          : 'Enter sub-category',
                      suggestions: subOptions,
                    ),
                  ),
                ],
              );
            case 'brand':
              return Row(
                children: [
                  Expanded(
                    child: ManualSuggestField(
                      controller: brandCtrl,
                      label: '$stepNum. Brand Name *',
                      suggestions: provider.brandNames,
                      validator: (v) =>
                          v == null || v.trim().isEmpty ? 'Required' : null,
                    ),
                  ),
                  IconButton(
                    tooltip: 'Brand Master',
                    icon: const Icon(Icons.add_circle_outline_rounded,
                        color: AppColors.primary),
                    onPressed: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                          builder: (_) => const BrandMasterScreen()),
                    ),
                  ),
                ],
              );
            case 'colour':
              return TextFormField(
                controller: colourCtrl,
                decoration: InputDecoration(
                  labelText: '$stepNum. Colour',
                  hintText: 'e.g. Green, Teak, Warm White',
                ),
              );
            case 'materialName':
              return TextFormField(
                controller: materialCtrl,
                decoration: InputDecoration(
                  labelText: '$stepNum. Material Name',
                  hintText: 'e.g. Teak Wood, PVC, WPC, Pine',
                ),
              );
            case 'design':
              return TextFormField(
                controller: designCtrl,
                decoration: InputDecoration(
                  labelText: '$stepNum. Design',
                  hintText: 'e.g. Fluted, Plain, Carving',
                ),
              );
            case 'code':
              return TextFormField(
                controller: codeCtrl,
                decoration: InputDecoration(
                  labelText: '$stepNum. Code No.',
                ),
              );
            case 'hsn':
              return TextFormField(
                controller: hsnCtrl,
                decoration: InputDecoration(
                  labelText: '$stepNum. HSN Code',
                  hintText: 'e.g. 4411, 4412, 8302',
                ),
              );
            case 'grade':
              return ManualSuggestField(
                controller: gradeCtrl,
                label: '$stepNum. Grade',
                suggestions: PlywoodConstants.grades,
              );
            case 'thickness':
              return ManualSuggestField(
                controller: thicknessCtrl,
                label: '$stepNum. Thickness',
                hint: 'e.g. 18mm, 12mm, 1mm',
                suggestions: PlywoodConstants.thicknesses,
              );
            case 'size':
              return ManualSuggestField(
                controller: sizeCtrl,
                label:
                    '$stepNum. Size${sqFt > 0 ? ' (${sqFt.toStringAsFixed(0)} sq.ft)' : ''}',
                hint: 'e.g. 8x4 ft, 18 inch, 10 ft',
                suggestions: PlywoodConstants.sheetSizes.keys.toList(),
                onChanged: (_) => setModalState(() {}),
              );
            case 'godown':
              return ManualSuggestField(
                controller: godownCtrl,
                label: '$stepNum. Godown',
                suggestions: provider.godownLocations,
              );
            case 'rack':
              return TextFormField(
                controller: rackCtrl,
                decoration: InputDecoration(
                  labelText: '$stepNum. Rack No.',
                ),
              );
            case 'pRate':
              return TextFormField(
                controller: purchaseCtrl,
                keyboardType: TextInputType.number,
                decoration: InputDecoration(
                  labelText: '$stepNum. Purchase Rate (₹)',
                ),
              );
            case 'sRate':
              return TextFormField(
                controller: sellingCtrl,
                keyboardType: TextInputType.number,
                onChanged: (_) => setModalState(() {}),
                decoration: InputDecoration(
                  labelText: '$stepNum. Sale Rate (₹)',
                  helperText: (sellVal > 0 && sqFt > 0)
                      ? '≈ ₹${(sellVal / sqFt).toStringAsFixed(1)} / sq.ft'
                      : null,
                ),
              );
            default:
              return const SizedBox.shrink();
          }
        }

        return Padding(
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
                        ? 'Add ${categoryCtrl.text.trim().isEmpty ? 'Item' : categoryCtrl.text.trim()} Entry'
                        : 'Edit ${categoryCtrl.text.trim()} Entry',
                    style: const TextStyle(
                        fontSize: 18, fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: ManualSuggestField(
                          controller: categoryCtrl,
                          label: 'Category *',
                          suggestions: provider.categoryNames,
                          onChanged: (_) => setModalState(() {}),
                          validator: (v) => v == null || v.trim().isEmpty
                              ? 'Required'
                              : null,
                        ),
                      ),
                      IconButton(
                        tooltip: 'Customize Category Fields',
                        icon: const Icon(Icons.tune_rounded,
                            color: AppColors.primary),
                        onPressed: () {
                          if (activeCat != null) {
                            showCategoryFormSheet(context, provider,
                                existing: activeCat);
                          } else {
                            Navigator.push(
                              context,
                              MaterialPageRoute(
                                  builder: (_) => const CategoryMasterScreen()),
                            );
                          }
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  ...fieldKeys.asMap().entries.map((entry) {
                    return Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: buildFieldForKey(entry.value, entry.key + 1),
                    );
                  }),
                  // Stock Qty, Unit & Low Stock Alert
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: qtyCtrl,
                          keyboardType: TextInputType.number,
                          decoration: const InputDecoration(
                            labelText: 'Stock Qty',
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: ManualSuggestField(
                          controller: unitCtrl,
                          label: 'Unit',
                          suggestions: PlywoodConstants.unitLabels,
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: TextFormField(
                          controller: minAlertCtrl,
                          keyboardType: TextInputType.number,
                          decoration: const InputDecoration(
                            labelText: 'Alert Qty',
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text(
                        'Your Custom Fields (Optional)',
                        style: TextStyle(
                            fontWeight: FontWeight.w700, fontSize: 13),
                      ),
                      TextButton.icon(
                        onPressed: () {
                          setModalState(() {
                            customFieldRows.add(MapEntry(
                              TextEditingController(),
                              TextEditingController(),
                            ));
                          });
                        },
                        icon: const Icon(Icons.add_rounded, size: 18),
                        label: const Text('Add Field'),
                      ),
                    ],
                  ),
                  ...customFieldRows.asMap().entries.map((entry) {
                    final idx = entry.key;
                    final row = entry.value;
                    return Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Row(
                        children: [
                          Expanded(
                            child: TextFormField(
                              controller: row.key,
                              decoration: const InputDecoration(
                                labelText: 'Field Name',
                              ),
                            ),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: TextFormField(
                              controller: row.value,
                              decoration: const InputDecoration(
                                labelText: 'Value',
                              ),
                            ),
                          ),
                          IconButton(
                            tooltip: 'Delete field',
                            icon: const Icon(Icons.delete_outline_rounded,
                                color: AppColors.red),
                            onPressed: () => setModalState(
                                () => customFieldRows.removeAt(idx)),
                          ),
                        ],
                      ),
                    );
                  }),
                  const SizedBox(height: 14),
                  ElevatedButton(
                    onPressed: () async {
                      if (!formKey.currentState!.validate()) return;

                      final cleanedCustom = <String, String>{};
                      for (final row in customFieldRows) {
                        final k = row.key.text.trim();
                        final v = row.value.text.trim();
                        if (k.isNotEmpty && v.isNotEmpty) {
                          cleanedCustom[k] = v;
                        }
                      }

                      final enteredCat = categoryCtrl.text.trim();
                      final enteredSub = subCatCtrl.text.trim();
                      final enteredBrand = brandCtrl.text.trim();

                      if (enteredBrand.isNotEmpty &&
                          provider.brandByName(enteredBrand) == null) {
                        await provider.saveBrand(BrandItem(
                          name: enteredBrand,
                          createdAt: DateTime.now(),
                        ));
                      }

                      final existingCat = provider.categoryByName(enteredCat);
                      if (existingCat == null) {
                        await provider.saveCategory(ProductCategory(
                          name: enteredCat,
                          subCategories:
                              enteredSub.isNotEmpty ? [enteredSub] : const [],
                          createdAt: DateTime.now(),
                        ));
                      } else if (enteredSub.isNotEmpty &&
                          !existingCat.subCategories.any((s) =>
                              s.toLowerCase() == enteredSub.toLowerCase())) {
                        await provider.saveCategory(
                          existingCat.copyWith(
                            subCategories: [
                              ...existingCat.subCategories,
                              enteredSub
                            ],
                          ),
                        );
                      }

                      final parsedDims =
                          _parseSizeDimensions(sizeCtrl.text.trim());
                      final autoName = PlywoodProduct.buildDisplayName(
                        category: enteredCat,
                        subCategory: enteredSub,
                        brand: enteredBrand,
                        colour: colourCtrl.text.trim(),
                        materialName: materialCtrl.text.trim(),
                        design: designCtrl.text.trim(),
                        grade: gradeCtrl.text.trim(),
                        thickness: thicknessCtrl.text.trim(),
                        sheetSize: sizeCtrl.text.trim(),
                        code: codeCtrl.text.trim(),
                      );

                      final prod = PlywoodProduct(
                        id: existing?.id,
                        name: autoName,
                        sku: codeCtrl.text.trim(),
                        category: enteredCat,
                        subCategory: enteredSub,
                        brand: enteredBrand,
                        hsnCode: hsnCtrl.text.trim(),
                        colour: colourCtrl.text.trim(),
                        design: designCtrl.text.trim(),
                        materialName: materialCtrl.text.trim(),
                        grade: gradeCtrl.text.trim(),
                        thickness: thicknessCtrl.text.trim(),
                        sheetSize: sizeCtrl.text.trim(),
                        lengthFt: parsedDims[0],
                        widthFt: parsedDims[1],
                        godownLocation: godownCtrl.text.trim().isEmpty
                            ? (provider.godownLocations.isNotEmpty
                                ? provider.godownLocations.first
                                : 'Main Godown')
                            : godownCtrl.text.trim(),
                        rackBay: rackCtrl.text.trim(),
                        unitLabel: unitCtrl.text.trim().isEmpty
                            ? 'Sheets'
                            : unitCtrl.text.trim(),
                        stockQty: int.tryParse(qtyCtrl.text.trim()) ?? 0,
                        minStockAlert:
                            int.tryParse(minAlertCtrl.text.trim()) ?? 15,
                        purchaseRate:
                            double.tryParse(purchaseCtrl.text.trim()) ?? 0,
                        sellingRate:
                            double.tryParse(sellingCtrl.text.trim()) ?? 0,
                        customFields: cleanedCustom,
                        updatedAt: DateTime.now(),
                      );
                      await provider.saveProduct(prod);
                      if (ctx.mounted) {
                        Navigator.pop(ctx);
                        showAppSnack(
                          context,
                          existing == null
                              ? 'Entry saved!'
                              : 'Entry updated!',
                        );
                      }
                    },
                    child:
                        Text(existing == null ? 'Save Entry' : 'Update Entry'),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    ),
  );
}
