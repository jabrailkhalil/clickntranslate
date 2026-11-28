package dev.clickn.translate.capture

import android.accessibilityservice.AccessibilityService
import android.graphics.Bitmap
import android.os.Build
import android.os.SystemClock
import android.view.Display
import androidx.annotation.RequiresApi
import dev.clickn.translate.trigger.ClickTranslateAccessibilityService
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.asExecutor
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeoutOrNull
import timber.log.Timber
import kotlin.coroutines.resume

class AccessibilityScreenshotter : Screenshotter {
    private val released = AtomicBoolean()
    override val isReady: Boolean
        get() = !released.get() && ClickTranslateAccessibilityService.isScreenshotReady()

    override suspend fun capture(): Bitmap? = requestMutex.withLock {
        if (!isReady || Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return@withLock null
        delay(pacing.delayBeforeRequest(SystemClock.uptimeMillis()))
        val service = ClickTranslateAccessibilityService.screenshotServiceOrNull() ?: return@withLock null
        if (released.get()) return@withLock null
        pacing.requestStarted(SystemClock.uptimeMillis())

        // The callback, the timeout and the caller can each be the last owner of the buffer.
        val pending = AtomicReference<Bitmap?>()
        try {
            val result = withTimeoutOrNull(5_000L) { readFrame(service, pending) }
            if (result != null && !released.get() && pending.compareAndSet(result, null)) result else null
        } finally {
            pending.getAndSet(null)?.recycle()
        }
    }

    @RequiresApi(Build.VERSION_CODES.R)
    private suspend fun readFrame(service: AccessibilityService, pending: AtomicReference<Bitmap?>): Bitmap? =
        suspendCancellableCoroutine { reply ->
            val handler = object : AccessibilityService.TakeScreenshotCallback {
                override fun onFailure(errorCode: Int) {
                    Timber.w("Accessibility screenshot error %d", errorCode)
                    reply.resume(null)
                }

                override fun onSuccess(result: AccessibilityService.ScreenshotResult) {
                    val buffer = result.hardwareBuffer
                    var hardwareBitmap: Bitmap? = null
                    val copy = try {
                        if (!reply.isActive || released.get()) null else {
                            hardwareBitmap = Bitmap.wrapHardwareBuffer(buffer, result.colorSpace)
                            hardwareBitmap?.copy(Bitmap.Config.ARGB_8888, false)
                        }
                    } catch (failure: RuntimeException) {
                        Timber.w(failure, "Cannot read accessibility frame")
                        null
                    } finally {
                        hardwareBitmap?.recycle()
                        buffer.close()
                    }
                    pending.set(copy)
                    reply.resume(copy, onCancellation = { _, value, _ ->
                        if (value != null && pending.compareAndSet(value, null)) value.recycle()
                    })
                }
            }
            try {
                service.takeScreenshot(Display.DEFAULT_DISPLAY, worker, handler)
            } catch (failure: RuntimeException) {
                Timber.w(failure, "Accessibility screenshot request failed")
                reply.resume(null)
            }
        }

    override fun release() {
        released.set(true)
    }

    private companion object {
        val worker = Dispatchers.Default.asExecutor()
        val pacing = AccessibilityScreenshotPacing()
        val requestMutex = Mutex()
    }
}
