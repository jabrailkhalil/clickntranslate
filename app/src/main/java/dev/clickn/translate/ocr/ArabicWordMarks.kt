package dev.clickn.translate.ocr

import android.graphics.Bitmap
import android.graphics.Rect
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.roundToInt
import kotlinx.coroutines.CancellationException
import timber.log.Timber

/** Compare two crops when a detector edge can hide a vowel or truncate a detached mark. */
internal object ArabicWordMarks {
    private const val SHORT_VOWELS = "َُِ"
    private const val MARKS = "ًٌٍَُِّْ"

    private fun arabicLetter(c: Char) = c.isLetter() && Character.UnicodeScript.of(c.code) == Character.UnicodeScript.ARABIC
    private fun wordToken(t: PaddleCtcToken) = t.text.singleOrNull()?.let { it in MARKS || arabicLetter(it) } == true

    /** An orphan initial mark may regain its missing letter. Otherwise only one internal vowel may be added. */
    fun addition(original: String, reading: PaddleRecognitionCandidate): String? {
        val chars = reading.ctcTokens.asReversed()
        val word = reading.text
        if (word.isEmpty() || original.isEmpty() || chars.size != word.length ||
            chars.indices.any { chars[it].text.singleOrNull() != word[it] }) return null
        val orphan = original[0] in SHORT_VOWELS
        val anchored = if (orphan) {
            if (!arabicLetter(word[0]) || word.getOrNull(1) != original[0] || chars[0].peakConfidence !in .8f..1f) return null
            word[0] + original
        } else original
        if (orphan && word == anchored) return word
        if (word.length != anchored.length + 1) return null
        for (i in 1 until word.lastIndex) {
            if (word[i] !in SHORT_VOWELS || !arabicLetter(word[i - 1]) || !arabicLetter(word[i + 1]) ||
                chars[i].peakConfidence !in .6f..1f || word.removeRange(i, i + 1) != anchored) continue
            return word
        }
        return null
    }

    /** A clipped stroke can be decoded after the last letter instead of the previous one. */
    internal fun mayHaveDisplacedFatha(word: String, finalConfidence: Float): Boolean =
        word.length >= 5 && word.last() == 'َ' && finalConfidence >= 0f && finalConfidence < .5f &&
            arabicLetter(word[word.lastIndex - 1]) && arabicLetter(word[word.lastIndex - 2]) &&
            'ّ' !in word && word.dropLast(3).any { it in SHORT_VOWELS }

    /** The caller must also verify a single clipped stroke above the penultimate letter. */
    internal fun realignedFatha(word: String, reading: PaddleRecognitionCandidate): String? {
        if (word.length < 5 || word.last() != 'َ' || reading.score !in .8f..1f ||
            (reading.ctcTokens.getOrNull(1)?.peakConfidence ?: 0f) !in .8f..1f) return null
        val expected = word.dropLast(2) + 'َ' + word[word.lastIndex - 1]
        if (reading.text != expected) return null
        return addition(word.dropLast(1), reading)
    }

    class Budget {
        private var remaining = 2
        fun reserve(): Boolean {
            if (remaining == 0) return false
            remaining--
            return true
        }
        val exhausted get() = remaining == 0
    }

    internal fun leadingAddition(original: String, reading: PaddleRecognitionCandidate): String? {
        val text = reading.text
        if (original.length !in 3..18 || !original.all(::arabicLetter) ||
            text.length != original.length + 1 || !text.endsWith(original) || !arabicLetter(text.first()) ||
            reading.score !in .85f..1f || reading.ctcTokens.size != text.length) return null
        val chars = reading.ctcTokens.asReversed()
        if (chars.first().peakConfidence !in .8f..1f ||
            chars.indices.any { chars[it].text.singleOrNull() != text[it] }) return null
        return text
    }

