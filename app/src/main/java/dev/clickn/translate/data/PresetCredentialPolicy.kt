// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.data

import kotlinx.serialization.Serializable

/** Local storage only. Deliberately not a member of Settings or TranslationPreset. */
@Serializable
internal data class PresetCredentialRecord(
    val ownerId: String,
    val groups: Map<String, PresetCredentialGroup>,
) {
    val hasCredentials: Boolean get() = groups.values.any { group -> group.values.values.any(String::isNotEmpty) }
    override fun toString(): String = "PresetCredentialRecord(<redacted>)"
}

@Serializable
internal data class PresetCredentialGroup(val binding: String, val values: Map<String, String>) {
    override fun toString(): String = "PresetCredentialGroup(<redacted>)"
}

internal object PresetCredentialPolicy {
    // Keep shared account credentials in one group even when both OCR and translation use them.
    private enum class Group(val fields: List<String>, val endpoint: (Settings) -> String = { "" }) {
        OPENAI(listOf("apiKey"), { it.baseUrl }),
        ANTHROPIC(listOf("anthropicApiKey"), { it.anthropicBaseUrl }),
        LIBRETRANSLATE(listOf("libreTranslateApiKey"), { it.libreTranslateBaseUrl }),
        DEEPL(listOf("deeplApiKey")),
        DEEPL_CUSTOM(listOf("deeplCustomToken"), { it.deeplBaseUrl }),
        NIUTRANS(listOf("niuTransApiKey", "niuTransAppId")),
        YOUDAO(listOf("youdaoAppKey", "youdaoAppSecret")),
        VOLC(listOf("volcAccessKeyId", "volcSecretAccessKey")),
        BAIDU_FANYI(listOf("baiduFanyiAppId", "baiduFanyiSecretKey")),
        TENCENT(listOf("tencentSecretId", "tencentSecretKey")),
        BAIDU_OCR(listOf("baiduOcrApiKey", "baiduOcrSecretKey")),
        PADDLE(listOf("paddleAiStudioToken")),
        TTS_HTTP(listOf("ttsHttpBearerToken"), { it.ttsHttpBaseUrl }),
        TTS_VOLC(listOf("ttsVolcengineApiKey"), { it.ttsVolcengineBaseUrl }),
        TTS_MINIMAX(listOf("ttsMiniMaxApiKey"), { it.ttsMiniMaxBaseUrl }),
        TTS_MIMO(listOf("ttsMimoApiKey"), { it.ttsMimoBaseUrl }),
    }

    val credentialFields: Set<String> = Group.entries.flatMapTo(linkedSetOf()) { it.fields }

    private fun selectedGroups(settings: Settings): Set<Group> = buildSet {
        when (settings.translatorEngine) {
            // Local LLM routing already uses the configured OpenAI endpoint as its compatibility fallback.
            TranslatorEngine.OPENAI, TranslatorEngine.LOCAL_SAKURA, TranslatorEngine.LOCAL_HY_MT2 -> add(Group.OPENAI)
            TranslatorEngine.ANTHROPIC -> add(Group.ANTHROPIC)
            TranslatorEngine.LIBRETRANSLATE -> add(Group.LIBRETRANSLATE)
            TranslatorEngine.DEEPL -> add(if (settings.deeplBaseUrl.isBlank()) Group.DEEPL else Group.DEEPL_CUSTOM)
            TranslatorEngine.NIUTRANS -> add(Group.NIUTRANS)
            TranslatorEngine.YOUDAO_PICTRANS -> add(Group.YOUDAO)
            TranslatorEngine.VOLC -> add(Group.VOLC)
            TranslatorEngine.BAIDU_FANYI -> add(Group.BAIDU_FANYI)
            TranslatorEngine.TENCENT -> add(Group.TENCENT)
            else -> Unit
        }
        when (settings.ocrEngine) {
            OcrEngineKind.BAIDU -> add(Group.BAIDU_OCR)
            OcrEngineKind.TENCENT -> add(Group.TENCENT)
            OcrEngineKind.YOUDAO -> add(Group.YOUDAO)
            OcrEngineKind.PADDLE_AI_STUDIO -> add(Group.PADDLE)
            else -> Unit
        }
        if (settings.ttsEnabled) when (settings.ttsProvider) {
            TtsProvider.GENERIC_HTTP -> add(Group.TTS_HTTP)
            TtsProvider.VOLCENGINE -> add(Group.TTS_VOLC)
            TtsProvider.MINIMAX -> add(Group.TTS_MINIMAX)
            TtsProvider.MIMO -> add(Group.TTS_MIMO)
            TtsProvider.SYSTEM -> Unit
        }
    }

