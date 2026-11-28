package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.async

internal data class FloatingButtonSettings(
    val sizeDp: Int,
    val alpha: Float,
    val snapToEdge: Boolean,
    val autoDock: Boolean,
    val dockInsetDp: Int,
) {
    fun normalized() = copy(
        alpha = if (alpha.isFinite()) alpha.coerceIn(0.1f, 1f) else 1f,
        dockInsetDp = dockInsetDp.coerceIn(0, 40),
        sizeDp = sizeDp.coerceIn(32, 96),
    )

    fun applyTo(settings: Settings): Settings = settings.copy(
        floatingButtonSizeDp = sizeDp,
        floatingButtonAlpha = alpha,
        floatingButtonSnapToEdge = snapToEdge,
        floatingButtonAutoDock = autoDock,
        floatingButtonDockInsetDp = dockInsetDp,
    )
}

internal class FloatingButtonSettingsSaver(
    private val scope: CoroutineScope,
    private val write: suspend (FloatingButtonSettings) -> Unit,
) {
    private var latestWrite: Deferred<FloatingButtonSettings>? = null

    @Synchronized
    fun save(value: FloatingButtonSettings): Deferred<FloatingButtonSettings> {
        val predecessor = latestWrite
        return scope.async {
            predecessor?.join()
            value.normalized().also { write(it) }
        }.also { latestWrite = it }
    }
}