    /** A right-to-left line can start just outside the detector. Never replace an existing letter. */
    fun restoreInitial(source: Bitmap, quad: DBPostprocessor.Quad, line: PaddleRecognitionCandidate,
        budget: Budget, checkActive: () -> Unit, read: (Bitmap, Boolean) -> PaddleRecognitionCandidate): PaddleRecognitionCandidate {
        if (budget.exhausted || line.orientation != PaddleCropOrientation.ORIGINAL || line.widthCapped ||
            line.ctcSteps <= 0 || line.targetWidth <= 0 || quad.height !in 22f..240f ||
            abs(quad.p1.y - quad.p0.y) > quad.height * .18f || abs(quad.p2.y - quad.p3.y) > quad.height * .18f) return line
        val word = line.text.substringBefore(' ')
        if (word.length !in 3..18 || !word.all(::arabicLetter)) return line
        // The last space in visual CTC order separates the first word from the rest of the line.
        val tokens = line.ctcTokens
        val gap = tokens.getOrNull(tokens.size - word.length - 1) ?: return line
        if (gap.text != " " || word.indices.any { tokens[tokens.lastIndex - it].text.singleOrNull() != word[it] }) return line
        val left = (quad.p0.x + quad.p3.x) * .5f
        val right = (quad.p1.x + quad.p2.x) * .5f
        val step = (right - left) * line.tensorWidth / line.targetWidth / line.ctcSteps
        val start = floor(left + (gap.step + .5f) * step).toInt().coerceAtLeast(0)
        val edge = maxOf(quad.p1.x, quad.p2.x).toInt()
        val pad = quad.height * .28f
        val end = ceil(edge + pad).toInt().coerceAtMost(source.width)
        val top = floor(minOf(quad.p0.y, quad.p1.y) - pad).toInt().coerceAtLeast(0)
        val bottom = ceil(maxOf(quad.p2.y, quad.p3.y) + pad).toInt().coerceAtMost(source.height)
        val width = end - start
        val height = bottom - top
        if (step <= 0f || edge - start < 8 || end - edge < 4 || height < 8 || width.toLong() * height > 130_000L) return line
        checkActive()
        try {
            val pixels = IntArray(width * height)
            source.getPixels(pixels, 0, width, start, top, width, height)
            val ink = inkBounds(pixels, width, height) ?: return line
            // Require ink past the cut and a clear outer margin. Avoid picking up a neighbouring label.
            if (start + ink.right < edge + 2 || ink.right > width - 2 || !budget.reserve()) return line
            val restored = confirmWord(pixels, width, height, ink, checkActive, read) {
                leadingAddition(word, it)
            } ?: return line
            return line.copy(text = restored + line.text.substring(word.length))
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            Timber.w(failure, "Arabic leading edge check skipped")
            return line
        }
    }

