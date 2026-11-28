package dev.clickn.translate.ui

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities

internal enum class ModelDownloadNetworkKind { WIFI, CELLULAR, UNKNOWN }
internal enum class ModelDownloadNetworkWarning { CELLULAR, UNKNOWN }

internal fun classifyModelDownloadNetwork(
    hasWifi: Boolean,
    hasEthernet: Boolean,
    hasCellular: Boolean,
): ModelDownloadNetworkKind = when {
    hasEthernet || hasWifi -> ModelDownloadNetworkKind.WIFI
    hasCellular -> ModelDownloadNetworkKind.CELLULAR
    else -> ModelDownloadNetworkKind.UNKNOWN
}

internal fun modelDownloadNetworkWarningFor(kind: ModelDownloadNetworkKind): ModelDownloadNetworkWarning? =
    when (kind) {
        ModelDownloadNetworkKind.UNKNOWN -> ModelDownloadNetworkWarning.UNKNOWN
        ModelDownloadNetworkKind.CELLULAR -> ModelDownloadNetworkWarning.CELLULAR
        ModelDownloadNetworkKind.WIFI -> null
    }

internal fun currentModelDownloadNetworkKind(context: Context): ModelDownloadNetworkKind {
    val manager = context.getSystemService(ConnectivityManager::class.java) ?: return ModelDownloadNetworkKind.UNKNOWN
    val active = try {
        manager.getNetworkCapabilities(manager.activeNetwork)
    } catch (_: SecurityException) {
        null
    } ?: return ModelDownloadNetworkKind.UNKNOWN
    return classifyModelDownloadNetwork(
        hasWifi = active.hasTransport(NetworkCapabilities.TRANSPORT_WIFI),
        hasEthernet = active.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET),
        hasCellular = active.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR),
    )
}
