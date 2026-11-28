plugins {
    alias(libs.plugins.android.library)
    alias(libs.plugins.kotlin.android)
}

val llamaRoot = rootProject.file("third_party/llama.cpp")
val cpuOnlyDebug = providers.gradleProperty("archiveCpuDebug").map(String::toBooleanStrict).orElse(false)
val shaderToolchain = providers.gradleProperty("vulkanHostToolchain")
val nativeStaging = providers.gradleProperty("nativeBuildStagingDir")

android {
    namespace = "com.arm.aichat" // JNI names exported by the official Android binding.
    compileSdk = 35
    buildToolsVersion = "35.0.0"
    ndkVersion = providers.gradleProperty("archiveNdkVersion").get()

    defaultConfig {
        minSdk = 33
        aarMetadata.minCompileSdk = 35
        ndk.abiFilters.add("arm64-v8a")
        consumerProguardFiles("consumer-rules.pro")

        // Runtime backend discovery expects separate, CPU-feature-specific libraries.
        externalNativeBuild.cmake.arguments.apply {
            addAll(listOf(
                "-DCMAKE_BUILD_TYPE=Release",
                "-DCMAKE_MESSAGE_LOG_LEVEL=DEBUG",
                "-DCMAKE_VERBOSE_MAKEFILE=ON",
                "-DBUILD_SHARED_LIBS=ON",
                "-DLLAMA_BUILD_APP=OFF",
                "-DLLAMA_BUILD_COMMON=ON",
                "-DLLAMA_OPENSSL=OFF",
                "-DGGML_NATIVE=OFF",
                "-DGGML_BACKEND_DL=ON",
                "-DGGML_CPU_ALL_VARIANTS=ON",
                "-DGGML_LLAMAFILE=OFF",
            ))
            shaderToolchain.orNull?.let { path ->
                add("-DGGML_VULKAN_SHADERS_GEN_TOOLCHAIN=" + file(path).invariantSeparatorsPath)
            }
        }
    }

    buildTypes {
        named("debug") {
            externalNativeBuild.cmake.arguments.apply {
                add(if (cpuOnlyDebug.get()) "-DGGML_VULKAN=OFF" else "-DGGML_VULKAN=ON")
                add("-DCLICKTRANSLATE_NATIVE_LOGCAT=ON")
            }
        }
        named("release") {
            externalNativeBuild.cmake.arguments.addAll(listOf("-DGGML_VULKAN=ON", "-DCLICKTRANSLATE_NATIVE_LOGCAT=OFF"))
        }
    }

    sourceSets.named("main") {
        java.srcDir(llamaRoot.resolve("examples/llama.android/lib/src/main/java"))
    }
    externalNativeBuild.cmake {
        path = file("src/main/cpp/CMakeLists.txt")
        version = "3.22.1"
        nativeStaging.orNull?.let { buildStagingDirectory = file(it) }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    packaging {
        // On Snapdragon 8 Gen 3 the i8mm path produced invalid Qwen2 output.
        // The baseline and armv8.2_2 with DOTPROD/FP16 cover both older and newer ARM devices.
        jniLibs.excludes.addAll(listOf(
            "**/libggml-cpu-android_armv8.2_1.so",
            "**/libggml-cpu-android_armv8.6_1.so",
            "**/libggml-cpu-android_armv9.0_1.so",
            "**/libggml-cpu-android_armv9.2_1.so",
            "**/libggml-cpu-android_armv9.2_2.so",
        ))
        resources.excludes.add("/META-INF/{AL2.0,LGPL2.1}")
    }
}

kotlin.jvmToolchain(17)

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.datastore.preferences)
}
