// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import dev.clickn.translate.dictionary.DictionaryPackCatalog
import dev.clickn.translate.dictionary.DictionaryPackId
import dev.clickn.translate.dictionary.DictionaryPackStatus
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DictionaryLibraryWiringTest {
    @Test
    fun visibleOfflinePacks_tableDriven_hidesJapaneseAndKoreanWithoutMutatingCatalog() {
        data class State(val installed: Boolean, val invalidReason: String?)
        for (state in listOf(State(false, null), State(true, null), State(false, "invalid"))) {
            val all = DictionaryPackCatalog.all.reversed().map { spec ->
                DictionaryPackStatus(spec, state.installed, invalidReason = state.invalidReason)
            }
            assertEquals(
                state.toString(),
                all.filter { it.spec.id == DictionaryPackId.ECDICT },
                visibleDictionaryPackStatuses(all),
            )
            assertEquals(3, all.size)
            for (status in all) {
                val expected = if (status.spec.id == DictionaryPackId.ECDICT) listOf(status) else emptyList()
                assertEquals(status.toString(), expected, visibleDictionaryPackStatuses(listOf(status)))
            }
        }
        assertTrue(visibleDictionaryPackStatuses(emptyList()).isEmpty())
        assertEquals(DictionaryPackId.JMDICT, DictionaryPackCatalog.forLanguage("ja")?.id)
        assertEquals(DictionaryPackId.KOREAN_BASIC, DictionaryPackCatalog.forLanguage("ko")?.id)
        val screen = projectFile("app/src/main/java/dev/clickn/translate/ui/DictionaryLibraryScreen.kt").readText()
        assertTrue(screen.contains("visibleDictionaryPackStatuses(statuses)"))
        assertTrue(screen.contains("statuses = visibleStatuses"))
    }

    @Test
    fun dictionaryLibrary_tableDriven_keepsNavigationModeAndImportWired() {
        val cases = listOf(
            SourceExpectation(
                "settings entry",
                "app/src/main/java/dev/clickn/translate/ui/SettingsScreen.kt",
                listOf("settings_manage_dictionary_library", "onOpenDictionaryLibrary"),
            ),
            SourceExpectation(
                "route",
                "app/src/main/java/dev/clickn/translate/ui/MainActivity.kt",
                listOf("Route.DictionaryLibrary", "DictionaryLibraryScreen"),
            ),
            SourceExpectation(
                "mode selector",
                "app/src/main/java/dev/clickn/translate/ui/DictionaryLibraryScreen.kt",
                listOf(
                    "DictionaryLookupMode.entries",
                    "dictionary_mode_offline",
                    "dictionary_mode_online",
                    "SwitchRow(",
                    "settings.dictionaryTapLookupEnabled",
                    "viewModel::setTapLookupEnabled",
                ),
            ),
            SourceExpectation(
                "package import",
                "app/src/main/java/dev/clickn/translate/ui/DictionaryLibraryScreen.kt",
                listOf("ActivityResultContracts.OpenDocument", "viewModel.importPack"),
            ),
        )
        cases.forEach { case ->
            val source = projectFile(case.path).readText()
            case.required.forEach { marker ->
                assertTrue("${case.name}: missing $marker", marker in source)
            }
        }
    }

    @Test
    fun lookupPipeline_doesNotContainForbiddenCrossModeFallbacks() {
        val source = projectFile(
            "app/src/main/java/dev/clickn/translate/translate/FloatingWordLookupCoordinator.kt"
        ).readText()
        assertFalse("dictionary lookup must not call plain translation", "translator.translate(word" in source)
        assertTrue("offline mode must use offline repository", "offlineDictionary.lookup" in source)
        assertTrue("online mode must be capability-gated", "supportsOnlineDictionaryLookup" in source)
    }

    @Test
    fun sourceTapLookupSwitch_tableDriven_gatesEveryInteractiveEntryPoint() {
        val cases = listOf(
            SourceExpectation(
                "floating window tap",
                "app/src/main/java/dev/clickn/translate/overlay/OverlayManager.kt",
                listOf(
                    "textView.observeWordTaps",
                    "if (!dictionaryTapLookupEnabled || result == null)",
                    "cancelFloatingWordLookup(dismissPreview = true)",
                    "startFloatingWordLookup(hit.word, anchor)",
                ),
            ),
            SourceExpectation(
                "translation card tap",
                "app/src/main/java/dev/clickn/translate/overlay/TranslationCardOverlay.kt",
                listOf(
                    "setSourceWordLookupEnabled",
                    "observeWordTaps",
                    "if (sourceWordLookupEnabled && result != null)",
                    "onTapped(hit.word, anchor)",
                    "settings.dictionaryTapLookupEnabled",
                ),
            ),
            SourceExpectation(
                "service wiring",
                "app/src/main/java/dev/clickn/translate/service/CaptureService.kt",
                listOf(
                    "if (settings.dictionaryTapLookupEnabled)",
                    "!settings.dictionaryTapLookupEnabled || !canShowCapturePanel",
                    "updateDictionaryTapLookupEnabled(presentation.dictionaryTapLookupEnabled)",
                    "translationCard?.setSourceWordLookupEnabled",
                ),
            ),
            SourceExpectation(
                "persistent setting",
                "app/src/main/java/dev/clickn/translate/data/SettingsRepository.kt",
                listOf("dictionary_tap_lookup_enabled", "value(Keys.DictionaryTapLookupEnabled, Settings::dictionaryTapLookupEnabled)"),
            ),
        )
        cases.forEach { case ->
            val source = projectFile(case.path).readText()
            case.required.forEach { marker ->
                assertTrue("${case.name}: missing $marker", marker in source)
            }
        }
    }

    @Test
    fun aTapPreferenceChangedDuringCaptureStillAppliesWhenTheFrameArrives() {
        val preferences = dev.clickn.translate.service.CaptureOverlayPreferences()
        for (enable in listOf(true, false)) {
            val oldFrame = dev.clickn.translate.data.Settings().copy(dictionaryTapLookupEnabled = !enable)
            preferences.applied(oldFrame.copy(dictionaryTapLookupEnabled = enable))
            assertEquals(enable, preferences.style(oldFrame, false).dictionaryTapLookupEnabled)
        }
    }

    @Test
    fun dictionaryLibrary_compactLayout_doesNotRenderRedundantSummaryOrLargeCards() {
        val source = projectFile(
            "app/src/main/java/dev/clickn/translate/ui/DictionaryLibraryScreen.kt"
        ).readText()
        val forbidden = listOf(
            "dictionary_library_summary",
            "dictionary_pack_import_note",
            "DictionaryModeCard",
            "DictionaryPackCard",
            "SingleChoiceSegmentedButtonRow",
            "dictionary_pack_ready_format",
            "dictionary_pack_source_format",
            "status.entryCount",
            "status.version",
            "status.byteCount",
            "status.spec.sourceName",
            "status.spec.licenseName",
            "formattedSize",
        )
        forbidden.forEach { marker ->
            assertFalse("compact dictionary layout must not contain $marker", marker in source)
        }
        listOf(
            "DictionaryModeGroup",
            "DictionaryPackGroup",
            "DictionaryPackRow",
            "DictionarySectionCard",
            "CardDefaults.cardElevation(defaultElevation = 0.dp)",
            "BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)",
            "status.installed -> stringResource(R.string.dictionary_pack_installed)",
            "dictionaryPackFailureMessageResource(status.invalidKind ?: DictionaryPackFailureKind.UNKNOWN)",
            "R.string.dictionary_pack_not_installed",
        ).forEach { marker ->
            assertTrue("compact dictionary layout missing $marker", marker in source)
        }
        assertFalse("database/provider exception details must not be displayed",
            source.contains("status.invalidReason != null -> status.invalidReason"))
        for ((directory, installed) in listOf("values" to "Installed", "values-zh-rCN" to "已安装")) {
            val strings = projectFile("app/src/main/res/$directory/strings.xml").readText()
            assertTrue(directory, strings.contains("<string name=\"dictionary_pack_installed\">$installed</string>"))
        }
    }

    private data class SourceExpectation(
        val name: String,
        val path: String,
        val required: List<String>,
    )

    private fun projectFile(path: String): File = File(path).takeIf(File::isFile)
        ?: File("..", path)
}
