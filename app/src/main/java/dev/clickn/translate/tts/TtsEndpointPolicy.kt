package dev.clickn.translate.tts

import dev.clickn.translate.data.MimoTtsModel
import dev.clickn.translate.data.MiniMaxTtsModel
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TtsProvider
import dev.clickn.translate.data.VolcengineTtsResource
import java.io.ByteArrayOutputStream
import java.util.Base64
import kotlinx.serialization.json.*
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

internal const val MINIMAX_CN_LOW_LATENCY_BASE_URL = "https://api-bj.minimaxi.com"
internal const val MINIMAX_GLOBAL_BASE_URL = "https://api.minimax.io"
internal const val MINIMAX_GLOBAL_LOW_LATENCY_BASE_URL = "https://api-uw.minimax.io"
internal const val MIMO_TOKEN_PLAN_CN_BASE_URL = "https://token-plan-cn.xiaomimimo.com/v1"
internal const val MIMO_TOKEN_PLAN_SGP_BASE_URL = "https://token-plan-sgp.xiaomimimo.com/v1"
internal const val MIMO_TOKEN_PLAN_EU_BASE_URL = "https://token-plan-ams.xiaomimimo.com/v1"
internal const val MIMO_BUILTIN_VOICE_REFERENCE_1 = "builtin:mimo_voice_reference_1"
internal const val MIMO_BUILTIN_VOICE_REFERENCE_2 = "builtin:mimo_voice_reference_2"
internal const val MIMO_VOICE_SAMPLE_MAX_BASE64_BYTES = 10 * 1024 * 1024
private const val MAX_DECODED_AUDIO = 20 * 1024 * 1024

internal data class TtsAudioPayload(val bytes: ByteArray, val mimeType: String?) {
    override fun toString() = "TtsAudioPayload(size=${bytes.size}, mimeType=$mimeType)"
}

private fun speechEndpoint(raw: String, suffix: String): String? {
    val url = raw.trim().toHttpUrlOrNull() ?: return null
    val root = url.encodedPath.trimEnd('/')
    val remaining = when {
        root.endsWith(suffix, true) -> ""
        suffix.startsWith("/v1/") && root.endsWith("/v1", true) -> suffix.removePrefix("/v1")
        else -> suffix
    }
    return url.newBuilder().encodedPath(root + remaining).build().toString()
}

internal fun ttsEndpointUrlOrNull(raw: String) = speechEndpoint(raw, "/api/tts")
internal fun miniMaxTtsEndpointUrlOrNull(raw: String) = speechEndpoint(raw, "/v1/t2a_v2")
internal fun mimoTtsEndpointUrlOrNull(raw: String) = speechEndpoint(raw, "/v1/chat/completions")
internal fun volcengineTtsEndpointUrlOrNull(raw: String) = speechEndpoint(raw, "/api/v3/tts/unidirectional")
internal fun ttsApiHttpHostOrNull(raw: String): String? = raw.trim().toHttpUrlOrNull()?.takeIf { it.scheme == "http" }?.host
internal fun ttsHttpHostOrNull(raw: String): String? = ttsApiHttpHostOrNull(raw)
private val tokenPlans = setOf(MIMO_TOKEN_PLAN_CN_BASE_URL, MIMO_TOKEN_PLAN_SGP_BASE_URL, MIMO_TOKEN_PLAN_EU_BASE_URL)
internal fun isMimoTokenPlanBaseUrl(raw: String) = raw.trim().trimEnd('/').lowercase() in tokenPlans
internal fun isMimoBuiltinVoiceReference(raw: String) = raw == MIMO_BUILTIN_VOICE_REFERENCE_1 || raw == MIMO_BUILTIN_VOICE_REFERENCE_2

