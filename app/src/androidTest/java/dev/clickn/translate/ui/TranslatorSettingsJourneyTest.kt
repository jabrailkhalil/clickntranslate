package dev.clickn.translate.ui

import android.content.Context
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.FloatingSkill
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.MenuItemId
import dev.clickn.translate.translate.BalanceAmount
import dev.clickn.translate.translate.ConnectionBalance
import dev.clickn.translate.translate.TestResult
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import java.math.BigDecimal
import java.util.Locale
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class TranslatorSettingsJourneyTest {
    @get:Rule val compose = createEmptyComposeRule()
    private enum class Choice(val code: String) { ENGLISH("en"), FRENCH("fr") }

    @Test fun providerCredentialsAndMenuOrderOnCompactForm() {
        val accounts = ProviderAccountDraft()
        val showOrder = mutableStateOf(false)
        val firstOrder = listOf(MenuItemId.HOME, MenuItemId.SETTINGS, MenuItemId.REGION)
        val order = mutableStateOf(firstOrder)
        host(content = {
            Column(Modifier.widthIn(max = 288.dp)) {
                if (showOrder.value) ArcMenuOrderEditor(order.value, FloatingSkill.FULL_SCREEN) { order.value = it }
                else ProviderFields(accounts, ProviderSetting.YoudaoKey, ProviderSetting.YoudaoSecret)
            }
        }) { ctx, _, shot ->
            val fields = compose.onAllNodes(hasSetTextAction())
            fields.assertCountEquals(2)
            fields[0].performTextReplacement("fixture-account")
            fields[1].performTextReplacement("fixture-password")
            compose.onAllNodesWithContentDescription(ctx.getString(R.string.secret_show))[1].performClick()
            compose.onNodeWithText("fixture-password").assertIsDisplayed()
            shot("07-account-fields")
            compose.runOnIdle {
                assertEquals("fixture-account", accounts[ProviderSetting.YoudaoKey])
                assertEquals("fixture-password", accounts[ProviderSetting.YoudaoSecret])
                showOrder.value = true
            }
            val handles = compose.onAllNodesWithContentDescription(ctx.getString(R.string.settings_arc_menu_drag_handle))
            handles.assertCountEquals(3)
            val home = compose.onNodeWithText(ctx.getString(R.string.settings_arc_menu_item_home))
            val region = compose.onNodeWithText(ctx.getString(R.string.settings_arc_menu_item_region))
            val before = home.fetchSemanticsNode().boundsInRoot.center
            val after = region.fetchSemanticsNode().boundsInRoot.center
            handles[0].performTouchInput {
                down(center)
                advanceEventTime(viewConfiguration.longPressTimeoutMillis + 100)
                moveBy(Offset(0f, after.y - before.y))
                up()
            }
            compose.runOnIdle { assertEquals(listOf(MenuItemId.SETTINGS, MenuItemId.REGION, MenuItemId.HOME), order.value) }
            shot("08-reordered-menu")
        }
    }

    @Test fun connectionStatesAndPicker() {
        val key = mutableStateOf(0)
        var pending = CompletableDeferred<TestResult>()
        val fetched = mutableStateOf(emptyList<String>())
        val picked = mutableListOf<String>()
        val names = listOf("catalog-small", "catalog-standard", "catalog-wide")
        val oldRequestReturned = AtomicBoolean()
        val callbacks = mutableListOf<String>()
        host(content = {
            TranslatorConnectionTestPanel(key.value, onTest = {
                val request = pending
                withContext(NonCancellable) { request.await() }.also {
                    if (it.message == "Old response") oldRequestReturned.set(true)
                }
            }, onModels = { models ->
                callbacks += models.joinToString()
                fetched.value = models
            })
            if (fetched.value.isNotEmpty()) TranslatorModelPicker(fetched.value) { picked += it }
        }) { ctx, out, shot ->
            val action = ctx.getString(R.string.settings_test_connection)
            val busy = ctx.getString(R.string.settings_test_testing)
            compose.onNodeWithText(action).assertIsDisplayed()
            shot("01-idle")
            compose.onNodeWithText(action).performClick()
            compose.onNodeWithText(busy).assertIsNotEnabled()
            shot("02-testing")
            pending.complete(TestResult(true, "Catalog received", names, ConnectionBalance.Available(
                listOf(BalanceAmount("USD", BigDecimal("12.40"))), canUseApi = true,
            )))
            compose.onNodeWithText("Catalog received", substring = true).assertIsDisplayed()
            compose.runOnIdle { assertEquals(names, fetched.value) }
            shot("03-success")
            compose.onNodeWithText(ctx.getString(R.string.settings_test_pick_model)).performClick()
            compose.onNodeWithText(names[1]).assertIsDisplayed()
            if (InstrumentationRegistry.getArguments().getString("journeyRun") == "candidate") {
                val label = ctx.resources.getQuantityString(R.plurals.settings_test_model_count, names.size, names.size)
                compose.onNodeWithText(label).assertIsDisplayed()
                verifyModelCountGrammar(ctx)
            }
            shot("04-models")
            compose.onNodeWithText(names[1]).performClick()
            compose.runOnIdle { assertEquals(listOf(names[1]), picked) }
            compose.runOnIdle { pending = CompletableDeferred() }
            compose.onNodeWithText(action).performClick()
            compose.onNodeWithText(ctx.getString(R.string.settings_test_pick_model)).assertDoesNotExist()
            val priorMessageVisible = compose.onAllNodesWithText("Catalog received").fetchSemanticsNodes().isNotEmpty()
            pending.complete(TestResult(true, "Account reachable", balance = ConnectionBalance.Available(
                listOf(BalanceAmount("USD", BigDecimal.ZERO)), canUseApi = false,
            )))
            compose.onNodeWithText("Account reachable").assertIsDisplayed()
            shot("07-unavailable-balance")
            compose.runOnIdle {
                key.value++; fetched.value = emptyList()
                pending = CompletableDeferred()
            }
            compose.onNodeWithText("Catalog received", substring = true).assertDoesNotExist()
            compose.onNodeWithText(action).performClick()
            pending.complete(TestResult(false, "Endpoint unavailable", balance = ConnectionBalance.Failed("fixture")))
            compose.onNodeWithText("Endpoint unavailable", substring = true).assertIsDisplayed()
            shot("05-failed")
            val stale = CompletableDeferred<TestResult>()
            compose.runOnIdle { key.value++; pending = stale }
            compose.onNodeWithText(action).performClick()
            compose.onNodeWithText(busy).assertIsDisplayed()
            compose.runOnIdle { key.value++ }
            compose.onNodeWithText(action).assertIsEnabled()
            stale.complete(TestResult(true, "Old response", listOf("stale")))
            compose.waitUntil(5_000) { oldRequestReturned.get() }
            compose.onNodeWithText("Old response", substring = true).assertDoesNotExist()
            compose.runOnIdle {
                assertEquals(emptyList<String>(), fetched.value)
                assertEquals(listOf("", names.joinToString(), "", "", "", "", ""), callbacks)
                File(out, "result-history.json").writeText(
                    JSONArray(listOf(priorMessageVisible, JSONArray(callbacks))).toString(),
                )
            }
        }
    }

    @Test fun enumPickerFocusesTheAttachedSearchField() {
        val selected = mutableStateOf(Choice.ENGLISH)
        host(content = {
            EnumLanguagePicker(
                label = "Route", current = selected.value, options = Choice.entries,
                labelResOf = { Languages.byCode(it.code).nameRes }, bcp47Of = Choice::code,
                onSelect = { selected.value = it },
            )
        }) { ctx, _, shot ->
            compose.onNodeWithText("Route").performClick()
            val field = compose.onNode(hasSetTextAction())
            field.assertIsFocused()
            val wanted = Languages.nameOf(ctx, "fr")
            field.performTextReplacement(wanted)
            shot("06-enum-picker")
            compose.onNode(hasText(wanted) and hasClickAction() and !hasSetTextAction()).performClick()
            compose.runOnIdle { assertEquals(Choice.FRENCH, selected.value) }
        }
    }

    private fun verifyModelCountGrammar(context: Context) {
        val checks = mapOf(
            "en" to listOf("1 model", "2 models", "5 models"),
            "de" to listOf("1 Modell", "2 Modelle", "5 Modelle"),
            "es" to listOf("1 modelo", "2 modelos", "5 modelos"),
            "fr" to listOf("1 modèle", "2 modèles", "5 modèles"),
            "ru" to listOf("1 модель", "2 модели", "5 моделей"),
            "zh-CN" to listOf("1 个模型", "2 个模型", "5 个模型"),
        )
        for ((tag, labels) in checks) {
            val configuration = android.content.res.Configuration(context.resources.configuration)
            configuration.setLocale(Locale.forLanguageTag(tag))
            val res = context.createConfigurationContext(configuration).resources
            listOf(1, 2, 5).zip(labels).forEach { (n, expected) ->
                assertEquals(tag, expected, res.getQuantityString(R.plurals.settings_test_model_count, n, n))
            }
        }
    }

    private fun host(content: @Composable () -> Unit, run: (Context, File, (String) -> Unit) -> Unit) {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val args = InstrumentationRegistry.getArguments()
        val mode = args.getString("journeyRun") ?: "candidate"
        val theme = args.getString("journeyTheme") ?: "light"
        val lang = args.getString("journeyLocale") ?: "en"
        require(mode.matches(Regex("[A-Za-z0-9_-]{1,40}")))
        require(theme in setOf("light", "dark") && lang in setOf("en", "ru"))
        val target = instrumentation.targetContext
        val out = File(target.filesDir, "qa-translator-settings/$mode/$theme-$lang")
        check(out.isDirectory || out.mkdirs())
        val prior = AppLocalePrefs.read(target)
        val priorDefault = Locale.getDefault()
        try {
            AppLocalePrefs.write(target, lang)
            val ctx = AppLocalePrefs.wrap(target)
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    WindowCompat.getInsetsController(activity.window, activity.window.decorView).hide(WindowInsetsCompat.Type.statusBars())
                    activity.setContent {
                        ClickTranslateTheme(if (theme == "dark") ThemeMode.DARK else ThemeMode.LIGHT) {
                            Surface(Modifier.fillMaxSize()) { Column(Modifier.padding(16.dp)) { content() } }
                        }
                    }
                }
                try {
                    run(ctx, out) { captureUiFixture(compose, out, it) }
                } catch (failure: Throwable) {
                    runCatching { captureUiFixture(compose, out, "failure") }
                    throw failure
                }
            }
        } finally {
            AppLocalePrefs.write(target, prior)
            Locale.setDefault(priorDefault)
        }
    }
}
