package dev.clickn.translate.ocr

import java.text.Normalizer
import java.util.Locale
import dev.clickn.translate.ocr.MangaMixedScriptOutcome.*

internal data class MangaMixedScriptPaddleLine(val text: String, val confidence: Float)

internal enum class MangaMixedScriptOutcome { KEEP_MANGA, CORRECTED_WITH_PADDLE, PRESERVE_ORIGINAL_IMAGE }

internal data class MangaMixedScriptDecision(
    val outcome: MangaMixedScriptOutcome,
    val outputText: String?,
    val reason: String,
    val mangaRuns: List<String>,
    val paddleRuns: List<String>,
)

internal object MangaMixedScriptCorrectionPolicy {
    private const val MIN_ANCHOR = 3

    private class Envelope(val text: String, val start: Int, anchorEnd: Int, val endExclusive: Int) {
        val anchor = text.substring(start, anchorEnd)
        val normalized = Normalizer.normalize(anchor, Normalizer.Form.NFKC).lowercase(Locale.ROOT)
        fun surface() = text.substring(start, endExclusive)
    }

    private class Replacement(val mangaEnvelope: Envelope, val paddle: Envelope)

    fun requiresPaddleComparison(mangaText: String): Boolean {
        var letters = 0
        for (c in mangaText) {
            if (isLatin(c)) {
                if (++letters == MIN_ANCHOR) return true
            } else {
                letters = 0
            }
        }
        return false
    }

    fun decide(mangaText: String, paddleLines: List<MangaMixedScriptPaddleLine>): MangaMixedScriptDecision {
        val manga = ArrayList<Envelope>()
        collect(mangaText, manga)
        if (manga.isEmpty()) return MangaMixedScriptDecision(KEEP_MANGA, mangaText, "no_latin_run", emptyList(), emptyList())

        val anchors = manga.map { it.anchor }
        val paddle = ArrayList<Envelope>()
        for (line in paddleLines) {
            if (line.confidence.isFinite() && line.confidence >= 0.9f) collect(line.text, paddle)
        }
        fun preserve(reason: String) = MangaMixedScriptDecision(
            PRESERVE_ORIGINAL_IMAGE, null, reason, anchors, paddle.map { it.surface() },
        )
        if (paddle.size < manga.size) return preserve("missing_reliable_paddle_run")

        val selected = ArrayList<String>(manga.size)
        val replacements = ArrayList<Replacement>()
        var distances = IntArray(0)
        for (source in manga) {
            var winner = -1
            var best = -1.0
            var tied = false
            for (i in paddle.indices) {
                val target = paddle[i]
                val short = minOf(source.anchor.length, target.anchor.length)
                val long = maxOf(source.anchor.length, target.anchor.length)
                if (short.toLong() * 2 < long) continue
                val score = if (paddle.size == 1) {
                    1.0
                } else {
                    val a = source.normalized
                    val b = target.normalized
                    val edit = if (a == b) 0 else {
                        if (distances.size <= b.length) distances = IntArray(b.length + 1)
                        editDistance(a, b, distances)
                    }
                    val longest = maxOf(a.length, b.length)
                    (4.0 * (longest - edit) + minOf(a.length, b.length)) / longest
                }
                if (score > best + 1e-9) {
                    best = score
                    winner = i
                    tied = false
                } else if (kotlin.math.abs(score - best) <= 1e-9 && target.normalized != paddle[winner].normalized) {
                    tied = true
                }
            }
            if (winner < 0) return preserve("unmatched_latin_run")
            if (tied) return preserve("ambiguous_paddle_run")
            val target = paddle.removeAt(winner)
            selected.add(target.surface())
            if (source.normalized != target.normalized) replacements.add(Replacement(source, target))
        }
        if (replacements.isEmpty()) {
            return MangaMixedScriptDecision(KEEP_MANGA, mangaText, "cross_model_agreement", anchors, selected)
        }
        // Whole-line Paddle replacement is deliberately avoided so surrounding Japanese text is preserved.
        val output = buildString(mangaText.length) {
            var cursor = 0
            for (replacement in replacements) {
                append(mangaText, cursor, replacement.mangaEnvelope.start)
                val target = replacement.paddle
                append(target.text, target.start, target.endExclusive)
                cursor = replacement.mangaEnvelope.endExclusive
            }
            append(mangaText, cursor, mangaText.length)
        }
        return MangaMixedScriptDecision(CORRECTED_WITH_PADDLE, output, "high_confidence_latin_repair", anchors, selected)
    }

    private fun collect(text: String, result: MutableList<Envelope>) {
        var pos = 0
        while (pos < text.length) {
            if (!isLatin(text[pos])) {
                pos++
                continue
            }
            val start = pos++
            while (pos < text.length && isLatin(text[pos])) pos++
            if (pos - start < MIN_ANCHOR) continue
            val anchorEnd = pos
            while (pos < text.length && isConnector(text[pos])) {
                val fragment = pos + 1
                var next = fragment
                while (next < text.length && next - fragment < MIN_ANCHOR && isLatin(text[next])) next++
                if (next - fragment !in 1 until MIN_ANCHOR) break
                pos = next
            }
            result.add(Envelope(text, start, anchorEnd, pos))
        }
    }

    private fun isLatin(c: Char): Boolean = when (c) {
        in 'a'..'z', in 'A'..'Z' -> true
        else -> c.code >= 0x80 && c.isLetter() && Character.UnicodeScript.of(c.code) == Character.UnicodeScript.LATIN
    }

    private fun isConnector(c: Char) = c == '.' || c == '-' || c == '\'' || c == '_' ||
        c in '\u2010'..'\u2014' || c == '\u2019' || c == '\uFF0E'

    private fun editDistance(a: String, b: String, row: IntArray): Int {
        for (j in 0..b.length) row[j] = j
        for (i in a.indices) {
            var previous = row[0]
            row[0] = i + 1
            for (j in b.indices) {
                val above = row[j + 1]
                row[j + 1] = minOf(above + 1, row[j] + 1, previous + if (a[i] == b[j]) 0 else 1)
                previous = above
            }
        }
        return row[b.length]
    }
}