internal fun normalizedTtsTextOrNull(raw: String, maxChars: Int = 800): String? {
    val limit = maxChars.coerceAtLeast(1)
    val out = StringBuilder(minOf(limit, raw.length, 256))
    for (line in raw.lineSequence()) {
        val content = line.trim()
        if (content.isEmpty()) continue
        if (out.isEmpty() && content.startsWith("[!]")) return null
        if (out.isNotEmpty()) out.append('\n')
        val count = minOf(content.length, limit - out.length)
        for (i in 0 until count) out.append(if (content[i] == '\u00a0') ' ' else content[i])
        if (out.length == limit) {
            if (count < content.length && out.last().isHighSurrogate() && content[count].isLowSurrogate()) out.setLength(out.length - 1)
            break
        }
    }
    return out.toString().takeIf { it.isNotEmpty() }
}

private fun Float.within(min: Float, max: Float) = if (isFinite()) coerceIn(min, max) else 1f
internal fun ttsSpeechRate(value: Float) = value.within(.25f, 4f)
internal fun ttsPitch(value: Float) = value.within(.25f, 4f)
internal fun miniMaxSpeechRate(value: Float) = value.within(.5f, 2f)
internal fun miniMaxPitch(value: Int) = value.coerceIn(-12, 12)

internal fun spokenTtsLanguageTag(raw: String) = raw.trim().replace('_', '-').let {
    if (it.isEmpty() || it.equals("auto", true)) "auto" else it
}

internal fun resolvedSpokenTtsLanguageTag(text: String, configured: String): String {
    val requested = spokenTtsLanguageTag(configured)
    if (requested != "auto") return requested
    var han = false
    var latin = false
    var index = 0
    while (index < text.length) {
        val cp = text.codePointAt(index)
        index += Character.charCount(cp)
        when (Character.UnicodeScript.of(cp)) {
            Character.UnicodeScript.KATAKANA, Character.UnicodeScript.HIRAGANA -> return "ja"
            Character.UnicodeScript.HANGUL -> return "ko"
            Character.UnicodeScript.ARABIC -> return "ar"
            Character.UnicodeScript.CYRILLIC -> return "ru"
            Character.UnicodeScript.HEBREW -> return "he"
            Character.UnicodeScript.DEVANAGARI -> return "hi"
            Character.UnicodeScript.THAI -> return "th"
            Character.UnicodeScript.GREEK -> return "el"
            Character.UnicodeScript.HAN -> han = true
            Character.UnicodeScript.LATIN -> if (Character.isLetter(cp)) latin = true
            else -> if (cp in 0x3040..0x30ff) return "ja"
        }
    }
    return if (han) "zh-CN" else if (latin) "en" else "auto"
}

internal fun ttsTestLanguageTag(text: String, fallback: String) = resolvedSpokenTtsLanguageTag(text, "auto").let {
    if (it == "auto") spokenTtsLanguageTag(fallback) else it
}
internal fun settingsForTtsTest(text: String, settings: Settings) =
    settings.copy(ttsEnabled = true, targetLang = ttsTestLanguageTag(text, settings.targetLang))
internal fun shouldResetTtsTestFeedback(current: TtsProvider, next: TtsProvider) = current != next
internal fun ttsTestMayIncurCharges(provider: TtsProvider) = provider != TtsProvider.SYSTEM

internal enum class TtsProviderGroup { ON_DEVICE, LOCAL, ONLINE }
internal fun ttsProviderGroup(provider: TtsProvider) = when (provider) {
    TtsProvider.SYSTEM -> TtsProviderGroup.ON_DEVICE
    TtsProvider.GENERIC_HTTP -> TtsProviderGroup.LOCAL
    else -> TtsProviderGroup.ONLINE
}

