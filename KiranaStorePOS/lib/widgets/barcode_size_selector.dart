import 'package:flutter/material.dart';
import '../services/pc_print_bridge_service.dart';

/// Shared sticker-size & alignment selector supporting standard presets (50x25, 50x30, 40x25, 38x25, 58mm roll)
/// as well as arbitrary Custom Width x Height x Gap and X/Y Center Shift (in mm).
class BarcodeSizeSelector extends StatefulWidget {
  final String selectedMode;
  final double widthMm;
  final double heightMm;
  final double gapMm;
  final double offsetXMm;
  final double offsetYMm;
  final String fontStyle;
  final Future<void> Function(String mode, double widthMm, double heightMm, double gapMm) onChanged;
  final bool compact;

  const BarcodeSizeSelector({
    super.key,
    required this.selectedMode,
    required this.widthMm,
    required this.heightMm,
    required this.gapMm,
    this.offsetXMm = 0.0,
    this.offsetYMm = 0.0,
    this.fontStyle = 'MODERN',
    required this.onChanged,
    this.compact = false,
  });

  @override
  State<BarcodeSizeSelector> createState() => _BarcodeSizeSelectorState();
}

class _BarcodeSizeSelectorState extends State<BarcodeSizeSelector> {
  late TextEditingController _wCtrl;
  late TextEditingController _hCtrl;
  late TextEditingController _gCtrl;
  bool _showCustom = false;
  late double _ox;
  late double _oy;

  static const List<({String mode, String label, double w, double h})> _presets = [
    (mode: 'TSPL_50X25', label: '50×25 mm (2"×1")', w: 50, h: 25),
    (mode: 'TSPL_50X30', label: '50×30 mm', w: 50, h: 30),
    (mode: 'TSPL_40X25', label: '40×25 mm', w: 40, h: 25),
    (mode: 'TSPL_38X25', label: '38×25 mm', w: 38, h: 25),
    (mode: 'ESCPOS_58', label: '58mm Bill Paper', w: 58, h: 30),
  ];

  static const List<({String id, String label})> _fontStyles = [
    (id: 'MODERN', label: 'Modern Clean'),
    (id: 'STYLISH', label: 'Stylish Bold'),
    (id: 'CLASSIC', label: 'Classic Serif'),
    (id: 'PRINTER', label: 'Printer Mono'),
  ];

  static String _fmt(double v) => (v - v.roundToDouble()).abs() < 0.05 ? '${v.round()}' : v.toStringAsFixed(1);

  @override
  void initState() {
    super.initState();
    _showCustom = widget.selectedMode == 'TSPL_CUSTOM';
    _ox = widget.offsetXMm;
    _oy = widget.offsetYMm;
    _wCtrl = TextEditingController(text: _fmt(widget.widthMm));
    _hCtrl = TextEditingController(text: _fmt(widget.heightMm));
    _gCtrl = TextEditingController(text: _fmt(widget.gapMm));
  }

