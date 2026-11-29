package dev.clickn.translate.data

import androidx.annotation.StringRes
import dev.clickn.translate.R
import kotlinx.serialization.json.*

enum class SettingsPersistence { DATA_STORE, RUNTIME_ONLY }
enum class SettingsPortability { PORTABLE, DEVICE_LOCAL, CREDENTIAL, PRIVATE_CONNECTION, RUNTIME_ONLY }
enum class SettingsDiagnostic { VALUE, SUMMARY, MASKED, OMITTED }

data class SettingsFieldRule(
    val name: String,
    val persistence: SettingsPersistence = SettingsPersistence.DATA_STORE,
    val portability: SettingsPortability = SettingsPortability.PORTABLE,
    val diagnostic: SettingsDiagnostic = SettingsDiagnostic.VALUE,
    val searchEntryId: String? = null,
)

data class SettingsFieldDecodeResult(
    val settings: Settings,
    val skippedFields: List<String>,
    val appliedFields: Set<String> = emptySet(),
)

internal fun settingsSearchEntryId(@StringRes itemLabelRes: Int) = "res:$itemLabelRes"

object SettingsFieldPolicy {
    private enum class Treatment(val portability: SettingsPortability, val diagnostic: SettingsDiagnostic) {
        EXPORT(SettingsPortability.PORTABLE, SettingsDiagnostic.VALUE),
        SUMMARIZE_EXPORT(SettingsPortability.PORTABLE, SettingsDiagnostic.SUMMARY),
        LOCAL(SettingsPortability.DEVICE_LOCAL, SettingsDiagnostic.VALUE),
        SUMMARIZE_LOCAL(SettingsPortability.DEVICE_LOCAL, SettingsDiagnostic.SUMMARY),
        HIDE_LOCAL(SettingsPortability.DEVICE_LOCAL, SettingsDiagnostic.OMITTED),
        SECRET(SettingsPortability.CREDENTIAL, SettingsDiagnostic.MASKED),
        CONNECTION(SettingsPortability.PRIVATE_CONNECTION, SettingsDiagnostic.SUMMARY),
        TRANSIENT(SettingsPortability.RUNTIME_ONLY, SettingsDiagnostic.OMITTED),
    }

