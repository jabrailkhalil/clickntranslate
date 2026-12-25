package dev.clickn.translate.llm

import android.os.Build
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class LocalLlmDeviceCapability @Inject constructor() {
    companion object {
        private const val MINIMUM_NATIVE_API = Build.VERSION_CODES.TIRAMISU

        internal fun supportsSdk(sdkInt: Int) = sdkInt >= MINIMUM_NATIVE_API

        // The APK ships only arm64-v8a ggml kernels. An x86 native bridge can advertise
        // ARM as a secondary ABI and load the library, then SIGILL on the first decode.
        internal fun supportsNativeInference(
            sdkInt: Int = Build.VERSION.SDK_INT,
            abis: Array<out String> = Build.SUPPORTED_64_BIT_ABIS,
        ) = supportsSdk(sdkInt) && abis.firstOrNull() == "arm64-v8a"
    }

    fun isSupported() = supportsNativeInference()
}
