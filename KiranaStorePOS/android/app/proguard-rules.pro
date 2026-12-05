# Keep App MainActivity & Flutter Plugins
-keep class com.kiranastore.pos.** { *; }
-keep class io.flutter.plugins.** { *; }
-dontwarn com.google.android.play.core.**

# Keep Google ML Kit Text & Barcode Recognition
-dontwarn com.google.mlkit.**
-keep class com.google.mlkit.** { *; }
-dontwarn com.google_mlkit_text_recognition.**
-keep class com.google_mlkit_text_recognition.** { *; }
-dontwarn com.google_mlkit_commons.**
-keep class com.google_mlkit_commons.** { *; }

# Keep CameraX & Mobile Scanner
-dontwarn androidx.camera.**
-keep class androidx.camera.** { *; }
-keep class dev.steenbakker.mobile_scanner.** { *; }

# Keep Sqflite, FilePicker, SharePlus, Printing
-keep class com.tekartik.sqflite.** { *; }
-keep class com.mr.flutter.plugin.filepicker.** { *; }
-keep class dev.fluttercommunity.plus.share.** { *; }
-keep class net.nfet.flutter.printing.** { *; }

# Keep AndroidX Core & Startup Initializers
-keep class androidx.core.app.CoreComponentFactory { *; }
-keep class androidx.startup.** { *; }
-keep class androidx.emoji2.** { *; }