private val boosts = mapOf(
    "af" to "Afrikaans", "ar" to "Arabic", "bg" to "Bulgarian", "ca" to "Catalan", "cs" to "Czech",
    "da" to "Danish", "de" to "German", "el" to "Greek", "en" to "English", "es" to "Spanish", "fa" to "Persian",
    "fi" to "Finnish", "fil" to "Filipino", "fr" to "French", "he" to "Hebrew", "hi" to "Hindi", "hr" to "Croatian",
    "hu" to "Hungarian", "id" to "Indonesian", "it" to "Italian", "ja" to "Japanese", "ko" to "Korean", "ms" to "Malay",
    "nb" to "Norwegian", "nl" to "Dutch", "nn" to "Nynorsk", "pl" to "Polish", "pt" to "Portuguese", "ro" to "Romanian",
    "ru" to "Russian", "sk" to "Slovak", "sl" to "Slovenian", "sv" to "Swedish", "ta" to "Tamil", "th" to "Thai",
    "tl" to "Filipino", "tr" to "Turkish", "uk" to "Ukrainian", "vi" to "Vietnamese", "yue" to "Chinese,Yue", "zh" to "Chinese",
)
private val modernBoosts = setOf("Persian", "Filipino", "Tamil")
internal fun miniMaxLanguageBoost(raw: String, model: MiniMaxTtsModel? = null): String {
    val boost = boosts[spokenTtsLanguageTag(raw).substringBefore('-').lowercase()] ?: return "auto"
    val revision = model?.apiId.orEmpty()
    return if (boost in modernBoosts && (revision.startsWith("speech-01") || revision.startsWith("speech-02"))) "auto" else boost
}

private val volcLanguages = setOf("en", "ja", "id", "ko", "it", "de", "fr", "th", "vi", "ru", "ms", "ar", "pl", "tr", "sv")
internal fun volcengineExplicitLanguage(raw: String): String? {
    val tag = spokenTtsLanguageTag(raw).lowercase()
    return when (val main = tag.substringBefore('-')) {
        "zh", "yue" -> "zh-cn"
        "es" -> "es-mx"
        "pt" -> if (tag == "pt-br") tag else main
        "tl", "fil" -> "fil"
        else -> main.takeIf(volcLanguages::contains)
    }
}

internal fun ttsHttpProfile(provider: TtsProvider) = when (provider) {
    TtsProvider.VOLCENGINE -> "volcengine"
    TtsProvider.MINIMAX -> "minimax"
    TtsProvider.MIMO -> "mimo"
    else -> "generic"
}

private fun JsonObjectBuilder.optional(key: String, value: String) {
    value.trim().takeIf(String::isNotEmpty)?.let { put(key, it) }
}
internal fun buildTtsHttpPayload(text: String, settings: Settings): String = with(settings) {
    buildJsonObject {
        put("profile", ttsHttpProfile(ttsProvider))
        put("text", normalizedTtsTextOrNull(text).orEmpty())
        put("language", spokenTtsLanguageTag(targetLang))
        put("sourceLang", sourceLang)
        put("targetLang", targetLang)
        put("format", "mp3")
        put("pitch", ttsPitch(ttsPitch))
        put("speed", ttsSpeechRate(ttsSpeed))
        optional("emotion", ttsEmotion)
        optional("voice", ttsVoice)
    }.toString()
}

internal fun buildVolcengineTtsPayload(text: String, settings: Settings): String = with(settings) {
    val extras = buildJsonObject {
        volcengineExplicitLanguage(targetLang)?.let { put("explicit_language", it) }
        val pitch = ttsVolcenginePitch.coerceIn(-12, 12)
        if (pitch != 0) putJsonObject("post_process") { put("pitch", pitch) }
    }
    buildJsonObject {
        putJsonObject("req_params") {
            put("speaker", ttsVolcengineSpeaker.trim().ifEmpty { "zh_female_vv_uranus_bigtts" })
            put("text", normalizedTtsTextOrNull(text).orEmpty())
            putJsonObject("audio_params") { put("sample_rate", 24000); put("format", "mp3") }
            if (ttsVolcengineResource == VolcengineTtsResource.VOICE_CLONE_2_0) {
                put("model", ttsVolcengineModel.trim().ifEmpty { "seed-tts-2.0-standard" })
                if (ttsVolcengineToneFidelity) put("tone_fidelity", true)
            } else if (ttsVolcengineContext.isNotBlank()) putJsonArray("context_texts") { add(ttsVolcengineContext.trim()) }
            if (extras.isNotEmpty()) put("additions", extras.toString())
        }
    }.toString()
}