    private fun Group.binding(settings: Settings): String = name + ":" + endpoint(settings).trim().trimEnd('/')

    private val readers: Map<String, (Settings) -> String> = mapOf(
        "libreTranslateApiKey" to Settings::libreTranslateApiKey,
        "apiKey" to Settings::apiKey,
        "anthropicApiKey" to Settings::anthropicApiKey,
        "deeplApiKey" to Settings::deeplApiKey,
        "deeplCustomToken" to Settings::deeplCustomToken,
        "niuTransApiKey" to Settings::niuTransApiKey,
        "niuTransAppId" to Settings::niuTransAppId,
        "youdaoAppKey" to Settings::youdaoAppKey,
        "youdaoAppSecret" to Settings::youdaoAppSecret,
        "volcAccessKeyId" to Settings::volcAccessKeyId,
        "volcSecretAccessKey" to Settings::volcSecretAccessKey,
        "baiduFanyiAppId" to Settings::baiduFanyiAppId,
        "baiduFanyiSecretKey" to Settings::baiduFanyiSecretKey,
        "tencentSecretId" to Settings::tencentSecretId,
        "tencentSecretKey" to Settings::tencentSecretKey,
        "baiduOcrApiKey" to Settings::baiduOcrApiKey,
        "baiduOcrSecretKey" to Settings::baiduOcrSecretKey,
        "paddleAiStudioToken" to Settings::paddleAiStudioToken,
        "ttsHttpBearerToken" to Settings::ttsHttpBearerToken,
        "ttsVolcengineApiKey" to Settings::ttsVolcengineApiKey,
        "ttsMiniMaxApiKey" to Settings::ttsMiniMaxApiKey,
        "ttsMimoApiKey" to Settings::ttsMimoApiKey,
    )

    fun capture(id: String, settings: Settings): PresetCredentialRecord {
        return PresetCredentialRecord(id, selectedGroups(settings).associate { group ->
            group.name to PresetCredentialGroup(group.binding(settings), group.fields.associateWith { readers.getValue(it)(settings) })
        })
    }

    fun matches(id: String, settings: Settings, record: PresetCredentialRecord?): Boolean {
        val groups = selectedGroups(settings)
        if (record == null) return groups.none { group -> group.fields.any { readers.getValue(it)(settings).isNotEmpty() } }
        if (record.ownerId != id || record.groups.size != groups.size) return false
        return groups.all { group ->
            val stored = record.groups[group.name] ?: return@all false
            stored.binding == group.binding(settings) && stored.values.size == group.fields.size &&
                group.fields.all { stored.values[it] == readers.getValue(it)(settings) }
        }
    }

    fun apply(id: String, settings: Settings, record: PresetCredentialRecord?): Settings {
        val values = readers.mapValuesTo(mutableMapOf()) { (_, read) -> read(settings) }
        for (group in selectedGroups(settings)) {
            val saved = record?.takeIf { it.ownerId == id }?.groups?.get(group.name)
                ?.takeIf { it.binding == group.binding(settings) }
            for (field in group.fields) values[field] = saved?.values?.get(field).orEmpty()
        }
        return settings.copy(
            libreTranslateApiKey = values.getValue("libreTranslateApiKey"),
            apiKey = values.getValue("apiKey"), anthropicApiKey = values.getValue("anthropicApiKey"),
            deeplApiKey = values.getValue("deeplApiKey"), deeplCustomToken = values.getValue("deeplCustomToken"),
            niuTransApiKey = values.getValue("niuTransApiKey"), niuTransAppId = values.getValue("niuTransAppId"),
            youdaoAppKey = values.getValue("youdaoAppKey"), youdaoAppSecret = values.getValue("youdaoAppSecret"),
            volcAccessKeyId = values.getValue("volcAccessKeyId"), volcSecretAccessKey = values.getValue("volcSecretAccessKey"),
            baiduFanyiAppId = values.getValue("baiduFanyiAppId"), baiduFanyiSecretKey = values.getValue("baiduFanyiSecretKey"),
            tencentSecretId = values.getValue("tencentSecretId"), tencentSecretKey = values.getValue("tencentSecretKey"),
            baiduOcrApiKey = values.getValue("baiduOcrApiKey"), baiduOcrSecretKey = values.getValue("baiduOcrSecretKey"),
            paddleAiStudioToken = values.getValue("paddleAiStudioToken"), ttsHttpBearerToken = values.getValue("ttsHttpBearerToken"),
            ttsVolcengineApiKey = values.getValue("ttsVolcengineApiKey"), ttsMiniMaxApiKey = values.getValue("ttsMiniMaxApiKey"),
            ttsMimoApiKey = values.getValue("ttsMimoApiKey"),
        )
    }
}
