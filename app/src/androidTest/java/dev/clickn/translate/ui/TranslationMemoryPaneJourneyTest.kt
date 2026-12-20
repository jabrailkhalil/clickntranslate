package dev.clickn.translate.ui

import android.content.res.Configuration
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.translate.TranslationMemoryEntity
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import java.util.Locale
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class TranslationMemoryPaneJourneyTest {
    @get:Rule val compose = createEmptyComposeRule()
    private var restoreLocale: (() -> Unit)? = null

    @After fun restoreFixtureLocale() {
        restoreLocale?.invoke()
    }

    @Test fun captureFiveStatesAndExerciseEditing() {
        val instrument = InstrumentationRegistry.getInstrumentation()
        val arguments = InstrumentationRegistry.getArguments()
        val run = arguments.getString("memoryRun") ?: "candidate"
        require(run.matches(Regex("[A-Za-z0-9_-]{1,40}")))
        val lang = arguments.getString("memoryLocale") ?: "en"
        require(lang in setOf("en", "ru", "zh-CN", "fr", "es", "de"))
        val theme = arguments.getString("memoryTheme") ?: "light"
        require(theme == "light" || theme == "dark")
        val priorTag = AppLocalePrefs.read(instrument.targetContext)
        val priorDefault = Locale.getDefault()
        restoreLocale = {
            AppLocalePrefs.write(instrument.targetContext, priorTag)
            Locale.setDefault(priorDefault)
        }
        // Dialogs inherit the activity configuration, including the stored in-app language.
        AppLocalePrefs.write(instrument.targetContext, lang)
        val output = File(instrument.targetContext.filesDir, "qa-translation-memory/$run/$theme-$lang")
        check(output.isDirectory || output.mkdirs())
        val first = entry(11, "dev.local.reader", "Station Reader", "Boarding at platf0rm seven",
            "Boarding at platform seven", "Посадка у седьмой платформы", "ru")
        val global = entry(22, "", "", "The café reopens tomorrow", "The café reopens tomorrow",
            "Le café rouvre demain", "fr")
        val rows = mutableStateOf(listOf(first, global))
        val search = mutableStateOf("")
        val disabled = mutableStateOf(false)
        val saved = mutableListOf<Triple<Long, String, String>>()
        var rejectNextEdit = true
        val removed = mutableListOf<Long>()
        val config = Configuration(instrument.targetContext.resources.configuration).apply {
            setLocale(Locale.forLanguageTag(lang))
        }
        val localized = instrument.targetContext.createConfigurationContext(config)
        fun label(id: Int) = localized.getString(id)

        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                WindowCompat.getInsetsController(activity.window, activity.window.decorView)
                    .hide(WindowInsetsCompat.Type.statusBars())
                // Apply the fixture locale to the activity context to retain its native dialog window token.
                val paneContext = android.view.ContextThemeWrapper(activity, 0).apply {
                    applyOverrideConfiguration(config)
                }
                activity.setContent {
                    CompositionLocalProvider(LocalContext provides paneContext, LocalConfiguration provides config) {
                        ClickTranslateTheme(if (theme == "dark") ThemeMode.DARK else ThemeMode.LIGHT) {
                            Surface(Modifier.fillMaxSize()) {
                                TranslationMemoryPane(
                                    entries = rows.value,
                                    query = search.value,
                                    onUpdate = update@{ id, source, translation ->
                                        if (rejectNextEdit) {
                                            rejectNextEdit = false
                                            return@update false
                                        }
                                        saved.add(Triple(id, source, translation))
                                        rows.value = rows.value.map {
                                            if (it.id == id) it.copy(correctedSource = source, correctedTranslation = translation) else it
                                        }
                                        true
                                    },
                                    onDelete = { id ->
                                        removed.add(id)
                                        rows.value = rows.value.filter { it.id != id }
                                    },
                                    masterSwitch = {
                                        SwitchRow(label(R.string.translation_library_disable_all), disabled.value) {
                                            disabled.value = it
                                        }
                                    },
                                )
                            }
                        }
                    }
                }
            }

            try {
                compose.onNodeWithText(first.correctedSource).assertIsDisplayed()
                compose.onNodeWithText(global.correctedTranslation).assertIsDisplayed()
                capture(output, "01-populated")

                compose.runOnIdle { rows.value = emptyList() }
                compose.onNodeWithText(label(R.string.translation_memory_empty)).assertIsDisplayed()
                compose.onNodeWithText(label(R.string.translation_library_disable_all)).assertIsDisplayed()
                capture(output, "02-empty")

                compose.runOnIdle { rows.value = listOf(first, global); search.value = "unmatched-709159" }
                compose.onNodeWithText(label(R.string.translation_memory_filter_empty)).assertIsDisplayed()
                compose.onNodeWithText(first.correctedSource).assertDoesNotExist()
                capture(output, "03-no-matches")

                compose.runOnIdle { search.value = "" }
                val edit = label(R.string.translation_memory_edit)
                compose.onAllNodes(hasContentDescription(edit) or hasText(edit)).onFirst().performClick()
                val fields = compose.onAllNodes(hasSetTextAction())
                fields.assertCountEquals(2)
                capture(output, "04-editor")

                val save = compose.onNode(
                    hasText(label(R.string.translation_memory_save)) and hasAnyAncestor(isDialog()),
                )
                save.assertIsEnabled()
                fields[0].performTextReplacement("")
                save.assertIsNotEnabled()
                val revisedSource = "Boarding at platform eight"
                val revisedTranslation = "Посадка у восьмой платформы"
                fields[0].performTextReplacement(revisedSource)
                fields[1].performTextReplacement(revisedTranslation)
                save.assertIsDisplayed().assertIsEnabled().performClick()
                compose.onNodeWithText(label(R.string.library_write_failed)).assertIsDisplayed()
                capture(output, "05-write-retry")
                fields[0].assertTextContains(revisedSource)
                fields[1].assertTextContains(revisedTranslation)
                compose.runOnIdle { assertEquals(0, saved.size) }
                save.assertIsEnabled().performClick()
                compose.onNodeWithText(revisedSource).assertIsDisplayed()
                compose.runOnIdle { assertEquals(listOf(Triple(first.id, revisedSource, revisedTranslation)), saved) }

                val delete = label(R.string.translation_memory_delete)
                fun openDelete() = compose.onAllNodes(hasContentDescription(delete) or hasText(delete))
                    .onFirst().performClick()
                openDelete()
                compose.onNodeWithText(label(R.string.translation_memory_delete_confirm_title)).assertIsDisplayed()
                capture(output, "05-delete-confirmation")
                Espresso.pressBack()
                compose.onNodeWithText(revisedTranslation).assertIsDisplayed()
                compose.runOnIdle { assertEquals(emptyList<Long>(), removed) }

                openDelete()
                val deleteButton = hasClickAction() and
                    (hasText(label(R.string.dictionary_pack_delete)) or hasText(delete)) and hasAnyAncestor(isDialog())
                compose.onNode(deleteButton).performClick()
                compose.onNodeWithText(revisedTranslation).assertDoesNotExist()
                compose.onNodeWithText(global.correctedTranslation).assertIsDisplayed()
                compose.runOnIdle { assertEquals(listOf(first.id), removed) }
            } catch (failure: Throwable) {
                runCatching { capture(output, "failure") }
                throw failure
            }
        }
    }

    private fun capture(directory: File, name: String) = captureUiFixture(compose, directory, name)

    private fun entry(
        id: Long,
        pkg: String,
        app: String,
        observed: String,
        source: String,
        translation: String,
        target: String,
    ) = TranslationMemoryEntity(
        id = id, scopePackage = pkg, appLabel = app, sourceLang = "en", targetLang = target,
        observedSource = observed, normalizedObservedSource = observed.lowercase(Locale.ROOT),
        normalizedObservedLength = observed.length, correctedSource = source,
        normalizedCorrectedSource = source.lowercase(Locale.ROOT), normalizedCorrectedLength = source.length,
        correctedTranslation = translation, createdAtMs = 1, updatedAtMs = 2, lastUsedAtMs = 3, hitCount = 1,
    )
}