internal fun volcengineTtsHeaders(apiKey: String, resource: VolcengineTtsResource, requestId: String): Map<String, String> {
    val key = apiKey.trim()
    check(key.isNotEmpty()) { "Volcengine API Key is required" }
    return mapOf("X-Api-Request-Id" to requestId, "X-Api-Resource-Id" to resource.apiId, "X-Api-Key" to key,
        "X-Control-Require-Usage-Tokens-Return" to "*")
}

internal fun buildMiniMaxTtsPayload(text: String, settings: Settings) = with(settings) {
    buildJsonObject {
        put("model", ttsMiniMaxModel.apiId)
        put("text", normalizedTtsTextOrNull(text).orEmpty())
        put("stream", false)
        put("subtitle_enable", false)
        put("language_boost", miniMaxLanguageBoost(targetLang, ttsMiniMaxModel))
        putJsonObject("audio_setting") {
            put("channel", 1)
            put("format", "mp3")
            put("sample_rate", 32000)
            put("bitrate", 128000)
        }
        putJsonObject("voice_setting") {
            put("voice_id", ttsMiniMaxVoice.trim().ifEmpty { "male-qn-qingse" })
            put("vol", 1.0f)
            put("pitch", miniMaxPitch(ttsMiniMaxPitch))
            put("speed", miniMaxSpeechRate(ttsMiniMaxSpeed))
            optional("emotion", ttsMiniMaxEmotion)
        }
    }.toString()
}

internal fun buildMimoTtsPayload(text: String, settings: Settings, voiceSampleDataUrl: String? = null) = with(settings) {
    val prompt = when (ttsMimoModel) {
        MimoTtsModel.PRESET -> ttsMimoInstruction
        MimoTtsModel.VOICE_DESIGN -> ttsMimoVoiceDesignPrompt.also { check(it.isNotBlank()) { "Missing voice description" } }
        MimoTtsModel.VOICE_CLONE -> ttsMimoVoiceCloneInstruction.also { check(!voiceSampleDataUrl.isNullOrBlank()) { "Missing voice sample" } }
    }
    buildJsonObject {
        put("stream", false)
        put("model", ttsMimoModel.apiId)
        putJsonArray("messages") {
            if (prompt.isNotBlank()) addJsonObject { put("role", "user"); put("content", prompt.trim()) }
            addJsonObject { put("role", "assistant"); put("content", normalizedTtsTextOrNull(text).orEmpty()) }
        }
        putJsonObject("audio") {
            put("format", "wav")
            when (ttsMimoModel) {
                MimoTtsModel.PRESET -> put("voice", ttsMimoVoice.trim().ifEmpty { "mimo_default" })
                MimoTtsModel.VOICE_CLONE -> put("voice", voiceSampleDataUrl.orEmpty())
                MimoTtsModel.VOICE_DESIGN -> Unit
            }
        }
    }.toString()
}

private fun JsonObject.child(name: String) = get(name) as? JsonObject
private fun JsonObject.scalar(name: String) = (get(name) as? JsonPrimitive)?.contentOrNull
private fun Json.speechObject(raw: String): JsonObject =
    try { parseToJsonElement(raw) as? JsonObject ?: error("Expected a speech JSON object") }
    catch (e: IllegalArgumentException) { throw IllegalStateException("Invalid speech JSON", e) }

