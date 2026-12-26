package dev.clickn.translate.ui

import android.content.Context
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.Surface
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.tts.MiniMaxManagedVoice
import dev.clickn.translate.tts.MiniMaxManagedVoiceType
import dev.clickn.translate.tts.MiniMaxVoiceCreationResult
import dev.clickn.translate.tts.MiniMaxVoiceDesignRequest
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import java.util.Locale
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MiniMaxVoiceJourneyTest {
    @get:Rule val compose = createEmptyComposeRule()
    private fun confirm(title: String, label: String) = compose.onNode(
        hasText(label) and hasClickAction() and
            hasAnyAncestor(isDialog() and hasAnyDescendant(hasText(title))),
    ).performClick()

    private class Account {
        val selected = mutableStateOf("InitialVoice")
        val choices = mutableListOf(
            MiniMaxManagedVoice("FixtureNarrator", MiniMaxManagedVoiceType.GENERATION, listOf("Quiet synthetic narrator")),
            MiniMaxManagedVoice("FixtureGuide", MiniMaxManagedVoiceType.CLONING, listOf("Calm synthetic guide")),
        )
        val preview = mutableListOf<Pair<String,String>>()
        val deleted = mutableListOf<String>()
        val trial = mutableListOf<String>()
        val designs = mutableListOf<MiniMaxVoiceDesignRequest>()
        val samples = mutableListOf<String>()
        var loads = 0
    }

    @Test fun findPreviewDeleteAndSelect() = withAccount { ctx, account, shot ->
        fun s(id: Int) = ctx.getString(id)
        val catalog = s(R.string.settings_tts_minimax_voice_search)
        compose.onNodeWithContentDescription(catalog).assertIsDisplayed()
        shot("01-field")
        compose.onNodeWithContentDescription(catalog).performClick()
        compose.onNodeWithText("FixtureNarrator").assertIsDisplayed()
        compose.runOnIdle { assertEquals(1,account.loads) }
        shot("02-catalog")
        for (resource in listOf(R.string.settings_tts_minimax_voice_tab_search,
            R.string.settings_tts_minimax_voice_tab_clone, R.string.settings_tts_minimax_voice_tab_design)) {
            val label = s(resource)
            compose.onNodeWithText(label, useUnmergedTree = true)
                .performSemanticsAction(SemanticsActions.GetTextLayoutResult) { read ->
                    val layouts = mutableListOf<TextLayoutResult>()
                    assertTrue(label, read(layouts))
                    val tab = layouts.single()
                    assertEquals(label, 1, tab.lineCount)
                    // A centered Tab can lay out its paragraph at the full slot width.
                    // Measure the actual line, excluding the empty alignment margins.
                    val width = tab.getLineRight(0) - tab.getLineLeft(0)
                    assertTrue("$label: $width in ${tab.size} at ${tab.getLineLeft(0)} to ${tab.getLineRight(0)} " +
                        "with paragraph width ${tab.multiParagraph.width}, ${tab.layoutInput.constraints}",
                        width > 0 && width <= tab.size.width)
                    assertFalse(label, tab.didOverflowHeight)
                    assertFalse(label, tab.isLineEllipsized(0))
                    assertEquals(label, label.length, tab.getLineEnd(0, visibleEnd = true))
                }
        }
        val search = compose.onNode(hasSetTextAction() and hasText(s(R.string.settings_tts_minimax_voice_search_placeholder)))
        search.performClick().performTextReplacement("NoSuchSyntheticName")
        val empty = compose.onNodeWithText(s(R.string.settings_tts_minimax_voice_no_results)).assertIsDisplayed()
        shot("03-no-results")
        val result = empty.fetchSemanticsNode()
        compose.runOnUiThread {
            assertTrue("The whole empty state must fit above the keyboard",
                !result.boundsInWindow.isEmpty && result.boundsInWindow.height >= result.size.height)
        }
        search.performTextReplacement("FixtureGuide")
        val delete = compose.onNodeWithContentDescription(s(R.string.settings_tts_minimax_voice_delete))
        delete.assertIsDisplayed()
        compose.onNodeWithContentDescription(s(R.string.settings_tts_minimax_voice_preview)).assertIsDisplayed()
        compose.onNodeWithText(s(R.string.settings_tts_minimax_voice_preview_cost_hint)).assertIsDisplayed()
        shot("03-search-match")
        search.performImeAction()
        search.assertIsNotFocused()
        val oneVoice = ctx.resources.getQuantityString(R.plurals.settings_tts_minimax_voice_results, 1, 1)
        compose.waitUntil(5_000) { compose.onNodeWithText(oneVoice).isDisplayed() }
        delete.assertIsDisplayed().performClick()
        compose.onNodeWithText(s(R.string.settings_tts_minimax_voice_delete_title)).assertIsDisplayed()
        shot("04-delete")
        Espresso.pressBack()
        compose.runOnIdle { assertTrue(account.deleted.isEmpty()) }
        compose.onNodeWithContentDescription(s(R.string.settings_tts_minimax_voice_delete)).performClick()
        confirm(s(R.string.settings_tts_minimax_voice_delete_title), s(R.string.settings_tts_minimax_voice_delete))
        compose.runOnIdle { assertEquals(listOf("FixtureGuide"),account.deleted) }
        val notice = compose.onNodeWithText(ctx.getString(R.string.settings_tts_minimax_voice_deleted, "FixtureGuide"))
        notice.assertIsDisplayed()
        search.performClick().performTextReplacement("FixtureNarrator")
        val preview = compose.onNodeWithContentDescription(s(R.string.settings_tts_minimax_voice_preview))
        compose.waitUntil(2_000) { !notice.isDisplayed() && preview.isDisplayed() }
        preview.assertIsDisplayed().assertIsEnabled().performClick()
        compose.runOnIdle { assertEquals("FixtureNarrator",account.preview.single().first) }
        compose.onNode(hasText("FixtureNarrator") and hasClickAction() and !hasSetTextAction()).performClick()
        compose.onNodeWithText(s(R.string.settings_tts_minimax_voice_use_title)).assertIsDisplayed()
        shot("05-use")
        confirm(s(R.string.settings_tts_minimax_voice_use_title), s(R.string.settings_tts_minimax_voice_use))
        compose.runOnIdle { assertEquals("FixtureNarrator", account.selected.value); assertTrue(account.samples.last().isNotBlank()) }
    }

    @Test fun cloneOptionsAndDesignedVoiceConfirmation() = withAccount { ctx, account, shot ->
        fun s(id: Int) = ctx.getString(id)
        compose.onNodeWithContentDescription(s(R.string.settings_tts_minimax_voice_search)).performClick()
        compose.onNodeWithText(s(R.string.settings_tts_minimax_voice_tab_clone)).performClick()
        compose.onNodeWithText(s(R.string.settings_tts_minimax_clone_source_select)).assertIsDisplayed()
        shot("06-clone")
        val noise = compose.onNode(hasText(s(R.string.settings_tts_minimax_clone_noise_reduction)) and hasClickAction())
        noise.performScrollTo().performClick()
        compose.onNodeWithText(s(R.string.settings_tts_minimax_voice_tab_design)).performClick()
        compose.onNodeWithText(s(R.string.settings_tts_minimax_design_prompt)).assertIsDisplayed()
        shot("07-design")
        fun field(label: Int) = compose.onNode(hasText(s(label)) and hasSetTextAction())
        field(R.string.settings_tts_minimax_design_prompt).performTextReplacement("A synthetic neutral narrator")
        shot("07-prompt")
        compose.onNode(hasText(s(R.string.settings_tts_minimax_design_ai_generate)) or
            hasContentDescription(s(R.string.settings_tts_minimax_design_ai_generate)))
            .performScrollTo().assertIsDisplayed().assertIsEnabled().performClick()
        compose.onNodeWithText("A synthetic neutral narrator, clearly articulated").assertExists()
        field(R.string.settings_tts_minimax_design_preview_text).performTextReplacement("A local test sample.")
        val create = compose.onNode(hasText(s(R.string.settings_tts_minimax_create)) and hasClickAction())
        create.performScrollTo().performClick()
        compose.onNodeWithText(s(R.string.settings_tts_minimax_create_confirm_title)).assertIsDisplayed()
        shot("08-create")
        compose.runOnIdle { assertTrue(account.designs.isEmpty()) }
        confirm(s(R.string.settings_tts_minimax_create_confirm_title), s(R.string.settings_tts_minimax_create))
        compose.runOnIdle {
            assertEquals("A synthetic neutral narrator, clearly articulated",account.designs.single().prompt)
            assertEquals("A local test sample.",account.designs.single().previewText)
            assertEquals("FixtureNewDesign",account.selected.value)
            assertTrue(account.trial.isEmpty())
        }
        field(R.string.settings_tts_minimax_design_preview_text).assertIsNotFocused()
        compose.onNode(hasText(s(R.string.settings_tts_minimax_design_trial_play)) and hasClickAction())
            .performScrollTo().assertIsDisplayed().assertIsEnabled().performClick()
        compose.waitUntil(5_000) { compose.runOnIdle { account.trial.isNotEmpty() } }
        compose.runOnIdle { assertEquals(listOf("f00d"),account.trial) }
        shot("09-designed")
    }

    private fun withAccount(actions: (Context, Account, (String) -> Unit) -> Unit) {
        val instrument = InstrumentationRegistry.getInstrumentation()
        val target = instrument.targetContext
        val args = InstrumentationRegistry.getArguments()
        val mode = args.getString("journeyRun") ?: "candidate"
        val theme = args.getString("journeyTheme") ?: "light"
        val lang = args.getString("journeyLocale") ?: "en"
        require(mode.matches(Regex("[A-Za-z0-9_-]{1,40}")) && theme in setOf("light","dark") &&
            lang in setOf("en", "ru", "de", "es", "fr", "zh-CN"))
        val dir = File(target.filesDir,"qa-voice-manager/$mode/$theme-$lang")
        check(dir.isDirectory || dir.mkdirs())
        val prior = AppLocalePrefs.read(target)
        val oldLocale = Locale.getDefault()
        val account = Account()
        try {
            AppLocalePrefs.write(target,lang)
            val ctx = AppLocalePrefs.wrap(target)
            ActivityScenario.launch(MainActivity::class.java).use { session ->
                session.onActivity { activity ->
                    activity.setContent {
                        activity.MainWindowTheme(if (theme == "dark") ThemeMode.DARK else ThemeMode.LIGHT) {
                            Surface(Modifier.fillMaxSize()) {
                                Column(Modifier.safeDrawingPadding().padding(16.dp)) {
                                    MiniMaxVoiceField(
                                        value = account.selected.value, onValueChange = { account.selected.value = it },
                                        baseUrl = "https://voice.invalid", apiKey = "local-fixture",
                                        onLoadManagedVoices = { _,_ -> account.loads++; account.choices.toList() },
                                        onCloneVoice = { error("Unexpected clone request") },
                                        onDesignVoice = {
                                            account.designs += it
                                            MiniMaxVoiceCreationResult(MiniMaxManagedVoice("FixtureNewDesign",MiniMaxManagedVoiceType.GENERATION), "f00d")
                                        },
                                        onPlayTrialAudio = { account.trial += it }, onGenerateVoiceDescription = { "$it, clearly articulated" },
                                        onDeleteVoice = { _,_,v -> account.deleted += v.voiceId; account.choices.remove(v) },
                                        previewLanguageTag = lang, onTestTextChange = { account.samples += it },
                                        onPreviewVoice = { v,text -> account.preview += v to text },
                                    )
                                }
                            }
                        }
                    }
                }
                var lastFrame = "start"
                try {
                    actions(ctx, account) { name ->
                        captureUiFixture(compose, dir, name)
                        lastFrame = name
                    }
                } catch (e: Throwable) {
                    runCatching { captureUiFixture(compose, dir, "failure-after-" + lastFrame) }
                    throw e
                }
            }
        } finally { AppLocalePrefs.write(target,prior); Locale.setDefault(oldLocale) }
    }
}
