package dev.clickn.translate.service

import dev.clickn.translate.data.FloatingSkill
import dev.clickn.translate.data.Settings
import org.junit.Assert.*
import org.junit.Test

class CaptureSkillChoicesTest {
    @Test fun lateDataStoreCallbacksCannotOverwriteTheLatestChoice() {
        val choices = CaptureSkillChoices()
        val old = choices.select(FloatingSkill.INPUT_TRANSLATE)
        val middle = choices.select(FloatingSkill.WORD_SELECT)
        val last = choices.select(FloatingSkill.LOOP)
        val baseline = Settings().copy(sourceLang = "ar", floatingButtonSkill = FloatingSkill.FULL_SCREEN)
        val selected = choices.settingsFor(last, baseline)
        assertEquals(FloatingSkill.LOOP, selected.floatingButtonSkill)
        assertEquals("ar", selected.sourceLang)
        assertSame(selected, choices.settingsFor(old, selected))
        assertSame(selected, choices.settingsFor(middle, selected))
        assertSame(selected, choices.settingsFor(last, selected))
    }

    @Test fun reopeningTheSameSkillDoesNotReviveItsOldGuide() {
        val choices = CaptureSkillChoices()
        val old = choices.select(FloatingSkill.INPUT_TRANSLATE)
        assertTrue(choices.canGuide(old, FloatingSkill.INPUT_TRANSLATE))
        val word = choices.select(FloatingSkill.WORD_SELECT)
        assertFalse(choices.canGuide(old, FloatingSkill.INPUT_TRANSLATE))
        assertFalse(choices.canGuide(word, FloatingSkill.WORD_SELECT))
        val fresh = choices.select(FloatingSkill.INPUT_TRANSLATE)
        assertFalse(choices.canGuide(old, FloatingSkill.INPUT_TRANSLATE))
        assertFalse(choices.canGuide(fresh, FloatingSkill.WORD_SELECT))
        assertTrue(choices.canGuide(fresh, FloatingSkill.INPUT_TRANSLATE))
    }
}
