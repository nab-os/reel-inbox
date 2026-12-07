plugins {
    id("com.android.application")
}

// Release builds are signed in CI from secrets (see .github/workflows/android.yml);
// local builds without them produce a debug-signed APK only.
val keystoreFile = System.getenv("KEYSTORE_FILE")

android {
    namespace = "io.github.nabos.reelinbox"
    compileSdk = 36

    defaultConfig {
        applicationId = "io.github.nabos.reelinbox"
        minSdk = 29
        targetSdk = 36
        // CI passes the tag (v1.2.3 -> 1.2.3) and a growing code (the run number).
        versionName = System.getenv("VERSION_NAME") ?: "0.0.0-dev"
        versionCode = (System.getenv("VERSION_CODE") ?: "1").toInt()
    }

    signingConfigs {
        if (keystoreFile != null) {
            create("release") {
                storeFile = file(keystoreFile)
                storePassword = System.getenv("KEYSTORE_PASSWORD")
                keyAlias = System.getenv("KEY_ALIAS")
                keyPassword = System.getenv("KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
            if (keystoreFile != null) signingConfig = signingConfigs.getByName("release")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