    fun refine(source: Bitmap, quad: DBPostprocessor.Quad, line: PaddleRecognitionCandidate,
        budget: Budget, checkActive: () -> Unit, read: (Bitmap, Boolean) -> PaddleRecognitionCandidate): PaddleRecognitionCandidate {
        if (budget.exhausted || line.orientation != PaddleCropOrientation.ORIGINAL || line.widthCapped ||
            line.ctcSteps <= 0 || line.targetWidth <= 0 || line.text.none { it in SHORT_VOWELS } ||
            quad.height !in 22f..240f) return line
        // Long, nearly horizontal lines can rise several pixels over their entire width.
        val allowedRise = maxOf(quad.height * .16f, quad.width * .10f)
        if (abs(quad.p0.y - quad.p1.y) > allowedRise || abs(quad.p3.y - quad.p2.y) > allowedRise) return line
        val tokens = line.ctcTokens
        val raw = StringBuilder(tokens.joinToString("") { it.text })
        if (arabicCtcLogicalText(raw.toString()) != line.text) return line
        val left = (quad.p0.x + quad.p3.x) * .5f
        val right = (quad.p1.x + quad.p2.x) * .5f
        val stepWidth = (right - left) * line.tensorWidth / line.targetWidth / line.ctcSteps
        val extra = quad.height * .24f
        val y0 = floor(minOf(quad.p0.y, quad.p1.y) - extra).toInt().coerceAtLeast(0)
        val y1 = ceil(maxOf(quad.p2.y, quad.p3.y) + extra).toInt().coerceAtMost(source.height)
        if (stepWidth <= 0f || y1 <= y0) return line
        var i = tokens.size
        var changed = false
        // Work backwards so replacements never move the offsets of the next word.
        while (i > 0 && !budget.exhausted) {
            if (!wordToken(tokens[i - 1])) {
                i--
                continue
            }
            val end = i
            while (i > 0 && wordToken(tokens[i - 1])) i--
            val before = tokens.getOrNull(i - 1)
            val after = tokens.getOrNull(end)
            if (before != null && before.text != " " || after != null && after.text != " ") continue
            val word = tokens.subList(i, end).asReversed().joinToString("") { it.text }
            if (word.length !in 3..18 || word.none { it in SHORT_VOWELS }) continue
            val vowelGap = (0 until word.lastIndex).any { arabicLetter(word[it]) && arabicLetter(word[it + 1]) }
            val shadda = word.indexOf('ّ')
            val suspect = if (shadda >= 1 && shadda == word.lastIndexOf('ّ') &&
                (word[shadda - 1] == 'َ' || word.getOrNull(shadda + 1) == 'َ')) {
                tokens[end - 1 - shadda].takeIf { it.peakConfidence < .65f }
            } else null
            if (!vowelGap && suspect == null) continue
            // A detector can clip the outer letter as well as an upper mark. Only
            // extend exposed edges, never an internal boundary shared with another word.
            val margin = quad.height * .16f
            val x0 = floor(before?.let { left + (it.step + .5f) * stepWidth } ?: (left - margin)).toInt().coerceAtLeast(0)
            val x1 = ceil(after?.let { left + (it.step + .5f) * stepWidth } ?: (right + margin)).toInt().coerceAtMost(source.width)
            val width = x1 - x0
            val height = y1 - y0
            if (width < 8 || width.toLong() * height > 130_000L) continue
            if (vowelGap && !budget.reserve()) continue
            try {
                val displaced = mayHaveDisplacedFatha(word, tokens[i].peakConfidence)
                // CTC records the Arabic letters in visual order, starting at the word's end.
                val anchor = if (displaced) tokens[i + 2] else suspect
                val markX = anchor?.let { left + (it.step + .5f) * stepWidth }
                val corrected = reread(source, Rect(x0, y0, x1, y1), quad, word, vowelGap, markX,
                    displaced, budget, checkActive, read) ?: continue
                val offset = tokens.subList(0, i).sumOf { it.text.length }
                raw.replace(offset, offset + word.length, corrected.reversed())
                changed = true
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Timber.w(e, "Arabic vowel check skipped")
            }
        }
        return if (changed) line.copy(text = arabicCtcLogicalText(raw.toString())) else line
    }

    private fun reread(source: Bitmap, region: Rect, quad: DBPostprocessor.Quad, word: String,
        vowelGap: Boolean, markX: Float?, displaced: Boolean, budget: Budget,
        checkActive: () -> Unit, read: (Bitmap, Boolean) -> PaddleRecognitionCandidate): String? {
        checkActive()
        val width = region.width()
        val height = region.height()
        val pixels = IntArray(width * height)
        source.getPixels(pixels, 0, width, region.left, region.top, width, height)
        val bounds = inkBounds(pixels, width, height) ?: return null
        val clippedFatha = markX != null && run {
            val t = ((markX - quad.p0.x) / (quad.p1.x - quad.p0.x)).coerceIn(0f, 1f)
            val cut = quad.p0.y + t * (quad.p1.y - quad.p0.y) - region.top
            singleClippedStroke(pixels, width, bounds, markX - region.left, cut, quad.height)
        }
        if (!vowelGap && (!clippedFatha || !budget.reserve())) return null
        // A second view can recover a detached mark when the detector grazes the ink.
        val edge = maxOf(1f, quad.height * .035f)
        if (region.top + bounds.top > minOf(quad.p0.y, quad.p1.y) + edge &&
            region.top + bounds.bottom < maxOf(quad.p2.y, quad.p3.y) - edge) return null
        return confirmWord(pixels, width, height, bounds, checkActive, read) { prediction ->
            when {
                clippedFatha && displaced -> realignedFatha(word, prediction) ?: addition(word, prediction)
                clippedFatha && prediction.score >= .8f && prediction.text == word.replace("ّ", "") -> prediction.text
                else -> addition(word, prediction)
            }
        }
    }

