package dev.clickn.translate.ocr

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Rect
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import timber.log.Timber

internal data class TextLineOrientationVote(val angle: Int, val confidence: Float)

@Singleton
class PaddleTextLineOrientationClassifier @Inject constructor(
    @ApplicationContext private val context: Context,
    private val installer: OrientationModelInstaller,
) {
    private val runtime = PaddleOrientationSession {
        installer.checkInstalled()?.textLine
            ?: throw ModelNotReadyException(context.getString(R.string.err_orientation_model_not_ready))
    }

    suspend fun classifyFromBlocks(bitmap: Bitmap, blocks: List<TextBlock>): OrientationResult? {
        if (blocks.isEmpty()) return null
        return withContext(Dispatchers.Default) {
            runtime.prepare()
            val votes = blocks.asSequence().map { it.boundingBox }
                .filter { it.width() >= MIN_SIDE && it.height() >= MIN_SIDE }
                .sortedByDescending { it.width().toLong() * it.height() }
                .take(MAX_LINES)
                .mapNotNull { vote(bitmap, it) }.toList()
            combineLineVotes(votes)?.also {
                Timber.i("[orient-textline] angle=%d conf=%.2f votes=%d", it.rawAngle, it.confidence, votes.size)
            }
        }
    }

    fun close() = runtime.close()

    private fun vote(source: Bitmap, bounds: Rect): TextLineOrientationVote? {
        val dx = (bounds.width() * .08f).roundToInt()
        val dy = (bounds.height() * .08f).roundToInt()
        val left = (bounds.left - dx).coerceIn(0, source.width)
        val top = (bounds.top - dy).coerceIn(0, source.height)
        val w = (bounds.right + dx).coerceIn(0, source.width) - left
        val h = (bounds.bottom + dy).coerceIn(0, source.height) - top
        if (w < MIN_SIDE || h < MIN_SIDE) return null

        // Android may return the input bitmap for a full-frame crop or a same-size scale.
        val crop = Bitmap.createBitmap(source, left, top, w, h)
        val input = try {
            val sample = Bitmap.createScaledBitmap(crop, WIDTH, HEIGHT, true)
            try {
                PaddleOrientationInput.read(sample, 0, 0, WIDTH, HEIGHT)
            } finally {
                if (sample !== crop && sample !== source) sample.recycle()
            }
        } finally {
            if (crop !== source) crop.recycle()
        }
        val scores = runtime.predict(input, WIDTH, HEIGHT)
        if (scores.size < 2) return null
        val best = scores.indices.maxBy { scores[it] }
        return TextLineOrientationVote(angleForClass(best), scores[best])
    }

    companion object {
        const val SOURCE = "paddle-textline-ori"
        internal const val MIN_CONFIDENCE = .85f
        internal const val MIN_ANGLE_180_RATIO = .6f
        internal const val MAX_LINES = 8
        private const val MIN_SIDE = 8
        private const val WIDTH = 160
        private const val HEIGHT = 80

        internal fun angleForClass(classId: Int) = if (classId == 1) 180 else 0

        internal fun combineLineVotes(votes: List<TextLineOrientationVote>): OrientationResult? {
            var total = 0
            var upright = 0
            var reversed = 0
            var uprightConfidence = 0.0
            var reversedConfidence = 0.0
            for (vote in votes) {
                if (!(vote.confidence >= MIN_CONFIDENCE)) continue
                total++
                when (vote.angle) {
                    0 -> { upright++; uprightConfidence += vote.confidence }
                    180 -> { reversed++; reversedConfidence += vote.confidence }
                }
            }
            val angle: Int
            val confidence: Float
            if (reversed > 0 && reversed.toFloat() / total >= MIN_ANGLE_180_RATIO) {
                angle = 180
                confidence = (reversedConfidence / reversed).toFloat()
            } else if (upright > reversed) {
                angle = 0
                confidence = (uprightConfidence / upright).toFloat()
            } else return null
            return OrientationResult(TextOrientation.HORIZONTAL_LTR, confidence, angle, SOURCE)
        }
    }
}