    private val fields = buildMap {
        fun register(treatment: Treatment, @StringRes label: Int?, vararg names: String) {
            val retention = if (treatment == Treatment.TRANSIENT) SettingsPersistence.RUNTIME_ONLY else SettingsPersistence.DATA_STORE
            val search = label?.let(::settingsSearchEntryId)
            for (name in names) {
                check(put(name, SettingsFieldRule(name, retention, treatment.portability, treatment.diagnostic, search)) == null)
            }
        }
        register(Treatment.CONNECTION, null, "orientationModelMirrorUrl", "lingvaBaseUrl", "libreTranslateBaseUrl",
            "myMemoryEmail")
        register(Treatment.CONNECTION, R.string.settings_search_item_anthropic_base_url, "anthropicBaseUrl")
        register(Treatment.CONNECTION, R.string.settings_search_item_base_url, "baseUrl")
        register(Treatment.CONNECTION, R.string.settings_search_item_cleartext_hosts, "cleartextAllowedHosts")
        register(Treatment.CONNECTION, R.string.settings_search_item_deepl_advanced, "deeplBaseUrl")
        register(Treatment.CONNECTION, R.string.settings_search_item_llm_mirror, "localLlmMirrorUrl")
        register(Treatment.CONNECTION, R.string.settings_search_item_luna_ocr, "lunaOcrBaseUrl")
        register(Treatment.CONNECTION, R.string.settings_search_item_manga_ocr_download, "mangaOcrModelMirrorUrl")
        register(Treatment.CONNECTION, R.string.settings_search_item_paddle_download, "paddleModelMirrorUrl")
        register(Treatment.CONNECTION, R.string.settings_search_item_tts_http, "ttsHttpBaseUrl")
        register(Treatment.CONNECTION, R.string.settings_search_item_tts_provider, "ttsVolcengineBaseUrl",
            "ttsMiniMaxBaseUrl", "ttsMimoBaseUrl")
        register(Treatment.CONNECTION, R.string.settings_search_item_umi_ocr, "umiOcrBaseUrl")
        register(Treatment.EXPORT, null, "sourcePreservationEnabled", "mangaSoundEffectsEnabled",
            "translationMemoryEnabled", "wordSelectPreciseAdjust", "wordSelectCardMode", "wordSelectRememberRegion",
            "bubbleClusterGap", "mangaOcrCropPaddingPx")
        register(Treatment.EXPORT, R.string.settings_capture_content_orientation_label, "captureContentOrientation")
        register(Treatment.EXPORT, R.string.settings_capture_region_border_color, "captureRegionBorderColor")
        register(Treatment.EXPORT, R.string.settings_capture_region_border_enabled, "captureRegionBorderEnabled")
        register(Treatment.EXPORT, R.string.settings_capture_region_border_width_format, "captureRegionBorderWidthDp")
        register(Treatment.EXPORT, R.string.settings_capture_region_hide_on_capture, "captureRegionHideOnCapture")
        register(Treatment.EXPORT, R.string.settings_capture_region_move_enabled, "captureRegionAdjustmentEnabled")
        register(Treatment.EXPORT, R.string.settings_floating_window_border_style_label, "captureRegionBorderStyle")
        register(Treatment.EXPORT, R.string.settings_foreground_app_detection, "foregroundAppDetectionMode")
        register(Treatment.EXPORT, R.string.settings_glossary_enabled, "translationGlossaryEnabled")
        register(Treatment.EXPORT, R.string.settings_manage_dictionary_library, "dictionaryLookupMode",
            "dictionaryTapLookupEnabled")
        register(Treatment.EXPORT, R.string.settings_orient_auto_detect_title, "textOrientationAutoDetect")
        register(Treatment.EXPORT, R.string.settings_performance_overlay_label, "performanceOverlayEnabled")
        register(Treatment.EXPORT, R.string.settings_search_item_a11y_volume, "a11yVolumeTrigger")
        register(Treatment.EXPORT, R.string.settings_search_item_allow_wrap, "overlayAllowWrap")
        register(Treatment.EXPORT, R.string.settings_search_item_alpha, "overlayAlpha")
        register(Treatment.EXPORT, R.string.settings_search_item_anthropic_model, "anthropicModel")
        register(Treatment.EXPORT, R.string.settings_search_item_api_timeout, "apiTimeoutSeconds")
        register(Treatment.EXPORT, R.string.settings_search_item_arc_menu_order, "arcMenuPageSize",
            "floatingButtonSkill")
        register(Treatment.EXPORT, R.string.settings_search_item_avoid_collision, "overlayAvoidCollision")
        register(Treatment.EXPORT, R.string.settings_search_item_baidu_endpoint, "baiduOcrEndpoint")
        register(Treatment.EXPORT, R.string.settings_search_item_baidu_lang, "baiduOcrLanguage")
        register(Treatment.EXPORT, R.string.settings_search_item_border_style, "customBorderStyle")
        register(Treatment.EXPORT, R.string.settings_search_item_custom_theme, "customBgColor", "customFgColor",
            "customBorderColor", "customBorderWidth")
        register(Treatment.EXPORT, R.string.settings_search_item_dbnet_advanced, "paddleDetectionProfile",
            "dbnetProbThresh", "dbnetBoxScoreThresh", "dbnetUnclipRatio", "mangaOcrDbnetUnclipRatio")
        register(Treatment.EXPORT, R.string.settings_search_item_deepl_advanced, "deeplProtocol", "deeplBearerAuth")
        register(Treatment.EXPORT, R.string.settings_search_item_deepl_pro, "deeplPro")
        register(Treatment.EXPORT, R.string.settings_search_item_developer_ocr, "developerOptionsEnabled",
            "ocrScreenshotSavingEnabled", "disableTranslationCache", "batchCumulativeCompletionTimeEnabled",
            "shareEntireScreen", "ocrRedBoxModeEnabled", "ocrRedBoxShowSourceText", "ocrRedBoxShowTranslation")
        register(Treatment.EXPORT, R.string.settings_search_item_failed_translation_retry, "retryFailedTranslation")
        register(Treatment.EXPORT, R.string.settings_search_item_floating_alpha, "floatingButtonAlpha")
        register(Treatment.EXPORT, R.string.settings_search_item_floating_auto_dock, "floatingButtonAutoDock")
        register(Treatment.EXPORT, R.string.settings_search_item_floating_dock_inset, "floatingButtonDockInsetDp")
        register(Treatment.EXPORT, R.string.settings_search_item_floating_size, "floatingButtonSizeDp")
        register(Treatment.EXPORT, R.string.settings_search_item_floating_snap, "floatingButtonSnapToEdge")
        register(Treatment.EXPORT, R.string.settings_search_item_floating_window_auto_hide,
            "floatingWindowAutoHideWhenObstructing")
        register(Treatment.EXPORT, R.string.settings_search_item_floating_window_content, "floatingWindowContentMode")
        register(Treatment.EXPORT, R.string.settings_search_item_floating_window_locked, "floatingWindowLocked")
        register(Treatment.EXPORT, R.string.settings_search_item_input_translation, "inputTranslationDoubleAction")
        register(Treatment.EXPORT, R.string.settings_search_item_llm_mirror, "localLlmMirror")
        register(Treatment.EXPORT, R.string.settings_search_item_local_llm_model, "localLlmContextSize",
            "localLlmMaxNewTokens")
        register(Treatment.EXPORT, R.string.settings_search_item_loop_interval, "captureLoopIntervalMs")
        register(Treatment.EXPORT, R.string.settings_search_item_loop_region, "loopTextRegionMode",
            "loopTranslateRegionOnly")
        register(Treatment.EXPORT, R.string.settings_search_item_loop_similarity, "loopSkipSimilarFrames",
            "loopFrameSimilarityThreshold")
        register(Treatment.EXPORT, R.string.settings_search_item_loop_trigger_mode, "loopTriggerMode",
            "loopTextStableDurationMs")
        register(Treatment.EXPORT, R.string.settings_search_item_manual_orientation, "manualTextOrientation")
        register(Treatment.EXPORT, R.string.settings_search_item_merge_adjacent, "mergeAdjacentBlocks")
        register(Treatment.EXPORT, R.string.settings_search_item_merge_strength, "mergeStrength")
        register(Treatment.EXPORT, R.string.settings_search_item_model_name, "model")
        register(Treatment.EXPORT, R.string.settings_search_item_niutrans, "niuTransMode", "niuTransTermLibraryId",
            "niuTransMemoryLibraryId")
        register(Treatment.EXPORT, R.string.settings_search_item_ocr_switch, "ocrEngine")
        register(Treatment.EXPORT, R.string.settings_search_item_offset, "overlayOffsetX", "overlayOffsetY")
        register(Treatment.EXPORT, R.string.settings_search_item_overlay_theme, "overlayStyleMode", "overlayTheme")
        register(Treatment.EXPORT, R.string.settings_search_item_paddle_download, "paddleModelVersion")
        register(Treatment.EXPORT, R.string.settings_search_item_placement, "overlayPlacement")
        register(Treatment.EXPORT, R.string.settings_search_item_render_mode, "renderMode")
        register(Treatment.EXPORT, R.string.settings_search_item_source_lang, "sourceLang")
        register(Treatment.EXPORT, R.string.settings_search_item_streaming, "streamingTranslate")
        register(Treatment.EXPORT, R.string.settings_search_item_target_lang, "targetLang")
        register(Treatment.EXPORT, R.string.settings_search_item_tencent_endpoint, "tencentOcrEndpoint")
        register(Treatment.EXPORT, R.string.settings_search_item_tencent_lang, "tencentOcrLanguage")
        register(Treatment.EXPORT, R.string.settings_search_item_tencent_region, "tencentRegion")
        register(Treatment.EXPORT, R.string.settings_search_item_text_size, "overlayTextSizeSp")
        register(Treatment.EXPORT, R.string.settings_search_item_text_style, "overlayTextStyle")
        register(Treatment.EXPORT, R.string.settings_search_item_translation_block_interaction,
            "translationBlockInteractionMode")
        register(Treatment.EXPORT, R.string.settings_search_item_translator_engine, "translatorEngine")
        register(Treatment.EXPORT, R.string.settings_search_item_tts_enable, "ttsEnabled")
        register(Treatment.EXPORT, R.string.settings_search_item_tts_http, "ttsHttpResponseMode")
        register(Treatment.EXPORT, R.string.settings_search_item_tts_provider, "ttsProvider", "ttsVoice",
            "ttsEmotion", "ttsSpeed", "ttsPitch", "ttsGainDb", "ttsVolcengineResource", "ttsVolcengineSpeaker",
            "ttsVolcengineModel", "ttsVolcenginePitch", "ttsVolcengineToneFidelity", "ttsMiniMaxModel",
            "ttsMiniMaxVoice", "ttsMiniMaxEmotion", "ttsMiniMaxSpeed", "ttsMiniMaxPitch", "ttsMimoModel",
            "ttsMimoVoice")
        register(Treatment.EXPORT, R.string.settings_search_item_upscale, "preprocess")
        register(Treatment.EXPORT, R.string.settings_search_item_volc, "volcRegion")
        register(Treatment.EXPORT, R.string.settings_send_app_name, "sendAppNameToTranslator")
        register(Treatment.EXPORT, R.string.settings_translation_mode, "translationContextMode")
        register(Treatment.EXPORT, R.string.settings_translation_output_follow_title,
            "translationOutputFollowRecognition")
        register(Treatment.EXPORT, R.string.settings_translation_output_layout_label, "translationOutputLayout",
            "translationOutputDirection")
        register(Treatment.EXPORT, R.string.settings_word_select_extract_only, "wordSelectExtractOnly")
        register(Treatment.HIDE_LOCAL, R.string.settings_search_item_tts_provider, "ttsMimoVoiceSampleUri")
        register(Treatment.LOCAL, null, "captureRegionSavedScreenW", "captureRegionSavedScreenH", "floatingButtonX",
            "floatingButtonY", "wordSelectLastRegion", "wordSelectLastRegionSavedScreenW",
            "wordSelectLastRegionSavedScreenH")
        register(Treatment.LOCAL, R.string.settings_search_item_floating_window_reset, "floatingWindowX",
            "floatingWindowY", "floatingWindowWidthDp", "floatingWindowHeightDp")
        register(Treatment.LOCAL, R.string.settings_search_item_ocr_switch, "autoOcr")
        register(Treatment.SECRET, null, "libreTranslateApiKey")
        register(Treatment.SECRET, R.string.settings_search_item_anthropic_api_key, "anthropicApiKey")
        register(Treatment.SECRET, R.string.settings_search_item_api_key, "apiKey")
        register(Treatment.SECRET, R.string.settings_search_item_baidu_api_key, "baiduOcrApiKey", "baiduOcrSecretKey")
        register(Treatment.SECRET, R.string.settings_search_item_baidu_fanyi, "baiduFanyiAppId",
            "baiduFanyiSecretKey")
        register(Treatment.SECRET, R.string.settings_search_item_deepl_advanced, "deeplCustomToken")
        register(Treatment.SECRET, R.string.settings_search_item_deepl_api_key, "deeplApiKey")
        register(Treatment.SECRET, R.string.settings_search_item_niutrans, "niuTransApiKey", "niuTransAppId")
        register(Treatment.SECRET, R.string.settings_search_item_paddle_ai_studio, "paddleAiStudioToken")
        register(Treatment.SECRET, R.string.settings_search_item_tencent_secret, "tencentSecretId",
            "tencentSecretKey")
        register(Treatment.SECRET, R.string.settings_search_item_tts_http, "ttsHttpBearerToken")
        register(Treatment.SECRET, R.string.settings_search_item_tts_provider, "ttsVolcengineApiKey",
            "ttsMiniMaxApiKey", "ttsMimoApiKey")
        register(Treatment.SECRET, R.string.settings_search_item_volc, "volcAccessKeyId", "volcSecretAccessKey")
        register(Treatment.SECRET, R.string.settings_search_item_youdao_pictrans, "youdaoAppKey", "youdaoAppSecret")
        register(Treatment.SUMMARIZE_EXPORT, null, "dictionaryPrompt")
        register(Treatment.SUMMARIZE_EXPORT, R.string.settings_openai_request_options_title, "openAiRequestOptions")
        register(Treatment.SUMMARIZE_EXPORT, R.string.settings_search_item_arc_menu_order, "floatingMenuItemOrder")
        register(Treatment.SUMMARIZE_EXPORT, R.string.settings_search_item_overlay_font, "overlayFontFileName",
            "overlayFontDisplayName", "overlayFonts")
        register(Treatment.SUMMARIZE_EXPORT, R.string.settings_search_item_prompt, "promptTemplate")
        register(Treatment.SUMMARIZE_EXPORT, R.string.settings_search_item_source_lang, "pinnedLanguages")
        register(Treatment.SUMMARIZE_EXPORT, R.string.settings_search_item_tts_provider, "ttsVolcengineContext",
            "ttsMimoInstruction", "ttsMimoVoiceDesignPrompt", "ttsMimoVoiceCloneInstruction")
        register(Treatment.SUMMARIZE_EXPORT, R.string.settings_section_translation_presets, "translationPresets",
            "activeTranslationPresetId")
        register(Treatment.SUMMARIZE_LOCAL, null, "captureRegion")
        register(Treatment.SUMMARIZE_LOCAL, R.string.settings_search_item_source_lang, "mlKitRecentSourceLanguages")
        register(Treatment.TRANSIENT, null, "runtimeTranslationContext", "runtimeTranslationPromptContext",
            "runtimeTranslationVisualContext", "runtimeTranslationScopePackage", "runtimeTranslationScopeLabel")
}

