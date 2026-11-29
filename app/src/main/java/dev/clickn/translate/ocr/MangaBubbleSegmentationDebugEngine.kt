package dev.clickn.translate.ocr

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import android.content.Context
import android.graphics.Bitmap
import android.os.SystemClock
import java.io.Closeable
import java.io.File
import java.nio.FloatBuffer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

internal object MangaBubbleSegmentationDebugEngine {
    const val MODEL_FILE_NAME = "best.onnx"

    data class Output(
        val mask: BooleanArray,
        val detections: List<BubbleSegmentationPostprocessor.Detection>,
        val instanceMasks: List<BubbleSegmentationPostprocessor.InstanceMask>,
        val sessionPrepareMs: Long, val preprocessMs: Long, val inputTensorMs: Long,
        val inferenceMs: Long, val outputReadMs: Long, val postprocessMs: Long, val totalMs: Long,
    )

    private const val anchors = 8400
    private const val prototypeSize = 160
    private const val coefficients = 32
    private val access = Mutex()
    private val network = BubbleNetwork(sequential = false)
    private var io: SegmentationBuffers? = null

    fun modelFile(context: Context): File = context.filesDir.resolve("models/bubble_segmentation").resolve(MODEL_FILE_NAME)
    fun isInstalled(context: Context): Boolean = modelFile(context).let { it.isFile && it.length() >= 1024L * 1024 }

    suspend fun runIfInstalled(context: Context, bitmap: Bitmap): Output? = withContext(Dispatchers.Default) {
        if (!isInstalled(context)) return@withContext null
        access.withLock { segment(modelFile(context), bitmap) }
    }

    private fun segment(model: File, source: Bitmap): Output {
        val begin = SystemClock.elapsedRealtime()
        val session = network.session(model)
        val prepared = SystemClock.elapsedRealtime()
        val scaling = BubbleSegmentationPostprocessor.Letterbox.create(source.width, source.height, BubbleImageInput.side)
        val buffers = io ?: SegmentationBuffers().also { io = it }
        val tensorsReady = SystemClock.elapsedRealtime()
        BubbleImageInput.write(source, buffers.image.pixels, scaling.scaledWidth, scaling.scaledHeight, scaling.padLeft, scaling.padTop)
        val inputReady = SystemClock.elapsedRealtime()
        session.run(buffers.inputs, buffers.outputs).use {
            val inferred = SystemClock.elapsedRealtime()
            val predictions = buffers.predictions.read()
            val prototypes = buffers.prototypes.read()
            val copied = SystemClock.elapsedRealtime()
            val result = BubbleSegmentationPostprocessor.process(
                detectionOutput = predictions, anchorCount = anchors, prototypeOutput = prototypes,
                prototypeWidth = prototypeSize, prototypeHeight = prototypeSize,
                maskChannelCount = coefficients, letterbox = scaling,
            )
            val end = SystemClock.elapsedRealtime()
            return Output(
                result.unionMask, result.detections, result.instanceMasks,
                prepared - begin, inputReady - tensorsReady, tensorsReady - prepared,
                inferred - inputReady, copied - inferred, end - copied, end - begin,
            )
        }
    }

    /** A tensor and the direct storage supplied to ORT belong together for their entire lifetime. */
    private class Pinned(vararg axes: Int) : Closeable {
        val pixels: FloatBuffer = BubbleImageInput.floats(axes.fold(1, Math::multiplyExact))
        val tensor: OnnxTensor = OnnxTensor.createTensor(OrtEnvironment.getEnvironment(), pixels, LongArray(axes.size) { axes[it].toLong() })

        fun read(): FloatArray = FloatArray(pixels.capacity()).also { pixels.duplicate().get(it) }

        override fun close() { tensor.close() }
    }

    private class SegmentationBuffers {
        val image = Pinned(1, 3, BubbleImageInput.side, BubbleImageInput.side)
        val predictions: Pinned
        val prototypes: Pinned
        val inputs = mapOf("images" to image.tensor)
        val outputs: Map<String, OnnxTensor>

        init {
            // Keep an earlier allocation from leaking when the next native allocation fails.
            try {
                predictions = Pinned(1, 5 + coefficients, anchors)
                try { prototypes = Pinned(1, coefficients, prototypeSize, prototypeSize) }
                catch (failure: Throwable) { predictions.close(); throw failure }
            } catch (failure: Throwable) {
                image.close()
                throw failure
            }
            outputs = mapOf("output0" to predictions.tensor, "output1" to prototypes.tensor)
        }
    }
}
