package dev.clickn.translate.ui

import dev.clickn.translate.data.AutoOcrRoute
import dev.clickn.translate.data.AutoOcrRoutingPolicy
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.ocr.lunaOcrEndpointUrlOrNull
import dev.clickn.translate.ocr.umiOcrEndpointUrlOrNull

internal fun ocrConnectionFields(engine: OcrEngineKind): List<ProviderSetting> = when (engine) {
    OcrEngineKind.BAIDU -> listOf(ProviderSetting.BaiduOcrKey, ProviderSetting.BaiduOcrSecret)
    OcrEngineKind.TENCENT -> listOf(ProviderSetting.TencentId, ProviderSetting.TencentKey, ProviderSetting.TencentRegion)
    OcrEngineKind.YOUDAO -> listOf(ProviderSetting.YoudaoKey, ProviderSetting.YoudaoSecret)
    OcrEngineKind.PADDLE_AI_STUDIO -> listOf(ProviderSetting.PaddleToken)
    OcrEngineKind.UMI_OCR -> listOf(ProviderSetting.UmiUrl)
    OcrEngineKind.LUNA_OCR -> listOf(ProviderSetting.LunaUrl)
    else -> emptyList()
}

/** Merge just this connection into the latest settings when the user confirms. */
internal class MobileOcrConnection(val engine: OcrEngineKind, initial: Settings) {
    val fields = ProviderAccountDraft(initial)
    fun applyTo(current: Settings): Settings = when (engine) {
        OcrEngineKind.BAIDU -> current.copy(baiduOcrApiKey = fields[ProviderSetting.BaiduOcrKey].trim(),
            baiduOcrSecretKey = fields[ProviderSetting.BaiduOcrSecret].trim())
        OcrEngineKind.TENCENT -> current.copy(tencentSecretId = fields[ProviderSetting.TencentId].trim(),
            tencentSecretKey = fields[ProviderSetting.TencentKey].trim(), tencentRegion = fields[ProviderSetting.TencentRegion].trim())
        OcrEngineKind.YOUDAO -> current.copy(youdaoAppKey = fields[ProviderSetting.YoudaoKey].trim(),
            youdaoAppSecret = fields[ProviderSetting.YoudaoSecret].trim())
        OcrEngineKind.PADDLE_AI_STUDIO -> current.copy(paddleAiStudioToken = fields[ProviderSetting.PaddleToken].trim())
        OcrEngineKind.UMI_OCR -> current.copy(umiOcrBaseUrl = fields[ProviderSetting.UmiUrl].trim())
        OcrEngineKind.LUNA_OCR -> current.copy(lunaOcrBaseUrl = fields[ProviderSetting.LunaUrl].trim())
        else -> current
    }.copy(ocrEngine = engine)

    fun ready(current: Settings): Boolean = when (engine) {
        OcrEngineKind.UMI_OCR -> umiOcrEndpointUrlOrNull(fields[ProviderSetting.UmiUrl].trim()) != null
        OcrEngineKind.LUNA_OCR -> lunaOcrEndpointUrlOrNull(fields[ProviderSetting.LunaUrl].trim()) != null
        else -> AutoOcrRoutingPolicy.configured(applyTo(current), AutoOcrRoute(engine))
    }
}
