package dev.clickn.translate.data

import java.util.concurrent.TimeUnit
import okhttp3.OkHttpClient

fun OkHttpClient.withApiTimeout(seconds: Int): OkHttpClient {
    val requestSeconds = seconds.coerceIn(5, 600)
    val connectSeconds = (requestSeconds / 2).coerceIn(5, 15)
    val requestMs = requestSeconds * 1000
    if (connectTimeoutMillis == connectSeconds * 1000 && readTimeoutMillis == requestMs &&
        writeTimeoutMillis == requestMs && callTimeoutMillis == requestMs) return this

    return newBuilder().apply {
        connectTimeout(connectSeconds.toLong(), TimeUnit.SECONDS)
        readTimeout(requestSeconds.toLong(), TimeUnit.SECONDS)
        writeTimeout(requestSeconds.toLong(), TimeUnit.SECONDS)
        callTimeout(requestSeconds.toLong(), TimeUnit.SECONDS)
    }.build()
}
