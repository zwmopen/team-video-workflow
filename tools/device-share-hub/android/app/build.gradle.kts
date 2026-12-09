plugins {
    id("com.android.application")
}

val excludeWebRtc = providers.gradleProperty("dshExcludeWebRtc").orNull.toBoolean()
val arm64Only = providers.gradleProperty("dshArm64Only").orNull.toBoolean()

android {
    namespace = "com.zwm.gallery"
    compileSdk = 36
    ndkVersion = "27.2.12479018"

    val excludeImageProc = (findProperty("dshExcludeImageProcessing") as String?)?.toBoolean() == true


    if (!excludeImageProc) {
        externalNativeBuild {
            cmake {
                path = file("../../../image-processing-core/adapters/android/CMakeLists.txt")
                version = "3.22.1"
            }
        }
    }

    defaultConfig {
        applicationId = "com.zwm.gallery"
        minSdk = 26
        targetSdk = 36
        versionCode = 289
        versionName = "0.9.21"
        buildConfigField("boolean", "DSH_EXCLUDE_IMAGE_PROCESSING", excludeImageProc.toString())
        buildConfigField("boolean", "DSH_EXCLUDE_WEBRTC", excludeWebRtc.toString())
        if (arm64Only) {
            ndk {
                abiFilters += listOf("arm64-v8a")
            }
        }
    }

    buildTypes {
        debug {
            signingConfig = signingConfigs.getByName("debug")
        }

        release {
            // CI replaces this intermediate signature with the v3 signing lineage.
            signingConfig = signingConfigs.getByName("debug")
            isDebuggable = false
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        buildConfig = true
    }

    lint {
        disable.add("PropertyEscape")
        abortOnError = false
    }
}

dependencies {
    implementation(project(":live-core"))
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    if (excludeWebRtc) {
        compileOnly("io.getstream:stream-webrtc-android:1.3.10")
    } else {
        implementation("io.getstream:stream-webrtc-android:1.3.10")
    }
    testImplementation("junit:junit:4.13.2")
    // Android's platform org.json methods are not executable in local JVM tests.
    testImplementation("org.json:json:20240303")
}
