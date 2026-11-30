// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CatalystAlertDialogTest {
    @Test
    fun maxHeight_isTableDrivenAcrossCompactAndLargeScreens() {
        data class Case(
            val name: String,
            val screenHeightDp: Int,
            val expectedMaxHeightDp: Float,
        )

        listOf(
            Case("compact screen", 400, 340f),
            Case("regular phone", 640, 544f),
            Case("just below height cap", 752, 639.2f),
            Case("large phone reaches cap", 800, 640f),
            Case("tablet remains capped", 1_200, 640f),
        ).forEach { case ->
            assertEquals(
                case.name,
                case.expectedMaxHeightDp,
                catalystDialogMaxHeightDp(case.screenHeightDp),
                0.001f,
            )
        }
    }

    @Test
    fun sharedDialog_usesCatalystZincStructureWithBoundedScrollableContent() {
        val source = sourceFile("src/main/java/dev/clickn/translate/ui/CatalystAlertDialog.kt").readText()

        data class Case(val name: String, val marker: String)

        listOf(
            Case("custom Compose dialog", "Dialog("),
            Case("custom window width", "DialogProperties(usePlatformDefaultWidth = false)"),
            Case("shared zinc palette", "FloatingMenuTourPalette.colors("),
            Case("zinc surface", "color = colors.surface"),
            Case("zinc border", "BorderStroke(1.dp, colors.outline)"),
            Case("Catalyst corner radius", "RoundedCornerShape(8.dp)"),
            Case("bounded height", ".heightIn(max = maxHeight)"),
            Case("scrolling content", "body.verticalScroll(rememberScrollState())"),
            Case("fixed responsive actions", "FlowRow("),
        ).forEach { case ->
            assertTrue(case.name, source.contains(case.marker))
        }
    }

    @Test
    fun allKnownSystemDialogs_useSharedComponent_tableDrivenByScreen() {
        data class Case(
            val name: String,
            val path: String,
            val expectedSharedDialogCalls: Int? = null,
        )

        listOf(
            Case(
                name = "onboarding",
                path = "src/main/java/dev/clickn/translate/onboarding/OnboardingScreen.kt",
                expectedSharedDialogCalls = 1,
            ),
            Case(
                name = "main",
                path = "src/main/java/dev/clickn/translate/ui/MainScreen.kt",
                expectedSharedDialogCalls = 7,
            ),
            Case(
                name = "logs",
                path = "src/main/java/dev/clickn/translate/ui/LogScreen.kt",
                expectedSharedDialogCalls = 2,
            ),
            Case(
                name = "MiniMax voice manager",
                path = "src/main/java/dev/clickn/translate/ui/MiniMaxVoiceManagerDialog.kt",
                expectedSharedDialogCalls = 1,
            ),
            Case(
                name = "settings",
                path = "src/main/java/dev/clickn/translate/ui/SettingsScreen.kt",
            ),
        ).forEach { case ->
            val source = sourceFile(case.path).readText()
            if (case.expectedSharedDialogCalls != null) {
                assertEquals(case.name, case.expectedSharedDialogCalls, source.countOccurrences("CatalystAlertDialog("))
            } else {
                checkSettingsDialogRoutes(source)
            }
            assertFalse(
                "${case.name} must not import Material AlertDialog",
                source.contains("import androidx.compose.material3.AlertDialog"),
            )
            assertFalse(
                "${case.name} must not call Material AlertDialog",
                Regex("""\bAlertDialog\s*\(""").containsMatchIn(source),
            )
        }
    }

    @Test
    fun updateDownloadKeepsBackgroundAndCancellationDistinctFromInstallation() {
        val source = sourceFile("src/main/java/dev/clickn/translate/ui/MainScreen.kt").readText()
        val download = source.substringAfter("is UpdateViewModel.State.Downloading -> CatalystAlertDialog(")
            .substringBefore("is UpdateViewModel.State.Ready")
        assertTrue(download.contains("LinearProgressIndicator("))
        assertTrue(download.contains("onClick = onDismiss"))
        assertTrue(download.contains("onClick = onCancel"))
        val ready = source.substringAfter("is UpdateViewModel.State.Ready -> CatalystAlertDialog(")
            .substringBefore("is UpdateViewModel.State.Failed")
        assertTrue(ready.contains("onInstall(state.apk)"))
        assertTrue(ready.contains("later(state.apk.version)"))
        val controls = source.substringAfter("val later: @Composable").substringBefore("when (state)")
        assertTrue(controls.contains("onClick = onDismiss"))
    }

    @Test
    fun updateDialog_keepsVersionVisibleWhileReleaseNotesScroll() {
        val source = sourceFile("src/main/java/dev/clickn/translate/ui/MainScreen.kt").readText()
        val loadedState = source
            .substringAfter("is UpdateViewModel.State.Loaded -> {")
            .substringBefore("is UpdateViewModel.State.Failed -> {")

        data class Case(val name: String, val marker: String)

        listOf(
            Case("shared Catalyst dialog", "CatalystAlertDialog("),
            Case("outer body does not scroll", "contentScrollable = false"),
            Case("release notes scroll", ".verticalScroll(rememberScrollState())"),
            Case("solid zinc primary action", "Button(onClick = {"),
        ).forEach { case ->
            assertTrue(case.name, loadedState.contains(case.marker))
        }
    }

    @Test
    fun transparentOverlayHosts_remainOutsideDialogMigration_tableDriven() {
        listOf(
            "src/main/java/dev/clickn/translate/overlay/DraggableOverlayWindow.kt",
            "src/main/java/dev/clickn/translate/overlay/OverlayManager.kt",
            "src/main/java/dev/clickn/translate/overlay/TranslationBlockCopyOverlay.kt",
            "src/main/java/dev/clickn/translate/overlay/TranslationCardOverlay.kt",
        ).forEach { path ->
            val source = sourceFile(path).readText()
            assertTrue(path, source.contains("import android.app.Dialog"))
            assertTrue(path, source.contains("Theme_ClickTranslate_Transparent"))
            assertFalse(path, source.contains("CatalystAlertDialog("))
        }
    }

    private fun checkSettingsDialogRoutes(source: String) {
        val routes = mapOf(
            "pendingPresetImportPlan?.takeIf" to "CatalystAlertDialog",
            "if (showUnsavedDialog)" to "CatalystAlertDialog",
            "if (showUnsupportedPresetDownloadDialog)" to "SettingsDecisionDialog",
            "pendingModelDownload?.let" to "SettingsDecisionDialog",
            "pendingLanguageSwapOrigin?.let" to "SettingsDecisionDialog",
            "if (showOverlayFontDeleteTip)" to "CatalystAlertDialog",
            "pendingOverlayFontDelete?.let" to "SettingsDecisionDialog",
            "mlKitMissingModelsPrompt?.let" to "CatalystAlertDialog",
            "if (showSakuraFallbackDialog)" to "SakuraLanguageDialog",
            "private fun SakuraLanguageDialog(" to "CatalystAlertDialog",
            "languagePrompt?.let" to "SettingsDecisionDialog",
            "if (showDbnetResetConfirm)" to "CatalystAlertDialog",
            "if (showResetMainPromptDialog)" to "CatalystAlertDialog",
            "if (showResetRequestOptionsDialog)" to "CatalystAlertDialog",
            "private fun DeleteTranslationPresetDialog(" to "CatalystAlertDialog",
            "private fun SaveTranslationPresetDialog(" to "CatalystAlertDialog",
            "private fun SettingHelpDialogButton(" to "CatalystAlertDialog",
            "if (showSupportedLanguages)" to "CatalystAlertDialog",
            "private fun PaddleSection(" to "ModelPackageControls",
            "private fun MangaOcrSection(" to "ModelPackageControls",
            "private fun OrientationModelSection(" to "ModelPackageControls",
            "private fun LocalLlmSection(" to "ModelPackageControls",
            "if (confirming)" to "SettingsDecisionDialog",
            "private fun SettingsDecisionDialog(" to "CatalystAlertDialog",
        )
        val lines = source.lines()
        for ((anchor, component) in routes) {
            val starts = lines.indices.filter { lines[it].trimStart().startsWith(anchor) }
            assertTrue("$anchor must use $component", starts.any { start ->
                val closingBrace = lines[start].takeWhile(Char::isWhitespace) + "}"
                lines.asSequence().drop(start + 1).takeWhile { it != closingBrace }
                    .any { it.contains("$component(") }
            })
        }
    }

    private fun String.countOccurrences(needle: String): Int = split(needle).size - 1

    private fun sourceFile(path: String): File =
        listOf(File(path), File("app", path)).firstOrNull(File::isFile)
            ?: error("Source file not found: $path")
}