    val rules: List<SettingsFieldRule> = buildList {
        val schema = Settings.serializer().descriptor
        for (index in 0 until schema.elementsCount) add(fields.getValue(schema.getElementName(index)))
        addAll(fields.values.filter { it.persistence == SettingsPersistence.RUNTIME_ONLY })
        check(size == fields.size)
    }
    val portableFieldNames: Set<String> = rules.filter { it.portability == SettingsPortability.PORTABLE }.mapTo(linkedSetOf(), SettingsFieldRule::name)
    val protectedFieldNames: Set<String> = fields.keys - portableFieldNames
    val searchEntryIds: Set<String> = rules.mapNotNullTo(linkedSetOf(), SettingsFieldRule::searchEntryId)
    private val codec = Json { ignoreUnknownKeys = true; encodeDefaults = true; explicitNulls = false }

    private fun values(settings: Settings) = codec.encodeToJsonElement(Settings.serializer(), settings).jsonObject
    private fun read(values: Map<String, JsonElement>): Settings =
        codec.decodeFromJsonElement(Settings.serializer(), JsonObject(values))

    fun encodePortable(settings: Settings): JsonObject =
        JsonObject(values(MangaOcrSettingsPolicy.normalize(settings)).filterKeys { it in portableFieldNames })

    fun decodePortable(values: JsonObject): SettingsFieldDecodeResult {
        val transferable = values.filterKeys { it in portableFieldNames }.toMutableMap()
        if ("retryFailedTranslation" !in transferable) {
            values["retryEmptyTranslation"]?.let { transferable["retryFailedTranslation"] = it }
        }
        fun decode(candidate: Map<String, JsonElement>) = try { read(candidate) } catch (_: IllegalArgumentException) { null }
        val full = decode(transferable)
        if (full != null) return SettingsFieldDecodeResult(MangaOcrSettingsPolicy.normalize(full), emptyList(), transferable.keys)

        // A damaged entry must not discard its valid neighbors. Try contiguous groups before
        // testing individual fields, so one legacy value need not decode every valid field twice.
        val ordered = transferable.entries.toList()
        val accepted = linkedMapOf<String, JsonElement>()
        val rejected = mutableListOf<String>()
        var lastValid = Settings()
        fun admit(start: Int, end: Int) {
            if (start == end) return
            for (i in start until end) accepted[ordered[i].key] = ordered[i].value
            val next = decode(accepted)
            if (next != null) {
                lastValid = next
            } else {
                for (i in start until end) accepted.remove(ordered[i].key)
                if (end - start == 1) rejected.add(ordered[start].key)
                else {
                    val middle = start + (end - start) / 2
                    admit(start, middle)
                    admit(middle, end)
                }
            }
        }
        admit(0, ordered.size)
        return SettingsFieldDecodeResult(MangaOcrSettingsPolicy.normalize(lastValid), rejected.sorted(), accepted.keys)
    }

