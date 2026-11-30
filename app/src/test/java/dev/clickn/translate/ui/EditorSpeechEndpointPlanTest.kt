package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import java.util.Locale
import org.junit.Assert.*
import org.junit.Test

class EditorSpeechEndpointPlanTest {
    @Test fun regionalUrlsKeepTheirConfiguredSpellingAndOtherAccountsKeys() {
        val form = EditorNetworkVoices(Settings(ttsMiniMaxApiKey = "mini-test", ttsMimoApiKey = "mimo-test"))
        for (account in listOf(form.volcengineAccount, form.miniMaxAccount, form.mimoAccount)) {
            for (plan in account.plans) {
                val imported = "  " + plan.second.uppercase(Locale.ROOT) + "/// "
                account.url.edit(imported)
                assertEquals(plan, matchingVoicePlan(account.url.value, account.plans))
                assertEquals(imported, account.url.value)
                assertNotNull(account.resolve(plan.second))
            }
        }
        assertEquals("mini-test", form.miniMaxApiKey.value)
        assertEquals("mimo-test", form.mimoApiKey.value)
    }

    @Test fun customAndInvalidValuesAreEditableWithoutSelectingAnOfficialPlan() {
        val form = EditorNetworkVoices()
        val account = form.mimoAccount
        val official = account.plans.first().second
        val custom = "https://proxy.example.test/v1"
        for (value in listOf(custom, " ", ":::::", official + "/different-path")) {
            account.url.edit(value)
            assertNull(matchingVoicePlan(account.url.value, account.plans))
            assertEquals(value, form.mimoBaseUrl.value)
        }
        assertNotNull(account.resolve(custom))
        assertNull(account.resolve(":::::"))
        assertEquals(form.miniMaxAccount.plans.first().second, form.miniMaxBaseUrl.value)
    }
}
