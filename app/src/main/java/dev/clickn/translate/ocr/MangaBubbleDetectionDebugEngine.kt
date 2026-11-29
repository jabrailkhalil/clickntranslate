package dev.clickn.translate.ocr

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.graphics.Bitmap
import android.os.SystemClock
import dev.clickn.translate.util.CpuThreadPolicy
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

/** The fixed image input shared by the RT-DETR detector and optional segmentation network. */
internal object BubbleImageInput {
    const val side = 640
    const val plane = side * side
    private val unit = FloatArray(256) { it / 255f }

    fun floats(count: Int): FloatBuffer =
        ByteBuffer.allocateDirect(count * Float.SIZE_BYTES).order(ByteOrder.nativeOrder()).asFloatBuffer()

    fun write(bitmap: Bitmap, out: FloatBuffer, width: Int = side, height: Int = side, left: Int = 0, top: Int = 0) {
        require(width > 0 && height > 0 && left >= 0 && top >= 0 && left + width <= side && top + height <= side)
        require(out.capacity() == plane * 3)
        val image = if (bitmap.width == width && bitmap.height == height) bitmap else Bitmap.createScaledBitmap(bitmap, width, height, true)
        try {
            val stripHeight = minOf(32, height)
            val pixels = IntArray(width * stripHeight)
            if (width != side || height != side) {
                val neutral = unit[114]
                for (i in 0 until out.capacity()) out.put(i, neutral)
            }
            var row = 0
            while (row < height) {
                val rows = minOf(stripHeight, height - row)
                image.getPixels(pixels, 0, width, 0, row, width, rows)
                for (dy in 0 until rows) {
                    putRgbRow(pixels, dy * width, width, out, (top + row + dy) * side + left, plane)
                }
                row += rows
            }
            out.rewind()
        } finally {
            if (image !== bitmap) image.recycle()
        }
    }

    internal fun putRgbRow(argb: IntArray, from: Int, count: Int, destination: FloatBuffer, start: Int, planeSize: Int) {
        for (x in 0 until count) {
            val pixel = argb[from + x]
            val offset = start + x
            destination.put(offset, unit[pixel ushr 16 and 255])
            destination.put(planeSize + offset, unit[pixel ushr 8 and 255])
            destination.put(2 * planeSize + offset, unit[pixel and 255])
        }
    }
}

/** Each inference adapter holds its own cache under its own coroutine mutex. */
internal class BubbleNetwork(private val sequential: Boolean) {
    private var path: String? = null
    private var length = -1L
    private var timestamp = -1L
    private var current: OrtSession? = null

    fun session(file: File): OrtSession {
        val size = file.length()
        val modified = file.lastModified()
        val location = file.absolutePath
        current?.let { if (path == location && length == size && timestamp == modified) return it }
        current?.close()
        current = null
        val replacement = OrtSession.SessionOptions().use { options ->
            options.setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
            options.setIntraOpNumThreads(CpuThreadPolicy.select(CpuThreadPolicy.availableProcessors()))
            if (sequential) {
                options.setInterOpNumThreads(1)
                options.setExecutionMode(OrtSession.SessionOptions.ExecutionMode.SEQUENTIAL)
            }
            OrtEnvironment.getEnvironment().createSession(location, options)
        }
        current = replacement
        length = size
        timestamp = modified
        path = location
        return replacement
    }
}

internal object MangaBubbleDetectionDebugEngine {
    data class Output(
        val detections: List<MangaBubbleDetectionPostprocessor.Detection>,
        val textDetections: List<MangaBubbleDetectionPostprocessor.Detection>,
        val sessionPrepareMs: Long, val preprocessMs: Long, val inferenceMs: Long,
        val postprocessMs: Long, val totalMs: Long,
    )

    private val network = BubbleNetwork(sequential = true)
    private val access = Mutex()
    fun modelFile(context: Context): File? = BubbleDetectionModelProvider.prepare(context)
    fun isInstalled(context: Context): Boolean = modelFile(context) != null

    suspend fun runIfInstalled(context: Context, bitmap: Bitmap): Output? = withContext(Dispatchers.Default) {
        val model = modelFile(context) ?: return@withContext null
        access.withLock { detect(model, bitmap) }
    }

    private fun detect(model: File, bitmap: Bitmap): Output {
        val start = SystemClock.elapsedRealtime()
        val session = network.session(model)
        val opened = SystemClock.elapsedRealtime()
        val pixels = BubbleImageInput.floats(3 * BubbleImageInput.plane)
        BubbleImageInput.write(bitmap, pixels)
        val dimensions = ByteBuffer.allocateDirect(2 * Long.SIZE_BYTES).order(ByteOrder.nativeOrder()).asLongBuffer()
        dimensions.put(0, bitmap.width.toLong())
        dimensions.put(1, bitmap.height.toLong())
        val ready = SystemClock.elapsedRealtime()
        val env = OrtEnvironment.getEnvironment()
        val result = OnnxTensor.createTensor(env, pixels, longArrayOf(1, 3, 640, 640)).use { input ->
            OnnxTensor.createTensor(env, dimensions, longArrayOf(1, 2)).use { originalSize ->
                val imageName = session.inputNames.firstOrNull { it == "images" } ?: session.inputNames.first { it != "orig_target_sizes" }
                val sizeName = session.inputNames.firstOrNull { it == "orig_target_sizes" } ?: session.inputNames.first { it != imageName }
                session.run(mapOf(imageName to input, sizeName to originalSize)).use { output ->
                    val labelBuffer = (output[0] as OnnxTensor).longBuffer
                    val coordinates = (output[1] as OnnxTensor).floatBuffer
                    val scoresBuffer = (output[2] as OnnxTensor).floatBuffer
                    val labels = LongArray(labelBuffer.remaining()).also(labelBuffer::get)
                    val scores = FloatArray(scoresBuffer.remaining()).also(scoresBuffer::get)
                    require(coordinates.remaining() % 4 == 0) { "Each detector box must have four coordinates" }
                    val boxes = Array(coordinates.remaining() / 4) { FloatArray(4).also(coordinates::get) }
                    val inferred = SystemClock.elapsedRealtime()
                    val (bubbles, texts) = MangaBubbleDetectionPostprocessor
                        .processAll(bitmap.width, bitmap.height, labels, boxes, scores)
                        .partition { it.kind == MangaBubbleDetectionPostprocessor.Kind.BUBBLE }
                    val end = SystemClock.elapsedRealtime()
                    Output(bubbles, texts, opened - start, ready - opened, inferred - ready, end - inferred, end - start)
                }
            }
        }
        return result
    }
}
