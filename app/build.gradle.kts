// Modified for Click'n'Translate on October 3, 2026.
import com.android.build.api.artifact.ScopedArtifact
import com.android.build.api.variant.ScopedArtifacts
import java.util.jar.JarEntry
import java.util.jar.JarOutputStream

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
    alias(libs.plugins.hilt)
    alias(libs.plugins.ksp)
}

hilt {
    enableAggregatingTask = true
}

val localLlmGenerationThreads = providers
    .gradleProperty("localLlmGenerationThreads")
    .orElse("6")
    .get()
    .toInt()
require(localLlmGenerationThreads == 4 || localLlmGenerationThreads == 6) {
    "localLlmGenerationThreads must be 4 or 6 for the controlled TG/PP A/B test"
}

val localLlmBatchSize = providers
    .gradleProperty("localLlmBatchSize")
    .orElse("4")
    .get()
    .toInt()
require(localLlmBatchSize in setOf(1, 2, 4, 8)) {
    "localLlmBatchSize must be one of 1, 2, 4, or 8"
}

val mangaOcrBatchSize = providers
    .gradleProperty("mangaOcrBatchSize")
    .orElse("4")
    .get()
    .toInt()
require(mangaOcrBatchSize in setOf(1, 2, 4)) {
    "mangaOcrBatchSize must be one of 1, 2, or 4"
}

val mobileReleaseApiUrl = providers.gradleProperty("mobileReleaseApiUrl")
    .orElse("https://api.github.com/repos/jabrailkhalil/clickntranslate/releases/latest").get()
    .replace("\\", "\\\\").replace("\"", "\\\"")

