package dev.clickn.translate.ui

import dev.clickn.translate.tts.MiniMaxManagedVoice
import dev.clickn.translate.tts.MiniMaxManagedVoiceType.CLONING
import dev.clickn.translate.tts.MiniMaxManagedVoiceType.GENERATION
import org.junit.Assert.*
import org.junit.Test

class MiniMaxVoiceInventoryTest {
    private val saved = MiniMaxManagedVoice("AccountVoice", CLONING)
    private val created = MiniMaxManagedVoice("CreatedVoice", GENERATION)

    @Test fun creationSurvivesClosingThePickerUntilThisAccountAcknowledgesIt() {
        val first = MiniMaxVoiceInventory(emptyList())
        first.refresh(listOf(saved))
        first.created(created)
        val reopened = MiniMaxVoiceInventory(first.pending)
        assertFalse(reopened.loaded)
        reopened.refresh(listOf(saved))
        assertEquals(listOf(created, saved), reopened.voices)
        val serverVersion = created.copy(description = listOf("Published"))
        reopened.refresh(listOf(saved, serverVersion))
        assertTrue(reopened.loaded)
        assertTrue(reopened.pending.isEmpty())
        assertEquals(listOf(saved, serverVersion), reopened.voices)
    }

    @Test fun removalAndReplacementAreSpecificToTheManagedVoiceType() {
        val sameId = created.copy(type = CLONING)
        val directory = MiniMaxVoiceInventory(listOf(created))
        directory.refresh(listOf(sameId))
        directory.created(created.copy(description = listOf("newer")))
        assertEquals(2, directory.voices.size)
        directory.removed(created)
        assertTrue(directory.pending.isEmpty())
        assertEquals(listOf(sameId), directory.voices)
    }

    @Test fun cloneRequiresAudioAndAValidIdAndSupportsAnOptionalTranscriptPair() {
        fun ready(audio: Boolean = true, id: String = "AccountVoice", prompt: Boolean = false, text: String = "", validation: String = "") =
            canSubmitVoiceClone(audio, id, prompt, text, validation)
        assertTrue(ready())
        assertFalse(ready(audio = false))
        assertFalse(ready(id = "!"))
        assertFalse(ready(prompt = true))
        assertFalse(ready(text = "Hello."))
        assertFalse(ready(prompt = true, text = "Hello"))
        assertTrue(ready(prompt = true, text = "こんにちは。", validation = "x".repeat(200)))
        assertFalse(ready(validation = "x".repeat(201)))
    }

    @Test fun designRequiresANonBlankDescriptionAndAtMostFiveHundredCharactersOfSpeech() {
        assertTrue(canSubmitVoiceDesign("A calm voice", "a".repeat(500)))
        assertFalse(canSubmitVoiceDesign("A calm voice", "a".repeat(501)))
        assertFalse(canSubmitVoiceDesign("A calm voice", "\n"))
        assertFalse(canSubmitVoiceDesign("  ", "Sample"))
    }
}
