package dev.clickn.translate.download

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.llm.LlmModelInstaller
import dev.clickn.translate.llm.LlmModelKind
import dev.clickn.translate.network.HttpBodyLogPolicy
import dev.clickn.translate.ocr.MangaOcrModelInstaller
import dev.clickn.translate.ocr.OrientationModelInstaller
import dev.clickn.translate.ocr.PaddleModelInstaller
import dev.clickn.translate.ocr.TesseractModelFiles
import dev.clickn.translate.translate.executeForTranslation
import java.io.EOFException
import java.io.IOException
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton
import javax.net.ssl.SSLException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response

internal enum class ModelDownloadNetworkTarget {
    LOCAL_LLM, PADDLE_OCR, MANGA_OCR, ORIENTATION, TESSERACT_ARABIC, ML_KIT_TRANSLATION;
}

internal enum class ModelDownloadNetworkFailureKind {
    NO_NETWORK, DNS, TLS, TIMEOUT, CONNECTION, HTTP, INVALID_SOURCE, UNKNOWN;
}

internal data class ModelDownloadNetworkProbeResult(
    val target: ModelDownloadNetworkTarget, val successful: Boolean, val host: String,
    val httpCode: Int? = null, val elapsedMs: Long = 0L, val failureKind: ModelDownloadNetworkFailureKind? = null,
    val detail: String = "", val cause: Throwable? = null,
)

internal object ModelDownloadNetworkPolicy {
    fun acceptsHttpCode(code: Int) = code in 200 until 300

    fun classifyFailure(error: Throwable) = when (error) {
        is SSLException -> ModelDownloadNetworkFailureKind.TLS
        is UnknownHostException -> ModelDownloadNetworkFailureKind.DNS
        is ConnectException, is EOFException -> ModelDownloadNetworkFailureKind.CONNECTION
        is SocketTimeoutException -> ModelDownloadNetworkFailureKind.TIMEOUT
        is IllegalArgumentException -> ModelDownloadNetworkFailureKind.INVALID_SOURCE
        else -> ModelDownloadNetworkFailureKind.UNKNOWN
    }

    fun configuredModels(version: PaddleModelVersion) = listOf(
        ModelDownloadSpec.llm(LlmModelKind.SAKURA_1_5B_Q4), ModelDownloadSpec.paddle(version), ModelDownloadSpec.mangaOcr(),
    )

    fun response(target: ModelDownloadNetworkTarget, reply: Response, startedNs: Long): ModelDownloadNetworkProbeResult {
        val code = reply.code
        val failure = when {
            !acceptsHttpCode(code) -> ModelDownloadNetworkFailureKind.HTTP
            reply.body?.source()?.request(1) != true -> ModelDownloadNetworkFailureKind.CONNECTION
            else -> null
        }
        val error = if (failure == ModelDownloadNetworkFailureKind.CONNECTION) EOFException("Empty model response") else null
        val description = when (failure) {
            ModelDownloadNetworkFailureKind.HTTP -> "HTTP $code"
            null -> ""
            else -> error?.message.orEmpty()
        }
        return ModelDownloadNetworkProbeResult(target, failure == null, reply.request.url.host, code,
            TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - startedNs), failure, description, error)
    }
}

@Singleton
class ModelDownloadNetworkTester @Inject constructor(
    @ApplicationContext private val context: Context, private val baseClient: OkHttpClient,
    private val settingsRepository: SettingsRepository, private val llmInstaller: LlmModelInstaller,
    private val paddleInstaller: PaddleModelInstaller, private val mangaOcrInstaller: MangaOcrModelInstaller,
    private val orientationModelInstaller: OrientationModelInstaller,
) {
    internal suspend fun requireReachable(spec: ModelDownloadSpec): ModelDownloadNetworkProbeResult {
        val result = inspect(spec, settingsRepository.get().apiTimeoutSeconds)
        if (result.successful) return result
        result.cause?.let { throw it }
        result.httpCode?.let { throw ModelDownloadHttpException(it) }
        throw IOException(result.detail)
    }

    internal suspend fun probeConfiguredSources(): List<ModelDownloadNetworkProbeResult> {
        val settings = settingsRepository.get()
        return ModelDownloadNetworkPolicy.configuredModels(settings.paddleModelVersion).map { spec ->
            inspect(spec, settings.apiTimeoutSeconds)
        }
    }

    private suspend fun inspect(spec: ModelDownloadSpec, timeout: Int): ModelDownloadNetworkProbeResult = withContext(Dispatchers.IO) {
        val target = when (spec.type) {
            ModelDownloadType.ORIENTATION -> ModelDownloadNetworkTarget.ORIENTATION
            ModelDownloadType.PADDLE -> ModelDownloadNetworkTarget.PADDLE_OCR
            ModelDownloadType.LLM -> ModelDownloadNetworkTarget.LOCAL_LLM
            ModelDownloadType.TESSERACT_ARABIC -> ModelDownloadNetworkTarget.TESSERACT_ARABIC
            ModelDownloadType.MANGA_OCR -> ModelDownloadNetworkTarget.MANGA_OCR
            ModelDownloadType.ML_KIT_TRANSLATION -> ModelDownloadNetworkTarget.ML_KIT_TRANSLATION
        }
        var host = ""
        val start = System.nanoTime()
        try {
            val url = when (spec.type) {
                ModelDownloadType.ORIENTATION -> orientationModelInstaller.downloadProbeUrl()
                ModelDownloadType.PADDLE -> paddleInstaller.downloadProbeUrl(PaddleModelVersion.valueOf(spec.variant))
                ModelDownloadType.MANGA_OCR -> mangaOcrInstaller.downloadProbeUrl()
                ModelDownloadType.LLM -> llmInstaller.downloadProbeUrl(LlmModelKind.valueOf(spec.variant))
                ModelDownloadType.TESSERACT_ARABIC -> TesseractModelFiles.models.first().url
                ModelDownloadType.ML_KIT_TRANSLATION -> error("ML Kit manages model download URLs")
            }.toHttpUrl()
            host = url.host
            val network = context.getSystemService(ConnectivityManager::class.java)
            val active = network?.activeNetwork?.let(network::getNetworkCapabilities)
            if (active?.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) != true) {
                return@withContext ModelDownloadNetworkProbeResult(target, false, host,
                    failureKind = ModelDownloadNetworkFailureKind.NO_NETWORK, detail = "No active network")
            }
            val limit = timeout.coerceIn(5, 120).toLong()
            val client = baseClient.newBuilder().apply {
                connectTimeout(limit, TimeUnit.SECONDS)
                readTimeout(limit, TimeUnit.SECONDS)
                callTimeout(limit, TimeUnit.SECONDS)
            }.build()
            val request = Request.Builder().url(url).header("Range", "bytes=0-0")
                .tag(HttpBodyLogPolicy::class.java, HttpBodyLogPolicy.METADATA_ONLY).build()
            client.newCall(request).executeForTranslation().use { ModelDownloadNetworkPolicy.response(target, it, start) }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            currentCoroutineContext().ensureActive()
            ModelDownloadNetworkProbeResult(target, false, host, elapsedMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start),
                failureKind = ModelDownloadNetworkPolicy.classifyFailure(failure), detail = failure.message ?: failure.javaClass.simpleName,
                cause = failure)
        }
    }
}
