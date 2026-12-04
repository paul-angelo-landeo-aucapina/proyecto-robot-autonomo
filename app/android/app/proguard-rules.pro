# Keep kotlinx.serialization generated serializers
-keepattributes *Annotation*, InnerClasses
-dontnote kotlinx.serialization.SerializationKt
-keep,includedescriptorclasses class com.ajv.robotcontrol.**$$serializer { *; }
-keepclassmembers class com.ajv.robotcontrol.** {
    *** Companion;
}
