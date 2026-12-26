// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.data

import android.content.Context
import android.content.res.Configuration
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.MutablePreferences
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.floatPreferencesKey
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.core.booleanPreferencesKey
import dev.clickn.translate.R
import dev.clickn.translate.capture.CaptureRegion
import dev.clickn.translate.capture.CaptureRegionBorderStyle
import dev.clickn.translate.capture.normalizedCaptureRegionBorderWidthDp
import dev.clickn.translate.util.sha256Hex
import dagger.hilt.android.qualifiers.ApplicationContext
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

private fun normalizeLoopFrameSimilarity(value: Float): Float =
    if (value.isFinite()) value.coerceIn(0.50f, 0.99f) else 0.95f

private fun normalizeLoopTextStableDuration(value: Long): Long = value.coerceIn(200L, 2000L)

// SHA-256 of the UTF-8 strings returned by Resources in 1.8.3, after Android's
// whitespace and escape handling. Editing any character makes the prompt custom.
private val originalTranslationPrompts = mapOf(
    "8c02fdc8a0c78fedeb80297d7574710dacaedecff39b8fe1c73c53e018f11c0f" to "ru",
    "ba498bedd01f090948fd0a49a42d65f9a4377bdf3918e7e858ca997fffccc896" to "es",
    "fb06039984349ad0eaf8ee11511af4af4d9bc620e79eff7ff45de8f166976f84" to "de",
    "106d7e0226e7f59df96deaca6be7d8d0f9437d58f7916bbd7318dad4f06b890e" to "fr",
)
private val originalDictionaryPrompts = mapOf(
    "8d10cda5acb712d0ea55a7c967d4dbce83f410d687959fd30310e8cdb26cf842" to "ru",
    "eb8bb6544902aee65da1088515bf58db5711114aa2e73dd4513f0b491477f858" to "es",
    "e0f030ca070cadd5b85c88c479ede0c19838eeb6f89f289f07aaac7f1406f8c6" to "de",
    "99de71a40022a1d06a4e67ebca08cd5269dd3dce196ff7120e7cf964c587bc4f" to "fr",
)