android {
    namespace = "dev.clickn.translate"
    compileSdk = 35
    buildToolsVersion = "35.0.0"
    ndkVersion = providers.gradleProperty("archiveNdkVersion").get()

    defaultConfig {
        applicationId = "dev.clickn.translate"
        manifestPlaceholders["launcherLabel"] = "Clickn"
        minSdk = 26
        targetSdk = 35
        versionCode = 47
        versionName = "1.8.4"
        buildConfigField("String", "MOBILE_RELEASE_API_URL", "\"$mobileReleaseApiUrl\"")

        // Controlled local-LLM A/B switch. PP remains device-policy selected (6 on the
        // target 8-core phone); TG can be rebuilt as 4 or 6 without source changes.
        buildConfigField("int", "LOCAL_LLM_GENERATION_THREADS", localLlmGenerationThreads.toString())
        // Independent llama.cpp sequences decoded together. B1 remains the serial baseline.
        buildConfigField("int", "LOCAL_LLM_BATCH_SIZE", localLlmBatchSize.toString())
        // Controlled Manga OCR ONNX batch A/B switch; batch=1 preserves the serial baseline.
        buildConfigField("int", "MANGA_OCR_BATCH_SIZE", mangaOcrBatchSize.toString())

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        vectorDrawables.useSupportLibrary = true

        // 主流 64 位 ARM 设备：arm64-v8a。不支持 32 位 / x86 来瘦 APK 体积。
        ndk {
            abiFilters += listOf("arm64-v8a")
        }
    }

    // Release 签名：CI 通过环境变量注入 keystore；本地不配置时跳过，assembleRelease 会用未签名输出。
    // Optional signing environment variables for manually requested builds:
    //   RELEASE_KEYSTORE_PATH / RELEASE_KEYSTORE_PASSWORD / RELEASE_KEY_ALIAS / RELEASE_KEY_PASSWORD
    val releaseKeystorePath: String? = System.getenv("RELEASE_KEYSTORE_PATH")
    val hasReleaseSigning = !releaseKeystorePath.isNullOrBlank() && file(releaseKeystorePath).exists()

    signingConfigs {
        providers.environmentVariable("CLICKN_ACCEPTANCE_DEBUG_KEYSTORE").orNull?.let { path ->
            getByName("debug").storeFile = file(path)
        }
        if (hasReleaseSigning) {
            create("release") {
                storeFile = file(releaseKeystorePath!!)
                storePassword = System.getenv("RELEASE_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("RELEASE_KEY_ALIAS")
                keyPassword = System.getenv("RELEASE_KEY_PASSWORD")
            }
        }
    }

    testBuildType = providers.gradleProperty("androidTestBuildType").orElse("debug").get().also {
        require(it in setOf("debug", "validation")) { "androidTestBuildType must be debug or validation" }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            if (hasReleaseSigning) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
        debug {
            applicationIdSuffix = if (providers.gradleProperty("previewBuild").isPresent) ".preview" else ".debug"
            manifestPlaceholders["launcherLabel"] = "Clickn"
            isDebuggable = true
        }
        // Exercise the minified release code on-device without using a production key.
        create("validation") {
            initWith(getByName("release"))
            applicationIdSuffix = ".validation"
            versionNameSuffix = "-validation"
            manifestPlaceholders["launcherLabel"] = "Clickn QA"
            signingConfig = signingConfigs.getByName("debug")
            matchingFallbacks += listOf("release")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
        freeCompilerArgs += listOf(
            "-opt-in=kotlinx.serialization.ExperimentalSerializationApi",
            "-opt-in=kotlinx.coroutines.ExperimentalCoroutinesApi",
            "-opt-in=androidx.compose.material3.ExperimentalMaterial3Api",
            "-opt-in=androidx.compose.foundation.layout.ExperimentalLayoutApi"
        )
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    packaging {
        resources {
            excludes += "/META-INF/AL2.0"
        }
        // 必须开启：:llama-android 引入的 llama.cpp 用 GGML_BACKEND_DL=ON 模式，启动时
        // ggml_backend_load_all_from_path() 用 readdir 扫 nativeLibraryDir 找
        // libggml-cpu-android_*.so 系列 dlopen。AGP 5.0+ 默认 useLegacyPackaging=false 不把
        // native libs 解压到 /data/app/.../lib/arm64/（留在 APK 内），导致 readdir 拿到空目录
        // → "no backends are loaded" → loadModel 必败。
        // 腾讯官方 Hy-MT demo APK manifest 里 extractNativeLibs=true 同此目的。
        jniLibs {
            useLegacyPackaging = true
        }
    }
}

dependencies {
    // AndroidX core
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.appcompat)
    implementation(libs.google.material)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.service)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.work.runtime.ktx)

    // Compose
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.material.icons.extended)
    debugImplementation(libs.androidx.compose.ui.tooling)

    // Hilt
    implementation(libs.hilt.android)
    ksp(libs.hilt.compiler)
    implementation(libs.hilt.navigation.compose)
    implementation(libs.hilt.work)
    ksp(libs.hilt.work.compiler)

    // Network / Serialization
    implementation(libs.retrofit)
    implementation(libs.retrofit.kotlinx.serialization)
    implementation(libs.okhttp)
    implementation(libs.okhttp.logging)
    implementation(libs.kotlinx.serialization.json)

    // ML Kit (latin + 日 + 中 + 韩，四种端侧识别器；AUTO 模式按文字类型挑选)
    implementation(libs.mlkit.text.recognition)
    implementation(libs.mlkit.text.recognition.japanese)
    implementation(libs.mlkit.text.recognition.chinese)
    implementation(libs.mlkit.text.recognition.korean)
    implementation(libs.mlkit.translate)
    // Explicit Arabic + English on-device OCR; models are downloaded separately by the user.
    implementation("cz.adaptech.tesseract4android:tesseract4android:4.9.0")
    implementation("com.google.mlkit:language-id:17.0.6")

    // DataStore / Room
    implementation(libs.androidx.datastore.preferences)
    implementation(libs.androidx.room.runtime)
    implementation(libs.androidx.room.ktx)
    ksp(libs.androidx.room.compiler)
    implementation(libs.androidx.exifinterface)

    // 物理动画：悬浮球松手吸边用 SpringAnimation
    implementation(libs.androidx.dynamicanimation)

    // Coroutines
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.kotlinx.coroutines.play.services)

    // Logging
    implementation(libs.timber)

    // Shizuku
    implementation(libs.shizuku.api)
    implementation(libs.shizuku.provider)

    // ONNX Runtime (PaddleOCR PP-OCRv4)
    implementation(libs.onnxruntime.android)

    // 端侧 LLM 翻译（llama.cpp + GGUF）。运行时仅在 Build.VERSION.SDK_INT >= 33 启用，
    // 详见 :llama-android 模块说明与 LlamaEngineHolder。
    implementation(project(":llama-android"))

    // Test
    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    androidTestImplementation(libs.androidx.junit)
    androidTestImplementation(libs.androidx.espresso.core)
    // Test APKs inherit the app's dependency versions. AndroidX Test's ViewCapture
    // requires SuspendToFutureAdapter from 1.2, including in the minified QA build.
    constraints {
        add("debugImplementation", "androidx.concurrent:concurrent-futures-ktx:1.2.0")
        add("validationImplementation", "androidx.concurrent:concurrent-futures-ktx:1.2.0")
    }
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    androidTestImplementation("com.squareup.okhttp3:mockwebserver:${libs.versions.okhttp.get()}")
}

