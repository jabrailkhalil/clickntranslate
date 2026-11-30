package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import org.junit.Assert.assertEquals
import org.junit.Test

class ProviderAccountDraftTest {
    @Test
    fun importedAccountValuesAreBoundToTheMatchingControl() {
        val source = Settings(
            deeplApiKey = "DeepLKey", deeplBaseUrl = "DeepLUrl", deeplCustomToken = "DeepLToken",
            niuTransApiKey = "NiuKey", niuTransAppId = "NiuApp", niuTransTermLibraryId = "NiuTerms",
            niuTransMemoryLibraryId = "NiuMemory", youdaoAppKey = "YoudaoKey", youdaoAppSecret = "YoudaoSecret",
            volcAccessKeyId = "VolcKey", volcSecretAccessKey = "VolcSecret", volcRegion = "VolcRegion",
            baiduFanyiAppId = "BaiduTranslatorId", baiduFanyiSecretKey = "BaiduTranslatorSecret",
            baiduOcrApiKey = "BaiduOcrKey", baiduOcrSecretKey = "BaiduOcrSecret",
            umiOcrBaseUrl = "UmiUrl", lunaOcrBaseUrl = "LunaUrl", paddleAiStudioToken = "PaddleToken",
            tencentSecretId = "TencentId", tencentSecretKey = "TencentKey", tencentRegion = "TencentRegion",
        )
        val draft = ProviderAccountDraft(source)
        for (field in ProviderSetting.entries) assertEquals(field.name, draft[field])
        draft[ProviderSetting.BaiduOcrSecret] = ""
        draft[ProviderSetting.YoudaoSecret] = "edited"
        assertEquals("BaiduTranslatorSecret", draft[ProviderSetting.BaiduTranslatorSecret])
        assertEquals("YoudaoKey", draft[ProviderSetting.YoudaoKey])
        draft.restore(source)
        for (field in ProviderSetting.entries) assertEquals(field.name, draft[field])
    }

    @Test
    fun credentialsRetainTheirVisibilityAndKeyboardPolicies() {
        assertEquals(setOf(ProviderSetting.UmiUrl, ProviderSetting.LunaUrl),
            ProviderSetting.entries.filter { it.address }.toSet())
        assertEquals(setOf(ProviderSetting.DeepLKey, ProviderSetting.DeepLToken, ProviderSetting.NiuKey,
            ProviderSetting.NiuApp, ProviderSetting.YoudaoKey, ProviderSetting.YoudaoSecret, ProviderSetting.VolcKey,
            ProviderSetting.VolcSecret, ProviderSetting.BaiduTranslatorSecret, ProviderSetting.BaiduOcrKey,
            ProviderSetting.BaiduOcrSecret, ProviderSetting.PaddleToken, ProviderSetting.TencentKey),
            ProviderSetting.entries.filter { it.secret }.toSet())
    }
}