    private fun confirmWord(pixels: IntArray, width: Int, height: Int, bounds: Rect, checkActive: () -> Unit,
        read: (Bitmap, Boolean) -> PaddleRecognitionCandidate, accept: (PaddleRecognitionCandidate) -> String?): String? {
        val tight = maxOf(2, (bounds.height() * .04f).roundToInt())
        val loose = maxOf(tight + 2, (bounds.height() * .12f).roundToInt())
        fun cropBounds(pad: Int) = Rect(maxOf(0, bounds.left - tight), maxOf(0, bounds.top - pad),
            minOf(width, bounds.right + tight), minOf(height, bounds.bottom + pad))
        val first = cropBounds(tight)
        val second = cropBounds(loose)
        if (first == second) return null
        fun observe(box: Rect, provisional: Boolean): String? {
            checkActive()
            val image = Bitmap.createBitmap(pixels, box.top * width + box.left, width, box.width(), box.height(),
                Bitmap.Config.ARGB_8888)
            return try {
                val prediction = read(image, provisional)
                checkActive()
                accept(prediction)
            } finally {
                image.recycle()
            }
        }
        val proposal = observe(first, provisional = true) ?: return null
        return proposal.takeIf { observe(second, provisional = false) == it }
    }

    data class DetachedMark(val index: Int, val ink: Rect)

    /**
     * At large sizes the detector can split a fatha above a shadda into a tiny "Latin"
     * box above an Arabic word. Keep both original boxes unless the pixels and two
     * differently scaled CTC reads confirm that they form a single marked word.
     */
    fun rejoinDetachedMark(source: Bitmap, quads: Map<Int, DBPostprocessor.Quad>,
        results: MutableMap<Int, PaddleRecognitionCandidate?>, budget: Budget, checkActive: () -> Unit,
        read: (Int, Bitmap, Boolean) -> PaddleRecognitionCandidate) {
        if (budget.exhausted || results.size < 2 || results.values.none { it != null && 'َ' in it.text }) return
        val potential = results.keys.filter { id ->
            val word = results[id] ?: return@filter false
            word.orientation == PaddleCropOrientation.ORIGINAL && !word.widthCapped &&
                'َ' in word.text && 'ّ' !in word.text && word.text.length in 4..20 &&
                word.text.all { it in MARKS || arabicLetter(it) }
        }.toMutableList()
        for ((markId, separate) in results) {
            if (budget.exhausted || potential.isEmpty()) return
            val ch = separate?.text?.singleOrNull() ?: continue
            if (ch !in 'a'..'z' && ch !in 'A'..'Z') continue
            val mark = quads.getValue(markId)
            if (mark.height !in 6f..64f || mark.width / mark.height !in 0.65f..1.6f) continue
            checkActive()
            val target = potential.singleOrNull { id ->
                val q = quads.getValue(id)
                val height = q.height
                height in 24f..180f && abs(q.p1.y - q.p0.y) < .16f * height &&
                    mark.height / height in 0.12f..0.42f && mark.width / height in 0.12f..0.42f &&
                    mark.p0.x > q.p0.x && mark.p1.x < q.p1.x &&
                    abs(mark.centerY + mark.height / 2 - minOf(q.p0.y, q.p1.y)) < .16f * height
            } ?: continue
            val base = results.getValue(target) ?: continue
            try {
                val corrected = readStack(source, mark, quads.getValue(target), base.text, budget, checkActive) { bitmap, compact ->
                    read(target, bitmap, compact)
                } ?: continue
                results[target] = base.copy(text = corrected.first, attachedMark = DetachedMark(markId, corrected.second))
                results[markId] = null
                potential.remove(target)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Timber.w(e, "Could not verify a detached Arabic mark")
            }
        }
    }

