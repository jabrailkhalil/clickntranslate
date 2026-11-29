package dev.clickn.translate.ocr

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.graphics.Bitmap
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.util.CpuThreadPolicy
import java.io.File
import java.nio.FloatBuffer
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.exp
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import timber.log.Timber

/** Owns one native session. Closing and inference use the same monitor. */
internal class PaddleOrientationSession(private val model: () -> File) {
    private var active: OrtSession? = null

    @Synchronized
    fun prepare() {
        if (active != null) return
        val file = model()
        val threads = CpuThreadPolicy.select(CpuThreadPolicy.availableProcessors())
        active = OrtSession.SessionOptions().use { options ->
            options.setIntraOpNumThreads(threads)
            OrtEnvironment.getEnvironment().createSession(file.absolutePath, options)
        }
        Timber.i("Orientation model ready: %s (%d KiB), %d threads", file.name, file.length() / 1024, threads)
    }

    @Synchronized
    fun predict(input: FloatArray, width: Int, height: Int): FloatArray {
        prepare()
        val session = checkNotNull(active)
        val dimensions = longArrayOf(1L, 3L, height.toLong(), width.toLong())
        OnnxTensor.createTensor(OrtEnvironment.getEnvironment(), FloatBuffer.wrap(input), dimensions).use { tensor ->
            session.run(mapOf(session.inputNames.first() to tensor)).use { output ->
                return PaddleDocOriClassifier.softmax(PaddleDocOriClassifier.extractScores(output[0].value))
            }
        }
    }

    @Synchronized
    fun close() {
        try {
            active?.close()
        } finally {
            active = null
        }
    }
}

/** Both PP-LCNet variants accept RGB channel planes with ImageNet normalization. */
internal object PaddleOrientationInput {
    private fun channel(mean: Float, deviation: Float) =
        FloatArray(256) { (it / 255f - mean) / deviation }
    private val red = channel(.485f, .229f)
    private val green = channel(.456f, .224f)
    private val blue = channel(.406f, .225f)

    fun read(bitmap: Bitmap, x: Int, y: Int, width: Int, height: Int): FloatArray {
        val plane = width * height
        val pixels = IntArray(plane)
        bitmap.getPixels(pixels, 0, width, x, y, width, height)
        val channels = FloatArray(3 * plane)
        for (i in pixels.indices) {
            val color = pixels[i]
            channels[i] = red[color ushr 16 and 255]
            channels[plane + i] = green[color ushr 8 and 255]
            channels[plane * 2 + i] = blue[color and 255]
        }
        return channels
    }
}

@Singleton
class PaddleDocOriClassifier @Inject constructor(
    @ApplicationContext private val context: Context,
    private val installer: OrientationModelInstaller,
) : OrientationClassifier {
    private val runtime = PaddleOrientationSession {
        installer.checkInstalled()?.doc
            ?: throw ModelNotReadyException(context.getString(R.string.err_orientation_model_not_ready))
    }

    suspend fun ensureReady() = withContext(Dispatchers.IO) { runtime.prepare() }

    override suspend fun classifyFromBitmap(bitmap: Bitmap): OrientationResult = withContext(Dispatchers.Default) {
        runtime.prepare()
        val scale = 256f / minOf(bitmap.width, bitmap.height)
        val w = (bitmap.width * scale).roundToInt().coerceAtLeast(256)
        val h = (bitmap.height * scale).roundToInt().coerceAtLeast(256)
        val scaled = Bitmap.createScaledBitmap(bitmap, w, h, true)
        val input = try {
            PaddleOrientationInput.read(scaled, (w - SIDE) / 2, (h - SIDE) / 2, SIDE, SIDE)
        } finally {
            if (scaled !== bitmap) scaled.recycle()
        }
        val distribution = runtime.predict(input, SIDE, SIDE)
        val winner = distribution.indices.maxByOrNull { distribution[it] }
        val angle = if (winner != null && winner in 0..3) winner * 90 else 0
        val confidence = winner?.let { distribution[it] } ?: 0f
        Timber.i("[orient-pre] doc-ori angle=%d conf=%.2f", angle, confidence)
        OrientationResult(orientationForAngle(angle, confidence), confidence, angle, SOURCE)
    }

    override fun refineWithBoxes(prelim: OrientationResult, blocks: List<TextBlock>, bitmapW: Int, bitmapH: Int) = prelim

    fun close() = runtime.close()

    companion object {
        const val SOURCE = "paddle-doc-ori"
        internal const val MIN_VERTICAL_CONFIDENCE = .65f
        private const val SIDE = 224

        internal fun orientationForAngle(angle: Int, confidence: Float): TextOrientation {
            val sideways = angle % 180 == 90 || angle % 180 == -90
            return if (sideways && !(confidence < MIN_VERTICAL_CONFIDENCE)) TextOrientation.VERTICAL_RTL
            else TextOrientation.UNKNOWN
        }

        internal fun softmax(scores: FloatArray): FloatArray {
            val ceiling = scores.maxOrNull() ?: return FloatArray(0)
            var total = 0.0
            val normalized = FloatArray(scores.size) { i ->
                val weight = exp((scores[i] - ceiling).toDouble())
                total += weight
                weight.toFloat()
            }
            if (total.isFinite() && total > 0.0) {
                for (i in normalized.indices) normalized[i] = (normalized[i] / total).toFloat()
            } else normalized.fill(1f / normalized.size)
            return normalized
        }

        internal fun extractScores(value: Any?): FloatArray {
            var output = value
            while (output is Array<*>) output = output.firstOrNull()
            return output as? FloatArray ?: FloatArray(0)
        }
    }
}