  @override
  void didUpdateWidget(covariant BarcodeSizeSelector oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.selectedMode == 'TSPL_CUSTOM') {
      _showCustom = true;
    }
    if (oldWidget.widthMm != widget.widthMm) _wCtrl.text = _fmt(widget.widthMm);
    if (oldWidget.heightMm != widget.heightMm) _hCtrl.text = _fmt(widget.heightMm);
    if (oldWidget.gapMm != widget.gapMm) _gCtrl.text = _fmt(widget.gapMm);
    _ox = widget.offsetXMm;
    _oy = widget.offsetYMm;
  }

  @override
  void dispose() {
    _wCtrl.dispose();
    _hCtrl.dispose();
    _gCtrl.dispose();
    super.dispose();
  }

  Future<void> _selectPreset(String mode, double w, double h) async {
    setState(() {
      _showCustom = false;
      _wCtrl.text = _fmt(w);
      _hCtrl.text = _fmt(h);
    });
    final gap = double.tryParse(_gCtrl.text.trim()) ?? widget.gapMm;
    await PcPrintBridgeService.saveFormatPrefs(
      barcodeMode: mode,
      widthMm: w,
      heightMm: h,
      gapMm: gap,
      offsetXMm: _ox,
      offsetYMm: _oy,
    );
    await widget.onChanged(mode, w, h, gap);
  }

  Future<void> _applyCustom({bool saveAsCustomMode = true}) async {
    final w = (double.tryParse(_wCtrl.text.trim()) ?? widget.widthMm).clamp(20.0, 120.0).toDouble();
    final h = (double.tryParse(_hCtrl.text.trim()) ?? widget.heightMm).clamp(12.0, 120.0).toDouble();
    final g = (double.tryParse(_gCtrl.text.trim()) ?? 3.0).clamp(0.0, 10.0).toDouble();
    final targetMode = saveAsCustomMode ? 'TSPL_CUSTOM' : widget.selectedMode;
    _wCtrl.text = _fmt(w);
    _hCtrl.text = _fmt(h);
    _gCtrl.text = _fmt(g);
    await PcPrintBridgeService.saveFormatPrefs(
      barcodeMode: targetMode,
      widthMm: w,
      heightMm: h,
      gapMm: g,
      offsetXMm: _ox,
      offsetYMm: _oy,
    );
    await widget.onChanged(targetMode, w, h, g);
    if (mounted && saveAsCustomMode) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Sticker Size saved: ${_fmt(w)} × ${_fmt(h)} mm (Gap ${_fmt(g)} mm)'),
          duration: const Duration(seconds: 2),
          backgroundColor: Colors.teal.shade800,
        ),
      );
    }
  }

  Future<void> _nudgeOffset(double dx, double dy) async {
    setState(() {
      _ox = (_ox + dx).clamp(-10.0, 10.0);
      _oy = (_oy + dy).clamp(-10.0, 10.0);
    });
    await _applyCustom(saveAsCustomMode: false);
  }

  @override
  Widget build(BuildContext context) {
    final fontSize = widget.compact ? 10.5 : 11.5;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: 6,
          runSpacing: 4,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(
              'Sticker Size:',
              style: TextStyle(fontSize: widget.compact ? 11.5 : 12.5, fontWeight: FontWeight.bold),
            ),
            for (final p in _presets)
              ChoiceChip(
                label: Text(p.label, style: TextStyle(fontSize: fontSize)),
                selected: widget.selectedMode == p.mode && !_showCustom,
                visualDensity: VisualDensity.compact,
                onSelected: (sel) {
                  if (sel) _selectPreset(p.mode, p.w, p.h);
                },
              ),
            ChoiceChip(
              label: Text(
                widget.selectedMode == 'TSPL_CUSTOM'
                    ? 'Custom (${_fmt(widget.widthMm)}×${_fmt(widget.heightMm)}mm)'
                    : 'Custom / Shift',
                style: TextStyle(fontSize: fontSize),
              ),
              selected: _showCustom || widget.selectedMode == 'TSPL_CUSTOM',
              visualDensity: VisualDensity.compact,
              onSelected: (sel) {
                setState(() => _showCustom = !_showCustom);
              },
            ),
          ],
        ),
        const SizedBox(height: 6),
        Wrap(
          spacing: 6,
          runSpacing: 4,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(
              'Font Style:',
              style: TextStyle(fontSize: widget.compact ? 11.5 : 12.5, fontWeight: FontWeight.bold),
            ),
            for (final f in _fontStyles)
              ChoiceChip(
                label: Text(f.label, style: TextStyle(fontSize: fontSize)),
                selected: widget.fontStyle.toUpperCase() == f.id,
                visualDensity: VisualDensity.compact,
                onSelected: (sel) async {
                  if (!sel) return;
                  await PcPrintBridgeService.saveFormatPrefs(fontStyle: f.id);
                  await widget.onChanged(
                    widget.selectedMode,
                    widget.widthMm,
                    widget.heightMm,
                    widget.gapMm,
                  );
                },
              ),
          ],
        ),
        if (_showCustom || widget.selectedMode == 'TSPL_CUSTOM') ...[
          const SizedBox(height: 8),
          Container(
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(
              color: Colors.indigo.shade50.withOpacity(0.55),
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: Colors.indigo.shade200),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _wCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(
                          labelText: 'Width mm',
                          hintText: '50',
                          isDense: true,
                          border: OutlineInputBorder(),
                          contentPadding: EdgeInsets.symmetric(horizontal: 8, vertical: 8),
                        ),
                        style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                      ),
                    ),
                    const Padding(
                      padding: EdgeInsets.symmetric(horizontal: 4),
                      child: Text('×', style: TextStyle(fontWeight: FontWeight.bold)),
                    ),
                    Expanded(
                      child: TextField(
                        controller: _hCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(
                          labelText: 'Height mm',
                          hintText: '25',
                          isDense: true,
                          border: OutlineInputBorder(),
                          contentPadding: EdgeInsets.symmetric(horizontal: 8, vertical: 8),
                        ),
                        style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                      ),
                    ),
                    const SizedBox(width: 6),
                    SizedBox(
                      width: 62,
                      child: TextField(
                        controller: _gCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(
                          labelText: 'Gap',
                          hintText: '3',
                          isDense: true,
                          border: OutlineInputBorder(),
                          contentPadding: EdgeInsets.symmetric(horizontal: 8, vertical: 8),
                        ),
                        style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                      ),
                    ),
                    const SizedBox(width: 6),
                    FilledButton(
                      style: FilledButton.styleFrom(
                        backgroundColor: Colors.indigo.shade700,
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                      ),
                      onPressed: () => _applyCustom(saveAsCustomMode: true),
                      child: const Text('Apply', style: TextStyle(fontSize: 12)),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 6,
                  runSpacing: 4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(
                      'Center Shift (X: ${_fmt(_ox)}mm, Y: ${_fmt(_oy)}mm):',
                      style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600, color: Colors.black87),
                    ),
                    ActionChip(
                      label: const Text('◀ Left', style: TextStyle(fontSize: 10.5)),
                      visualDensity: VisualDensity.compact,
                      onPressed: () => _nudgeOffset(-1, 0),
                    ),
                    ActionChip(
                      label: const Text('Right ▶', style: TextStyle(fontSize: 10.5)),
                      visualDensity: VisualDensity.compact,
                      onPressed: () => _nudgeOffset(1, 0),
                    ),
                    ActionChip(
                      label: const Text('▲ Up', style: TextStyle(fontSize: 10.5)),
                      visualDensity: VisualDensity.compact,
                      onPressed: () => _nudgeOffset(0, -1),
                    ),
                    ActionChip(
                      label: const Text('Down ▼', style: TextStyle(fontSize: 10.5)),
                      visualDensity: VisualDensity.compact,
                      onPressed: () => _nudgeOffset(0, 1),
                    ),
                    if (_ox != 0 || _oy != 0)
                      TextButton(
                        style: TextButton.styleFrom(visualDensity: VisualDensity.compact, padding: EdgeInsets.zero),
                        onPressed: () => _nudgeOffset(-_ox, -_oy),
                        child: const Text('Reset 0', style: TextStyle(fontSize: 10.5)),
                      ),
                    ActionChip(
                      label: const Text('⚙ Calibrate Roll', style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.bold)),
                      backgroundColor: Colors.teal.shade50,
                      visualDensity: VisualDensity.compact,
                      onPressed: () async {
                        final res = await PcPrintBridgeService.calibrateBarcodeOnPc();
                        if (!context.mounted) return;
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(
                            content: Text(res.message),
                            backgroundColor: res.success ? Colors.teal.shade800 : Colors.red.shade800,
                          ),
                        );
                      },
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}