    private fun readStack(source: Bitmap, mark: DBPostprocessor.Quad, body: DBPostprocessor.Quad,
        word: String, budget: Budget, checkActive: () -> Unit, read: (Bitmap, Boolean) -> PaddleRecognitionCandidate): Pair<String, Rect>? {
        val top = mark.axisAlignedBounds()
        val base = body.axisAlignedBounds()
        val extra = ceil(body.height * .24f).toInt()
        val left = (base[0] - extra).coerceAtLeast(0)
        val y = (top[1] - extra).coerceAtLeast(0)
        val width = minOf(source.width, base[2] + extra) - left
        val height = minOf(source.height, base[3] + extra) - y
        if (width < 8 || height < 8 || width.toLong() * height > 130_000L) return null
        val pixels = IntArray(width * height)
        source.getPixels(pixels, 0, width, left, y, width, height)
        val ink = inkBounds(pixels, width, height) ?: return null
        // A shadda has three short teeth under the vowel, unlike a single stroke
        // or a superscript E. Do not retry merely because a small symbol is present.
        if (!stackedMark(pixels, width, top[0] - left, top[1] - y, top[2] - left, top[3] - y) ||
            !budget.reserve()) return null
        // Stop at the gap between words if our horizontal padding includes a neighbour.
        val gap = ceil(body.height * .21f).toInt()
        fun boundary(range: IntProgression, end: Int): Int {
            var spaces = 0
            for (x in range) {
                if ((ink.top until ink.bottom).any { luma(pixels[it * width + x]) < 164 }) spaces = 0
                else if (++spaces >= gap) return x - range.step * (gap - 1)
            }
            return end
        }
        ink.left = maxOf(ink.left, boundary(top[0] - left downTo ink.left, ink.left - 1) + 1)
        ink.right = minOf(ink.right, boundary(top[2] - left until ink.right, ink.right))
        if (ink.width() < 8) return null
        val inkExtent = Rect(ink)
        inkExtent.offset(left, y)
        val pad = maxOf(2, (body.height * .04f).roundToInt())
        ink.inset(-pad, -pad)
        if (!ink.intersect(0, 0, width, height)) return null
        val crop = Bitmap.createBitmap(pixels, ink.top * width + ink.left, width, ink.width(), ink.height(), Bitmap.Config.ARGB_8888)
        return try {
            // Recover the horizontal sampling density lost when the separate box increases the height.
            val scale = ((ink.height() - 2 * pad) / body.height).coerceIn(1f, 1.7f)
            fun observe(compact: Boolean, confirmed: String? = null): String? {
                checkActive()
                val target = (crop.width * scale * if (compact) 1f else 1.1f).roundToInt()
                val probe = Bitmap.createScaledBitmap(crop, target, crop.height, true)
                return try {
                    val candidate = read(probe, compact)
                    checkActive()
                    stackedReading(word, candidate, inkExtent.bottom > base[3] + body.height * .04f, confirmed)
                } finally { if (probe !== crop) probe.recycle() }
            }
            val first = observe(true) ?: return null
            if (observe(false, first) == first) first to inkExtent else null
        } finally { crop.recycle() }
    }

    internal fun stackedMark(pixels: IntArray, width: Int, x0: Int, y0: Int, x1: Int, y1: Int): Boolean {
        if (x0 < 0 || y0 < 0 || width < 1 || x1 > width || y1 > pixels.size / width) return false
        var upper = 0
        for (row in y0 until y1) {
            var runs = 0
            var dark = false
            for (col in x0 until x1) {
                val next = luma(pixels[row * width + col]) < 128
                if (next && !dark) runs++
                dark = next
            }
            if (runs == 1 && row < (y0 + y1) / 2) upper++
            if (upper >= 2 && runs == 3 && row >= (y0 + y1) / 2) return true
        }
        return false
    }