// AndroidTest runs in a separate APK. R8 sees no callers for e.g. AndroidX
// Trace and can delete those APIs before the instrumentation runner starts.
// Trace only actual cross-APK references and only for -PandroidTestBuildType=validation.
abstract class ValidationTestApi @Inject constructor(private val commands: ExecOperations) : DefaultTask() {
    @get:Classpath abstract val appJars: ListProperty<RegularFile>
    @get:Classpath abstract val appDirs: ListProperty<Directory>
    @get:Classpath abstract val testJars: ListProperty<RegularFile>
    @get:Classpath abstract val testDirs: ListProperty<Directory>
    @get:Classpath abstract val platform: ListProperty<RegularFile>
    @get:Classpath abstract val d8: RegularFileProperty
    @get:OutputFile abstract val rules: RegularFileProperty

    @TaskAction fun trace() {
        // The runner also calls optional JUnit 3 and private framework APIs absent from
        // android.jar. Report them while tracing. The two R8 builds remain strict.
        val options = mutableListOf(
            // External test calls cannot follow mapping entries R8 treats as synthesized
            // (including Kotlin enum getEntries). Keep the traced API names stable.
            "--keep-rules", "--output", rules.get().asFile.path,
            "--map-diagnostics:MissingDefinitionsDiagnostic", "error", "warning",
        )
        fun input(kind: String, path: File) { options.add(kind); options.add(path.path) }
        fun classes(kind: String, jars: ListProperty<RegularFile>, dirs: ListProperty<Directory>) {
            jars.get().forEach { input(kind, it.asFile) }
            // TraceReferences accepts archives, not loose class directories.
            dirs.get().filter { it.asFile.isDirectory }.forEachIndexed { index, dir ->
                val jar = temporaryDir.resolve("$kind-$index.jar")
                JarOutputStream(jar.outputStream().buffered()).use { out ->
                    dir.asFile.walkTopDown().filter { it.isFile && it.extension == "class" }.forEach { file ->
                        out.putNextEntry(JarEntry(file.relativeTo(dir.asFile).invariantSeparatorsPath))
                        file.inputStream().use { it.copyTo(out) }
                        out.closeEntry()
                    }
                }
                input(kind, jar)
            }
        }
        platform.get().forEach { input("--lib", it.asFile) }
        classes("--target", appJars, appDirs)
        classes("--source", testJars, testDirs)
        val arguments = temporaryDir.resolve("trace-options.txt")
        arguments.writeText(options.joinToString("\n"))
        commands.javaexec {
            classpath(d8)
            mainClass.set("com.android.tools.r8.tracereferences.TraceReferences")
            args("@$arguments")
        }
        // Test clocks inherit getKey() as a default method. There is no direct call
        // from the test APK for TraceReferences to find, and in some app variants
        // the only implementation of InfiniteAnimationPolicy lives in that APK.
        rules.get().asFile.appendText("""

            -keepclassmembers interface androidx.compose.ui.platform.InfiniteAnimationPolicy { public *** getKey(); }
            -keepclassmembers interface androidx.compose.runtime.MonotonicFrameClock { public *** getKey(); }

        """.trimIndent())
    }
}