@Singleton
class SettingsRepository internal constructor(
    private val context: Context,
    secretCipher: SettingsSecretCipher,
    incomingSettingsStore: DataStore<Preferences>,
    private val recoveryGate: SettingsImportRecoveryGate = SettingsImportRecoveryGate.readyForIsolatedStore(),
) {
    @Inject
    constructor(@ApplicationContext context: Context, secretCipher: SettingsSecretCipher,
        storage: SettingsStorage, recoveryGate: SettingsImportRecoveryGate) :
        this(context, secretCipher, storage.dataStore, recoveryGate)

    private val rawSettingsStore = incomingSettingsStore
    private val settingsStore = recoveryGate.wrap(incomingSettingsStore)

    internal suspend fun awaitImportRecovery() = recoveryGate.awaitReady()
    internal fun isImportRecoveryReady(): Boolean = recoveryGate.isReady()

    private object Keys {
        val BaseUrl = stringPreferencesKey("base_url")
        val ApiKey = stringPreferencesKey("api_key")
        val Model = stringPreferencesKey("model")
        val AnthropicBaseUrl = stringPreferencesKey("anthropic_base_url")
        val AnthropicApiKey = stringPreferencesKey("anthropic_api_key")
        val AnthropicModel = stringPreferencesKey("anthropic_model")
        val SourceLang = stringPreferencesKey("source_lang")
        val TargetLang = stringPreferencesKey("target_lang")
        val Prompt = stringPreferencesKey("prompt")
        val OpenAiRequestOptions = stringPreferencesKey("openai_request_options_json")
        val OcrEngine = stringPreferencesKey("ocr_engine")
        val AutoOcr = stringPreferencesKey("auto_ocr")
        val LoopInterval = longPreferencesKey("loop_interval_ms")
        val LoopTriggerMode = stringPreferencesKey("loop_trigger_mode")
        val LoopTextStableDuration = longPreferencesKey("loop_text_stable_duration_ms")
        val LoopSkipSimilarFrames = booleanPreferencesKey("loop_skip_similar_frames")
        val LoopFrameSimilarityThreshold = floatPreferencesKey("loop_frame_similarity_threshold")
        val LoopTextRegionMode = stringPreferencesKey("loop_text_region_mode")
        val LoopTranslateRegionOnly = booleanPreferencesKey("loop_translate_region_only")
        val DeveloperOptionsEnabled = booleanPreferencesKey("developer_options_enabled")
        val ShareEntireScreen = booleanPreferencesKey("share_entire_screen")
        val PerformanceOverlayEnabled = booleanPreferencesKey("performance_overlay_enabled")
        val OcrScreenshotSavingEnabled = booleanPreferencesKey("ocr_screenshot_saving_enabled")
        val DisableTranslationCache = booleanPreferencesKey("disable_translation_cache")
        val BatchCumulativeCompletionTimeEnabled =
            booleanPreferencesKey("batch_cumulative_completion_time_enabled")
        val TranslationContextMode = stringPreferencesKey("translation_context_mode")
        val OcrRedBoxModeEnabled = booleanPreferencesKey("ocr_red_box_mode_enabled")
        val OcrRedBoxShowSourceText = booleanPreferencesKey("ocr_red_box_show_source_text")
        val OcrRedBoxShowTranslation = booleanPreferencesKey("ocr_red_box_show_translation")
        val OverlayStyleMode = stringPreferencesKey("overlay_style_mode")
        val TextSize = intPreferencesKey("overlay_text_size")
        val OverlayTextStyle = stringPreferencesKey("overlay_text_style_json")
        val Alpha = floatPreferencesKey("overlay_alpha")
        val OverlayFontFileName = stringPreferencesKey("overlay_font_file_name")
        val OverlayFontDisplayName = stringPreferencesKey("overlay_font_display_name")
        val OverlayFonts = stringPreferencesKey("overlay_fonts_json")
        val Region = stringPreferencesKey("capture_region_json")
        val RegionSavedW = intPreferencesKey("capture_region_saved_screen_w")
        val RegionSavedH = intPreferencesKey("capture_region_saved_screen_h")
        val RegionBorderEnabled = booleanPreferencesKey("capture_region_border_enabled")
        val RegionHideOnCapture = booleanPreferencesKey("capture_region_hide_on_capture")
        val RegionBorderColor = intPreferencesKey("capture_region_border_color")
        val RegionBorderWidth = intPreferencesKey("capture_region_border_width_dp")
        val RegionBorderStyle = stringPreferencesKey("capture_region_border_style")
        val RegionAdjustmentEnabled = booleanPreferencesKey("capture_region_adjustment_enabled")
        val Streaming = booleanPreferencesKey("streaming_translate")
        val RetryFailedTranslation = booleanPreferencesKey("retry_failed_translation")
        val LegacyRetryEmptyTranslation = booleanPreferencesKey("retry_empty_translation")
        val TtsEnabled = booleanPreferencesKey("tts_enabled")
        val TtsProvider = stringPreferencesKey("tts_provider")
        val TtsVoice = stringPreferencesKey("tts_voice")
        val TtsEmotion = stringPreferencesKey("tts_emotion")
        val TtsSpeed = floatPreferencesKey("tts_speed")
        val TtsPitch = floatPreferencesKey("tts_pitch")
        val TtsGainDb = intPreferencesKey("tts_gain_db")
        val TtsHttpBaseUrl = stringPreferencesKey("tts_http_base_url")
        val TtsHttpBearerToken = stringPreferencesKey("tts_http_bearer_token")
        val TtsHttpResponseMode = stringPreferencesKey("tts_http_response_mode")
        val TtsVolcengineResource = stringPreferencesKey("tts_volcengine_resource")
        val TtsVolcengineBaseUrl = stringPreferencesKey("tts_volcengine_base_url")
        val TtsVolcengineApiKey = stringPreferencesKey("tts_volcengine_api_key")
        val TtsVolcengineSpeaker = stringPreferencesKey("tts_volcengine_speaker")
        val TtsVolcengineModel = stringPreferencesKey("tts_volcengine_model")
        val TtsVolcengineContext = stringPreferencesKey("tts_volcengine_context")
        val TtsVolcenginePitch = intPreferencesKey("tts_volcengine_pitch")
        val TtsVolcengineToneFidelity = booleanPreferencesKey("tts_volcengine_tone_fidelity")
        val TtsMiniMaxModel = stringPreferencesKey("tts_minimax_model")
        val TtsMiniMaxBaseUrl = stringPreferencesKey("tts_minimax_base_url")
        val TtsMiniMaxApiKey = stringPreferencesKey("tts_minimax_api_key")
        val TtsMiniMaxVoice = stringPreferencesKey("tts_minimax_voice")
        val TtsMiniMaxEmotion = stringPreferencesKey("tts_minimax_emotion")
        val TtsMiniMaxSpeed = floatPreferencesKey("tts_minimax_speed")
        val TtsMiniMaxPitch = intPreferencesKey("tts_minimax_pitch")
        val TtsMimoModel = stringPreferencesKey("tts_mimo_model")
        val TtsMimoBaseUrl = stringPreferencesKey("tts_mimo_base_url")
        val TtsMimoApiKey = stringPreferencesKey("tts_mimo_api_key")
        val TtsMimoVoice = stringPreferencesKey("tts_mimo_voice")
        // Legacy single field, read only for migration.
        val TtsMimoInstruction = stringPreferencesKey("tts_mimo_instruction")
        val TtsMimoPresetInstruction = stringPreferencesKey("tts_mimo_preset_instruction")
        val TtsMimoVoiceDesignPrompt = stringPreferencesKey("tts_mimo_voice_design_prompt")
        val TtsMimoVoiceCloneInstruction = stringPreferencesKey("tts_mimo_voice_clone_instruction")
        val TtsMimoVoiceSampleUri = stringPreferencesKey("tts_mimo_voice_sample_uri")
        val RenderModeKey = stringPreferencesKey("render_mode")
        val TranslationBlockInteractionMode = stringPreferencesKey("translation_block_interaction_mode")
        val Upscale = booleanPreferencesKey("pre_upscale")
        val Invert = booleanPreferencesKey("pre_invert")
        val Binarize = booleanPreferencesKey("pre_binarize")
        val BaiduKey = stringPreferencesKey("baidu_api_key")
        val BaiduSecret = stringPreferencesKey("baidu_secret_key")
        val A11yVolume = booleanPreferencesKey("a11y_volume_trigger")
        val TencentId = stringPreferencesKey("tencent_secret_id")
        val TencentKey = stringPreferencesKey("tencent_secret_key")
        val TencentRegion = stringPreferencesKey("tencent_region")
        val Placement = stringPreferencesKey("overlay_placement")
        val PaddleVersion = stringPreferencesKey("paddle_model_version")
        val PaddleDetectionProfile = stringPreferencesKey("paddle_detection_profile")
        val PaddleMirror = stringPreferencesKey("paddle_mirror_url")
        val MangaOcrMirror = stringPreferencesKey("manga_ocr_mirror_url")
        val OrientationModelMirror = stringPreferencesKey("orientation_model_mirror_url")
        val OffsetX = intPreferencesKey("overlay_offset_x")
        val OffsetY = intPreferencesKey("overlay_offset_y")
        val ThemeKey = stringPreferencesKey("overlay_theme")
        val CustomBg = intPreferencesKey("overlay_custom_bg")
        val CustomFg = intPreferencesKey("overlay_custom_fg")
        val CustomBorder = intPreferencesKey("overlay_custom_border")
        val CustomBorderW = intPreferencesKey("overlay_custom_border_w")
        val TranslatorEng = stringPreferencesKey("translator_engine")
        val LingvaUrl = stringPreferencesKey("lingva_url")
        val LibreUrl = stringPreferencesKey("libre_url")
        val LibreKey = stringPreferencesKey("libre_api_key")
        val MyMemoryEmail = stringPreferencesKey("mymemory_email")
        val DeeplKey = stringPreferencesKey("deepl_key")
        val DeeplPro = booleanPreferencesKey("deepl_pro")
        val DeeplProtocol = stringPreferencesKey("deepl_protocol")
        val DeeplBaseUrl = stringPreferencesKey("deepl_base_url")
        val DeeplBearerAuth = booleanPreferencesKey("deepl_bearer_auth")
        val DeeplCustomToken = stringPreferencesKey("deepl_custom_token")
        val NiuTransMode = stringPreferencesKey("niutrans_mode")
        val NiuTransApiKey = stringPreferencesKey("niutrans_api_key")
        val NiuTransAppId = stringPreferencesKey("niutrans_app_id")
        val NiuTransTermLibraryId = stringPreferencesKey("niutrans_term_library_id")
        val NiuTransMemoryLibraryId = stringPreferencesKey("niutrans_memory_library_id")
        val FloatingSize = intPreferencesKey("floating_button_size_dp")
        val FloatingAlpha = floatPreferencesKey("floating_button_alpha")
        val FloatingX = intPreferencesKey("floating_button_x")
        val FloatingY = intPreferencesKey("floating_button_y")
        val FloatingSnapEdge = booleanPreferencesKey("floating_button_snap_edge")
        val FloatingAutoDock = booleanPreferencesKey("floating_button_auto_dock")
        val FloatingDockInset = intPreferencesKey("floating_button_dock_inset_dp")
        val FloatingWindowX = intPreferencesKey("floating_window_x")
        val FloatingWindowY = intPreferencesKey("floating_window_y")
        val FloatingWindowW = intPreferencesKey("floating_window_width_dp")
        val FloatingWindowH = intPreferencesKey("floating_window_height_dp")
        val FloatingWindowContentMode = stringPreferencesKey("floating_window_content_mode")
        val FloatingWindowLocked = booleanPreferencesKey("floating_window_locked")
        val FloatingWindowAutoHideWhenObstructing =
            booleanPreferencesKey("floating_window_auto_hide_when_obstructing")
        val CustomBorderStyle = stringPreferencesKey("custom_border_style")
        /** 0.3.x 旧 key，silent migrate 到 CustomBorderStyle。 */
        val LegacyFloatingWindowBorderStyle = stringPreferencesKey("floating_window_border_style")
        // 收藏的语言代码列表，逗号分隔（"ja,zh-CN,en"）。逗号不可能出现在 BCP-47 tag 里，分隔安全。
        val PinnedLangs = stringPreferencesKey("pinned_languages")
        val MlKitRecentSourceLanguages = stringPreferencesKey("mlkit_recent_source_languages")
        val OverlayWrap = booleanPreferencesKey("overlay_allow_wrap")
        val OverlayCollision = booleanPreferencesKey("overlay_avoid_collision")
        val BaiduEndpoint = stringPreferencesKey("baidu_ocr_endpoint")
        val BaiduLanguage = stringPreferencesKey("baidu_ocr_language")
        val UmiOcrBaseUrl = stringPreferencesKey("umi_ocr_base_url")
        val LunaOcrBaseUrl = stringPreferencesKey("luna_ocr_base_url")
        val PaddleAiStudioToken = stringPreferencesKey("paddle_ai_studio_token")
        val TencentEndpoint = stringPreferencesKey("tencent_ocr_endpoint")
        val TencentLanguage = stringPreferencesKey("tencent_ocr_language")
        val ApiTimeoutSec = intPreferencesKey("api_timeout_seconds")
        val MergeAdjacent = booleanPreferencesKey("ocr_merge_adjacent")
        val MergeStrengthKey = stringPreferencesKey("ocr_merge_strength")
        val TextOrientAutoDetect = booleanPreferencesKey("text_orient_auto_detect")
        val TextOrientAutoDefaultOnMigrated = booleanPreferencesKey("text_orient_auto_default_on_migrated")
        val CaptureContentOrientation = stringPreferencesKey("capture_content_orientation")
        val ManualTextOrient = stringPreferencesKey("manual_text_orient")
        val TranslationOutputFollowRecognition =
            booleanPreferencesKey("translation_output_follow_recognition")
        val TranslationOutputLayout = stringPreferencesKey("translation_output_layout")
        val TranslationOutputDirection = stringPreferencesKey("translation_output_direction")
        val TranslationGlossaryEnabled = booleanPreferencesKey("translation_glossary_enabled")
        val SourcePreservationEnabled = booleanPreferencesKey("source_preservation_enabled")
        val MangaSoundEffectsEnabled = booleanPreferencesKey("manga_sound_effects_enabled")
        val TranslationMemoryEnabled = booleanPreferencesKey("translation_memory_enabled")
        val ForegroundAppDetectionMode = stringPreferencesKey("foreground_app_detection_mode")
        val SendAppNameToTranslator = booleanPreferencesKey("send_app_name_to_translator")
        val YoudaoAppKey = stringPreferencesKey("youdao_app_key")
        val YoudaoAppSecret = stringPreferencesKey("youdao_app_secret")
        val VolcAccessKeyId = stringPreferencesKey("volc_access_key_id")
        val VolcSecretAccessKey = stringPreferencesKey("volc_secret_access_key")
        val VolcRegion = stringPreferencesKey("volc_region")
        val BaiduFanyiAppId = stringPreferencesKey("baidu_fanyi_app_id")
        val BaiduFanyiSecretKey = stringPreferencesKey("baidu_fanyi_secret_key")
        // 明文 HTTP 白名单 host，以 \n 分隔保存（hostname 不含 \n，分隔安全）
        val CleartextHosts = stringPreferencesKey("cleartext_allowed_hosts")
        // 弧菜单按钮顺序：逗号分隔 MenuItemId.name 列表。MenuItemId.name 不含逗号，分隔安全。
        val FloatingMenuOrder = stringPreferencesKey("floating_menu_item_order")
        val ArcMenuPageSize = intPreferencesKey("arc_menu_page_size")
        val TranslationPresets = stringPreferencesKey("translation_presets_json")
        val ActiveTranslationPresetId = stringPreferencesKey("active_translation_preset_id")
        // 主球当前技能（FULL_SCREEN / WORD_SELECT）
        val FloatingSkillKey = stringPreferencesKey("floating_button_skill")
        val InputTranslationDoubleAction =
            stringPreferencesKey("input_translation_double_action")
        // 划词翻译行为开关
        val WordSelectPreciseAdjust = booleanPreferencesKey("word_select_precise_adjust")
        val WordSelectCardMode = booleanPreferencesKey("word_select_card_mode")
        val WordSelectExtractOnly = booleanPreferencesKey("word_select_extract_only")
        val WordSelectRememberRegion = booleanPreferencesKey("word_select_remember_region")
        val WordSelectLastRegion = stringPreferencesKey("word_select_last_region_json")
        val WordSelectLastRegionSavedW = intPreferencesKey("word_select_last_region_saved_screen_w")
        val WordSelectLastRegionSavedH = intPreferencesKey("word_select_last_region_saved_screen_h")
        val DictionaryLookupMode = stringPreferencesKey("dictionary_lookup_mode")
        val DictionaryTapLookupEnabled = booleanPreferencesKey("dictionary_tap_lookup_enabled")
        // 划词翻译词典 prompt
        val DictionaryPrompt = stringPreferencesKey("dictionary_prompt")
        // 端侧 LLM 推理参数
        val LocalLlmCtxSize = intPreferencesKey("local_llm_ctx_size")
        val LocalLlmMaxNewTokens = intPreferencesKey("local_llm_max_new_tokens")
        val LocalLlmMirrorChoice = stringPreferencesKey("local_llm_mirror_choice")
        val LocalLlmMirror = stringPreferencesKey("local_llm_mirror_url")
        // DBNet 检测阈值：prob/score/gap 共用；unclip 按 Paddle/MangaOCR 分开。
        val DbnetProbThresh = floatPreferencesKey("dbnet_prob_thresh")
        val DbnetBoxScoreThresh = floatPreferencesKey("dbnet_box_score_thresh")
        val DbnetUnclipRatio = floatPreferencesKey("dbnet_unclip_ratio")
        val MangaOcrDbnetUnclipRatio = floatPreferencesKey("manga_ocr_dbnet_unclip_ratio")
        val BubbleClusterGap = intPreferencesKey("bubble_cluster_gap")
        val MangaOcrCropPaddingPx = intPreferencesKey("manga_ocr_crop_padding_px")
        val SharePromptMainEntryCount = intPreferencesKey("share_prompt_main_entry_count")
        val SharePromptShown = booleanPreferencesKey("share_prompt_shown")
        val MainStatusPresetSeen = booleanPreferencesKey("main_status_preset_seen")
        val MainPresetCarouselSeen = booleanPreferencesKey("main_preset_carousel_seen")
        val MainCaptureGallerySeen = booleanPreferencesKey("main_capture_gallery_seen")
    }

    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false }
    private val secretCodec = SettingsSecretCodec(secretCipher)
    private val credentialStringKeys = setOf(
        Keys.LibreKey, Keys.ApiKey, Keys.AnthropicApiKey, Keys.BaiduKey, Keys.BaiduSecret,
        Keys.TencentId, Keys.TencentKey, Keys.DeeplKey, Keys.DeeplCustomToken,
        Keys.NiuTransApiKey, Keys.NiuTransAppId, Keys.YoudaoAppKey, Keys.YoudaoAppSecret,
        Keys.PaddleAiStudioToken, Keys.VolcAccessKeyId, Keys.VolcSecretAccessKey,
        Keys.BaiduFanyiAppId, Keys.BaiduFanyiSecretKey, Keys.TtsHttpBearerToken,
        Keys.TtsVolcengineApiKey, Keys.TtsMiniMaxApiKey, Keys.TtsMimoApiKey,
    )
    private val credentialBindingKeys = credentialStringKeys + setOf(
        Keys.BaseUrl, Keys.AnthropicBaseUrl, Keys.LibreUrl, Keys.DeeplBaseUrl,
        Keys.TtsHttpBaseUrl, Keys.TtsVolcengineBaseUrl, Keys.TtsMiniMaxBaseUrl, Keys.TtsMimoBaseUrl,
    )
    private var defaultSettingsProvider: () -> Settings = {
        Settings(translatorEngine = TranslatorEngine.GOOGLE,
            targetLang = defaultTranslationTarget(android.content.res.Resources.getSystem().configuration.locales[0]))
    }
    private var defaultPromptProvider: () -> String = { context.getString(R.string.default_prompt) }
    private var defaultDictionaryPromptProvider: () -> String = {
        context.getString(R.string.default_dictionary_prompt)
    }
    private val secureStringKeys get() = protectedFields.keys

    internal val selectionSnapshots: Flow<TranslationSelectionSnapshot> = settingsStore.data
        .map { prefs -> TranslationSelectionSnapshot(prefs.toSettings(), TranslationSelectionRevision.read(prefs)) }
        .flowOn(Dispatchers.IO)

    val settings: Flow<Settings> = selectionSnapshots.map { it.settings }

    suspend fun get(): Settings = settings.first()

    suspend fun recordMainScreenEntryForSharePrompt(): Boolean {
        var eligibleToShow = false
        settingsStore.edit { prefs ->
            val decision = SharePromptPolicy.onMainScreenEntry(
                storedEntryCount = prefs[Keys.SharePromptMainEntryCount] ?: 0,
                promptAlreadyShown = prefs[Keys.SharePromptShown] ?: false,
            )
            prefs[Keys.SharePromptMainEntryCount] = decision.nextEntryCount
            eligibleToShow = decision.eligibleToShow
        }
        return eligibleToShow
    }

    suspend fun markSharePromptShown() {
        settingsStore.edit { prefs ->
            prefs[Keys.SharePromptShown] = true
        }
    }

    suspend fun hasSeenMainStatusPreset(): Boolean =
        settingsStore.data.first()[Keys.MainStatusPresetSeen] ?: false

    suspend fun markMainStatusPresetSeen() {
        settingsStore.edit { prefs ->
            prefs[Keys.MainStatusPresetSeen] = true
        }
    }

    suspend fun hasSeenMainPresetCarousel(): Boolean =
        settingsStore.data.first()[Keys.MainPresetCarouselSeen] ?: false

    suspend fun markMainPresetCarouselSeen() {
        settingsStore.edit { prefs ->
            prefs[Keys.MainPresetCarouselSeen] = true
        }
    }

    suspend fun hasSeenMainCaptureGallery(): Boolean =
        settingsStore.data.first()[Keys.MainCaptureGallerySeen] ?: false

    suspend fun markMainCaptureGallerySeen() {
        settingsStore.edit { prefs ->
            prefs[Keys.MainCaptureGallerySeen] = true
        }
    }

    internal fun setDefaultPromptProvidersForTest(
        prompt: () -> String,
        dictionaryPrompt: () -> String,
        defaults: () -> Settings = { Settings() },
    ) {
        defaultSettingsProvider = defaults
        defaultPromptProvider = prompt
        defaultDictionaryPromptProvider = dictionaryPrompt
    }

    suspend fun migratePlaintextSecretsIfNeeded(): Int {
        var migrated = 0
        settingsStore.edit { prefs ->
            secureStringKeys.forEach { key ->
                val raw = prefs[key] ?: return@forEach
                if (prefs.migrateLegacyValue(key, raw)) migrated++
            }
        }
        return migrated
    }

    internal suspend fun migrateBundledPromptsIfNeeded() {
        settingsStore.edit { prefs ->
            fun refresh(key: Preferences.Key<String>, originals: Map<String, String>, resource: Int) {
                val stored = prefs[key] ?: return
                val previous = secretCodec.decodeStored(stored) ?: return
                // Avoid copying or hashing long user-authored text during startup.
                if (previous.length > 2048) return
                val tag = originals[sha256Hex(previous.toByteArray())] ?: return
                // Preserve the template's language even if the UI has changed since setup.
                val config = Configuration(context.resources.configuration).apply {
                    setLocale(Locale.forLanguageTag(tag))
                }
                prefs.putSecure(key, context.createConfigurationContext(config).getString(resource))
            }
            refresh(Keys.Prompt, originalTranslationPrompts, R.string.default_prompt)
            refresh(Keys.DictionaryPrompt, originalDictionaryPrompts, R.string.default_dictionary_prompt)
        }
    }

    suspend fun migrateTextOrientationAutoDetectDefaultOnIfNeeded(): Boolean {
        var changed = false
        settingsStore.edit { prefs ->
            if (prefs[Keys.TextOrientAutoDefaultOnMigrated] == true) return@edit
            if (prefs[Keys.TextOrientAutoDetect] == false) {
                prefs[Keys.TextOrientAutoDetect] = true
                changed = true
            }
            prefs[Keys.TextOrientAutoDefaultOnMigrated] = true
        }
        return changed
    }

    suspend fun migrateRetiredMangaOcrAdvancedSettingsIfNeeded(): Boolean {
        var changed = false
        settingsStore.edit { prefs ->
            if (prefs[Keys.BubbleClusterGap]?.let {
                    MangaOcrAdvancedSettingsPolicy.effectiveBubbleClusterGap(it)
                } != prefs[Keys.BubbleClusterGap]
            ) {
                prefs[Keys.BubbleClusterGap] = MangaOcrAdvancedSettingsPolicy.BUBBLE_CLUSTER_GAP
                changed = true
            }
            if (prefs[Keys.MangaOcrCropPaddingPx]?.let {
                    MangaOcrAdvancedSettingsPolicy.effectiveCropPaddingPx(it)
                } != prefs[Keys.MangaOcrCropPaddingPx]
            ) {
                prefs[Keys.MangaOcrCropPaddingPx] = MangaOcrAdvancedSettingsPolicy.CROP_PADDING_PX
                changed = true
            }

            val storedPresets = prefs[Keys.TranslationPresets]
                ?.let(secretCodec::decodeStored)
                ?.takeIf(String::isNotBlank)
                ?.let { raw ->
                    runCatching { json.decodeFromString<List<TranslationPreset>>(raw) }
                        .getOrNull()
                }
            val normalizedPresets = storedPresets?.map(MangaOcrAdvancedSettingsPolicy::normalize)
            if (storedPresets != null && normalizedPresets != storedPresets) {
                prefs.putSecure(Keys.TranslationPresets, json.encodeToString(normalizedPresets))
                changed = true
            }
        }
        return changed
    }

    suspend fun migrateMangaOcrDetectorToV6SmallIfNeeded(): Boolean {
        var changed = false
        settingsStore.edit { prefs ->
            val engine = runCatching {
                OcrEngineKind.valueOf(prefs[Keys.OcrEngine].orEmpty())
            }.getOrDefault(Settings().ocrEngine)
            val storedVersion = runCatching {
                PaddleModelVersion.valueOf(prefs[Keys.PaddleVersion].orEmpty())
            }.getOrDefault(Settings().paddleModelVersion)
            val migratedVersion = MangaOcrModelPolicy.effectiveDetectorVersion(
                ocrEngine = engine,
                requestedVersion = storedVersion,
            )
            if (migratedVersion != storedVersion) {
                prefs[Keys.PaddleVersion] = migratedVersion.name
                changed = true
            }

            val storedPresets = prefs[Keys.TranslationPresets]
                ?.let(secretCodec::decodeStored)
                ?.takeIf(String::isNotBlank)
                ?.let { raw ->
                    runCatching { json.decodeFromString<List<TranslationPreset>>(raw) }
                        .getOrNull()
                }
            val normalizedPresets = storedPresets?.map(MangaOcrSettingsPolicy::normalize)
            if (storedPresets != null && normalizedPresets != storedPresets) {
                prefs.putSecure(Keys.TranslationPresets, json.encodeToString(normalizedPresets))
                changed = true
            }
        }
        return changed
    }

    /**
     * 任何用到 [Settings.captureRegion] 的入口都应该先调一次：把上次保存时屏幕尺寸跟当前
     * 屏幕尺寸比较，不同就按比例 rescale region 写回，更新 saved 字段。这样旋转屏幕时
     * 无论 Service 在没在跑、Activity 重建多少次，region 都保持「相对位置」语义一致。
     *
     * - 历史数据（saved=0）：当前作为新的 savedScreen 写回，region 不动（用户原来在哪屏幕方向
     *   保存的不知道，保守当成「当前方向就是原方向」）。
     * - savedScreen == currentScreen：不动。
     * - 不同：按 currentW/savedW、currentH/savedH 线性 rescale。
     *
     * 返回 rescale 后的 region（已经写回 DataStore）。
     */
    suspend fun rescaleCaptureRegionIfNeeded(currentW: Int, currentH: Int): CaptureRegion? =
        rescaleStoredRegion(Keys.Region, Keys.RegionSavedW, Keys.RegionSavedH, currentW, currentH)

    private suspend fun rescaleStoredRegion(
        regionKey: Preferences.Key<String>, widthKey: Preferences.Key<Int>, heightKey: Preferences.Key<Int>,
        width: Int, height: Int,
    ): CaptureRegion? = withContext(Dispatchers.IO) {
        if (width <= 0 || height <= 0) return@withContext null
        var scaled: CaptureRegion? = null
        settingsStore.edit { prefs ->
            val encoded = prefs[regionKey]?.takeIf(String::isNotBlank) ?: return@edit
            val region = runCatching { json.decodeFromString<CaptureRegion>(encoded) }.getOrNull() ?: return@edit
            val previousWidth = prefs[widthKey] ?: 0
            val previousHeight = prefs[heightKey] ?: 0
            if (previousWidth > 0 && previousHeight > 0 && (width != previousWidth || height != previousHeight)) {
                val x = width.toFloat() / previousWidth
                val y = height.toFloat() / previousHeight
                scaled = CaptureRegion(
                    (region.left * x).toInt().coerceIn(0, width), (region.top * y).toInt().coerceIn(0, height),
                    (region.right * x).toInt().coerceIn(0, width), (region.bottom * y).toInt().coerceIn(0, height),
                )
                prefs[regionKey] = json.encodeToString(checkNotNull(scaled))
            } else scaled = region
            prefs[widthKey] = width
            prefs[heightKey] = height
        }
        scaled
    }

    // Saving a drag or rotation only needs these local keys. Avoid a full settings
    // read, including decryption of all provider credentials, for every gesture.
    internal suspend fun setFloatingButtonPosition(x: Int, y: Int) {
        settingsStore.edit { prefs ->
            prefs[Keys.FloatingX] = x
            prefs[Keys.FloatingY] = y
        }
    }

    internal suspend fun setFloatingWindowPlacement(x: Int, y: Int, widthDp: Int, heightDp: Int) {
        settingsStore.edit { prefs ->
            prefs[Keys.FloatingWindowX] = x
            prefs[Keys.FloatingWindowY] = y
            prefs[Keys.FloatingWindowW] = widthDp
            prefs[Keys.FloatingWindowH] = heightDp
        }
    }

    internal suspend fun setFloatingWindowLocked(locked: Boolean) {
        settingsStore.edit { it[Keys.FloatingWindowLocked] = locked }
    }

    /** Region gestures must not decrypt/re-encrypt every credential and preset in Settings. */
    suspend fun setCaptureRegion(region: CaptureRegion?, screenWidth: Int, screenHeight: Int) =
        withContext(Dispatchers.IO) {
            require(screenWidth > 0 && screenHeight > 0)
            settingsStore.edit { prefs -> prefs.writeCaptureRegion(region, screenWidth, screenHeight) }
            Unit
        }

    private fun MutablePreferences.writeCaptureRegion(region: CaptureRegion?, width: Int, height: Int) {
        this[Keys.Region] = region?.let { json.encodeToString(it) }.orEmpty()
        this[Keys.RegionSavedW] = width
        this[Keys.RegionSavedH] = height
    }

    suspend fun rescaleWordSelectLastRegionIfNeeded(currentW: Int, currentH: Int) {
        if (currentW <= 0 || currentH <= 0) return
        rescaleStoredRegion(Keys.WordSelectLastRegion, Keys.WordSelectLastRegionSavedW, Keys.WordSelectLastRegionSavedH, currentW, currentH)
    }

    private fun MutablePreferences.putSecure(key: Preferences.Key<String>, value: String) {
        val encoded = if (key in credentialStringKeys) secretCodec.encryptCredential(value)
            else secretCodec.encryptPlainText(value)
        if (value.isNotEmpty() && secretCodec.isEncrypted(this[key].orEmpty()) && encoded == value) {
            throw SecureSettingsUnavailableException()
        }
        this[key] = encoded
    }

    private fun MutablePreferences.migrateLegacyValue(key: Preferences.Key<String>, stored: String): Boolean {
        if (!secretCodec.needsMigration(stored)) return false
        try {
            putSecure(key, stored)
        } catch (_: SecureSettingsUnavailableException) {
            // This value already existed in an older installation. Leave it in place
            // until secure storage recovers, without blocking unrelated preferences.
            return false
        }
        return this[key] != stored
    }

    // Kept outside both Settings and TranslationPreset: no export/diagnostic serializer sees these records.
    private fun presetCredentialKey(id: String) = stringPreferencesKey("local_preset_credentials_v1_$id")

    private fun Preferences.hasUnreadableBinding() = credentialBindingKeys.any { key ->
        val stored = this[key]
        stored != null && secretCodec.isEncrypted(stored) && secretCodec.decodeStored(stored) == null
    }

    private fun Preferences.presetCredentials(id: String, requireReadable: Boolean = false): PresetCredentialRecord? {
        val stored = this[presetCredentialKey(id)]?.takeIf(secretCodec::isEncrypted) ?: return null
        val raw = secretCodec.decodeStored(stored)
        if (raw == null) {
            if (requireReadable) throw SecureSettingsUnavailableException()
            return null
        }
        return runCatching { json.decodeFromString<PresetCredentialRecord>(raw) }.getOrNull()?.takeIf { it.ownerId == id }
    }

    private fun MutablePreferences.rememberCredentials(id: String, source: Settings, automatic: AutoOcrSettings? = null) {
        val record = PresetCredentialPolicy.capture(id, source, automatic)
        val previous = presetCredentials(id, requireReadable = true)
        if (previous == record) return
        if ((previous != null || record.groups.isNotEmpty()) && hasUnreadableBinding()) {
            throw SecureSettingsUnavailableException()
        }
        val key = presetCredentialKey(id)
        if (record.hasCredentials) {
            this[key] = secretCodec.encryptCredential(json.encodeToString(record))
        } else {
            remove(key)
        }
    }

    suspend fun saveTranslationPreset(preset: TranslationPreset, source: Settings? = null): TranslationPreset {
        require(!TranslationPresetCatalog.isBuiltIn(preset.id))
        return commitCustomPreset(source) { preset }
    }

    internal suspend fun createCurrentPreset(name: String, shortName: String): TranslationPreset {
        val requestedTitle = name.trim()
        val title = requestedTitle.ifEmpty { "Custom preset" }
        val abbreviation = shortName.trim().ifEmpty { requestedTitle.take(8).ifEmpty { "Custom" } }
        return commitCustomPreset { snapshot ->
            TranslationPresetCatalog.fromSettings(newCustomTranslationPresetId(), title, abbreviation, snapshot)
        }
    }

    private suspend fun commitCustomPreset(
        credentialSource: Settings? = null,
        profileFor: (Settings) -> TranslationPreset,
    ): TranslationPreset {
        lateinit var saved: TranslationPreset
        updateWithPreferences(explicitTranslationChoice = true) { snapshot, storage ->
            saved = profileFor(snapshot)
            val id = saved.id
            storage.rememberCredentials(id, credentialSource ?: snapshot)
            val selected = saved.applyTo(snapshot).copy(
                activeTranslationPresetId = id,
                translationPresets = TranslationPresetCatalog.upsertCustom(snapshot.translationPresets, saved),
            )
            PresetCredentialPolicy.apply(id, selected, storage.presetCredentials(id, requireReadable = true))
        }
        return saved
    }

    suspend fun duplicateTranslationPreset(id: String, name: String, shortName: String): TranslationPreset? =
        copyCustomPreset(id) { name to shortName }

    internal suspend fun copyEditorPreset(id: String, name: String, shortName: String): TranslationPreset? =
        copyCustomPreset(id) { original ->
            val title = name.trim().ifEmpty { "${original.name} Copy" }
            title to shortName.trim().ifEmpty { original.shortName }
        }

    private suspend fun copyCustomPreset(
        originalId: String,
        namesFor: (TranslationPreset) -> Pair<String, String>,
    ): TranslationPreset? {
        var duplicate: TranslationPreset? = null
        updateWithPreferences { snapshot, storage ->
            val original = TranslationPresetCatalog.find(snapshot.translationPresets, originalId)
                ?: return@updateWithPreferences null
            val (title, label) = namesFor(original)
            val id = newCustomTranslationPresetId()
            val profile = original.copy(id = id, name = title, shortName = label)
            val binding = storage.presetCredentials(originalId, requireReadable = true)?.copy(ownerId = id)
            storage[presetCredentialKey(id)] = binding?.let {
                secretCodec.encryptCredential(json.encodeToString(it))
            }.orEmpty()
            duplicate = profile
            snapshot.copy(translationPresets = TranslationPresetCatalog.upsertCustom(snapshot.translationPresets, profile))
        }
        return duplicate
    }

    internal suspend fun removeCustomPreset(id: String) {
        if (TranslationPresetCatalog.isBuiltIn(id)) return
        updateWithPreferences { snapshot, _ ->
            val retained = snapshot.translationPresets.filterNot { profile -> profile.id == id }
            val selected = snapshot.activeTranslationPresetId
            when {
                selected == id -> snapshot.copy(translationPresets = retained, activeTranslationPresetId = "")
                retained.size != snapshot.translationPresets.size -> snapshot.copy(translationPresets = retained)
                else -> null
            }
        }
    }

    suspend fun applyTranslationPreset(id: String, presetToSave: TranslationPreset? = null): Settings? {
        var found = false
        val committed = updateWithPreferences(readBack = true, explicitTranslationChoice = true) { current, prefs ->
            if (TranslationPresetCatalog.find(current.translationPresets, id) == null) {
                return@updateWithPreferences null
            }
            val prepared = if (presetToSave != null && !TranslationPresetCatalog.isBuiltIn(presetToSave.id)) {
                prefs.rememberCredentials(presetToSave.id, current)
                current.copy(translationPresets = TranslationPresetCatalog.upsertCustom(
                    current.translationPresets, presetToSave,
                ))
            } else current
            val preset = requireNotNull(TranslationPresetCatalog.find(prepared.translationPresets, id))
            found = true
            PresetCredentialPolicy.apply(
                id, preset.applyTo(prepared).copy(activeTranslationPresetId = id), prefs.presetCredentials(id, requireReadable = true),
            )
        }
        return committed.takeIf { found }
    }

    suspend fun updateAfterPresetImport(importedNames: Set<String>, transform: (Settings) -> Settings): Settings =
        updateImportedSettings(importedNames, rollback = null, transform = transform)

    internal suspend fun importPresetValues(
        imported: List<TranslationPreset>,
        rollback: SettingsImportRollback? = null,
    ): TranslationPresetImportResult {
        var result: TranslationPresetImportResult? = null
        updateImportedSettings(imported.mapTo(mutableSetOf()) { it.name }, rollback) { current ->
            val merged = TranslationPresetTransfer.mergeImportedPresets(current.translationPresets, imported)
            result = merged
            current.copy(translationPresets = merged.presets,
                activeTranslationPresetId = current.activeTranslationPresetId.takeIf { id ->
                    id.isNotBlank() && TranslationPresetCatalog.find(merged.presets, id) != null
                }.orEmpty())
        }
        return requireNotNull(result)
    }

    internal suspend fun updateImportedSettings(
        importedNames: Set<String>,
        rollback: SettingsImportRollback?,
        transform: (Settings) -> Settings,
    ): Settings = updateWithPreferences(readBack = true, rollback = rollback) { current, prefs ->
        val next = transform(current)
        val normalizedNames = importedNames.mapTo(mutableSetOf()) { it.trim().lowercase(java.util.Locale.ROOT) }
        val importedIds = next.translationPresets.filter {
            it.name.trim().lowercase(java.util.Locale.ROOT) in normalizedNames
        }.mapTo(mutableSetOf()) { it.id }
        importedIds.forEach { prefs.remove(presetCredentialKey(it)) }
        if (next.activeTranslationPresetId in importedIds) {
            PresetCredentialPolicy.apply(next.activeTranslationPresetId, next, null)
        } else next
    }

    internal suspend fun rollbackImportedSettings(rollback: SettingsImportRollback) =
        rollbackImportedSettingsInStore(rollback, settingsStore)

    /** The sole gate bypass: only the startup journal coordinator may restore these local values. */
    internal suspend fun recoverImportedSettings(changes: List<ImportPreferenceChange>) =
        rollbackImportedSettingsInStore(SettingsImportRollback.restoreToken(changes), rawSettingsStore)

    internal suspend fun importedFontReferencesForRecovery(): Set<String> = rawSettingsStore.data.first().toSettings().let {
        it.overlayFonts.mapTo(mutableSetOf()) { font -> font.fileName }.apply { add(it.overlayFontFileName) }
    }

    private suspend fun rollbackImportedSettingsInStore(rollback: SettingsImportRollback, store: DataStore<Preferences>) =
        withContext(Dispatchers.IO) {
            store.edit { prefs ->
                val before = prefs.toSettings()
                rollback.restore(prefs) { key, actual, expected ->
                    if (key == TranslationSelectionRevision.key) false
                    else if (actual == expected) true
                    else if (key in secureStringKeys && actual is String && expected is String) {
                        // An unrelated settings edit re-encrypts these values with a new
                        // nonce. Compare their content, without exporting either value.
                        val decoded = secretCodec.decodeStored(actual)
                        decoded != null && decoded == secretCodec.decodeStored(expected)
                    } else false
                }
                TranslationSelectionRevision.record(prefs, before, prefs.toSettings())
            }
            Unit
        }

    suspend fun rememberSnapshotCredentials(snapshot: TranslationPreset, source: Settings,
                                            automatic: AutoOcrSettings = AutoOcrSettings()) = withContext(Dispatchers.IO) {
        settingsStore.edit { it.rememberCredentials(snapshot.id, source, automatic) }
        Unit
    }

    suspend fun forgetSnapshotCredentials(id: String) = withContext(Dispatchers.IO) {
        settingsStore.edit { it.remove(presetCredentialKey(id)) }
        Unit
    }

    suspend fun settingsForSnapshot(snapshot: TranslationPreset,
                                    automatic: AutoOcrSettings = AutoOcrSettings()): Settings = withContext(Dispatchers.IO) {
        val prefs = settingsStore.data.first()
        // Old gallery tasks have no automatic routes. Never borrow today's refinements or their accounts.
        val selected = snapshot.applyTo(prefs.toSettings()).copy(autoOcr = automatic)
        PresetCredentialPolicy.apply(snapshot.id, selected, prefs.presetCredentials(snapshot.id), automatic)
    }

    suspend fun matchingCredentialPresetIds(source: Settings): Set<String> = withContext(Dispatchers.IO) {
        val prefs = settingsStore.data.first()
        TranslationPresetCatalog.all(prefs.toSettings().translationPresets).filter {
            PresetCredentialPolicy.matches(it.id, source, prefs.presetCredentials(it.id))
        }.mapTo(mutableSetOf()) { it.id }
    }

    private fun Preferences.secureString(
        key: Preferences.Key<String>,
        defaultValue: String
    ): String = this[key]?.let { secretCodec.decodeStored(it) } ?: defaultValue

    // A provider default is valid on first use. A stored but unreadable address must
    // never route the user's input or token to a different server.
    private fun Preferences.providerAddress(key: Preferences.Key<String>, default: String): String? {
        val stored = this[key] ?: return default
        return secretCodec.decodeStored(stored)
    }

    private fun Preferences.providerKey(key: Preferences.Key<String>, address: String?, default: String): String =
        if (address == null) "" else secureString(key, default)

    suspend fun update(transform: (Settings) -> Settings) {
        updateWithPreferences { current, _ -> transform(current) }
    }

    /** A confirmed choice supersedes pending model activation even when the value is already selected. */
    internal suspend fun selectTranslation(transform: (Settings) -> Settings) {
        updateWithPreferences(explicitTranslationChoice = true) { current, _ -> transform(current) }
    }

    internal suspend fun updateTranslationSelectionIfUnchanged(
        expected: TranslationSelectionSnapshot,
        requested: Settings,
    ) {
        updateWithPreferences { current, prefs ->
            if (expected.matches(current, TranslationSelectionRevision.read(prefs))) {
                current.copy(
                    translatorEngine = requested.translatorEngine,
                    sourceLang = requested.sourceLang,
                    targetLang = requested.targetLang,
                )
            } else null
        }
    }

    private class StoredField<T>(
        val load: (Preferences, Settings) -> T,
    )

    private object Fields {
        private val writers = ArrayList<(MutablePreferences, Settings) -> Unit>()

        fun write(prefs: MutablePreferences, settings: Settings) {
            for (writer in writers) writer(prefs, settings)
        }

        private fun <T> field(
            load: (Preferences, Settings) -> T,
            save: (MutablePreferences, Settings) -> Unit,
        ): StoredField<T> {
            writers.add(save)
            return StoredField(load)
        }

        private fun <T : Any> value(
            key: Preferences.Key<T>,
            pick: (Settings) -> T,
            normalize: (T) -> T = { it },
        ): StoredField<T> = field(
            { store, defaults -> normalize(store[key] ?: pick(defaults)) },
            { store, next -> store[key] = normalize(pick(next)) },
        )

        private inline fun <reified E : Enum<E>> choice(
            key: Preferences.Key<String>,
            noinline pick: (Settings) -> E,
            legacyKey: Preferences.Key<String>? = null,
            aliases: Map<String, E> = emptyMap(),
        ): StoredField<E> {
            val names = enumValues<E>().associateBy { it.name } + aliases
            return field(
                { store, defaults -> names[store[key] ?: legacyKey?.let { store[it] }] ?: pick(defaults) },
                { store, settings -> store[key] = pick(settings).name },
            )
        }

        private fun csv(key: Preferences.Key<String>, pick: (Settings) -> List<String>) = field(
            { store, defaults -> store[key]?.let { splitNames(it) } ?: pick(defaults) },
            { store, next -> store[key] = pick(next).joinToString(",") },
        )

        private fun splitNames(raw: String): List<String> =
            raw.splitToSequence(',').map(String::trim).filter(String::isNotEmpty).toList()

        private val olderLanguages = mapOf("AUTO" to "auto", "JA" to "ja", "ZH" to "zh-CN", "EN" to "en", "KO" to "ko")
        val sourceLang = field(
            { store, defaults -> (store[Keys.SourceLang] ?: defaults.sourceLang).let { olderLanguages[it] ?: it } },
            { store, settings -> store[Keys.SourceLang] = settings.sourceLang },
        )
        val ttsProvider = field(
            { store, defaults -> parseTtsProvider(store[Keys.TtsProvider].orEmpty(), defaults.ttsProvider) },
            { store, settings -> store[Keys.TtsProvider] = settings.ttsProvider.name },
        )
        val retryFailedTranslation = field(
            { store, defaults -> store[Keys.RetryFailedTranslation] ?: store[Keys.LegacyRetryEmptyTranslation] ?: defaults.retryFailedTranslation },
            { store, settings ->
                store[Keys.RetryFailedTranslation] = settings.retryFailedTranslation
                store.remove(Keys.LegacyRetryEmptyTranslation)
            },
        )
        val mangaSoundEffectsEnabled = field(
            { store, _ -> store[Keys.MangaSoundEffectsEnabled] ?: false },
            { store, settings -> store[Keys.MangaSoundEffectsEnabled] = settings.mangaSoundEffectsEnabled },
        )
        private val menuIds = MenuItemId.entries.associateBy { it.name }
        val floatingMenuItemOrder = field(
            { store, defaults ->
                val known = store[Keys.FloatingMenuOrder]?.let { raw -> splitNames(raw).mapNotNull(menuIds::get) }
                if (known.isNullOrEmpty()) defaults.floatingMenuItemOrder else FloatingMenu.normalizeOrder(known.distinct())
            },
            { store, settings -> store[Keys.FloatingMenuOrder] = settings.floatingMenuItemOrder.joinToString(",") { it.name } },
        )
        val customBorderStyle = choice(Keys.CustomBorderStyle, Settings::customBorderStyle, Keys.LegacyFloatingWindowBorderStyle)
        val renderMode = choice(Keys.RenderModeKey, Settings::renderMode, aliases = mapOf("BANNER" to RenderMode.FLOATING_WINDOW))
        val ttsMimoModel = choice(Keys.TtsMimoModel, Settings::ttsMimoModel)
        val pinnedLanguages = field(
            { store, defaults -> store[Keys.PinnedLangs]?.let { normalizedPinnedLanguages(splitNames(it)) } ?: defaults.pinnedLanguages },
            { store, next -> store[Keys.PinnedLangs] = normalizedPinnedLanguages(next.pinnedLanguages).joinToString(",") },
        )
        val mlKitRecentSourceLanguages = csv(Keys.MlKitRecentSourceLanguages, Settings::mlKitRecentSourceLanguages)
        val preprocess = field(
            { store, defaults ->
                val base = defaults.preprocess
                PreprocessOptions(store[Keys.Upscale] ?: base.upscale2x, store[Keys.Invert] ?: base.invert, store[Keys.Binarize] ?: base.binarize)
            },
            { store, settings ->
                val options = settings.preprocess
                store[Keys.Upscale] = options.upscale2x
                store[Keys.Invert] = options.invert
                store[Keys.Binarize] = options.binarize
            },
        )
        private val orientations = dev.clickn.translate.ocr.TextOrientation.entries.associateBy { it.name }
        val manualTextOrientation = field(
            { store, _ -> orientations[store[Keys.ManualTextOrient]] },
            { store, settings ->
                val orientation = settings.manualTextOrientation
                if (orientation == null) store.remove(Keys.ManualTextOrient) else store[Keys.ManualTextOrient] = orientation.name
            },
        )
        val model = value(Keys.Model, Settings::model)
        val anthropicModel = value(Keys.AnthropicModel, Settings::anthropicModel)
        val targetLang = value(Keys.TargetLang, Settings::targetLang)
        val ocrEngine = choice(Keys.OcrEngine, Settings::ocrEngine)
        val captureLoopIntervalMs = value(Keys.LoopInterval, Settings::captureLoopIntervalMs)
        val loopTriggerMode = choice(Keys.LoopTriggerMode, Settings::loopTriggerMode)
        val loopSkipSimilarFrames = value(Keys.LoopSkipSimilarFrames, Settings::loopSkipSimilarFrames)
        val loopTextRegionMode = choice(Keys.LoopTextRegionMode, Settings::loopTextRegionMode)
        val loopTranslateRegionOnly = value(Keys.LoopTranslateRegionOnly, Settings::loopTranslateRegionOnly)
        val developerOptionsEnabled = value(Keys.DeveloperOptionsEnabled, Settings::developerOptionsEnabled)
        val performanceOverlayEnabled = value(Keys.PerformanceOverlayEnabled, Settings::performanceOverlayEnabled)
        val ocrScreenshotSavingEnabled = value(Keys.OcrScreenshotSavingEnabled, Settings::ocrScreenshotSavingEnabled)
        val disableTranslationCache = value(Keys.DisableTranslationCache, Settings::disableTranslationCache)
        val batchCumulativeCompletionTimeEnabled = value(Keys.BatchCumulativeCompletionTimeEnabled, Settings::batchCumulativeCompletionTimeEnabled)
        val shareEntireScreen = value(Keys.ShareEntireScreen, Settings::shareEntireScreen)
        val translationContextMode = choice(Keys.TranslationContextMode, Settings::translationContextMode)
        val ocrRedBoxModeEnabled = value(Keys.OcrRedBoxModeEnabled, Settings::ocrRedBoxModeEnabled)
        val ocrRedBoxShowSourceText = value(Keys.OcrRedBoxShowSourceText, Settings::ocrRedBoxShowSourceText)
        val ocrRedBoxShowTranslation = value(Keys.OcrRedBoxShowTranslation, Settings::ocrRedBoxShowTranslation)
        val overlayStyleMode = choice(Keys.OverlayStyleMode, Settings::overlayStyleMode)
        val overlayTextSizeSp = value(Keys.TextSize, Settings::overlayTextSizeSp)
        val overlayAlpha = value(Keys.Alpha, Settings::overlayAlpha)
        val overlayFontFileName = value(Keys.OverlayFontFileName, Settings::overlayFontFileName)
        val overlayFontDisplayName = value(Keys.OverlayFontDisplayName, Settings::overlayFontDisplayName)
        val captureRegionSavedScreenW = value(Keys.RegionSavedW, Settings::captureRegionSavedScreenW)
        val captureRegionSavedScreenH = value(Keys.RegionSavedH, Settings::captureRegionSavedScreenH)
        val captureRegionBorderEnabled = value(Keys.RegionBorderEnabled, Settings::captureRegionBorderEnabled)
        val captureRegionHideOnCapture = value(Keys.RegionHideOnCapture, Settings::captureRegionHideOnCapture)
        val captureRegionBorderColor = value(Keys.RegionBorderColor, Settings::captureRegionBorderColor)
        val captureRegionBorderStyle = choice(Keys.RegionBorderStyle, Settings::captureRegionBorderStyle)
        val captureRegionAdjustmentEnabled = value(Keys.RegionAdjustmentEnabled, Settings::captureRegionAdjustmentEnabled)
        val streamingTranslate = value(Keys.Streaming, Settings::streamingTranslate)
        val ttsEnabled = value(Keys.TtsEnabled, Settings::ttsEnabled)
        val ttsVoice = value(Keys.TtsVoice, Settings::ttsVoice)
        val ttsEmotion = value(Keys.TtsEmotion, Settings::ttsEmotion)
        val ttsHttpResponseMode = choice(Keys.TtsHttpResponseMode, Settings::ttsHttpResponseMode)
        val ttsVolcengineResource = choice(Keys.TtsVolcengineResource, Settings::ttsVolcengineResource)
        val ttsVolcengineSpeaker = value(Keys.TtsVolcengineSpeaker, Settings::ttsVolcengineSpeaker)
        val ttsVolcengineModel = value(Keys.TtsVolcengineModel, Settings::ttsVolcengineModel)
        val ttsVolcengineContext = value(Keys.TtsVolcengineContext, Settings::ttsVolcengineContext)
        val ttsVolcengineToneFidelity = value(Keys.TtsVolcengineToneFidelity, Settings::ttsVolcengineToneFidelity)
        val ttsMiniMaxModel = choice(Keys.TtsMiniMaxModel, Settings::ttsMiniMaxModel)
        val ttsMiniMaxVoice = value(Keys.TtsMiniMaxVoice, Settings::ttsMiniMaxVoice)
        val ttsMiniMaxEmotion = value(Keys.TtsMiniMaxEmotion, Settings::ttsMiniMaxEmotion)
        val ttsMimoVoice = value(Keys.TtsMimoVoice, Settings::ttsMimoVoice)
        val ttsMimoVoiceSampleUri = value(Keys.TtsMimoVoiceSampleUri, Settings::ttsMimoVoiceSampleUri)
        val translationBlockInteractionMode = choice(Keys.TranslationBlockInteractionMode, Settings::translationBlockInteractionMode)
        val a11yVolumeTrigger = value(Keys.A11yVolume, Settings::a11yVolumeTrigger)
        val tencentRegion = value(Keys.TencentRegion, Settings::tencentRegion)
        val overlayPlacement = choice(Keys.Placement, Settings::overlayPlacement)
        val paddleModelVersion = choice(Keys.PaddleVersion, Settings::paddleModelVersion)
        val paddleDetectionProfile = choice(Keys.PaddleDetectionProfile, Settings::paddleDetectionProfile)
        val overlayOffsetX = value(Keys.OffsetX, Settings::overlayOffsetX)
        val overlayOffsetY = value(Keys.OffsetY, Settings::overlayOffsetY)
        val overlayTheme = choice(Keys.ThemeKey, Settings::overlayTheme)
        val customBgColor = value(Keys.CustomBg, Settings::customBgColor)
        val customFgColor = value(Keys.CustomFg, Settings::customFgColor)
        val customBorderColor = value(Keys.CustomBorder, Settings::customBorderColor)
        val customBorderWidth = value(Keys.CustomBorderW, Settings::customBorderWidth)
        val translatorEngine = choice(Keys.TranslatorEng, Settings::translatorEngine)
        val translationGlossaryEnabled = value(Keys.TranslationGlossaryEnabled, Settings::translationGlossaryEnabled)
        val sourcePreservationEnabled = value(Keys.SourcePreservationEnabled, Settings::sourcePreservationEnabled)
        val translationMemoryEnabled = value(Keys.TranslationMemoryEnabled, Settings::translationMemoryEnabled)
        val foregroundAppDetectionMode = choice(Keys.ForegroundAppDetectionMode, Settings::foregroundAppDetectionMode)
        val sendAppNameToTranslator = value(Keys.SendAppNameToTranslator, Settings::sendAppNameToTranslator)
        val deeplPro = value(Keys.DeeplPro, Settings::deeplPro)
        val deeplProtocol = choice(Keys.DeeplProtocol, Settings::deeplProtocol)
        val deeplBearerAuth = value(Keys.DeeplBearerAuth, Settings::deeplBearerAuth)
        val niuTransMode = choice(Keys.NiuTransMode, Settings::niuTransMode)
        val niuTransTermLibraryId = value(Keys.NiuTransTermLibraryId, Settings::niuTransTermLibraryId)
        val niuTransMemoryLibraryId = value(Keys.NiuTransMemoryLibraryId, Settings::niuTransMemoryLibraryId)
        val floatingButtonSizeDp = value(Keys.FloatingSize, Settings::floatingButtonSizeDp)
        val floatingButtonX = value(Keys.FloatingX, Settings::floatingButtonX)
        val floatingButtonY = value(Keys.FloatingY, Settings::floatingButtonY)
        val floatingButtonSnapToEdge = value(Keys.FloatingSnapEdge, Settings::floatingButtonSnapToEdge)
        val floatingButtonAutoDock = value(Keys.FloatingAutoDock, Settings::floatingButtonAutoDock)
        val floatingButtonDockInsetDp = value(Keys.FloatingDockInset, Settings::floatingButtonDockInsetDp)
        val floatingWindowX = value(Keys.FloatingWindowX, Settings::floatingWindowX)
        val floatingWindowY = value(Keys.FloatingWindowY, Settings::floatingWindowY)
        val floatingWindowWidthDp = value(Keys.FloatingWindowW, Settings::floatingWindowWidthDp)
        val floatingWindowHeightDp = value(Keys.FloatingWindowH, Settings::floatingWindowHeightDp)
        val floatingWindowContentMode = choice(Keys.FloatingWindowContentMode, Settings::floatingWindowContentMode)
        val floatingWindowLocked = value(Keys.FloatingWindowLocked, Settings::floatingWindowLocked)
        val floatingWindowAutoHideWhenObstructing = value(Keys.FloatingWindowAutoHideWhenObstructing, Settings::floatingWindowAutoHideWhenObstructing)
        val overlayAllowWrap = value(Keys.OverlayWrap, Settings::overlayAllowWrap)
        val overlayAvoidCollision = value(Keys.OverlayCollision, Settings::overlayAvoidCollision)
        val baiduOcrEndpoint = choice(Keys.BaiduEndpoint, Settings::baiduOcrEndpoint)
        val baiduOcrLanguage = choice(Keys.BaiduLanguage, Settings::baiduOcrLanguage)
        val tencentOcrEndpoint = choice(Keys.TencentEndpoint, Settings::tencentOcrEndpoint)
        val tencentOcrLanguage = choice(Keys.TencentLanguage, Settings::tencentOcrLanguage)
        val apiTimeoutSeconds = value(Keys.ApiTimeoutSec, Settings::apiTimeoutSeconds)
        val mergeAdjacentBlocks = value(Keys.MergeAdjacent, Settings::mergeAdjacentBlocks)
        val mergeStrength = choice(Keys.MergeStrengthKey, Settings::mergeStrength)
        val textOrientationAutoDetect = value(Keys.TextOrientAutoDetect, Settings::textOrientationAutoDetect)
        val captureContentOrientation = choice(Keys.CaptureContentOrientation, Settings::captureContentOrientation)
        val volcRegion = value(Keys.VolcRegion, Settings::volcRegion)
        val activeTranslationPresetId = value(Keys.ActiveTranslationPresetId, Settings::activeTranslationPresetId)
        val floatingButtonSkill = choice(Keys.FloatingSkillKey, Settings::floatingButtonSkill)
        val inputTranslationDoubleAction = choice(Keys.InputTranslationDoubleAction, Settings::inputTranslationDoubleAction)
        val wordSelectPreciseAdjust = value(Keys.WordSelectPreciseAdjust, Settings::wordSelectPreciseAdjust)
        val wordSelectCardMode = value(Keys.WordSelectCardMode, Settings::wordSelectCardMode)
        val wordSelectExtractOnly = value(Keys.WordSelectExtractOnly, Settings::wordSelectExtractOnly)
        val wordSelectRememberRegion = value(Keys.WordSelectRememberRegion, Settings::wordSelectRememberRegion)
        val wordSelectLastRegionSavedScreenW = value(Keys.WordSelectLastRegionSavedW, Settings::wordSelectLastRegionSavedScreenW)
        val wordSelectLastRegionSavedScreenH = value(Keys.WordSelectLastRegionSavedH, Settings::wordSelectLastRegionSavedScreenH)
        val dictionaryLookupMode = choice(Keys.DictionaryLookupMode, Settings::dictionaryLookupMode)
        val dictionaryTapLookupEnabled = value(Keys.DictionaryTapLookupEnabled, Settings::dictionaryTapLookupEnabled)
        val localLlmContextSize = value(Keys.LocalLlmCtxSize, Settings::localLlmContextSize)
        val localLlmMaxNewTokens = value(Keys.LocalLlmMaxNewTokens, Settings::localLlmMaxNewTokens)
        val localLlmMirror = choice(Keys.LocalLlmMirrorChoice, Settings::localLlmMirror)
        val dbnetProbThresh = value(Keys.DbnetProbThresh, Settings::dbnetProbThresh)
        val dbnetBoxScoreThresh = value(Keys.DbnetBoxScoreThresh, Settings::dbnetBoxScoreThresh)
        val dbnetUnclipRatio = value(Keys.DbnetUnclipRatio, Settings::dbnetUnclipRatio)
        val mangaOcrDbnetUnclipRatio = value(Keys.MangaOcrDbnetUnclipRatio, Settings::mangaOcrDbnetUnclipRatio)
        val loopTextStableDurationMs = value(Keys.LoopTextStableDuration, Settings::loopTextStableDurationMs, ::normalizeLoopTextStableDuration)
        val loopFrameSimilarityThreshold = value(Keys.LoopFrameSimilarityThreshold, Settings::loopFrameSimilarityThreshold, ::normalizeLoopFrameSimilarity)
        val captureRegionBorderWidthDp = value(Keys.RegionBorderWidth, Settings::captureRegionBorderWidthDp, ::normalizedCaptureRegionBorderWidthDp)
        val floatingButtonAlpha = value(Keys.FloatingAlpha, Settings::floatingButtonAlpha, ::normalizedFloatingButtonAlpha)
        val arcMenuPageSize = value(Keys.ArcMenuPageSize, Settings::arcMenuPageSize, FloatingMenu::coercePageSize)
        val ttsSpeed = value(Keys.TtsSpeed, Settings::ttsSpeed, { it.coerceIn(0.25f, 4f) })
        val ttsPitch = value(Keys.TtsPitch, Settings::ttsPitch, { it.coerceIn(0.25f, 4f) })
        val ttsGainDb = value(Keys.TtsGainDb, Settings::ttsGainDb, { it.coerceIn(MIN_TTS_PLAYBACK_GAIN_DB, MAX_TTS_PLAYBACK_GAIN_DB) })
        val ttsVolcenginePitch = value(Keys.TtsVolcenginePitch, Settings::ttsVolcenginePitch, { it.coerceIn(-12, 12) })
        val ttsMiniMaxPitch = value(Keys.TtsMiniMaxPitch, Settings::ttsMiniMaxPitch, { it.coerceIn(-12, 12) })
        val ttsMiniMaxSpeed = value(Keys.TtsMiniMaxSpeed, Settings::ttsMiniMaxSpeed, { it.coerceIn(0.5f, 2f) })
    }

    private inline fun <reified T> decodePreference(raw: String?): T? {
        if (raw.isNullOrBlank()) return null
        return try {
            json.decodeFromString<T>(raw)
        } catch (_: IllegalArgumentException) {
            null
        }
    }

    private fun MutablePreferences.writeStructured(settings: Settings) {
        this[Keys.AutoOcr] = json.encodeToString(settings.autoOcr.normalized())
        this[Keys.OverlayTextStyle] = json.encodeToString(settings.overlayTextStyle.normalized())
        this[Keys.OverlayFonts] = json.encodeToString(OverlayFontPolicy.normalizeImportedFonts(settings.overlayFonts))
        fun region(value: CaptureRegion?) = value?.let { json.encodeToString(it) }.orEmpty()
        this[Keys.Region] = region(settings.captureRegion)
        this[Keys.WordSelectLastRegion] = region(settings.wordSelectLastRegion)
        this[Keys.TtsMimoPresetInstruction] = settings.ttsMimoInstruction
        this[Keys.TtsMimoVoiceDesignPrompt] = settings.ttsMimoVoiceDesignPrompt
        this[Keys.TtsMimoVoiceCloneInstruction] = settings.ttsMimoVoiceCloneInstruction
        remove(Keys.TtsMimoInstruction)
        val plan = resolveTranslationOutputSettings(settings.translationOutputFollowRecognition,
            settings.translationOutputLayout, settings.translationOutputDirection)
        this[Keys.TranslationOutputFollowRecognition] = plan.followRecognition
        this[Keys.TranslationOutputLayout] = plan.layout.name
        this[Keys.TranslationOutputDirection] = plan.direction.name
        this[Keys.BubbleClusterGap] = MangaOcrAdvancedSettingsPolicy.BUBBLE_CLUSTER_GAP
        this[Keys.MangaOcrCropPaddingPx] = MangaOcrAdvancedSettingsPolicy.CROP_PADDING_PX
    }

    private val protectedFields = mapOf<Preferences.Key<String>, (Settings) -> String>(
        Keys.BaseUrl to Settings::baseUrl,
        Keys.ApiKey to Settings::apiKey,
        Keys.AnthropicBaseUrl to Settings::anthropicBaseUrl,
        Keys.AnthropicApiKey to Settings::anthropicApiKey,
        Keys.Prompt to Settings::promptTemplate,
        Keys.TtsHttpBaseUrl to Settings::ttsHttpBaseUrl,
        Keys.TtsHttpBearerToken to Settings::ttsHttpBearerToken,
        Keys.TtsVolcengineBaseUrl to Settings::ttsVolcengineBaseUrl,
        Keys.TtsVolcengineApiKey to Settings::ttsVolcengineApiKey,
        Keys.TtsMiniMaxBaseUrl to Settings::ttsMiniMaxBaseUrl,
        Keys.TtsMiniMaxApiKey to Settings::ttsMiniMaxApiKey,
        Keys.TtsMimoBaseUrl to Settings::ttsMimoBaseUrl,
        Keys.TtsMimoApiKey to Settings::ttsMimoApiKey,
        Keys.BaiduKey to Settings::baiduOcrApiKey,
        Keys.BaiduSecret to Settings::baiduOcrSecretKey,
        Keys.TencentId to Settings::tencentSecretId,
        Keys.TencentKey to Settings::tencentSecretKey,
        Keys.PaddleMirror to Settings::paddleModelMirrorUrl,
        Keys.MangaOcrMirror to Settings::mangaOcrModelMirrorUrl,
        Keys.OrientationModelMirror to Settings::orientationModelMirrorUrl,
        Keys.LingvaUrl to Settings::lingvaBaseUrl,
        Keys.LibreUrl to Settings::libreTranslateBaseUrl,
        Keys.LibreKey to Settings::libreTranslateApiKey,
        Keys.MyMemoryEmail to Settings::myMemoryEmail,
        Keys.DeeplKey to Settings::deeplApiKey,
        Keys.DeeplBaseUrl to Settings::deeplBaseUrl,
        Keys.DeeplCustomToken to Settings::deeplCustomToken,
        Keys.NiuTransApiKey to Settings::niuTransApiKey,
        Keys.NiuTransAppId to Settings::niuTransAppId,
        Keys.UmiOcrBaseUrl to Settings::umiOcrBaseUrl,
        Keys.LunaOcrBaseUrl to Settings::lunaOcrBaseUrl,
        Keys.PaddleAiStudioToken to Settings::paddleAiStudioToken,
        Keys.YoudaoAppKey to Settings::youdaoAppKey,
        Keys.YoudaoAppSecret to Settings::youdaoAppSecret,
        Keys.VolcAccessKeyId to Settings::volcAccessKeyId,
        Keys.VolcSecretAccessKey to Settings::volcSecretAccessKey,
        Keys.BaiduFanyiAppId to Settings::baiduFanyiAppId,
        Keys.BaiduFanyiSecretKey to Settings::baiduFanyiSecretKey,
        Keys.DictionaryPrompt to Settings::dictionaryPrompt,
        Keys.LocalLlmMirror to Settings::localLlmMirrorUrl,
        Keys.OpenAiRequestOptions to { json.encodeToString(it.openAiRequestOptions.normalized()) },
        Keys.CleartextHosts to { CleartextHostPolicy.normalize(it.cleartextAllowedHosts).joinToString("\n") },
        Keys.TranslationPresets to { settings ->
            json.encodeToString(settings.translationPresets.filterNot { TranslationPresetCatalog.isBuiltIn(it.id) }
                .map(MangaOcrAdvancedSettingsPolicy::normalize))
        },
    )

    private fun MutablePreferences.writeProtectedFields(previous: Settings, next: Settings) {
        val locked by lazy(LazyThreadSafetyMode.NONE) { hasUnreadableBinding() }
        for ((key, encode) in protectedFields) {
            val candidate = encode(next)
            val existing = this[key]
            val changed = candidate != encode(previous)
            if (changed && locked) throw SecureSettingsUnavailableException()
            if (existing != null) {
                if (!changed && key in credentialStringKeys) {
                    migrateLegacyValue(key, existing)
                    continue
                }
                if (secretCodec.isEncrypted(existing)) {
                    if (!changed) continue
                    if (secretCodec.decodeStored(existing) == null) throw SecureSettingsUnavailableException()
                }
            }
            putSecure(key, candidate)
        }
    }

    private suspend fun updateWithPreferences(
        readBack: Boolean = false,
        rollback: SettingsImportRollback? = null,
        explicitTranslationChoice: Boolean = false,
        transform: (Settings, MutablePreferences) -> Settings?,
    ): Settings = withContext(Dispatchers.IO) {
        lateinit var result: Settings
        settingsStore.edit { prefs ->
            val oldPreferences = rollback?.let { prefs.asMap().toMap() }
            val current = prefs.toSettings()
            val change = transform(current, prefs)
            if (change == null) {
                result = current
                return@edit
            }
            val next = MangaOcrSettingsPolicy.normalize(
                if (translationLanguageCodesConflict(change.sourceLang, change.targetLang))
                    change.copy(sourceLang = current.sourceLang, targetLang = current.targetLang) else change,
            )
            if (current.translationPresets !== next.translationPresets) {
                val keep = next.translationPresets.mapTo(HashSet()) { it.id }
                for (profile in current.translationPresets) {
                    if (profile.id !in keep) prefs.remove(presetCredentialKey(profile.id))
                }
            }
            prefs.writeProtectedFields(current, next)
            Fields.write(prefs, next)
            prefs.writeStructured(next)
            result = if (readBack) prefs.toSettings() else next
            if (oldPreferences != null) rollback.record(oldPreferences, prefs.asMap().toMap())
            TranslationSelectionRevision.record(prefs, current, next, explicitTranslationChoice)
        }
        result
    }

    private fun Preferences.toSettings(): Settings {
        val defaults = defaultSettingsProvider()
        fun <T> read(property: StoredField<T>) = property.load(this, defaults)
        val output = resolveTranslationOutputSettings(
            this[Keys.TranslationOutputFollowRecognition],
            TranslationOutputLayout.entries.firstOrNull { it.name == this[Keys.TranslationOutputLayout] } ?: defaults.translationOutputLayout,
            TranslationOutputDirection.entries.firstOrNull { it.name == this[Keys.TranslationOutputDirection] } ?: defaults.translationOutputDirection,
        )
        val mimoModel = read(Fields.ttsMimoModel)
        val instructions = resolveMimoInstructionValues(mimoModel, this[Keys.TtsMimoInstruction],
            this[Keys.TtsMimoPresetInstruction], this[Keys.TtsMimoVoiceDesignPrompt], this[Keys.TtsMimoVoiceCloneInstruction])
        val baseUrl = providerAddress(Keys.BaseUrl, defaults.baseUrl)
        val anthropicBaseUrl = providerAddress(Keys.AnthropicBaseUrl, defaults.anthropicBaseUrl)
        val ttsHttpBaseUrl = providerAddress(Keys.TtsHttpBaseUrl, defaults.ttsHttpBaseUrl)
        val ttsVolcengineBaseUrl = providerAddress(Keys.TtsVolcengineBaseUrl, defaults.ttsVolcengineBaseUrl)
        val ttsMiniMaxBaseUrl = providerAddress(Keys.TtsMiniMaxBaseUrl, defaults.ttsMiniMaxBaseUrl)
        val ttsMimoBaseUrl = providerAddress(Keys.TtsMimoBaseUrl, defaults.ttsMimoBaseUrl)
        val libreTranslateBaseUrl = providerAddress(Keys.LibreUrl, defaults.libreTranslateBaseUrl)
        val deeplBaseUrl = providerAddress(Keys.DeeplBaseUrl, defaults.deeplBaseUrl)
        val lingvaBaseUrl = providerAddress(Keys.LingvaUrl, defaults.lingvaBaseUrl)
        val storedProfiles = secureString(Keys.TranslationPresets, "")
        val profiles = if (storedProfiles.isBlank()) defaults.translationPresets else
            decodePreference<List<TranslationPreset>>(storedProfiles).orEmpty().filterNot { TranslationPresetCatalog.isBuiltIn(it.id) }

        // Settings supplies empty runtimeTranslationContext, runtimeTranslationPromptContext,
        // runtimeTranslationVisualContext, runtimeTranslationScopePackage and runtimeTranslationScopeLabel for each read.
        return MangaOcrSettingsPolicy.normalize(Settings(
            deeplPro = read(Fields.deeplPro),
            floatingMenuItemOrder = read(Fields.floatingMenuItemOrder),
            wordSelectCardMode = read(Fields.wordSelectCardMode),
            dictionaryTapLookupEnabled = read(Fields.dictionaryTapLookupEnabled),
            loopTextStableDurationMs = read(Fields.loopTextStableDurationMs),
            model = read(Fields.model),
            ttsMiniMaxEmotion = read(Fields.ttsMiniMaxEmotion),
            localLlmContextSize = read(Fields.localLlmContextSize),
            overlayAllowWrap = read(Fields.overlayAllowWrap),
            dbnetProbThresh = read(Fields.dbnetProbThresh),
            dbnetUnclipRatio = read(Fields.dbnetUnclipRatio),
            ttsMiniMaxSpeed = read(Fields.ttsMiniMaxSpeed),
            captureRegionBorderColor = read(Fields.captureRegionBorderColor),
            captureRegionAdjustmentEnabled = read(Fields.captureRegionAdjustmentEnabled),
            floatingButtonDockInsetDp = read(Fields.floatingButtonDockInsetDp),
            translationBlockInteractionMode = read(Fields.translationBlockInteractionMode),
            mergeAdjacentBlocks = read(Fields.mergeAdjacentBlocks),
            niuTransTermLibraryId = read(Fields.niuTransTermLibraryId),
            captureContentOrientation = read(Fields.captureContentOrientation),
            textOrientationAutoDetect = read(Fields.textOrientationAutoDetect),
            mangaSoundEffectsEnabled = read(Fields.mangaSoundEffectsEnabled),
            pinnedLanguages = read(Fields.pinnedLanguages),
            batchCumulativeCompletionTimeEnabled = read(Fields.batchCumulativeCompletionTimeEnabled),
            overlayTheme = read(Fields.overlayTheme),
            translationGlossaryEnabled = read(Fields.translationGlossaryEnabled),
            floatingWindowY = read(Fields.floatingWindowY),
            ttsSpeed = read(Fields.ttsSpeed),
            wordSelectExtractOnly = read(Fields.wordSelectExtractOnly),
            overlayAlpha = read(Fields.overlayAlpha),
            niuTransMemoryLibraryId = read(Fields.niuTransMemoryLibraryId),
            ttsHttpResponseMode = read(Fields.ttsHttpResponseMode),
            wordSelectRememberRegion = read(Fields.wordSelectRememberRegion),
            dictionaryLookupMode = read(Fields.dictionaryLookupMode),
            targetLang = read(Fields.targetLang),
            arcMenuPageSize = read(Fields.arcMenuPageSize),
            ocrRedBoxModeEnabled = read(Fields.ocrRedBoxModeEnabled),
            loopTextRegionMode = read(Fields.loopTextRegionMode),
            floatingButtonAlpha = read(Fields.floatingButtonAlpha),
            tencentRegion = read(Fields.tencentRegion),
            ttsMimoVoice = read(Fields.ttsMimoVoice),
            ttsVolcengineResource = read(Fields.ttsVolcengineResource),
            sourcePreservationEnabled = read(Fields.sourcePreservationEnabled),
            a11yVolumeTrigger = read(Fields.a11yVolumeTrigger),
            ocrRedBoxShowTranslation = read(Fields.ocrRedBoxShowTranslation),
            floatingButtonSizeDp = read(Fields.floatingButtonSizeDp),
            floatingWindowHeightDp = read(Fields.floatingWindowHeightDp),
            floatingButtonY = read(Fields.floatingButtonY),
            mlKitRecentSourceLanguages = read(Fields.mlKitRecentSourceLanguages),
            mergeStrength = read(Fields.mergeStrength),
            floatingWindowLocked = read(Fields.floatingWindowLocked),
            deeplProtocol = read(Fields.deeplProtocol),
            ttsMiniMaxModel = read(Fields.ttsMiniMaxModel),
            ttsVolcengineModel = read(Fields.ttsVolcengineModel),
            floatingWindowX = read(Fields.floatingWindowX),
            floatingButtonX = read(Fields.floatingButtonX),
            loopSkipSimilarFrames = read(Fields.loopSkipSimilarFrames),
            disableTranslationCache = read(Fields.disableTranslationCache),
            wordSelectPreciseAdjust = read(Fields.wordSelectPreciseAdjust),
            volcRegion = read(Fields.volcRegion),
            paddleDetectionProfile = read(Fields.paddleDetectionProfile),
            loopTriggerMode = read(Fields.loopTriggerMode),
            overlayTextSizeSp = read(Fields.overlayTextSizeSp),
            retryFailedTranslation = read(Fields.retryFailedTranslation),
            ttsGainDb = read(Fields.ttsGainDb),
            developerOptionsEnabled = read(Fields.developerOptionsEnabled),
            overlayOffsetY = read(Fields.overlayOffsetY),
            streamingTranslate = read(Fields.streamingTranslate),
            wordSelectLastRegionSavedScreenW = read(Fields.wordSelectLastRegionSavedScreenW),
            overlayFontFileName = read(Fields.overlayFontFileName),
            ocrRedBoxShowSourceText = read(Fields.ocrRedBoxShowSourceText),
            overlayPlacement = read(Fields.overlayPlacement),
            customBgColor = read(Fields.customBgColor),
            ttsVolcengineSpeaker = read(Fields.ttsVolcengineSpeaker),
            activeTranslationPresetId = read(Fields.activeTranslationPresetId),
            floatingButtonSkill = read(Fields.floatingButtonSkill),
            sourceLang = read(Fields.sourceLang),
            tencentOcrLanguage = read(Fields.tencentOcrLanguage),
            ttsVoice = read(Fields.ttsVoice),
            floatingButtonAutoDock = read(Fields.floatingButtonAutoDock),
            mangaOcrDbnetUnclipRatio = read(Fields.mangaOcrDbnetUnclipRatio),
            renderMode = read(Fields.renderMode),
            localLlmMaxNewTokens = read(Fields.localLlmMaxNewTokens),
            translatorEngine = read(Fields.translatorEngine),
            ttsMiniMaxPitch = read(Fields.ttsMiniMaxPitch),
            customFgColor = read(Fields.customFgColor),
            floatingButtonSnapToEdge = read(Fields.floatingButtonSnapToEdge),
            floatingWindowContentMode = read(Fields.floatingWindowContentMode),
            tencentOcrEndpoint = read(Fields.tencentOcrEndpoint),
            loopTranslateRegionOnly = read(Fields.loopTranslateRegionOnly),
            ttsEmotion = read(Fields.ttsEmotion),
            translationMemoryEnabled = read(Fields.translationMemoryEnabled),
            floatingWindowAutoHideWhenObstructing = read(Fields.floatingWindowAutoHideWhenObstructing),
            ttsVolcengineToneFidelity = read(Fields.ttsVolcengineToneFidelity),
            ttsMiniMaxVoice = read(Fields.ttsMiniMaxVoice),
            manualTextOrientation = read(Fields.manualTextOrientation),
            translationContextMode = read(Fields.translationContextMode),
            baiduOcrEndpoint = read(Fields.baiduOcrEndpoint),
            ttsEnabled = read(Fields.ttsEnabled),
            captureRegionSavedScreenW = read(Fields.captureRegionSavedScreenW),
            niuTransMode = read(Fields.niuTransMode),
            dbnetBoxScoreThresh = read(Fields.dbnetBoxScoreThresh),
            captureRegionBorderStyle = read(Fields.captureRegionBorderStyle),
            floatingWindowWidthDp = read(Fields.floatingWindowWidthDp),
            overlayAvoidCollision = read(Fields.overlayAvoidCollision),
            overlayFontDisplayName = read(Fields.overlayFontDisplayName),
            loopFrameSimilarityThreshold = read(Fields.loopFrameSimilarityThreshold),
            ttsProvider = read(Fields.ttsProvider),
            customBorderColor = read(Fields.customBorderColor),
            customBorderWidth = read(Fields.customBorderWidth),
            foregroundAppDetectionMode = read(Fields.foregroundAppDetectionMode),
            overlayStyleMode = read(Fields.overlayStyleMode),
            ttsMimoVoiceSampleUri = read(Fields.ttsMimoVoiceSampleUri),
            preprocess = read(Fields.preprocess),
            anthropicModel = read(Fields.anthropicModel),
            paddleModelVersion = read(Fields.paddleModelVersion),
            baiduOcrLanguage = read(Fields.baiduOcrLanguage),
            shareEntireScreen = read(Fields.shareEntireScreen),
            inputTranslationDoubleAction = read(Fields.inputTranslationDoubleAction),
            deeplBearerAuth = read(Fields.deeplBearerAuth),
            overlayOffsetX = read(Fields.overlayOffsetX),
            sendAppNameToTranslator = read(Fields.sendAppNameToTranslator),
            wordSelectLastRegionSavedScreenH = read(Fields.wordSelectLastRegionSavedScreenH),
            captureRegionSavedScreenH = read(Fields.captureRegionSavedScreenH),
            ocrEngine = read(Fields.ocrEngine),
            captureRegionHideOnCapture = read(Fields.captureRegionHideOnCapture),
            ocrScreenshotSavingEnabled = read(Fields.ocrScreenshotSavingEnabled),
            ttsPitch = read(Fields.ttsPitch),
            captureLoopIntervalMs = read(Fields.captureLoopIntervalMs),
            customBorderStyle = read(Fields.customBorderStyle),
            ttsVolcengineContext = read(Fields.ttsVolcengineContext),
            apiTimeoutSeconds = read(Fields.apiTimeoutSeconds),
            ttsVolcenginePitch = read(Fields.ttsVolcenginePitch),
            captureRegionBorderWidthDp = read(Fields.captureRegionBorderWidthDp),
            localLlmMirror = read(Fields.localLlmMirror),
            performanceOverlayEnabled = read(Fields.performanceOverlayEnabled),
            captureRegionBorderEnabled = read(Fields.captureRegionBorderEnabled),
            baseUrl = baseUrl.orEmpty(),
            anthropicBaseUrl = anthropicBaseUrl.orEmpty(),
            ttsHttpBaseUrl = ttsHttpBaseUrl.orEmpty(),
            ttsVolcengineBaseUrl = ttsVolcengineBaseUrl.orEmpty(),
            ttsMiniMaxBaseUrl = ttsMiniMaxBaseUrl.orEmpty(),
            ttsMimoBaseUrl = ttsMimoBaseUrl.orEmpty(),
            libreTranslateBaseUrl = libreTranslateBaseUrl.orEmpty(),
            deeplBaseUrl = deeplBaseUrl.orEmpty(),
            lingvaBaseUrl = lingvaBaseUrl.orEmpty(),
            apiKey = providerKey(Keys.ApiKey, baseUrl, defaults.apiKey),
            anthropicApiKey = providerKey(Keys.AnthropicApiKey, anthropicBaseUrl, defaults.anthropicApiKey),
            ttsHttpBearerToken = providerKey(Keys.TtsHttpBearerToken, ttsHttpBaseUrl, defaults.ttsHttpBearerToken),
            ttsVolcengineApiKey = providerKey(Keys.TtsVolcengineApiKey, ttsVolcengineBaseUrl, defaults.ttsVolcengineApiKey),
            ttsMiniMaxApiKey = providerKey(Keys.TtsMiniMaxApiKey, ttsMiniMaxBaseUrl, defaults.ttsMiniMaxApiKey),
            ttsMimoApiKey = providerKey(Keys.TtsMimoApiKey, ttsMimoBaseUrl, defaults.ttsMimoApiKey),
            libreTranslateApiKey = providerKey(Keys.LibreKey, libreTranslateBaseUrl, defaults.libreTranslateApiKey),
            deeplApiKey = providerKey(Keys.DeeplKey, deeplBaseUrl, defaults.deeplApiKey),
            deeplCustomToken = providerKey(Keys.DeeplCustomToken, deeplBaseUrl, defaults.deeplCustomToken),
            promptTemplate = secureString(Keys.Prompt, defaultPromptProvider()),
            baiduOcrApiKey = secureString(Keys.BaiduKey, defaults.baiduOcrApiKey),
            baiduOcrSecretKey = secureString(Keys.BaiduSecret, defaults.baiduOcrSecretKey),
            tencentSecretId = secureString(Keys.TencentId, defaults.tencentSecretId),
            tencentSecretKey = secureString(Keys.TencentKey, defaults.tencentSecretKey),
            paddleModelMirrorUrl = secureString(Keys.PaddleMirror, defaults.paddleModelMirrorUrl),
            mangaOcrModelMirrorUrl = secureString(Keys.MangaOcrMirror, defaults.mangaOcrModelMirrorUrl),
            orientationModelMirrorUrl = secureString(Keys.OrientationModelMirror, defaults.orientationModelMirrorUrl),
            myMemoryEmail = secureString(Keys.MyMemoryEmail, defaults.myMemoryEmail),
            niuTransApiKey = secureString(Keys.NiuTransApiKey, defaults.niuTransApiKey),
            niuTransAppId = secureString(Keys.NiuTransAppId, defaults.niuTransAppId),
            umiOcrBaseUrl = secureString(Keys.UmiOcrBaseUrl, defaults.umiOcrBaseUrl),
            lunaOcrBaseUrl = secureString(Keys.LunaOcrBaseUrl, defaults.lunaOcrBaseUrl),
            paddleAiStudioToken = secureString(Keys.PaddleAiStudioToken, defaults.paddleAiStudioToken),
            youdaoAppKey = secureString(Keys.YoudaoAppKey, defaults.youdaoAppKey),
            youdaoAppSecret = secureString(Keys.YoudaoAppSecret, defaults.youdaoAppSecret),
            volcAccessKeyId = secureString(Keys.VolcAccessKeyId, defaults.volcAccessKeyId),
            volcSecretAccessKey = secureString(Keys.VolcSecretAccessKey, defaults.volcSecretAccessKey),
            baiduFanyiAppId = secureString(Keys.BaiduFanyiAppId, defaults.baiduFanyiAppId),
            baiduFanyiSecretKey = secureString(Keys.BaiduFanyiSecretKey, defaults.baiduFanyiSecretKey),
            dictionaryPrompt = secureString(Keys.DictionaryPrompt, defaultDictionaryPromptProvider()),
            localLlmMirrorUrl = secureString(Keys.LocalLlmMirror, defaults.localLlmMirrorUrl),
            openAiRequestOptions = decodePreference<OpenAiRequestOptions>(secureString(Keys.OpenAiRequestOptions, ""))?.normalized() ?: defaults.openAiRequestOptions,
            autoOcr = decodePreference<AutoOcrSettings>(this[Keys.AutoOcr] ?: "{}")?.normalized() ?: defaults.autoOcr,
            overlayTextStyle = decodePreference<OverlayTextStyle>(this[Keys.OverlayTextStyle])?.normalized() ?: defaults.overlayTextStyle,
            overlayFonts = decodePreference<List<OverlayFontEntry>>(this[Keys.OverlayFonts])?.let(OverlayFontPolicy::normalizeImportedFonts) ?: defaults.overlayFonts,
            captureRegion = decodePreference<CaptureRegion>(this[Keys.Region]),
            wordSelectLastRegion = decodePreference<CaptureRegion>(this[Keys.WordSelectLastRegion]),
            ttsMimoModel = mimoModel,
            ttsMimoInstruction = instructions.preset,
            ttsMimoVoiceDesignPrompt = instructions.voiceDesign,
            ttsMimoVoiceCloneInstruction = instructions.voiceClone,
            translationOutputFollowRecognition = output.followRecognition,
            translationOutputDirection = output.direction,
            translationOutputLayout = output.layout,
            cleartextAllowedHosts = CleartextHostPolicy.normalize(secureString(Keys.CleartextHosts, defaults.cleartextAllowedHosts.joinToString("\n")).split('\n')),
            translationPresets = profiles,
            bubbleClusterGap = MangaOcrAdvancedSettingsPolicy.BUBBLE_CLUSTER_GAP,
            mangaOcrCropPaddingPx = MangaOcrAdvancedSettingsPolicy.CROP_PADDING_PX,
        ))
    }
}

internal data class MimoInstructionValues(
    val preset: String,
    val voiceDesign: String,
    val voiceClone: String,
)

internal fun resolveMimoInstructionValues(
    model: MimoTtsModel,
    legacy: String?,
    preset: String?,
    voiceDesign: String?,
    voiceClone: String?,
): MimoInstructionValues {
    val current = MimoInstructionValues(preset.orEmpty(), voiceDesign.orEmpty(), voiceClone.orEmpty())
    if (legacy == null || preset != null || voiceDesign != null || voiceClone != null) return current
    return when (model) {
        MimoTtsModel.PRESET -> current.copy(preset = legacy)
        MimoTtsModel.VOICE_DESIGN -> current.copy(voiceDesign = legacy)
        MimoTtsModel.VOICE_CLONE -> current.copy(voiceClone = legacy)
    }
}

internal fun newCustomTranslationPresetId(): String = "custom_${java.util.UUID.randomUUID()}"