    internal fun stackedReading(original: String, candidate: PaddleRecognitionCandidate,
        bottomCut: Boolean, confirmed: String? = null): String? {
        if (candidate.widthCapped || candidate.score !in 0.65f..1f) return null
        val mark = candidate.ctcTokens.singleOrNull { it.text == "ّ" } ?: return null
        if (mark.peakConfidence !in 0.65f..1f) return null
        val text = java.text.Normalizer.normalize(candidate.text, java.text.Normalizer.Form.NFC)
        // The second pass may miss the fatha already seen by both the original and the
        // first probe. It still has to place the shadda on exactly the same letter.
        if (confirmed != null && mark.peakConfidence >= .80f && confirmed.replace("ّ", "") == original &&
            text == confirmed.replace("َّ", "ّ")) return confirmed
        if ("َّ" !in text) return null
        val without = text.replace("ّ", "")
        if (without == original) return text
        // A clipped descender may have lost one final letter and its vowel.
        return text.takeIf { bottomCut && without.length == original.length + 2 && without.startsWith(original) &&
            arabicLetter(without[without.lastIndex - 1]) && without.last() in SHORT_VOWELS }
    }

    /** A single rising stroke cut off above a tall letter. A second detached mark below it rules this out. */
    internal fun singleClippedStroke(pixels: IntArray, width: Int, bounds: Rect, x: Float, cutY: Float, lineHeight: Float): Boolean {
        val top = bounds.top
        if (top > cutY - maxOf(1f, .04f * lineHeight)) return false
        var left = bounds.right
        var right = bounds.left - 1
        var y = top
        while (y < bounds.bottom) {
            var ink = false
            for (col in bounds.left until bounds.right) if (luma(pixels[y * width + col]) < 128) {
                ink = true
                left = minOf(left, col)
                right = maxOf(right, col)
            }
            if (!ink) break
            if (++y - top > lineHeight * .2f) return false
        }
        val w = right - left + 1
        val h = y - top
        if (h < 2 || w < maxOf(5f, 1.5f * h) || w > .35f * lineHeight ||
            abs((right + left) * .5f - x) > .25f * lineHeight || abs(cutY - y) > .18f * lineHeight) return false
        var firstMiddle = 0f
        var previous = 0f
        for (col in left..right) {
            var first = top
            while (first < y && luma(pixels[first * width + col]) >= 128) first++
            if (first == y) return false
            var last = y - 1
            while (luma(pixels[last * width + col]) >= 128) last--
            for (row in first + 1 until last) if (luma(pixels[row * width + col]) >= 128) return false
            val middle = (first + last) * .5f
            if (col == left) firstMiddle = middle
            else if (middle > previous + .5f) return false
            previous = middle
        }
        if ((firstMiddle - previous) / (w - 1) !in .15f.. .85f) return false
        val nextInk = (y until bounds.bottom).firstOrNull { row ->
            (left..right).any { col -> luma(pixels[row * width + col]) < 128 }
        } ?: return false
        val stemEnd = nextInk + ceil(.32f * lineHeight).toInt()
        if (stemEnd >= bounds.bottom) return false
        return (left..right).any { col ->
            (nextInk + 2..stemEnd).all { row -> luma(pixels[row * width + col]) < 128 }
        }
    }

    private fun luma(c: Int) = ((c ushr 16 and 255) * 77 + (c ushr 8 and 255) * 150 + (c and 255) * 29) ushr 8

    /** Uniform screenshot backgrounds only. Keep the complete ink bounds, including detached marks. */
    private fun inkBounds(pixels: IntArray, width: Int, height: Int): Rect? {
        val bands = IntArray(16)
        for (x in 0 until width) {
            bands[luma(pixels[x]) / 16]++
            bands[luma(pixels[(height - 1) * width + x]) / 16]++
        }
        val band = bands.indices.maxBy { bands[it] }
        if (bands[band] < 1.6 * width || band !in 0..4 && band !in 11..15) return null
        val bg = band * 16 + 8
        var l = width
        var t = height
        var r = -1
        var b = -1
        var backgroundCount = 0
        for (i in pixels.indices) {
            val c = luma(pixels[i])
            if (abs(c - bg) < 32) backgroundCount++
            if (abs(c - bg) >= 52) {
                l = minOf(l, i % width)
                r = maxOf(r, i % width)
                t = minOf(t, i / width)
                b = maxOf(b, i / width)
            }
            if (band < 8) pixels[i] = pixels[i] xor 0x00ffffff
        }
        if (backgroundCount < .58 * pixels.size || r - l < 5 || b - t < 8 || t == 0 || b == height - 1) return null
        return Rect(l, t, r + 1, b + 1)
    }
}
