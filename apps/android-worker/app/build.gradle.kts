plugins { id("com.android.application") }

val workerUrl = providers.gradleProperty("WORKER_URL").orElse("http://10.0.2.2:3002")

android {
    namespace = "ru.digitalhive.worker"
    compileSdk = 35

    defaultConfig {
        applicationId = "ru.digitalhive.worker"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
        buildConfigField("String", "START_URL", "\"${workerUrl.get()}\"")
    }

    buildFeatures { buildConfig = true }
}
