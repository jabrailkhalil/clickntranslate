package dev.clickn.translate.ui

import dev.clickn.translate.data.*
import org.junit.Assert.*
import org.junit.Test

class EditorNetworkVoicesTest {
    @Test fun switchingAndReloadingAccountsKeepsUrlsKeysAndCustomReferenceWithTheirProvider() {
        val imported = Settings(
            ttsHttpBaseUrl = "http://local/speech", ttsHttpBearerToken = "local-token",
            ttsVolcengineBaseUrl = "https://a.example/api", ttsVolcengineApiKey = "first",
            ttsMiniMaxBaseUrl = "https://b.example/api", ttsMiniMaxApiKey = "second",
            ttsMimoBaseUrl = "https://c.example/api", ttsMimoApiKey = "third",
            ttsMiniMaxSpeed = 1.5f, ttsMiniMaxPitch = -3, ttsVolcengineToneFidelity = true,
            ttsMimoVoiceSampleUri = "content://samples/family"
        )
        val form = EditorNetworkVoices(imported)
        val accounts = listOf(form.volcengineAccount, form.miniMaxAccount, form.mimoAccount)
        val exportedAddresses = listOf(imported.ttsVolcengineBaseUrl, imported.ttsMiniMaxBaseUrl, imported.ttsMimoBaseUrl)
        assertEquals(exportedAddresses, accounts.map { it.url.value })
        assertEquals(listOf("first","second","third"), accounts.map { it.accessKey.value })
        form.miniMaxAccount.url.edit("https://edited.test/")
        form.mimoAccount.accessKey.edit("")
        assertEquals("https://edited.test/", form.miniMaxBaseUrl.value)
        assertEquals("third", imported.ttsMimoApiKey)
        assertEquals(listOf("first","second",""), accounts.map { it.accessKey.value })
        form.restore(imported.copy(ttsMimoVoiceSampleUri = ""))
        assertEquals(exportedAddresses, accounts.map { it.url.value })
        assertEquals("third", form.mimoApiKey.value)
        assertEquals("builtin:mimo_voice_reference_1", form.mimoVoiceSampleUri.value)
        assertEquals("local-token", form.httpBearerToken.value)
        assertEquals(-3, form.miniMaxPitch.value)
        assertTrue(form.volcengineToneFidelity.value)
    }

    @Test fun eachProviderHasItsOwnRealResolvablePlansAndOnlyMimoTokenPlansRestrictCloning() {
        val model = EditorNetworkVoices()
        val accounts = listOf(model.volcengineAccount, model.miniMaxAccount, model.mimoAccount)
        assertEquals(listOf(1,4,4), accounts.map { it.plans.size })
        for (account in accounts) {
            val resolved = account.plans.map { (_, base) -> account.resolve(base) }
            assertTrue(resolved.all { it != null && it.startsWith("https://") })
            assertEquals(resolved.size, resolved.toSet().size)
        }
        assertFalse(model.volcengineAccount.restrictsCustomVoice(model.volcengineBaseUrl.value))
        assertFalse(model.miniMaxAccount.restrictsCustomVoice(model.miniMaxBaseUrl.value))
        assertEquals(listOf(false,true,true,true), model.mimoAccount.plans.map { model.mimoAccount.restrictsCustomVoice(it.second) })
    }
}
