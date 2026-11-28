package dev.clickn.translate.service

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** The activity and Quick Settings tile observe the lifetime of the same capture service. */
object CaptureServiceState {
    private val active = MutableStateFlow(false)
    val running: StateFlow<Boolean> = active.asStateFlow()

    internal fun setRunning(v: Boolean) {
        active.value = v
    }
}
