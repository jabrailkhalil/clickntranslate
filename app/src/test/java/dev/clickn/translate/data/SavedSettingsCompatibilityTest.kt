package dev.clickn.translate.data

import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Test

class SavedSettingsCompatibilityTest {
    @Test
    fun upgradesSevenAndEightSlotHistoricalDefaultsReadFromSettingsJson() {
        val oldMiddleRows = listOf(
            listOf("FULL_SCREEN_SKILL", "PRESET_SWITCH", "LANGUAGE_PAIR", "SETTINGS"),
            listOf("PRESET_SWITCH", "FULL_SCREEN_SKILL", "LANGUAGE_PAIR", "SETTINGS"),
            listOf("PRESET_SWITCH", "SETTINGS", "LANGUAGE_PAIR", "FULL_SCREEN_SKILL"),
        )
        val expected = listOf("LOOP", "REGION", "FULL_SCREEN_SKILL", "INPUT_TRANSLATE_SKILL",
            "LANGUAGE_PAIR", "PRESET_SWITCH", "SETTINGS", "HOME")
        for (middle in oldMiddleRows) {
            val seven = listOf("LOOP", "REGION") + middle + "HOME"
            val variants = listOf(seven) + (0..seven.size).map { index ->
                seven.toMutableList().apply { add(index, "INPUT_TRANSLATE_SKILL") }
            }
            for (saved in variants) {
                val json = """{"floatingMenuItemOrder":[${saved.joinToString { "\"$it\"" }}]}"""
                val read = Json.decodeFromString(Settings.serializer(), json).floatingMenuItemOrder
                assertEquals(saved.toString(), expected, FloatingMenu.normalizeOrder(read).map { it.name })
            }
        }
    }

    @Test
    fun missingFieldsInPortableProfileKeepOlderOpacityAndDecodeAlias() {
        val old = Json.decodeFromString(TranslationPreset.serializer(),
            """{"id":"local","name":"Reading profile","retryEmptyTranslation":true}""")
        val installed = Settings()
        val active = old.applyTo(installed)
        assertEquals("Reading ", old.shortName)
        assertEquals(true, active.retryFailedTranslation)
        assertEquals(1f, installed.overlayAlpha, 0f)
        assertEquals(0.85f, active.overlayAlpha, 0f)
        assertEquals(2048, active.localLlmContextSize)
        assertEquals(256, active.localLlmMaxNewTokens)
    }

    @Test
    fun remoteOptionsKeepProtocolSelectionAndOldTimeoutWhileRepairingInvalidValues() {
        @Suppress("DEPRECATION")
        val stored = OpenAiRequestOptions(
            encodeUserTextBase64 = true,
            encodeUserTextUnicode = true,
            temperature = Double.POSITIVE_INFINITY,
            topP = Double.NaN,
            maxTokens = Int.MAX_VALUE,
            imageDetail = RemoteImageDetail.CUSTOM,
            customImageDetail = " extra-detail ",
            customReasoningEffort = "x".repeat(90),
            customThinkingEnabledJson = "\u2002\t",
            customThinkingDisabledJson = " {\n} ",
            timeoutSeconds = -7,
        )
        val options = stored.normalized()
        assertEquals(false, options.encodeUserTextUnicode)
        assertEquals(true, options.encodeUserTextBase64)
        assertEquals(0.3, options.temperature, 0.0)
        assertNull(options.topP)
        assertEquals(16384, options.maxTokens)
        assertEquals("extra-detail", stored.imageDetailWireValue())
        assertEquals("x".repeat(64), options.customReasoningEffort)
        assertEquals("{}", options.customThinkingEnabledJson)
        assertEquals("{\n}", options.customThinkingDisabledJson)
        @Suppress("DEPRECATION")
        assertEquals(-7, options.timeoutSeconds)
        assertSame(options, options.normalized())
    }

    @Test
    fun unknownSpeechProviderUsesCallerFallbackWhileOldAliasesHaveFixedMeanings() {
        assertEquals(TtsProvider.MIMO, parseTtsProvider("system", TtsProvider.MIMO))
        assertEquals(TtsProvider.SYSTEM, parseTtsProvider(" ALIYUN_GATEWAY ", TtsProvider.MIMO))
        assertEquals(TtsProvider.VOLCENGINE, parseTtsProvider(" VOLCENGINE_GATEWAY ", TtsProvider.MIMO))
    }
}
