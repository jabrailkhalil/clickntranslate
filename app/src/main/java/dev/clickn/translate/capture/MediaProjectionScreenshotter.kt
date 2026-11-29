// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.capture

import android.content.Context
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import dev.clickn.translate.util.VerticalDiagnosticLog
import dev.clickn.translate.util.physicalDisplaySize
import java.nio.ByteBuffer
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.android.asCoroutineDispatcher
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.job
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import timber.log.Timber

internal const val MEDIA_PROJECTION_CAPTURE_DISPLAY = "Click'n'Translate"

class MediaProjectionScreenshotter(
    private val context: Context,
    private val projection: MediaProjection,
    private val onCaptureSizeChanged: (Int, Int) -> Unit = { _, _ -> },
    onProjectionStopped: () -> Unit = {},
) : Screenshotter {
    private data class Output(val reader: ImageReader, val display: VirtualDisplay)

    private val density = context.resources.configuration.densityDpi
    private val worker = HandlerThread("MediaProjection-Capture").apply { start() }
    private val handler = Handler(worker.looper)
    private val dispatcher = handler.asCoroutineDispatcher()
    private val captureTurn = Mutex()
    private val startup = Any()
    @Volatile private var output: Output? = null
    private var frameWait: Job? = null // Main thread never touches the outstanding image/reader.
    private val lifetime = MediaProjectionLifetime(::dispose, onProjectionStopped)
    private val callback = object : MediaProjection.Callback() {
        override fun onStop() = lifetime.systemStopped()

        override fun onCapturedContentResize(width: Int, height: Int) {
            if (lifetime.isReleased) return
            onCaptureSizeChanged(width, height)
            resizeProjection(width, height, "capturedContentResize")
        }
    }

    override val isReady: Boolean get() = output != null && !lifetime.isReleased

    internal fun start() = synchronized(startup) {
        check(!lifetime.isReleased && output == null) { "Capture projection is already started or closed" }
        val size = physicalDisplaySize(context)
        var reader: ImageReader? = null
        try {
            projection.registerCallback(callback, handler)
            val created = newReader(size.width, size.height)
            reader = created
            val display = checkNotNull(projection.createVirtualDisplay(MEDIA_PROJECTION_CAPTURE_DISPLAY, created.width, created.height,
                density, MediaProjectionCaptureConfig.virtualDisplayFlags, created.surface, null, handler))
            output = Output(created, display)
            reader = null
            VerticalDiagnosticLog.i("mediaProjection initialized " + diagnosticSummary())
        } catch (failure: Throwable) {
            reader?.let(::closeReader)
            lifetime.release()
            throw failure
        }
    }

    internal fun diagnosticSummary(): String {
        val current = output?.reader
        return "configured=${current?.width ?: 0}x${current?.height ?: 0} densityDpi=$density ready=$isReady"
    }

    internal fun resizeProjection(targetWidth: Int, targetHeight: Int, reason: String) {
        if (!lifetime.isReleased) handler.post { resizeProjectionOnHandler(targetWidth, targetHeight, reason) }
    }

    private fun resizeProjectionOnHandler(targetWidth: Int, targetHeight: Int, reason: String) {
        val before = output ?: return
        val reader = before.reader
        if (lifetime.isReleased || !shouldResizeProjection(reader.width, reader.height, targetWidth, targetHeight)) return
        try {
            // A projection consent token is good for one VirtualDisplay. Rebind its surface
            // under the same worker that owns capture and teardown, even after rotating twice.
            val resized = rebindProjectionReader(reader, newReader(targetWidth, targetHeight),
                attach = { candidate ->
                    before.display.surface = null
                    before.display.resize(candidate.width, candidate.height, density)
                    before.display.surface = candidate.surface
                },
                dispose = ::closeReader, onLostSurface = lifetime::systemStopped) { active ->
                output = Output(active, before.display)
                frameWait?.cancel(CancellationException("Output changed"))
            }
            VerticalDiagnosticLog.i("mediaProjection resize reason=$reason replaced=$resized " + diagnosticSummary())
        } catch (error: Exception) {
            Timber.w(error, "Could not allocate projection reader (%s)", reason)
        }
    }

    override suspend fun capture(): Bitmap? = readFrame(null)
    override suspend fun captureAfter(minTimestampNanos: Long): Bitmap? = readFrame(minTimestampNanos)

    private suspend fun readFrame(after: Long?): Bitmap? = captureTurn.withLock {
        var owned: Bitmap? = null
        var requested: Output? = null
        try {
            withContext(dispatcher) {
                coroutineScope {
                    val slot = output ?: return@coroutineScope
                    if (!isReady) return@coroutineScope
                    requested = slot
                    frameWait = currentCoroutineContext().job
                    try {
                        val image = awaitImage(slot, after) ?: return@coroutineScope
                        image.use {
                            currentCoroutineContext().ensureActive()
                            if (isReady && output === slot) owned = copyRgba(image)
                        }
                    } finally {
                        frameWait = null
                    }
                }
            }
            currentCoroutineContext().ensureActive()
            if (isReady && output === requested) owned.also { owned = null } else null
        } catch (stopped: CancellationException) {
            currentCoroutineContext().ensureActive()
            if (isReady && requested === output) throw stopped
            null
        } finally {
            // The return dispatch can be cancelled after the pixel copy completed.
            owned?.recycle()
        }
    }

    private suspend fun awaitImage(slot: Output, after: Long?): Image? {
        val reader = slot.reader
        val source = object : LatestFrameSource<Image> {
            override fun acquireLatest(): Image? = try {
                reader.acquireLatestImage()
            } catch (retired: IllegalStateException) {
                Timber.d(retired, "Projection reader retired")
                null
            }

            override fun setOnFrameAvailableListener(listener: (() -> Unit)?) {
                val target = listener?.let { onFrame -> ImageReader.OnImageAvailableListener { onFrame() } }
                if (target != null && (!isReady || output !== slot)) return
                try {
                    reader.setOnImageAvailableListener(target, handler)
                } catch (retired: IllegalStateException) {
                    Timber.d(retired, "Detached from a retired projection reader")
                }
            }
        }
        return awaitLatestFrame(source, timeoutMs = 2000L, closeUndelivered = Image::close,
            acceptFrame = { isReady && output === slot && (after == null || it.timestamp > after) },
            finalDrainOnTimeout = after == null)
    }

    private fun copyRgba(image: Image): Bitmap {
        val plane = image.planes.first()
        val data = mediaProjectionRgbaPixels(plane.buffer, image.width, image.height, plane.rowStride, plane.pixelStride)
        val bitmap = Bitmap.createBitmap(image.width, image.height, Bitmap.Config.ARGB_8888)
        try {
            bitmap.copyPixelsFromBuffer(data)
            return bitmap
        } catch (failure: Throwable) {
            bitmap.recycle()
            throw failure
        }
    }

    private fun newReader(width: Int, height: Int) = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 2)

    private fun closeReader(reader: ImageReader) {
        runCatching { reader.setOnImageAvailableListener(null, null) }
        runCatching { reader.close() }.onFailure { Timber.w(it, "Projection reader close failed") }
    }

    override fun release() = lifetime.release()

    private fun dispose() {
        if (Looper.myLooper() == handler.looper || !handler.post(::releaseOnWorker)) releaseOnWorker()
    }

    private fun releaseOnWorker() = synchronized(startup) {
        val previous = output
        output = null
        frameWait?.cancel(CancellationException("Projection stopped"))
        if (previous != null) {
            runCatching { previous.display.release() }.onFailure { Timber.w(it, "Projection display release failed") }
            closeReader(previous.reader)
        }
        runCatching { projection.unregisterCallback(callback) }
        runCatching { projection.stop() }.onFailure { Timber.w(it, "Projection stop failed") }
        worker.quitSafely()
        Unit
    }
}