private val audioTypes = mapOf("wav" to "audio/wav", "mp3" to "audio/mpeg", "mpeg" to "audio/mpeg", "aac" to "audio/aac",
    "ogg" to "audio/ogg", "flac" to "audio/flac", "m4a" to "audio/mp4", "mp4" to "audio/mp4")

private fun base64Audio(value: String, provider: String): ByteArray {
    var data = value.trim()
    if (data.startsWith("data:", true)) data = data.substringAfter(',')
    if (data.any(Char::isWhitespace)) data = data.filterNot(Char::isWhitespace)
    require(data.length.toLong() <= ((MAX_DECODED_AUDIO.toLong() + 2) / 3) * 4) { "Speech audio exceeds 20 MB" }
    val result = try { Base64.getDecoder().decode(data) }
        catch (e: IllegalArgumentException) { throw IllegalArgumentException("$provider returned invalid base64 audio", e) }
    require(result.isNotEmpty() && result.size <= MAX_DECODED_AUDIO) { "Invalid speech audio length" }
    return result
}

internal fun decodeTtsJsonAudioPayload(raw: String, json: Json = Json): TtsAudioPayload {
    val packet = json.speechObject(raw)
    packet.scalar("error")?.takeIf(String::isNotBlank)?.let { error(it.take(200)) }
    fun audio(obj: JsonObject?, vararg keys: String) = keys.firstNotNullOfOrNull { obj?.scalar(it)?.takeIf(String::isNotBlank) }
    val data = audio(packet, "audioBase64", "audio", "data") ?: audio(packet.child("data"), "audioBase64", "audio", "base64")
        ?: error("Speech response is missing audio")
    val type = packet.scalar("mimeType") ?: packet.scalar("mime") ?: packet.scalar("contentType")
        ?: packet.scalar("format")?.let { audioTypes[it.lowercase()] }
    return TtsAudioPayload(base64Audio(data, "Speech service"), type)
}

private fun speechFrames(raw: String) = sequence {
    var pos = 0
    while (pos < raw.length) {
        if (raw[pos].isWhitespace()) { pos++; continue }
        require(raw[pos] == '{') { "Volcengine returned invalid JSON chunks" }
        val start = pos
        var depth = 0
        var quoted = false
        do {
            val c = raw[pos++]
            if (quoted) {
                if (c == '\\' && pos < raw.length) pos++ else if (c == '"') quoted = false
            } else when (c) {
                '{' -> depth++
                '}' -> depth--
                '"' -> quoted = true
            }
        } while (depth > 0 && pos < raw.length)
        require(depth == 0 && !quoted) { "Volcengine returned incomplete JSON chunks" }
        yield(raw.substring(start, pos))
    }
}
internal fun splitTopLevelJsonObjects(raw: String) = speechFrames(raw).toList()
internal fun decodeVolcengineTtsPayload(raw: String, json: Json = Json): TtsAudioPayload {
    val audio = ByteArrayOutputStream()
    var done = false
    for (frame in speechFrames(raw)) {
        if (done) continue
        val obj = json.speechObject(frame)
        val code = obj.scalar("code")?.toIntOrNull() ?: 0
        when (code) {
            20_000_000 -> done = true
            0 -> obj.scalar("data")?.takeIf(String::isNotBlank)?.let {
                val next = base64Audio(it, "Volcengine")
                require(next.size <= MAX_DECODED_AUDIO - audio.size()) { "Speech audio exceeds 20 MB" }
                audio.write(next)
            }
            else -> error("Volcengine $code " + obj.scalar("message").orEmpty().take(200))
        }
    }
    check(audio.size() > 0) { "Volcengine response is missing audio" }
    return TtsAudioPayload(audio.toByteArray(), "audio/mpeg")
}

