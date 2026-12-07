import 'package:flutter/material.dart';
import '../providers/app_provider.dart';
import '../theme/app_theme.dart';

void showAppSnack(BuildContext context, String message, {bool isError = false}) {
  ScaffoldMessenger.of(context).showSnackBar(
    SnackBar(
      content: Text(message, style: const TextStyle(fontWeight: FontWeight.w500)),
      backgroundColor: isError ? AppColors.red : AppColors.emerald,
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      margin: const EdgeInsets.all(14),
    ),
  );
}

Future<bool> showConfirmDialog(
  BuildContext context, {
  required String title,
  required String message,
  String confirmLabel = 'Confirm',
  bool isDestructive = false,
}) async {
  final res = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: AppColors.surface,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
      title: Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
      content: Text(
        message,
        style: const TextStyle(color: AppColors.textSecondary, height: 1.4),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(ctx, false),
          child: const Text('Cancel'),
        ),
        ElevatedButton(
          style: ElevatedButton.styleFrom(
            backgroundColor: isDestructive ? AppColors.red : AppColors.primary,
          ),
          onPressed: () => Navigator.pop(ctx, true),
          child: Text(confirmLabel),
        ),
      ],
    ),
  );
  return res ?? false;
}

class ClickableCard extends StatelessWidget {
  final Widget child;
  final VoidCallback? onTap;
  final EdgeInsetsGeometry padding;
  final Color? color;
  final Color? borderColor;

  const ClickableCard({
    super.key,
    required this.child,
    this.onTap,
    this.padding = const EdgeInsets.all(14),
    this.color,
    this.borderColor,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: color ?? AppColors.surface,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(16),
        child: Container(
          padding: padding,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: borderColor ?? AppColors.border),
          ),
          child: child,
        ),
      ),
    );
  }
}

class KpiMetricCard extends StatelessWidget {
  final String title;
  final String value;
  final String subtitle;
  final IconData icon;
  final Color accentColor;
  final Color softBgColor;
  final VoidCallback? onTap;

  const KpiMetricCard({
    super.key,
    required this.title,
    required this.value,
    required this.subtitle,
    required this.icon,
    required this.accentColor,
    required this.softBgColor,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return ClickableCard(
      onTap: onTap,
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Container(
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: softBgColor,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Icon(icon, size: 18, color: accentColor),
              ),
              if (onTap != null)
                const Icon(
                  Icons.arrow_forward_ios_rounded,
                  size: 13,
                  color: AppColors.textMuted,
                ),
            ],
          ),
          const SizedBox(height: 12),
          Text(
            title,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 12,
              fontWeight: FontWeight.w500,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            value,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontSize: 19,
              fontWeight: FontWeight.w800,
              letterSpacing: -0.4,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            subtitle,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(
              color: accentColor,
              fontSize: 11.5,
              fontWeight: FontWeight.w600,
            ),
          ),
        ],
      ),
    );
  }
}

class StatusBadge extends StatelessWidget {
  final String label;
  final Color color;
  final Color bgColor;
  final IconData? icon;

  const StatusBadge({
    super.key,
    required this.label,
    required this.color,
    required this.bgColor,
    this.icon,
  });

  factory StatusBadge.payment(String status) {
    switch (status) {
      case 'Paid':
        return const StatusBadge(
          label: 'Paid',
          color: AppColors.emerald,
          bgColor: AppColors.emeraldSoft,
        );
      case 'Partial':
        return const StatusBadge(
          label: 'Partial',
          color: AppColors.amber,
          bgColor: AppColors.amberSoft,
        );
      default:
        return const StatusBadge(
          label: 'Pending',
          color: AppColors.red,
          bgColor: AppColors.redSoft,
        );
    }
  }

  factory StatusBadge.movement(String type) {
    switch (type) {
      case 'IN':
        return const StatusBadge(
          label: 'STOCK IN',
          color: AppColors.emerald,
          bgColor: AppColors.emeraldSoft,
          icon: Icons.south_west_rounded,
        );
      case 'OUT':
        return const StatusBadge(
          label: 'STOCK OUT',
          color: AppColors.blue,
          bgColor: AppColors.blueSoft,
          icon: Icons.north_east_rounded,
        );
      case 'DAMAGE':
        return const StatusBadge(
          label: 'DAMAGE',
          color: AppColors.red,
          bgColor: AppColors.redSoft,
          icon: Icons.warning_amber_rounded,
        );
      default:
        return StatusBadge(
          label: type,
          color: AppColors.primary,
          bgColor: AppColors.primarySoft,
          icon: Icons.swap_horiz_rounded,
        );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 12, color: color),
            const SizedBox(width: 4),
          ],
          Text(
            label,
            style: TextStyle(
              color: color,
              fontSize: 11,
              fontWeight: FontWeight.w700,
              letterSpacing: 0.2,
            ),
          ),
        ],
      ),
    );
  }
}

