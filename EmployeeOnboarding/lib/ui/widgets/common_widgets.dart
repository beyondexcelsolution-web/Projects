import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:intl/intl.dart';

import '../../core/theme/app_theme.dart';
import '../../core/utils/security_utils.dart';
import '../../data/models/employee.dart';
import '../../services/attachment_service.dart';

/// Clean white corporate card with section header & optional trailing widget.
class SectionCard extends StatelessWidget {
  const SectionCard({
    super.key,
    required this.title,
    this.subtitle,
    this.icon,
    this.trailing,
    required this.child,
  });

  final String title;
  final String? subtitle;
  final IconData? icon;
  final Widget? trailing;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 14),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                if (icon != null) ...[
                  Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: AppTheme.surfaceTint,
                      borderRadius: BorderRadius.circular(9),
                    ),
                    child: Icon(icon, size: 18, color: AppTheme.primaryNavy),
                  ),
                  const SizedBox(width: 10),
                ],
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: const TextStyle(
                          fontSize: 15.5,
                          fontWeight: FontWeight.w700,
                          color: AppTheme.textPrimary,
                        ),
                      ),
                      if (subtitle != null && subtitle!.isNotEmpty)
                        Text(
                          subtitle!,
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppTheme.textSecondary,
                          ),
                        ),
                    ],
                  ),
                ),
                if (trailing != null) trailing!,
              ],
            ),
            const SizedBox(height: 14),
            child,
          ],
        ),
      ),
    );
  }
}

/// Reusable date picker field storing ISO `yyyy-MM-dd` strings.
class DatePickerField extends StatelessWidget {
  const DatePickerField({
    super.key,
    required this.label,
    required this.value,
    required this.onChanged,
    this.isRequired = false,
    this.firstDate,
    this.lastDate,
  });

  final String label;
  final String value;
  final ValueChanged<String> onChanged;
  final bool isRequired;
  final DateTime? firstDate;
  final DateTime? lastDate;

  @override
  Widget build(BuildContext context) {
    final displayText =
        value.isEmpty ? '' : SecurityUtils.formatDisplayDate(value);

    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: () async {
        final now = DateTime.now();
        final initial = DateTime.tryParse(value) ?? DateTime(now.year - 25, 1, 1);
        final minD = firstDate ?? DateTime(1940);
        final maxD = lastDate ?? DateTime(now.year + 25);
        final clampedInitial = initial.isBefore(minD)
            ? minD
            : (initial.isAfter(maxD) ? maxD : initial);

        final picked = await showDatePicker(
          context: context,
          initialDate: clampedInitial,
          firstDate: minD,
          lastDate: maxD,
        );
        if (picked != null) {
          onChanged(DateFormat('yyyy-MM-dd').format(picked));
        }
      },
      child: InputDecorator(
        decoration: InputDecoration(
          labelText: isRequired ? '$label *' : label,
          suffixIcon: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (value.isNotEmpty)
                IconButton(
                  tooltip: 'Clear date',
                  icon: const Icon(Icons.close, size: 17),
                  onPressed: () => onChanged(''),
                ),
              const Padding(
                padding: EdgeInsets.only(right: 12),
                child: Icon(Icons.calendar_today_outlined, size: 18),
              ),
            ],
          ),
        ),
        child: Text(
          displayText.isEmpty ? 'Select date' : displayText,
          style: TextStyle(
            fontSize: 14,
            color: displayText.isEmpty
                ? AppTheme.textMuted
                : AppTheme.textPrimary,
          ),
        ),
      ),
    );
  }
}

/// Reusable corporate dropdown with safe value fallback.
class LabeledDropdown extends StatelessWidget {
  const LabeledDropdown({
    super.key,
    required this.label,
    required this.value,
    required this.items,
    required this.onChanged,
    this.isRequired = false,
  });

  final String label;
  final String value;
  final List<String> items;
  final ValueChanged<String> onChanged;
  final bool isRequired;

