plugins { id("com.android.application") }

val ownerUrl = providers.gradleProperty("OWNER_URL").orElse("http://10.0.2.2:3000")

android {
    namespace = "ru.digitalhive.owner"
    compileSdk = 35

    defaultConfig {
        applicationId = "ru.digitalhive.owner"
        minSdk = 26
        targetSdk = 28
        versionCode = 1
        versionName = "1.0"
        buildConfigField("String", "START_URL", "\"${ownerUrl.get()}\"")
    }

    buildFeatures { buildConfig = true }
}
