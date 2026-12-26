package dev.clickn.translate.data

import kotlin.reflect.KProperty1
import kotlinx.serialization.Serializable

@Serializable
internal data class PresetCredentialRecord(val ownerId: String, val groups: Map<String, PresetCredentialGroup>) {
    val hasCredentials get() = groups.values.any { entry -> entry.values.values.any { it.isNotEmpty() } }
    override fun toString() = "PresetCredentialRecord(<redacted>)"
}

@Serializable
internal data class PresetCredentialGroup(val binding: String, val values: Map<String, String>) {
    override fun toString() = "PresetCredentialGroup(<redacted>)"
}

private typealias SecretField = KProperty1<Settings, String>

/** A preset only grants access to credentials belonging to its selected account and endpoint. */
internal object PresetCredentialPolicy {
    private enum class Account(val endpoint: SecretField?, vararg val secrets: SecretField) {
        OPENAI(Settings::baseUrl, Settings::apiKey),
        ANTHROPIC(Settings::anthropicBaseUrl, Settings::anthropicApiKey),
        LIBRETRANSLATE(Settings::libreTranslateBaseUrl, Settings::libreTranslateApiKey),
        DEEPL(null, Settings::deeplApiKey),
        DEEPL_CUSTOM(Settings::deeplBaseUrl, Settings::deeplCustomToken),
        NIUTRANS(null, Settings::niuTransApiKey, Settings::niuTransAppId),
        YOUDAO(null, Settings::youdaoAppKey, Settings::youdaoAppSecret),
        VOLC(null, Settings::volcAccessKeyId, Settings::volcSecretAccessKey),
        BAIDU_FANYI(null, Settings::baiduFanyiAppId, Settings::baiduFanyiSecretKey),
        TENCENT(null, Settings::tencentSecretId, Settings::tencentSecretKey),
        BAIDU_OCR(null, Settings::baiduOcrApiKey, Settings::baiduOcrSecretKey),
        PADDLE(null, Settings::paddleAiStudioToken),
        TTS_HTTP(Settings::ttsHttpBaseUrl, Settings::ttsHttpBearerToken),
        TTS_VOLC(Settings::ttsVolcengineBaseUrl, Settings::ttsVolcengineApiKey),
        TTS_MINIMAX(Settings::ttsMiniMaxBaseUrl, Settings::ttsMiniMaxApiKey),
        TTS_MIMO(Settings::ttsMimoBaseUrl, Settings::ttsMimoApiKey);

        fun identity(source: Settings) = "$name:${endpoint?.get(source).orEmpty().trim().trimEnd('/')}"
        fun save(source: Settings) = PresetCredentialGroup(identity(source), secrets.associate { it.name to it.get(source) })
    }

    val credentialFields: Set<String> = buildSet { for (account in Account.entries) account.secrets.mapTo(this) { it.name } }

    private val translationAccounts = mapOf(
        TranslatorEngine.OPENAI to Account.OPENAI,
        TranslatorEngine.ANTHROPIC to Account.ANTHROPIC,
        TranslatorEngine.LIBRETRANSLATE to Account.LIBRETRANSLATE,
        TranslatorEngine.NIUTRANS to Account.NIUTRANS,
        TranslatorEngine.YOUDAO_PICTRANS to Account.YOUDAO,
        TranslatorEngine.VOLC to Account.VOLC,
        TranslatorEngine.BAIDU_FANYI to Account.BAIDU_FANYI,
        TranslatorEngine.TENCENT to Account.TENCENT,
    )
    private val recognitionAccounts = mapOf(
        OcrEngineKind.BAIDU to Account.BAIDU_OCR, OcrEngineKind.TENCENT to Account.TENCENT,
        OcrEngineKind.YOUDAO to Account.YOUDAO, OcrEngineKind.PADDLE_AI_STUDIO to Account.PADDLE,
    )
    private val speechAccounts = mapOf(
        TtsProvider.GENERIC_HTTP to Account.TTS_HTTP, TtsProvider.VOLCENGINE to Account.TTS_VOLC,
        TtsProvider.MINIMAX to Account.TTS_MINIMAX, TtsProvider.MIMO to Account.TTS_MIMO,
    )

