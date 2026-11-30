// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DestructiveDeleteButtonUiAuditTest {
    private val settingsSource by lazy {
        sourceFile("src/main/java/dev/clickn/translate/ui/SettingsScreen.kt").readText()
    }
    private val glossarySource by lazy {
        sourceFile("src/main/java/dev/clickn/translate/ui/GlossaryScreen.kt").readText()
    }
    private val mainSource by lazy {
        sourceFile("src/main/java/dev/clickn/translate/ui/MainScreen.kt").readText()
    }
    private val buttonSource by lazy {
        sourceFile("src/main/java/dev/clickn/translate/ui/DestructiveTextButton.kt").readText()
    }

    @Test
    fun destructiveStyle_isLimitedToDeleteConfirmationActions() {
        data class Case(val name: String, val source: String, val marker: String)

        listOf(
            Case("red text button", buttonSource, "MaterialTheme.colorScheme.error"),
            Case("lightweight text button", buttonSource, "TextButton(onClick = onClick, enabled = enabled)"),
            Case("glossary delete confirmation stays disabled during its write", glossarySource,
                "DestructiveTextButton(label = confirmLabel, onClick = onConfirm, enabled = !busy)"),
            Case("preset delete confirmation", settingsSource, "label = stringResource(R.string.settings_translation_preset_delete)"),
            Case("model delete confirmation title", settingsSource, "title = stringResource(R.string.settings_model_delete_confirm_title)"),
            Case("model delete confirmation action", settingsSource, "acceptLabel = R.string.settings_model_delete_confirm_yes"),
            Case("destructive dialog action style", settingsSource, "DestructiveTextButton(label = stringResource(acceptLabel)"),
            Case("preset list delete stays neutral", settingsSource, "TextButton(onClick = onDelete)"),
        ).forEach { case ->
            assertTrue(case.name, case.source.contains(case.marker))
        }

        val controls = settingsSource.substringAfter("private fun ModelPackageControls(")
            .substringBefore("private fun SettingsDecisionDialog(")
        assertTrue("model package removal requires destructive confirmation",
            controls.contains("SettingsDecisionDialog(") && controls.contains("destructive = true"))
        for (family in listOf("Paddle", "Manga", "Orientation", "LocalLlm")) {
            assertTrue("$family uses the shared package actions", settingsSource.contains("ModelPackageLabels.$family, status"))
        }
        val font = settingsSource.substringAfter("pendingOverlayFontDelete?.let { font ->")
            .substringBefore("mlKitMissingModelsPrompt?.let")
        assertTrue("font removal requires destructive confirmation",
            font.contains("DestructiveTextButton(") || (font.contains("SettingsDecisionDialog(") && font.contains("destructive = true")))
        assertEquals(
            "glossary has one destructive delete confirmation",
            1,
            glossarySource.countOccurrences("DestructiveTextButton("),
        )
        assertFalse(
            "clear and other main-screen actions must remain unchanged",
            mainSource.contains("DestructiveTextButton("),
        )
        assertFalse(
            "model delete confirmations must not use neutral text buttons",
            settingsSource.contains("Text(stringResource(R.string.settings_model_delete_confirm_yes))"),
        )
    }

    private fun String.countOccurrences(value: String): Int = windowed(value.length).count { it == value }

    private fun sourceFile(path: String): File = listOf(File(path), File("app", path))
        .firstOrNull(File::isFile)
        ?: error("Source file not found: $path")
}
