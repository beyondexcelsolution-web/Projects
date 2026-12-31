plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "com.pramod.attendpro"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.pramod.attendpro"
        minSdk = 24
        targetSdk = 35
        versionCode = 13
        versionName = "3.0.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        vectorDrawables {
            useSupportLibrary = true
        }
    }

    flavorDimensions += "env"
    productFlavors {
        create("prod") {
            dimension = "env"
            resValue("string", "app_name", "AttendPro")
            buildConfigField("boolean", "IS_TEST_ENV", "false")
            buildConfigField("String", "COL_PREFIX", "\"\"")
            buildConfigField("String", "PWA_URL", "\"https://attendpro-portal.web.app\"")
        }
        create("sandbox") {
            dimension = "env"
            applicationIdSuffix = ".test"
            versionNameSuffix = "-TEST"
            resValue("string", "app_name", "AttendPro Test")
            buildConfigField("boolean", "IS_TEST_ENV", "true")
            buildConfigField("String", "COL_PREFIX", "\"test_\"")
            buildConfigField("String", "PWA_URL", "\"https://attendpro-portal.web.app/test/\"")
        }
    }

    signingConfigs {
        create("release") {
            val keystoreFile = file("attendpro-release.jks")
            if (keystoreFile.exists()) {
                storeFile = keystoreFile
                storePassword = "AttendPro2026!"
                keyAlias = "attendpro"
                keyPassword = "AttendPro2026!"
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            val keystoreFile = file("attendpro-release.jks")
            if (keystoreFile.exists()) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    lint {
        checkReleaseBuilds = false
        abortOnError = false
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.10.01")
    implementation(composeBom)

    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.activity:activity-compose:1.9.3")

    // Jetpack Compose UI + Material 3 + Extended Icons
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")

    // Coroutines
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.9.0")

    // Location Services (GPS without needing Google Maps API)
    implementation("com.google.android.gms:play-services-location:21.3.0")

    // Firebase Firestore for Cloud Sync (dynamically configurable via FirebaseOptions)
    implementation(platform("com.google.firebase:firebase-bom:33.5.1"))
    implementation("com.google.firebase:firebase-firestore-ktx")

    debugImplementation("androidx.compose.ui:ui-tooling")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}
