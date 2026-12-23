# Google ML Kit Vision & Text Recognition (Latin script)
-keep class com.google.mlkit.** { *; }
-dontwarn com.google.mlkit.**

# Suppress R8 missing-class warnings for optional script models not bundled
-dontwarn com.google.mlkit.vision.text.chinese.**
-dontwarn com.google.mlkit.vision.text.devanagari.**
-dontwarn com.google.mlkit.vision.text.japanese.**
-dontwarn com.google.mlkit.vision.text.korean.**

# Flutter Embedding & Plugins
-keep class io.flutter.plugin.** { *; }
-keep class io.flutter.embedding.** { *; }

# Optional Play Store deferred component classes referenced by Flutter embedding
-dontwarn com.google.android.play.core.splitcompat.**
-dontwarn com.google.android.play.core.splitinstall.**
-dontwarn com.google.android.play.core.tasks.**