  @override
  Widget build(BuildContext context) {
    final normalizedItems = <String>{...items};
    if (value.isNotEmpty) {
      normalizedItems.add(value);
    }
    final list = normalizedItems.toList();

    return DropdownButtonFormField<String>(
      value: value.isEmpty ? null : value,
      isExpanded: true,
      decoration: InputDecoration(
        labelText: isRequired ? '$label *' : label,
      ),
      items: list
          .map(
            (item) => DropdownMenuItem<String>(
              value: item,
              child: Text(item, overflow: TextOverflow.ellipsis),
            ),
          )
          .toList(),
      onChanged: (v) {
        if (v != null) onChanged(v);
      },
      validator: isRequired
          ? (v) => (v == null || v.isEmpty) ? 'Required' : null
          : null,
    );
  }
}

/// Displays an employee avatar photo from relative path or placeholder initials.
class EmployeeAvatar extends StatefulWidget {
  const EmployeeAvatar({
    super.key,
    required this.fullName,
    this.photoPath,
    this.radius = 24,
  });

  final String fullName;
  final String? photoPath;
  final double radius;

  @override
  State<EmployeeAvatar> createState() => _EmployeeAvatarState();
}

class _EmployeeAvatarState extends State<EmployeeAvatar> {
  File? _file;

  @override
  void initState() {
    super.initState();
    _resolve();
  }

  @override
  void didUpdateWidget(covariant EmployeeAvatar oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.photoPath != widget.photoPath) {
      _resolve();
    }
  }

  Future<void> _resolve() async {
    final f = await AttachmentService.instance.resolveFile(widget.photoPath);
    if (mounted) {
      setState(() => _file = f);
    }
  }

  @override
  Widget build(BuildContext context) {
    final initials = widget.fullName.trim().isEmpty
        ? 'EM'
        : widget.fullName
            .trim()
            .split(RegExp(r'\s+'))
            .take(2)
            .map((w) => w[0].toUpperCase())
            .join();

    if (_file != null) {
      return CircleAvatar(
        radius: widget.radius,
        backgroundColor: AppTheme.surfaceTint,
        backgroundImage: FileImage(_file!),
      );
    }

    return CircleAvatar(
      radius: widget.radius,
      backgroundColor: const Color(0xFFDBEAFE),
      child: Text(
        initials,
        style: TextStyle(
          color: AppTheme.primaryNavy,
          fontWeight: FontWeight.w700,
          fontSize: widget.radius * 0.65,
        ),
      ),
    );
  }
}

/// Interactive document upload tile supporting Camera, Gallery, or File Picker.
class DocumentUploadTile extends StatefulWidget {
  const DocumentUploadTile({
    super.key,
    required this.label,
    required this.docKey,
    required this.folderKey,
    this.attachment,
    required this.onUploaded,
    required this.onRemoved,
    this.isRequired = false,
  });

  final String label;
  final String docKey;
  final String folderKey;
  final EmployeeAttachment? attachment;
  final ValueChanged<EmployeeAttachment> onUploaded;
  final VoidCallback onRemoved;
  final bool isRequired;

  @override
  State<DocumentUploadTile> createState() => _DocumentUploadTileState();
}

class _DocumentUploadTileState extends State<DocumentUploadTile> {
  bool _busy = false;
  File? _resolved;

  @override
  void initState() {
    super.initState();
    _loadFile();
  }

