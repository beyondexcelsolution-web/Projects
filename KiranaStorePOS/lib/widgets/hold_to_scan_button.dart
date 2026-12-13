import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// Compact, thumb-friendly Hold / Press-to-Scan trigger button (barcode gun style).
/// Scanning is active ONLY while the user presses and holds the button;
/// releasing immediately stops scanning so nearby packets never scan by mistake.
class HoldToScanButton extends StatelessWidget {
  final bool isPressed;
  final ValueChanged<bool> onPressedChanged;
  final String idleLabel;
  final String activeLabel;

  const HoldToScanButton({
    super.key,
    required this.isPressed,
    required this.onPressedChanged,
    this.idleLabel = 'Hold to Scan',
    this.activeLabel = 'Scanning...',
  });

  @override
  Widget build(BuildContext context) {
    return Listener(
      onPointerDown: (_) {
        if (!isPressed) {
          HapticFeedback.selectionClick();
          onPressedChanged(true);
        }
      },
      onPointerUp: (_) {
        if (isPressed) {
          onPressedChanged(false);
        }
      },
      onPointerCancel: (_) {
        if (isPressed) {
          onPressedChanged(false);
        }
      },
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 100),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(
          color: isPressed ? Colors.green.shade700 : Colors.deepPurple.shade700,
          borderRadius: BorderRadius.circular(24),
          boxShadow: [
            BoxShadow(
              color: (isPressed ? Colors.green : Colors.deepPurple).withOpacity(0.28),
              blurRadius: isPressed ? 10 : 4,
              offset: const Offset(0, 2),
            ),
          ],
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              isPressed ? Icons.qr_code_scanner : Icons.touch_app,
              color: Colors.white,
              size: 18,
            ),
            const SizedBox(width: 6),
            Text(
              isPressed ? activeLabel : idleLabel,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 12.5,
                fontWeight: FontWeight.bold,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
