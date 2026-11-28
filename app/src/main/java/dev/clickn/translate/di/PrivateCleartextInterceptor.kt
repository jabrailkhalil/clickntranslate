package dev.clickn.translate.di

import java.io.IOException
import java.net.InetAddress
import java.util.Collections
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import okhttp3.HttpUrl
import okhttp3.Interceptor
import okhttp3.Response

@Singleton
class PrivateCleartextInterceptor @Inject constructor() : Interceptor {
    private class Hosts(values: Set<String>) {
        val entries: Set<String> = Collections.unmodifiableSet(HashSet(values))
        val lookup = entries.mapTo(HashSet()) { it.lowercase(Locale.ROOT) }
    }

    @Volatile private var hosts = Hosts(emptySet())
    var allowedHosts: Set<String>
        get() = hosts.entries
        set(value) {
            if (value != hosts.entries) hosts = Hosts(value)
        }

    internal fun permits(url: HttpUrl): Boolean {
        if (url.isHttps) return true
        val name = url.host
        if (name == "localhost" || name in hosts.lookup) return true
        if (':' !in name) {
            if (!name.all { it in '0'..'9' || it == '.' }) return false
            val octets = name.split('.')
            if (octets.size != 4 || octets.any { it.length !in 1..3 || it.toIntOrNull() !in 0..255 }) return false
        }
        // OkHttp has already canonicalised IPv6. Only numeric addresses reach the platform parser.
        val address = try { InetAddress.getByName(name) } catch (_: java.net.UnknownHostException) { return false }
        return address.isLoopbackAddress || address.isLinkLocalAddress || address.isSiteLocalAddress
    }

    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        if (!permits(request.url)) throw IOException(
            "Use HTTPS for ${request.url.host}, or explicitly allow that host in the HTTP settings."
        )
        return chain.proceed(request)
    }
}
