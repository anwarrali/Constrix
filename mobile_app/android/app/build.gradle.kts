import java.util.Properties

plugins {
    id("com.android.application")
    id("kotlin-android")
    id("dev.flutter.flutter-gradle-plugin")
}
dependencies {
  implementation(platform("com.google.firebase:firebase-bom:34.18.0"))

}
val constrixApplicationId = "ps.constrix.app"

val googleServicesConfig = file("google-services.json")
val googleServicesListsThisApp = googleServicesConfig.exists() &&
    Regex("\"package_name\"\\s*:\\s*\"" + Regex.escape(constrixApplicationId) + "\"")
        .containsMatchIn(googleServicesConfig.readText())
if (googleServicesListsThisApp) {
    apply(plugin = "com.google.gms.google-services")
} else if (googleServicesConfig.exists()) {
    logger.warn(
        "WARNING: android/app/google-services.json has no Android app for " +
        "$constrixApplicationId — building WITHOUT push notifications. In the " +
        "Firebase console add an Android app with that package name, download " +
        "the new google-services.json and put it in android/app/."
    )
} else {
    logger.lifecycle(
        "android/app/google-services.json not found — building without Firebase " +
        "push. See docs/NOTIFICATIONS.md to configure it."
    )
}

val keyProperties = Properties().apply {
    val keyPropertiesFile = rootProject.file("key.properties")
    if (keyPropertiesFile.exists()) {
        keyPropertiesFile.inputStream().use { load(it) }
    }
}
val androidKeystorePath = System.getenv("ANDROID_KEYSTORE_PATH")
    ?: keyProperties.getProperty("storeFile")
val androidKeystorePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
    ?: keyProperties.getProperty("storePassword")
val androidKeyAlias = System.getenv("ANDROID_KEY_ALIAS")
    ?: keyProperties.getProperty("keyAlias")
val androidKeyPassword = System.getenv("ANDROID_KEY_PASSWORD")
    ?: keyProperties.getProperty("keyPassword")
val ciReleaseSigningAvailable = listOf(
    androidKeystorePath,
    androidKeystorePassword,
    androidKeyAlias,
    androidKeyPassword,
).all { !it.isNullOrBlank() }
if (!ciReleaseSigningAvailable) {
    logger.lifecycle(
        "No upload key (android/key.properties) — release builds are signed " +
        "with the DEBUG key and Google Play will reject them. Run " +
        "tool/create-upload-key.ps1 once."
    )
}

android {
    namespace = "com.example.mobile_app"
    compileSdk = 36
    ndkVersion = "27.0.12077973"

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
        isCoreLibraryDesugaringEnabled = true
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_11.toString()
    }

    defaultConfig {
        applicationId = constrixApplicationId
        minSdk = 23
        targetSdk = 36
        versionCode = flutter.versionCode
        versionName = flutter.versionName
        manifestPlaceholders["usesCleartextTraffic"] = "false"
    }

    val ciReleaseSigning = if (ciReleaseSigningAvailable) {
        signingConfigs.create("ciRelease") {
            storeFile = file(androidKeystorePath!!)
            storePassword = androidKeystorePassword
            keyAlias = androidKeyAlias
            keyPassword = androidKeyPassword
        }
    } else {
        null
    }

    buildTypes {
        debug {
            manifestPlaceholders["usesCleartextTraffic"] = "true"
        }
        release {
            signingConfig = ciReleaseSigning ?: signingConfigs.getByName("debug")
            manifestPlaceholders["usesCleartextTraffic"] = "false"
        }
    }
}

flutter {
    source = "../.."
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}
