// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import java.io.File
import org.junit.Assert.assertTrue
import org.junit.Test

class GalleryShareImportContractTest {

    @Test
    fun `single and multiple image shares open the existing create task screen`() {
        val manifest = sourceFile("src/main/AndroidManifest.xml").readText()
        val activity = sourceFile(
            "src/main/java/dev/clickn/translate/ui/MainActivity.kt"
        ).readText()

        data class Case(
            val name: String,
            val source: String,
            val marker: String,
        )

        listOf(
            Case(
                "manifest accepts one shared image",
                manifest,
                "android.intent.action.SEND",
            ),
            Case(
                "manifest accepts multiple shared images",
                manifest,
                "android.intent.action.SEND_MULTIPLE",
            ),
            Case(
                "manifest limits both share entries to images",
                manifest,
                "android:mimeType=\"image/*\"",
            ),
            Case(
                "activity reads shared streams with compatibility API",
                activity,
                "IntentCompat.getParcelableExtra(",
            ),
            Case(
                "activity reads multiple shared streams with compatibility API",
                activity,
                "IntentCompat.getParcelableArrayListExtra(",
            ),
            Case(
                "shared images reuse gallery selection policy",
                activity,
                "GalleryTranslationWorkPolicy.sharedImageSelection(",
            ),
            Case(
                "share request opens create task route",
                activity,
                "routeName = Route.GalleryConfirm.name",
            ),
            Case(
                "share request populates the create task selection",
                activity,
                "photoSelection = next",
            ),
        ).forEach { case ->
            assertTrue(case.name, case.source.contains(case.marker))
        }
    }

    @Test
    fun `create task reuses the home preset switcher and applies before settings update`() {
        val gallery = sourceFile(
            "src/main/java/dev/clickn/translate/ui/GalleryTranslationScreens.kt"
        ).readText()
        val switcherStart = gallery.indexOf("private fun GalleryPresetSwitcher(")
        val switcherEnd = gallery.indexOf(
            "private fun GallerySelectedThumbnail(",
            switcherStart,
        )
        assertTrue("gallery preset switcher exists", switcherStart >= 0 && switcherEnd > switcherStart)
        val switcher = gallery.substring(switcherStart, switcherEnd)

        assertTrue(switcher.contains("PresetCarousel("))
        assertTrue(switcher.contains("rememberHomePresetPicker(settings, viewModel, snackbarHostState, enabled)"))
        val home = sourceFile("src/main/java/dev/clickn/translate/ui/MainScreen.kt").readText()
        assertTrue(home.contains("rememberHomePresetPicker(appSettings, viewModel, snackbarHostState)"))
        val controller = home.substringAfter("internal fun rememberHomePresetPicker(")
            .substringBefore("private fun CancelPresetSwitch(")
        for (action in listOf("matchingCredentialPresetIds(settings)", "viewModel.presetModelIssues(entries)",
            "viewModel.applyTranslationPreset(target.id)", "viewModel.saveTranslationPresetAndApply(draft, target.id)",
            "shouldConfirmUnsavedPresetSwitch(active, chosen.id)")) {
            assertTrue(action, controller.contains(action))
        }
    }

    private fun sourceFile(path: String): File =
        listOf(File(path), File("app", path)).firstOrNull(File::isFile)
            ?: error("Source file not found: $path")
}
