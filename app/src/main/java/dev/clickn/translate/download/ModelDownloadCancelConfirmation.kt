package dev.clickn.translate.download

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.getAndUpdate

internal class ModelDownloadCancelConfirmation {
    private val selected = MutableStateFlow<String?>(null)
    val request = selected.asStateFlow()

    fun show(requestKey: String) { selected.value = requestKey }

    fun dismiss() { selected.value = null }

    fun consume(currentRequestKey: String?): Boolean {
        val confirmed = selected.getAndUpdate { null }
        return confirmed != null && confirmed == currentRequestKey
    }
}