    fun applyPortable(current: Settings, imported: Settings, fields: Set<String> = portableFieldNames): Settings {
        val patch = values(imported).filterKeys { it in fields && it in portableFieldNames }
        val combined = if (patch.isEmpty()) current else read(values(current) + patch).copy(
            runtimeTranslationContext = current.runtimeTranslationContext,
            runtimeTranslationPromptContext = current.runtimeTranslationPromptContext,
            runtimeTranslationVisualContext = current.runtimeTranslationVisualContext,
            runtimeTranslationScopeLabel = current.runtimeTranslationScopeLabel,
            runtimeTranslationScopePackage = current.runtimeTranslationScopePackage,
        )
        return MangaOcrSettingsPolicy.normalize(combined)
    }

    fun formatDiagnostics(settings: Settings): String {
        val snapshot = values(MangaOcrSettingsPolicy.normalize(settings))
        return rules.joinToString(separator = "\n", postfix = "\n") { field ->
            "  ${field.name}: ${diagnostic(field.diagnostic, snapshot[field.name])}"
        }
    }

    private fun diagnostic(detail: SettingsDiagnostic, element: JsonElement?): String {
        if (detail == SettingsDiagnostic.OMITTED) return "<omitted>"
        val empty = when (element) {
            null, JsonNull -> true
            is JsonPrimitive -> element.isString && element.content.isBlank()
            is JsonArray -> element.isEmpty()
            is JsonObject -> element.isEmpty()
        }
        if (detail == SettingsDiagnostic.MASKED) return if (empty) "<empty>" else "<set>"
        return when (element) {
            null, JsonNull -> if (detail == SettingsDiagnostic.SUMMARY) "<empty>" else "<none>"
            is JsonArray -> "${element.size} item(s)"
            is JsonObject -> if (empty) "<empty>" else if (detail == SettingsDiagnostic.SUMMARY) "<set>" else element.toString().take(200)
            is JsonPrimitive -> when {
                detail == SettingsDiagnostic.VALUE || !element.isString -> element.content
                empty -> "<empty>"
                else -> "<configured; ${element.content.length} chars>"
            }
        }
    }
}