androidComponents.onVariants(androidComponents.selector().withBuildType("validation")) { variant ->
    val test = variant.androidTest ?: return@onVariants
    val buildTools = android.buildToolsVersion
    val d8Jar = androidComponents.sdkComponents.sdkDirectory.map {
        it.file("build-tools/$buildTools/lib/d8.jar")
    }
    val task = tasks.register<ValidationTestApi>("traceValidationTestApi") {
        d8.set(d8Jar)
        platform.set(androidComponents.sdkComponents.bootClasspath)
        rules.set(layout.buildDirectory.file("intermediates/validationTestApi/keep.pro"))
    }
    variant.artifacts.forScope(ScopedArtifacts.Scope.ALL).use(task)
        .toGet(ScopedArtifact.CLASSES, ValidationTestApi::appJars, ValidationTestApi::appDirs)
    test.artifacts.forScope(ScopedArtifacts.Scope.ALL).use(task)
        .toGet(ScopedArtifact.CLASSES, ValidationTestApi::testJars, ValidationTestApi::testDirs)
    variant.proguardFiles.add(task.flatMap { it.rules })
}

abstract class ScreenshotJavaAgent : CommandLineArgumentProvider {
    @get:Classpath
    abstract val agentClasspath: ConfigurableFileCollection

    override fun asArguments() = listOf("-javaagent:${agentClasspath.singleFile.absolutePath}")
}

// Contract tests also read these files directly. A resource-only edit can leave
// the JVM classpath unchanged and otherwise reuse a stale test result.
val contractFiles = fileTree(rootDir) {
    include(
        "app/build.gradle.kts",
        "app/src/main/AndroidManifest.xml",
        "app/src/main/java/**/*.kt",
        "app/src/main/res/**/*.xml",
        "llama-android/build.gradle.kts",
        "llama-android/src/main/cpp/**",
        "third_party/llama.cpp/examples/llama.android/lib/src/main/cpp/ai_chat.cpp",
    )
}
tasks.withType<org.gradle.api.tasks.testing.Test>().configureEach {
    inputs.files(contractFiles).withPropertyName("contractFiles").withPathSensitivity(PathSensitivity.RELATIVE)
}

// Optional native Compose rendering; no screenshot tooling ships inside the APK.
if (providers.gradleProperty("uiSnapshots").isPresent) {
    apply(plugin = "app.cash.paparazzi")
    android.sourceSets.getByName("test").java.srcDir("src/uiSnapshot/java")
    val snapshotAgent = configurations.create("snapshotAgent") { isTransitive = false }
    dependencies.add(snapshotAgent.name, "net.bytebuddy:byte-buddy-agent:1.15.10")
    val agentArguments = objects.newInstance<ScreenshotJavaAgent>()
    agentArguments.agentClasspath.from(snapshotAgent)
    tasks.withType<org.gradle.api.tasks.testing.Test>().configureEach {
        jvmArgumentProviders.add(agentArguments)
    }
}

// Android runtime tests are opt-in and never become APK dependencies.
if (providers.gradleProperty("runtimeUiTests").isPresent) {
    android.testOptions.unitTests.isIncludeAndroidResources = true
    android.sourceSets.getByName("test").java.srcDir("src/runtimeTest/java")
    dependencies.add("testImplementation", "org.robolectric:robolectric:4.16.1")
    dependencies.add("testImplementation", dependencies.platform(libs.androidx.compose.bom))
    dependencies.add("testImplementation", "androidx.compose.ui:ui-test-junit4")
    dependencies.add("debugImplementation", "androidx.compose.ui:ui-test-manifest")
    tasks.withType<org.gradle.api.tasks.testing.Test>().configureEach { maxHeapSize = "3g" }
} else {
    tasks.withType<org.gradle.api.tasks.testing.Test>().configureEach { exclude("**/*RuntimeTest*") }
}
