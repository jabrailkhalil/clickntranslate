package dev.clickn.translate.llm

import android.os.Build
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class LocalLlmDeviceCapability @Inject constructor() {
    companion object {
        private const val MINIMUM_NATIVE_API = Build.VERSION_CODES.TIRAMISU

        internal fun supportsSdk(sdkInt: Int) = sdkInt >= MINIMUM_NATIVE_API
    }

    fun isSupported() = supportsSdk(Build.VERSION.SDK_INT)
}
