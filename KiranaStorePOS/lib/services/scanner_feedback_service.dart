import 'package:flutter/services.dart';

/// Retail Barcode Scanner Audio & Vibration Feedback Service
/// Provides instant hardware beep sound and tactile vibration whenever a product is scanned or added to cart.
class ScannerFeedbackService {
  static const MethodChannel _channel = MethodChannel('com.kiranastore.pos/feedback');

  /// Play sharp, loud supermarket POS scanner beep sound (2800Hz) and vibrate phone
  static Future<void> playScanSuccess() async {
    // 1. Flutter built-in haptic vibration
    try {
      HapticFeedback.heavyImpact();
    } catch (_) {}

    // 2. Native Android 2800Hz Supermarket POS Beep (AudioTrack static buffer) & Vibrator
    try {
      await _channel.invokeMethod('playScannerBeepAndVibrate');
    } catch (_) {
      // Fallback channel if needed
      try {
        const fallbackChannel = MethodChannel('com.kiranastore.pos/camera');
        await fallbackChannel.invokeMethod('playBeep');
      } catch (_) {}
    }
  }
}
