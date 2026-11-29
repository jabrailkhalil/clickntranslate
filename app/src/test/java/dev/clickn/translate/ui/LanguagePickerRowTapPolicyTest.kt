// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import org.junit.Assert.assertEquals
import org.junit.Test

class LanguagePickerRowTapPolicyTest {
    @Test fun regionalTagsKeepTheFirstPinAcrossDifferentProviderCasing() {
        val order = indexedLanguageCodes(listOf(" ZH-tw ", "en", "zh-TW", "", "EN", "pt-BR"))
        assertEquals(mapOf("zh-tw" to 0, "en" to 1, "pt-br" to 2), order)
    }


    @Test
    fun rowTapAction_tableDriven_routesEnabledConflictAndUnavailableRows() {
        data class Case(
            val name: String,
            val disabled: Boolean,
            val hasDisabledAction: Boolean,
            val expected: LanguagePickerRowTapAction,
        )

        listOf(
            Case(
                name = "enabled row selects normally",
                disabled = false,
                hasDisabledAction = false,
                expected = LanguagePickerRowTapAction.SELECT,
            ),
            Case(
                name = "enabled row ignores the disabled callback",
                disabled = false,
                hasDisabledAction = true,
                expected = LanguagePickerRowTapAction.SELECT,
            ),
            Case(
                name = "disabled conflict row opens its explanation",
                disabled = true,
                hasDisabledAction = true,
                expected = LanguagePickerRowTapAction.DISABLED_ACTION,
            ),
            Case(
                name = "other disabled row remains unavailable",
                disabled = true,
                hasDisabledAction = false,
                expected = LanguagePickerRowTapAction.NONE,
            ),
        ).forEach { case ->
            assertEquals(
                case.name,
                case.expected,
                languagePickerRowTapAction(case.disabled, case.hasDisabledAction),
            )
        }
    }
}