class PeriodFilterBar extends StatelessWidget {
  final TimePeriod selected;
  final ValueChanged<TimePeriod> onChanged;
  final bool includeAll;

  const PeriodFilterBar({
    super.key,
    required this.selected,
    required this.onChanged,
    this.includeAll = true,
  });

  @override
  Widget build(BuildContext context) {
    final items = TimePeriod.values
        .where((p) => includeAll || p != TimePeriod.all)
        .toList();
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: AppColors.surfaceAlt,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        children: items.map((period) {
          final isSelected = period == selected;
          return Expanded(
            child: GestureDetector(
              onTap: () => onChanged(period),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 180),
                padding: const EdgeInsets.symmetric(vertical: 8),
                decoration: BoxDecoration(
                  color: isSelected ? AppColors.surface : Colors.transparent,
                  borderRadius: BorderRadius.circular(9),
                  boxShadow: isSelected
                      ? [
                          BoxShadow(
                            color: Colors.black.withOpacity(0.05),
                            blurRadius: 4,
                            offset: const Offset(0, 1),
                          ),
                        ]
                      : null,
                ),
                alignment: Alignment.center,
                child: Text(
                  period.label,
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: isSelected ? FontWeight.w700 : FontWeight.w500,
                    color: isSelected
                        ? AppColors.primary
                        : AppColors.textSecondary,
                  ),
                ),
              ),
            ),
          );
        }).toList(),
      ),
    );
  }
}

class EmptyStateView extends StatelessWidget {
  final IconData icon;
  final String title;
  final String subtitle;
  final String? actionLabel;
  final VoidCallback? onAction;

  const EmptyStateView({
    super.key,
    required this.icon,
    required this.title,
    required this.subtitle,
    this.actionLabel,
    this.onAction,
  });

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              padding: const EdgeInsets.all(18),
              decoration: const BoxDecoration(
                color: AppColors.primarySoft,
                shape: BoxShape.circle,
              ),
              child: Icon(icon, size: 36, color: AppColors.primary),
            ),
            const SizedBox(height: 16),
            Text(
              title,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 17,
                fontWeight: FontWeight.w700,
                color: AppColors.textPrimary,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              subtitle,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 13.5,
                color: AppColors.textSecondary,
                height: 1.4,
              ),
            ),
            if (actionLabel != null && onAction != null) ...[
              const SizedBox(height: 18),
              ElevatedButton.icon(
                onPressed: onAction,
                icon: const Icon(Icons.add_rounded, size: 18),
                label: Text(actionLabel!),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class PermissionDeniedView extends StatelessWidget {
  final String moduleName;
  const PermissionDeniedView({super.key, required this.moduleName});

  @override
  Widget build(BuildContext context) {
    return EmptyStateView(
      icon: Icons.lock_outline_rounded,
      title: 'Access Restricted',
      subtitle:
          'You do not have permission to view $moduleName. Please contact the Client Admin to request access.',
    );
  }
}

class SectionHeader extends StatelessWidget {
  final String title;
  final String? actionLabel;
  final VoidCallback? onAction;

  const SectionHeader({
    super.key,
    required this.title,
    this.actionLabel,
    this.onAction,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Text(
          title,
          style: const TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w700,
            color: AppColors.textPrimary,
          ),
        ),
        if (actionLabel != null && onAction != null)
          InkWell(
            onTap: onAction,
            borderRadius: BorderRadius.circular(8),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
              child: Text(
                actionLabel!,
                style: const TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                  color: AppColors.primary,
                ),
              ),
            ),
          ),
      ],
    );
  }
}

class ChartBarDatum {
  final String label;
  final double primaryValue;
  final double secondaryValue;
  const ChartBarDatum({
    required this.label,
    required this.primaryValue,
    required this.secondaryValue,
  });
}

class DualMiniBarChart extends StatefulWidget {
  final List<ChartBarDatum> data;
  final String primaryLabel;
  final String secondaryLabel;
  final Color primaryColor;
  final Color secondaryColor;
  final String unitSuffix;

  const DualMiniBarChart({
    super.key,
    required this.data,
    required this.primaryLabel,
    required this.secondaryLabel,
    this.primaryColor = AppColors.emerald,
    this.secondaryColor = AppColors.blue,
    this.unitSuffix = '',
  });

  @override
  State<DualMiniBarChart> createState() => _DualMiniBarChartState();
}

class _DualMiniBarChartState extends State<DualMiniBarChart> {
  int? _selectedIdx;