/** The active reader owns its platform surface until the replacement attaches successfully. */
internal inline fun <R> rebindProjectionReader(
    current: R, candidate: R, attach: (R) -> Unit, dispose: (R) -> Unit,
    onLostSurface: () -> Unit, publish: (R) -> Unit,
): Boolean {
    try {
        attach(candidate)
    } catch (rejected: Exception) {
        try {
            attach(current)
        } catch (cannotRestore: Exception) {
            onLostSurface()
        } finally {
            dispose(candidate)
        }
        return false
    }
    publish(candidate)
    dispose(current)
    return true
}

/** Resource ownership only; the platform callback stays in the real screenshotter above. */
internal class MediaProjectionLifetime(
    private val releaseResources: () -> Unit,
    private val onProjectionStopped: () -> Unit,
) {
    private val released = AtomicBoolean(false)
    val isReleased: Boolean get() = released.get()

    fun release() {
        if (released.compareAndSet(false, true)) releaseResources()
    }

    fun systemStopped() {
        if (!released.compareAndSet(false, true)) return
        try { releaseResources() }
        finally { onProjectionStopped() }
    }
}

/** A MediaProjection plane can omit last-row padding. Never treat padding as visible pixels. */
internal fun mediaProjectionRgbaPixels(source: ByteBuffer, width: Int, height: Int, rowStride: Int, pixelStride: Int): ByteBuffer {
    require(width > 0 && height > 0 && pixelStride >= 4)
    val lastRowBytes = (width - 1L) * pixelStride + 4
    require(rowStride >= lastRowBytes && (height - 1L) * rowStride + lastRowBytes <= source.remaining()) {
        "Image plane ends before its last RGBA pixel"
    }
    val bytesPerRow = width * 4
    if (pixelStride == 4) {
        if (rowStride == bytesPerRow) return source.slice().apply { limit(bytesPerRow * height) }
        return packImageRows(source, bytesPerRow, rowStride, height)
    }
    val output = ByteBuffer.allocate(bytesPerRow * height)
    for (y in 0 until height) {
        var offset = source.position() + y * rowStride
        repeat(width) {
            for (channel in 0 until 4) output.put(source.get(offset + channel))
            offset += pixelStride
        }
    }
    output.flip()
    return output
}
