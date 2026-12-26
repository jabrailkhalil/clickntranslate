// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.overlay

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.translate.MlKitLanguagePolicy

class LanguageQuickSwitchOptionsTest {
    @Test fun staleQuickSelectionCannotChangeTheNewServiceOrCommitAnUnsupportedPair() {
        val options = LanguageQuickSwitchOptions
        val google = TranslatorEngine.GOOGLE
        val mlKit = TranslatorEngine.GOOGLE_ML_KIT
        val sakura = TranslatorEngine.LOCAL_SAKURA
        assertFalse(options.canCommit(google, mlKit, "ja", "en"))
        assertFalse(options.canCommit(mlKit, mlKit, "ja", "zu"))
        assertFalse(options.canCommit(mlKit, mlKit, "yue", "en"))
        assertTrue(options.canCommit(mlKit, mlKit, "ja", "en"))
        assertFalse(options.canCommit(sakura, sakura, "ja", "ru"))
        assertTrue(options.canCommit(sakura, sakura, "ja", "zh-CN"))
        assertFalse(options.canCommit(google, google, "en", "EN"))
    }

    @Test fun mlKitAliasesAreBlockedBeforeSelectionAndAgainWhenCommitting() {
        val mlKit = TranslatorEngine.GOOGLE_ML_KIT
        for ((saved, candidate) in listOf("no" to "nb", "zh" to "zh-CN", "zh-CN" to "zh-TW")) {
            val source = QuickLanguagePair("en", saved, engine = mlKit)
            val target = QuickLanguagePair(saved, "en", LanguageSlot.TARGET, mlKit)
            for (pair in listOf(source, target)) {
                assertTrue(pair.blocked(candidate))
                assertNull(pair.accept(candidate))
            }
            assertFalse(LanguageQuickSwitchOptions.canCommit(mlKit, mlKit, candidate, saved))
            assertFalse(LanguageQuickSwitchOptions.canCommit(mlKit, mlKit, saved, candidate))
        }
        val switched = requireNotNull(QuickLanguagePair("en", "ru", engine = mlKit).accept("nb"))
        assertTrue(switched.blocked("no"))
        assertTrue(LanguageQuickSwitchOptions.canCommit(mlKit, mlKit, switched.source, switched.target))
        val online = TranslatorEngine.GOOGLE
        assertTrue(LanguageQuickSwitchOptions.canCommit(online, online, "zh-CN", "zh-TW"))
    }

    @Test fun quickSwitchRespectsOfflinePairsAndExplicitSources() {
        val options = LanguageQuickSwitchOptions
        for (entry in Languages.ALL) for (slot in LanguageSlot.entries) {
            assertEquals(entry.code, MlKitLanguagePolicy.isSupportedLanguageTag(entry.code),
                options.supported(TranslatorEngine.GOOGLE_ML_KIT, slot, entry.code))
            assertEquals(entry.code, entry != Languages.AUTO,
                options.supported(TranslatorEngine.MYMEMORY, slot, entry.code))
        }
        assertTrue(options.supported(TranslatorEngine.GOOGLE, LanguageSlot.SOURCE, "auto"))
        assertFalse(options.supported(TranslatorEngine.GOOGLE, LanguageSlot.TARGET, "auto"))
    }


    @Test
    fun ordered_prioritizesAutomaticCurrentPinnedAndRecentThenKeepsLocalizedOrder() {
        data class Case(
            val name: String,
            val slot: LanguageSlot,
            val pinned: List<String>,
            val currentSource: String,
            val currentTarget: String,
            val expectedPrefix: List<String>
        )

        val cases = listOf(
            Case(
                name = "source-keeps-auto-as-selectable",
                slot = LanguageSlot.SOURCE,
                pinned = listOf("ko", "ja", "auto"),
                currentSource = "en",
                currentTarget = "zh-CN",
                expectedPrefix = listOf("auto", "en", "ko", "ja", "fr", "de", "zh-CN", "zh-TW")
            ),
            Case(
                name = "target-skips-auto-and-keeps-current-first",
                slot = LanguageSlot.TARGET,
                pinned = listOf("auto", "ja", "ko"),
                currentSource = "auto",
                currentTarget = "zh-CN",
                expectedPrefix = listOf("zh-CN", "ja", "ko", "fr", "de", "en", "zh-TW")
            )
        )

        cases.forEach { case ->
            val codes = LanguageQuickSwitchOptions.ordered(
                slot = case.slot,
                pinned = case.pinned,
                currentSource = case.currentSource,
                currentTarget = case.currentTarget,
                allLanguages = listOf("auto", "de", "en", "fr", "ja", "ko", "zh-CN", "zh-TW").map(Languages::byCode),
                recent = listOf("fr", "ko")
            ).map { it.code }

            assertEquals(case.name, case.expectedPrefix, codes.take(case.expectedPrefix.size))
        }
    }

    @Test
    fun ordered_targetLanguagesNeverIncludeAuto() {
        val codes = LanguageQuickSwitchOptions.ordered(
            slot = LanguageSlot.TARGET,
            pinned = listOf("auto"),
            currentSource = "ja",
            currentTarget = "auto",
            allLanguages = Languages.ALL
        ).map { it.code }

        assertFalse(codes.contains("auto"))
    }

    @Test
    fun conflictsWithOtherSlot_tableDriven_disablesOnlyMatchingOppositeLanguage() {
        data class Case(
            val name: String,
            val slot: LanguageSlot,
            val candidate: String,
            val source: String,
            val target: String,
            val expected: Boolean,
        )

        val cases = listOf(
            Case("source matching target is disabled", LanguageSlot.SOURCE, "zh-CN", "ja", "zh-CN", true),
            Case("source different from target stays enabled", LanguageSlot.SOURCE, "en", "ja", "zh-CN", false),
            Case("target matching source is disabled", LanguageSlot.TARGET, "ja", "ja", "zh-CN", true),
            Case("target comparison ignores case", LanguageSlot.TARGET, "JA", "ja", "zh-CN", true),
            Case("automatic source stays available", LanguageSlot.SOURCE, "auto", "ja", "zh-CN", false),
        )

        cases.forEach { case ->
            val actual = LanguageQuickSwitchOptions.conflictsWithOtherSlot(
                slot = case.slot,
                candidateCode = case.candidate,
                currentSource = case.source,
                currentTarget = case.target,
            )
            if (case.expected) {
                assertTrue(case.name, actual)
            } else {
                assertFalse(case.name, actual)
            }
        }
    }
}