  @override
  Widget build(BuildContext context) {
    double maxVal = 1;
    for (final d in widget.data) {
      if (d.primaryValue > maxVal) maxVal = d.primaryValue;
      if (d.secondaryValue > maxVal) maxVal = d.secondaryValue;
    }

    final selected = (_selectedIdx != null && _selectedIdx! < widget.data.length)
        ? widget.data[_selectedIdx!]
        : null;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            _legendDot(widget.primaryColor, widget.primaryLabel),
            const SizedBox(width: 14),
            _legendDot(widget.secondaryColor, widget.secondaryLabel),
            const Spacer(),
            if (selected != null)
              Text(
                '${selected.label}: ${selected.primaryValue.toStringAsFixed(0)} / ${selected.secondaryValue.toStringAsFixed(0)}${widget.unitSuffix}',
                style: const TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.w600,
                  color: AppColors.primary,
                ),
              ),
          ],
        ),
        const SizedBox(height: 12),
        SizedBox(
          height: 120,
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: List.generate(widget.data.length, (i) {
              final item = widget.data[i];
              final isSel = _selectedIdx == i;
              final h1 = (item.primaryValue / maxVal) * 86;
              final h2 = (item.secondaryValue / maxVal) * 86;

              return Expanded(
                child: InkWell(
                  onTap: () => setState(() => _selectedIdx = isSel ? null : i),
                  borderRadius: BorderRadius.circular(8),
                  child: Container(
                    padding: const EdgeInsets.symmetric(vertical: 4),
                    decoration: BoxDecoration(
                      color: isSel ? AppColors.primarySoft : Colors.transparent,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            AnimatedContainer(
                              duration: const Duration(milliseconds: 250),
                              width: 10,
                              height: h1 < 4 && item.primaryValue > 0 ? 4 : h1,
                              decoration: BoxDecoration(
                                color: widget.primaryColor,
                                borderRadius: BorderRadius.circular(4),
                              ),
                            ),
                            const SizedBox(width: 3),
                            AnimatedContainer(
                              duration: const Duration(milliseconds: 250),
                              width: 10,
                              height:
                                  h2 < 4 && item.secondaryValue > 0 ? 4 : h2,
                              decoration: BoxDecoration(
                                color: widget.secondaryColor,
                                borderRadius: BorderRadius.circular(4),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          item.label,
                          style: TextStyle(
                            fontSize: 10.5,
                            fontWeight:
                                isSel ? FontWeight.w700 : FontWeight.w500,
                            color: isSel
                                ? AppColors.primary
                                : AppColors.textSecondary,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              );
            }),
          ),
        ),
      ],
    );
  }

  Widget _legendDot(Color color, String label) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 9,
          height: 9,
          decoration: BoxDecoration(color: color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 5),
        Text(
          label,
          style: const TextStyle(
            fontSize: 11.5,
            color: AppColors.textSecondary,
            fontWeight: FontWeight.w600,
          ),
        ),
      ],
    );
  }
}

/// Brand logo avatar displaying Shri Shyam Plywoods & Tools artwork safely.
class ShriShyamLogoAvatar extends StatelessWidget {
  final double size;
  final double borderRadius;

  const ShriShyamLogoAvatar({
    super.key,
    this.size = 44,
    this.borderRadius = 14,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(borderRadius),
        border: Border.all(color: AppColors.primary.withOpacity(0.35), width: 1.4),
        boxShadow: [
          BoxShadow(
            color: AppColors.primary.withOpacity(0.14),
            blurRadius: 6,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      clipBehavior: Clip.antiAlias,
      child: Image.asset(
        'assets/images/shri_shyam_logo.jpg',
        fit: BoxFit.cover,
        errorBuilder: (_, __, ___) => Container(
          color: AppColors.primary,
          child: const Icon(Icons.layers_rounded, color: Colors.white),
        ),
      ),
    );
  }
}

/// Clean text field that lets the user type ANY value manually OR pick via dropdown icon.
class ManualSuggestField extends StatelessWidget {
  final TextEditingController controller;
  final String label;
  final String? hint;
  final List<String> suggestions;
  final String? Function(String?)? validator;
  final ValueChanged<String>? onChanged;

  const ManualSuggestField({
    super.key,
    required this.controller,
    required this.label,
    this.hint,
    this.suggestions = const [],
    this.validator,
    this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return TextFormField(
      controller: controller,
      validator: validator,
      onChanged: onChanged,
      decoration: InputDecoration(
        labelText: label,
        hintText: hint,
        suffixIcon: suggestions.isNotEmpty
            ? PopupMenuButton<String>(
                tooltip: 'Select saved option or type manually',
                icon: const Icon(Icons.keyboard_arrow_down_rounded,
                    color: AppColors.primary),
                onSelected: (val) {
                  controller.text = val;
                  onChanged?.call(val);
                },
                itemBuilder: (_) => suggestions
                    .map((s) => PopupMenuItem(value: s, child: Text(s)))
                    .toList(),
              )
            : null,
      ),
    );
  }
}
