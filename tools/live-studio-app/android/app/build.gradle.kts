plugins {
    id("com.android.application")
}

android {
    namespace = "com.zwm.livestudio"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.zwm.livestudio"
        minSdk = 26
        targetSdk = 36
        versionCode = 5
        versionName = "1.1.1"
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

    lint {
        abortOnError = true
        warningsAsErrors = false
        disable.add("MissingPermission")
    }
}

dependencies {
    implementation(project(":live-core"))
    testImplementation("junit:junit:4.13.2")
}