  @override
  void didUpdateWidget(covariant DocumentUploadTile oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.attachment?.relativePath != widget.attachment?.relativePath) {
      _loadFile();
    }
  }

  Future<void> _loadFile() async {
    final f = await AttachmentService.instance
        .resolveFile(widget.attachment?.relativePath);
    if (mounted) setState(() => _resolved = f);
  }

  Future<void> _pickSource() async {
    final source = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: AppTheme.surfaceWhite,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(18)),
      ),
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              ListTile(
                leading: const Icon(Icons.camera_alt_outlined,
                    color: AppTheme.primaryNavy),
                title: const Text('Take Photo (Camera)'),
                onTap: () => Navigator.pop(ctx, 'camera'),
              ),
              ListTile(
                leading: const Icon(Icons.photo_library_outlined,
                    color: AppTheme.primaryNavy),
                title: const Text('Choose from Gallery'),
                onTap: () => Navigator.pop(ctx, 'gallery'),
              ),
              ListTile(
                leading: const Icon(Icons.attach_file_rounded,
                    color: AppTheme.primaryNavy),
                title: const Text('Pick PDF / Document File'),
                onTap: () => Navigator.pop(ctx, 'file'),
              ),
            ],
          ),
        ),
      ),
    );
    if (source == null) return;

    setState(() => _busy = true);
    try {
      String? pickedPath;
      if (source == 'camera' || source == 'gallery') {
        final picker = ImagePicker();
        final xFile = await picker.pickImage(
          source:
              source == 'camera' ? ImageSource.camera : ImageSource.gallery,
          imageQuality: 82,
          maxWidth: 1600,
        );
        pickedPath = xFile?.path;
      } else {
        final res = await FilePicker.platform.pickFiles(
          type: FileType.custom,
          allowedExtensions: ['pdf', 'jpg', 'jpeg', 'png'],
        );
        pickedPath = res?.files.single.path;
      }

      if (pickedPath != null) {
        final saved = await AttachmentService.instance.saveEmployeeAttachment(
          folderKey: widget.folderKey,
          docKey: widget.docKey,
          sourceFilePath: pickedPath,
        );
        widget.onUploaded(saved);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Could not attach file: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final hasFile = widget.attachment != null;
    final isImage = hasFile &&
        RegExp(r'\.(jpg|jpeg|png|webp)$', caseSensitive: false)
            .hasMatch(widget.attachment!.relativePath);

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: hasFile ? const Color(0xFFF0FDF4) : AppTheme.surfaceWhite,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: hasFile ? const Color(0xFF86EFAC) : AppTheme.borderSlate,
        ),
      ),
      child: Row(
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              color: hasFile ? Colors.white : AppTheme.surfaceTint,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: AppTheme.borderSlate),
            ),
            clipBehavior: Clip.antiAlias,
            child: _resolved != null && isImage
                ? Image.file(_resolved!, fit: BoxFit.cover)
                : Icon(
                    hasFile
                        ? Icons.description_rounded
                        : Icons.cloud_upload_outlined,
                    color: hasFile
                        ? AppTheme.successGreen
                        : AppTheme.primaryNavy,
                  ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  widget.isRequired && !widget.label.endsWith('*')
                      ? '${widget.label} *'
                      : widget.label,
                  style: const TextStyle(
                    fontSize: 13.5,
                    fontWeight: FontWeight.w600,
                    color: AppTheme.textPrimary,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  hasFile
                      ? (widget.attachment!.originalName.isNotEmpty
                          ? widget.attachment!.originalName
                          : 'Attached')
                      : 'Tap Upload to capture or select file',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 12,
                    color: hasFile
                        ? AppTheme.successGreen
                        : AppTheme.textMuted,
                  ),
                ),
              ],
            ),
          ),
          if (_busy)
            const SizedBox(
              width: 22,
              height: 22,
              child: CircularProgressIndicator(strokeWidth: 2),
            )
          else ...[
            if (hasFile)
              IconButton(
                tooltip: 'Remove attachment',
                icon: const Icon(Icons.delete_outline,
                    color: AppTheme.dangerRed, size: 20),
                onPressed: widget.onRemoved,
              ),
            TextButton(
              onPressed: _pickSource,
              child: Text(hasFile ? 'Replace' : 'Upload'),
            ),
          ],
        ],
      ),
    );
  }
}