    private fun accounts(source: Settings, automatic: AutoOcrSettings? = null): Set<Account> = buildSet {
        if (source.translatorEngine == TranslatorEngine.DEEPL) {
            add(if (source.deeplBaseUrl.isBlank()) Account.DEEPL else Account.DEEPL_CUSTOM)
        } else translationAccounts[source.translatorEngine]?.let(::add)
        recognitionAccounts[source.ocrEngine]?.let(::add)
        if (source.ocrEngine == OcrEngineKind.ML_KIT_AUTO && source.translatorEngine != TranslatorEngine.YOUDAO_PICTRANS) {
            automatic?.routes?.values?.forEach { route -> recognitionAccounts[route.engine]?.let(::add) }
        }
        if (source.ttsEnabled) speechAccounts[source.ttsProvider]?.let(::add)
    }

    fun capture(id: String, settings: Settings, automatic: AutoOcrSettings? = null) =
        PresetCredentialRecord(id, accounts(settings, automatic).associate { it.name to it.save(settings) })

    fun matches(id: String, settings: Settings, record: PresetCredentialRecord?): Boolean {
        val selected = accounts(settings)
        if (record == null) return selected.all { account -> account.secrets.all { it.get(settings).isEmpty() } }
        // Older local profiles captured an OpenAI fallback. It must neither activate an
        // account nor make a local profile appear modified after an upgrade.
        val legacyOpenAi = settings.translatorEngine in setOf(TranslatorEngine.LOCAL_SAKURA, TranslatorEngine.LOCAL_HY_MT2) &&
            Account.OPENAI.name in record.groups
        val expectedGroups = if (legacyOpenAi) selected.size + 1 else selected.size
        if (id != record.ownerId || expectedGroups != record.groups.size) return false
        return selected.all { account ->
            val saved = record.groups[account.name] ?: return@all false
            account.identity(settings) == saved.binding && account.secrets.size == saved.values.size &&
                account.secrets.all { key -> saved.values[key.name] == key.get(settings) }
        }
    }

    fun apply(id: String, settings: Settings, record: PresetCredentialRecord?, automatic: AutoOcrSettings? = null): Settings {
        val selected = accounts(settings, automatic)
        if (selected.isEmpty()) return settings
        val groups = record?.takeIf { it.ownerId == id }?.groups.orEmpty()
        val replacements = buildMap<String, String> {
            for (account in selected) {
                val stored = groups[account.name]?.takeIf { it.binding == account.identity(settings) }
                for (secret in account.secrets) put(secret.name, stored?.values?.get(secret.name).orEmpty())
            }
        }
        fun restore(field: SecretField) = replacements[field.name] ?: field.get(settings)
        return settings.copy(
            apiKey = restore(Settings::apiKey),
            anthropicApiKey = restore(Settings::anthropicApiKey),
            libreTranslateApiKey = restore(Settings::libreTranslateApiKey),
            deeplApiKey = restore(Settings::deeplApiKey),
            deeplCustomToken = restore(Settings::deeplCustomToken),
            niuTransApiKey = restore(Settings::niuTransApiKey),
            niuTransAppId = restore(Settings::niuTransAppId),
            youdaoAppKey = restore(Settings::youdaoAppKey),
            youdaoAppSecret = restore(Settings::youdaoAppSecret),
            volcAccessKeyId = restore(Settings::volcAccessKeyId),
            volcSecretAccessKey = restore(Settings::volcSecretAccessKey),
            baiduFanyiAppId = restore(Settings::baiduFanyiAppId),
            baiduFanyiSecretKey = restore(Settings::baiduFanyiSecretKey),
            tencentSecretId = restore(Settings::tencentSecretId),
            tencentSecretKey = restore(Settings::tencentSecretKey),
            baiduOcrApiKey = restore(Settings::baiduOcrApiKey),
            baiduOcrSecretKey = restore(Settings::baiduOcrSecretKey),
            paddleAiStudioToken = restore(Settings::paddleAiStudioToken),
            ttsHttpBearerToken = restore(Settings::ttsHttpBearerToken),
            ttsVolcengineApiKey = restore(Settings::ttsVolcengineApiKey),
            ttsMiniMaxApiKey = restore(Settings::ttsMiniMaxApiKey),
            ttsMimoApiKey = restore(Settings::ttsMimoApiKey),
        )
    }
}
