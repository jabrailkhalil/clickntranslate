package dev.clickn.translate.ui

import java.io.File
import org.junit.Assert.*
import org.junit.Test

class EditorPresetErrorWiringTest {
    private val source = File("src/main/java/dev/clickn/translate/ui/SettingsScreen.kt").readText().replace("\r\n", "\n")

    @Test fun uiRemovesTheRowOnlyAfterTheProtectedPersistentDelete() {
        val delete = source.substringAfter("onDelete = { preset ->").substringBefore("val textOrientationContent")
        val previous = delete.indexOf("scope.launchPresetEdit(context)")
        val saved = delete.indexOf("viewModel.deleteTranslationPreset(preset.id)")
        val removed = delete.indexOf("translationPresets = translationPresets.filterNot")
        assertTrue(previous >= 0 && previous < saved && saved < removed)
    }

    @Test fun cancelledModelPreparationSkipsTheFailureAndAlwaysClearsTheBusyPreset() {
        val download = source.substringAfter("onDownloadModels = { preset, issues ->").substringBefore("onDelete = { preset ->")
        val cancelled = download.indexOf("catch (cancelled: CancellationException)")
        val forwarded = download.indexOf("throw cancelled")
        val failed = download.indexOf("settings_translation_preset_download_models_failed_format")
        val cleanup = download.indexOf("downloadingPresetId = null")
        assertTrue(cancelled >= 0 && cancelled < forwarded && forwarded < failed && failed < cleanup)
        assertTrue(download.substring(failed, cleanup).contains("finally"))
    }
}
