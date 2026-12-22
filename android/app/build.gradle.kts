plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "io.github.dundaryusuf566maker.archguard"
    compileSdk = 37

    defaultConfig {
        applicationId = "io.github.dundaryusuf566maker.archguard"
        minSdk = 26
        targetSdk = 36
        // CI passes the run number so every signed build can be installed over the previous one.
        versionCode = System.getenv("ARCHGUARD_VERSION_CODE")?.toIntOrNull() ?: 1
        versionName = "0.14.0"
    }

    // Release signing (Tur 7): the key never enters the repository. CI decodes it from repository secrets into a
    // temporary file and passes these four variables; without them the release build stays unsigned.
    val keystore = System.getenv("ARCHGUARD_KEYSTORE")?.takeIf { it.isNotBlank() }?.let { file(it) }
    signingConfigs {
        if (keystore != null) {
            create("release") {
                storeFile = keystore
                storePassword = System.getenv("ARCHGUARD_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("ARCHGUARD_KEY_ALIAS")
                keyPassword = System.getenv("ARCHGUARD_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
            if (keystore != null) signingConfig = signingConfigs.getByName("release")
        }
    }

    testOptions {
        // Robolectric screenshot tests read the app's real resources (strings in English and Turkish, themes).
        unitTests.isIncludeAndroidResources = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
    }

    androidResources {
        // Per-app language setting (Android 13+): the list comes from values/ (English) and values-tr/.
        generateLocaleConfig = true
    }
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2025.09.01"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.core:core-ktx:1.15.0")
    debugImplementation("androidx.compose.ui:ui-tooling")

    testImplementation("junit:junit:4.13.2")
    // The Android platform ships org.json; local JVM tests need the real implementation.
    testImplementation("org.json:json:20240303")
    // Screenshot and walk-through tests on the JVM (Tur 7): Robolectric draws the real Compose screens.
    testImplementation("org.robolectric:robolectric:4.16")
    testImplementation("androidx.compose.ui:ui-test-junit4")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}

// A failed test shows its message and the assertion tree in the CI log, not only the line number.
tasks.withType<Test>().configureEach {
    testLogging {
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
    }
}

// Every resolved dependency is pinned in gradle.lockfile (Tur 7). Refresh after a version change with
//   ./gradlew testDebugUnitTest lintDebug assembleDebug assembleRelease --write-locks
dependencyLocking {
    lockAllConfigurations()
}
