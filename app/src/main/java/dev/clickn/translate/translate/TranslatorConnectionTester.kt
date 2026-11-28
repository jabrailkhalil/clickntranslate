package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.data.withApiTimeout
import java.io.IOException
import java.math.BigDecimal
import java.net.URI
import java.text.NumberFormat
import java.util.Currency
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.coroutines.resume
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import okhttp3.Call
import okhttp3.Callback
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response

data class BalanceAmount(val currency: String, val total: BigDecimal)
sealed interface ConnectionBalance {
    data class Available(val amounts: List<BalanceAmount>, val canUseApi: Boolean) : ConnectionBalance
    data class Failed(val reason: String) : ConnectionBalance
}

internal fun deepSeekBalanceUrl(settings: Settings): String? {
    if (settings.translatorEngine != TranslatorEngine.OPENAI || settings.apiKey.isBlank()) return null
    val uri = runCatching { URI(settings.baseUrl.trim()) }.getOrNull() ?: return null
    if (!uri.scheme.equals("https", true) || !uri.host.equals("api.deepseek.com", true)) return null
    if (uri.rawUserInfo != null || uri.rawQuery != null || uri.rawFragment != null) return null
    if (uri.port != -1 && uri.port != 443) return null
    val path = uri.rawPath?.trimEnd('/').orEmpty()
    return "https://api.deepseek.com/user/balance".takeIf { path.isEmpty() || path == "/v1" }
}

private val balanceNumber = Regex("-?[0-9]{1,24}(?:\\.[0-9]{1,12})?")

internal fun parseDeepSeekBalance(raw: String, json: Json): ConnectionBalance.Available {
    val body = runCatching { json.parseToJsonElement(raw) as? JsonObject }.getOrNull()
        ?: error("Invalid balance object")
    val available = (body["is_available"] as? JsonPrimitive)?.booleanOrNull ?: error("Missing balance availability")
    val entries = body["balance_infos"] as? JsonArray ?: error("Missing balance info")
    require(entries.size in 1..8)
    val amounts = entries.map { value ->
        val entry = value as? JsonObject ?: error("Invalid balance info")
        val currency = (entry["currency"] as? JsonPrimitive)?.content ?: error("Missing balance currency")
        Currency.getInstance(currency)
        val total = (entry["total_balance"] as? JsonPrimitive)?.content ?: error("Missing balance amount")
        require(balanceNumber.matches(total))
        BalanceAmount(currency, total.toBigDecimal())
    }
    return ConnectionBalance.Available(amounts, available)
}

internal fun formatConnectionBalance(balance: ConnectionBalance.Available, locale: Locale): String =
    balance.amounts.joinToString(" / ") { amount ->
        val format = NumberFormat.getCurrencyInstance(locale)
        format.currency = Currency.getInstance(amount.currency)
        val digits = amount.total.scale().coerceAtLeast(2)
        format.maximumFractionDigits = digits
        format.minimumFractionDigits = digits
        format.format(amount.total)
    }

@Singleton
class TranslatorConnectionTester @Inject constructor(
    private val translator: RoutingTranslator,
    private val balances: DeepSeekBalanceClient,
) {
    suspend fun test(settings: Settings): TestResult =
        runConnectionTest(settings, translator::testConnection, balances::query)
}

internal suspend fun runConnectionTest(
    settings: Settings,
    testEngine: suspend (Settings) -> TestResult,
    queryBalance: suspend (Settings) -> ConnectionBalance,
): TestResult = coroutineScope {
    val wallet = if (deepSeekBalanceUrl(settings) == null) null else async {
        try {
            queryBalance(settings)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            ConnectionBalance.Failed(failure.javaClass.simpleName)
        }
    }
    val connection = try {
        testEngine(settings)
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (failure: Exception) {
        TestResult(false, failure.javaClass.simpleName)
    }
    if (wallet == null) connection else connection.copy(balance = wallet.await())
}

@Singleton
class DeepSeekBalanceClient @Inject constructor(private val client: OkHttpClient, private val json: Json) {
    suspend fun query(settings: Settings): ConnectionBalance {
        val endpoint = deepSeekBalanceUrl(settings) ?: return ConnectionBalance.Failed("unsupported_endpoint")
        return try {
            val request = Request.Builder().url(endpoint)
                .header("Authorization", "Bearer " + settings.apiKey.trim())
                .header("Accept", "application/json")
                .build()
            val http = client.withApiTimeout(settings.apiTimeoutSeconds).newBuilder()
                .followRedirects(false)
                .followSslRedirects(false)
                .build()
            readBalance(http.newCall(request))
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            ConnectionBalance.Failed(failure.javaClass.simpleName)
        }
    }

    private suspend fun readBalance(call: Call): ConnectionBalance = suspendCancellableCoroutine { result ->
        result.invokeOnCancellation { call.cancel() }
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                result.resume(ConnectionBalance.Failed(e.javaClass.simpleName))
            }

            override fun onResponse(call: Call, response: Response) {
                val balance = try {
                    response.use { reply ->
                        if (!reply.isSuccessful) return@use ConnectionBalance.Failed("HTTP_" + reply.code)
                        val source = reply.body?.source() ?: return@use ConnectionBalance.Failed("empty_body")
                        if (source.request(MAX_BODY_BYTES + 1)) return@use ConnectionBalance.Failed("body_too_large")
                        parseDeepSeekBalance(source.readUtf8(), json)
                    }
                } catch (failure: Exception) {
                    ConnectionBalance.Failed(failure.javaClass.simpleName)
                }
                result.resume(balance)
            }
        })
    }

    private companion object {
        const val MAX_BODY_BYTES = 65_536L
    }
}
