package dev.clickn.translate.ui

import dev.clickn.translate.data.OpenAiRequestOptions
import org.junit.Assert.*
import org.junit.Test

class RemoteRequestEditorTest {
    @Test fun eventsFromTwoPanelsMergeAgainstLatestDraftIncludingAfterImport() {
        val form = RemoteRequestEditor()
        val setImage = { form.update { copy(sendScreenImage = true) } }
        val setTemplate = { text: String -> form.update { copy(userMessageTemplate = text) } }
        val imported = OpenAiRequestOptions(maxTokens = 900, systemPromptSuffix = "private terminology")
        form.replace(imported)
        setImage()
        setTemplate("new wording")
        assertEquals(imported.copy(sendScreenImage = true, userMessageTemplate = "new wording"), form.value)
        form.replace(OpenAiRequestOptions())
        assertEquals(OpenAiRequestOptions(), form.value)
    }

    @Test fun enablingOneEncodingDisablesTheOtherAndTurningOffAnInactiveSwitchIsSafe() {
        val form = RemoteRequestEditor()
        form.setBase64(true)
        form.setUnicode(false)
        assertTrue(form.value.encodeUserTextBase64)
        form.setUnicode(true)
        assertFalse(form.value.encodeUserTextBase64)
        form.setBase64(false)
        assertTrue(form.value.encodeUserTextUnicode)
        form.setBase64(true)
        assertFalse(form.value.encodeUserTextUnicode)
        form.setBase64(false)
        assertFalse(form.value.encodeUserTextBase64)
    }

    @Test fun tokenLimitPasteHonorsCapForHugeValuesAndAcceptsLocalizedDigits() {
        val form = RemoteRequestEditor()
        listOf("12abc024" to 12024, "9".repeat(600) to 16384, "000٠" to 1, "٠١٢٣" to 123, "16,385" to 16384).forEach { (input, expected) ->
            form.setTokenLimit(input)
            assertEquals(expected, form.value.maxTokens)
        }
        form.setTokenLimit("")
        assertNull(form.value.maxTokens)
        form.setTokenLimit("draft")
        assertNull(form.value.maxTokens)
    }

    @Test fun providerWireFieldsDropSpacesAndLimitKeptCharacters() {
        assertEquals("custom.MED-3_安全", requestWireToken("custom. MED-3_安全!"))
        assertEquals("x".repeat(64), requestWireToken(" x ".repeat(100)))
    }
}