internal fun decodeMiniMaxTtsPayload(raw: String, json: Json = Json): TtsAudioPayload {
    val obj = json.speechObject(raw)
    val status = obj.child("base_resp")
    val code = status?.scalar("status_code")?.toIntOrNull() ?: 0
    if (code != 0) throw MiniMaxApiException(code, status?.scalar("status_msg").orEmpty())
    val audio = obj.child("data")?.scalar("audio")?.takeIf(String::isNotBlank) ?: error("MiniMax response is missing data.audio")
    val type = obj.child("extra_info")?.scalar("audio_format")?.let { audioTypes[it.lowercase()] }
    return TtsAudioPayload(decodeHexAudio(audio), type ?: "audio/mpeg")
}

internal fun decodeMimoTtsPayload(raw: String, json: Json = Json): TtsAudioPayload {
    val obj = json.speechObject(raw)
    val error = obj.child("error")?.scalar("message") ?: obj.scalar("error")
    if (!error.isNullOrBlank()) error("MiMo: " + error.take(200))
    val answer = (obj["choices"] as? JsonArray)?.firstOrNull() as? JsonObject
    val data = answer?.child("message")?.child("audio")?.scalar("data")?.takeIf(String::isNotBlank)
        ?: error("MiMo response is missing audio data")
    return TtsAudioPayload(base64Audio(data, "MiMo"), "audio/wav")
}

internal fun decodeHexAudio(raw: String): ByteArray {
    val digits = raw.count { !it.isWhitespace() }
    require(digits > 0 && digits % 2 == 0) { "MiniMax returned invalid hex audio" }
    require(digits / 2 <= MAX_DECODED_AUDIO) { "Speech audio exceeds 20 MB" }
    val result = ByteArray(digits / 2)
    var pos = 0
    var high = -1
    for (c in raw) if (!c.isWhitespace()) {
        val nibble = c.digitToIntOrNull(16) ?: error("MiniMax returned invalid hex audio")
        if (high < 0) high = nibble else {
            result[pos++] = ((high shl 4) or nibble).toByte()
            high = -1
        }
    }
    return result
}
internal fun decodeMiniMaxTrialAudio(raw: String) = TtsAudioPayload(decodeHexAudio(raw), "audio/mpeg")

internal fun mimoVoiceSampleMimeType(contentType: String?, displayName: String?): String? =
    when (contentType?.substringBefore(';')?.trim()?.lowercase()) {
        "audio/mpeg", "audio/mp3" -> "audio/mpeg"
        "audio/wav", "audio/wave", "audio/x-wav" -> "audio/wav"
        else -> when (displayName?.substringAfterLast('.', "")?.lowercase()) {
            "mp3" -> "audio/mpeg"
            "wav" -> "audio/wav"
            else -> null
        }
    }

internal fun mimoVoiceSampleDataUrl(bytes: ByteArray, mimeType: String): String {
    val encodedLength = (bytes.size.toLong() + 2) / 3 * 4
    check(encodedLength <= MIMO_VOICE_SAMPLE_MAX_BASE64_BYTES) { "MiMo voice sample exceeds the 10 MB base64 limit" }
    return "data:$mimeType;base64," + Base64.getEncoder().encodeToString(bytes)
}

internal fun ttsAudioExtension(mimeType: String?) = when (mimeType?.substringBefore(';')?.trim()?.lowercase()) {
    "audio/wave", "audio/wav", "audio/x-wav" -> "wav"
    "audio/aac", "audio/x-aac" -> "aac"
    "audio/ogg" -> "ogg"
    "audio/flac" -> "flac"
    "audio/mp4", "audio/m4a" -> "m4a"
    else -> "mp3"
}

internal fun isSupportedBinaryTtsContentType(contentType: String?): Boolean {
    val type = contentType?.substringBefore(';')?.trim()?.lowercase() ?: return true
    return type == "application/octet-stream" || type.startsWith("audio/")
}
internal fun selectSystemTtsVoiceName(availableNames: Collection<String>, requested: String): String? =
    requested.trim().takeIf(String::isNotEmpty)?.let { key -> availableNames.firstOrNull { it.equals(key, true) } }
