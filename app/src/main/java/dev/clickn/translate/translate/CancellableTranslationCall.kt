package dev.clickn.translate.translate

import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import okhttp3.ResponseBody
import okio.Buffer
import okio.BufferedSource
import okio.ForwardingSource
import okio.buffer
import java.io.IOException
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.Call
import okhttp3.Callback
import okhttp3.Response

/** Read and decode on OkHttp's worker; cancelling a stale translation closes its socket. */
internal suspend fun <T> Call.awaitTranslationPayload(parse: (String) -> T): T =
    awaitTranslationPayload(null, parse)

internal suspend fun <T> Call.awaitTranslationPayload(
    onHttpError: ((Int, String) -> Exception)?,
    parse: (String) -> T,
): T =
    suspendCancellableCoroutine { continuation ->
        continuation.invokeOnCancellation { cancel() }
        enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                if (continuation.isActive) continuation.resumeWithException(e)
            }

            override fun onResponse(call: Call, response: Response) {
                try {
                    val result = response.use {
                        if (!it.isSuccessful) {
                            throw onHttpError?.invoke(it.code, it.peekBody(8_192).string())
                                ?: TranslationException("Translation service: HTTP ${it.code}")
                        }
                        val body = it.body?.source() ?: throw TranslationException("Empty service response")
                        if (body.request(1_048_577)) throw TranslationException("Service response is too large")
                        parse(body.readUtf8())
                    }
                    if (continuation.isActive) continuation.resume(result)
                } catch (error: Exception) {
                    if (continuation.isActive) continuation.resumeWithException(error)
                }
            }
        })
    }

/** Keeps cancellation attached to this exchange until its response body is consumed or closed. */
internal suspend fun Call.executeForTranslation(): Response {
    val caller = currentCoroutineContext()
    caller.ensureActive()
    val bodyLifetime = Job(caller[Job])
    bodyLifetime.invokeOnCompletion { failure ->
        if (failure != null) cancel()
    }

    try {
        val response = execute()
        val body = response.body
        if (body == null) {
            bodyLifetime.complete()
            return response
        }
        val guarded = object : ResponseBody() {
            private val input = object : ForwardingSource(body.source()) {
                override fun read(sink: Buffer, byteCount: Long): Long = try {
                    super.read(sink, byteCount).also { if (it == -1L) bodyLifetime.complete() }
                } catch (failure: IOException) {
                    bodyLifetime.complete()
                    caller.ensureActive()
                    throw failure
                }

                override fun close() {
                    try {
                        super.close()
                    } finally {
                        bodyLifetime.complete()
                    }
                }
            }.buffer()
            override fun contentType() = body.contentType()
            override fun contentLength() = body.contentLength()
            override fun source(): BufferedSource = input
        }
        return response.newBuilder().body(guarded).build()
    } catch (failure: Throwable) {
        bodyLifetime.complete()
        caller.ensureActive()
        throw failure
    }
}
