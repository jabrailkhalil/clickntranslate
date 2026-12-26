// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.llm

import android.os.Build
import org.junit.Assert.assertEquals
import org.junit.Test

class LocalLlmDeviceCapabilityTest {
    @Test
    fun nativeInferenceRequiresThePackagedAbiAsThePrimary64BitArchitecture() {
        fun supported(sdk: Int, vararg abis: String) = LocalLlmDeviceCapability.supportsNativeInference(sdk, abis)
        assertEquals(true, supported(33, "arm64-v8a"))
        assertEquals(true, supported(36, "arm64-v8a", "x86_64"))
        assertEquals(false, supported(32, "arm64-v8a"))
        assertEquals(false, supported(35, "x86_64", "arm64-v8a"))
        assertEquals(false, supported(36, "x86_64"))
        assertEquals(false, supported(33))
    }

    @Test
    fun sdkSupportBoundary_isTableDriven() {
        data class Case(val sdk: Int, val supported: Boolean)
        val cases = listOf(
            Case(Build.VERSION_CODES.O, false),
            Case(Build.VERSION_CODES.S_V2, false),
            Case(Build.VERSION_CODES.TIRAMISU - 1, false),
            Case(Build.VERSION_CODES.TIRAMISU, true),
            Case(Build.VERSION_CODES.VANILLA_ICE_CREAM, true),
        )

        cases.forEach { case ->
            assertEquals(
                "sdk=${case.sdk}",
                case.supported,
                LocalLlmDeviceCapability.supportsSdk(case.sdk),
            )
        }
    }
}
