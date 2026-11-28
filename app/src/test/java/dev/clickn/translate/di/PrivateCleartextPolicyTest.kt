package dev.clickn.translate.di

import okhttp3.HttpUrl.Companion.toHttpUrl
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PrivateCleartextPolicyTest {
    @Test fun localAddressesAndExplicitHostsAreResolvedWithoutNetworkTraffic() {
        val policy = PrivateCleartextInterceptor()
        val choices = mutableSetOf("SeRvIcE.example")
        policy.allowedHosts = choices
        choices.add("elsewhere.example")
        for (address in listOf("localhost", "127.0.0.1", "[::1]", "192.168.4.1", "service.example")) {
            assertTrue(address, policy.permits("http://$address/".toHttpUrl()))
        }
        for (address in listOf("elsewhere.example", "api.service.example", "192.0.2.1", "[2001:db8::7]")) {
            assertFalse(address, policy.permits("http://$address/".toHttpUrl()))
            assertTrue(address, policy.permits("https://$address/".toHttpUrl()))
        }
        policy.allowedHosts = emptySet()
        assertFalse(policy.permits("http://service.example".toHttpUrl()))
    }
}
