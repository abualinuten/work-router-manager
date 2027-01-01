plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

android {
    namespace = "com.abualinuten.workrouter"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.abualinuten.workrouter"
        minSdk = 26
        targetSdk = 34
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        // رقم الإصدار الظاهر داخل التطبيق (VERSION في shop_app.py) + رقم البناء
        val appVer = Regex("VERSION = '([0-9.]+)'")
            .find(file("src/main/python/shop_app.py").readText())?.groupValues?.get(1) ?: "0"
        versionName = appVer + "." + (System.getenv("GITHUB_RUN_NUMBER") ?: "0")
        ndk {
            abiFilters += listOf("arm64-v8a")
        }
    }

    // مفتاح التوقيع لا يوجد في المستودع: يكتبه البناء من أسرار GitHub المخفية.
    val ks = file(System.getenv("SIGN_KEYSTORE") ?: "release.keystore")
    val ksPass = System.getenv("SIGN_PASSWORD")
    if (ks.exists() && !ksPass.isNullOrEmpty()) {
        signingConfigs {
            create("fixed") {
                storeFile = ks
                storeType = "PKCS12"
                storePassword = ksPass
                keyAlias = System.getenv("SIGN_ALIAS") ?: "wr"
                keyPassword = ksPass
            }
        }
        buildTypes {
            getByName("debug") { signingConfig = signingConfigs.getByName("fixed") }
            getByName("release") { signingConfig = signingConfigs.getByName("fixed") }
        }
    }

    buildTypes {
        getByName("release") { isMinifyEnabled = false }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation("androidx.core:core:1.13.1")
}

chaquopy {
    defaultConfig {
        version = "3.11"
        pip {
            install("tplinkrouterc6u")
            install("qrcode")
        }
    }
}
