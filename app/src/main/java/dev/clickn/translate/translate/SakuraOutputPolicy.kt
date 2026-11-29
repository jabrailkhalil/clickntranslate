package dev.clickn.translate.translate

internal enum class SakuraOutputRejectionReason {
    TOKEN_LIMIT, LINE_COUNT_MISMATCH, EMPTY, MULTILINE, TOO_LONG, PROMPT_ECHO, SOURCE_COPY, JAPANESE_RESIDUE,
    DEGENERATE_REPETITION,
}
internal enum class SakuraOutputDisposition { ACCEPTED, RETRYABLE, REJECTED }

internal data class SakuraLineValidation(
    val text: String?,
    val rejectionReason: SakuraOutputRejectionReason? = null,
    val disposition: SakuraOutputDisposition,
) {
    val accepted get() = disposition == SakuraOutputDisposition.ACCEPTED
    val retryable get() = disposition == SakuraOutputDisposition.RETRYABLE
}

internal data class SakuraGroupValidation(
    val lines: List<SakuraLineValidation>?,
    val rejectionReason: SakuraOutputRejectionReason? = null,
) {
    val accepted get() = lines?.all { it.accepted } == true
}

internal object SakuraOutputPolicy {
    fun validateGroup(
        sources: List<String>, output: String?, hitTokenLimit: Boolean, forbiddenEchoes: List<String>,
    ): SakuraGroupValidation {
        val body = output.orEmpty().trim()
        if (hitTokenLimit) return SakuraGroupValidation(null, SakuraOutputRejectionReason.TOKEN_LIMIT)
        if (body.isEmpty()) return SakuraGroupValidation(null, SakuraOutputRejectionReason.EMPTY)
        val rows = body.lines()
        return if (rows.size == sources.size) {
            SakuraGroupValidation(sources.mapIndexed { i, source -> validateLineDetailed(source, rows[i], forbiddenEchoes) })
        } else SakuraGroupValidation(null, SakuraOutputRejectionReason.LINE_COUNT_MISMATCH)
    }

    fun validateLine(source: String, output: String?, forbiddenEchoes: List<String>) =
        validateLineDetailed(source, output, forbiddenEchoes).accepted

    fun validateLineDetailed(source: String, output: String?, forbiddenEchoes: List<String>): SakuraLineValidation {
        val result = output.orEmpty().trim()
        fun reject(reason: SakuraOutputRejectionReason) = SakuraLineValidation(null, reason, SakuraOutputDisposition.REJECTED)
        fun retry(reason: SakuraOutputRejectionReason) = SakuraLineValidation(result, reason, SakuraOutputDisposition.RETRYABLE)
        if (source.isBlank() || result.isEmpty()) return reject(SakuraOutputRejectionReason.EMPTY)
        if (result.any { it == '\n' || it == '\r' } && source.none { it == '\n' || it == '\r' }) {
            return reject(SakuraOutputRejectionReason.MULTILINE)
        }

        val to = TextUnits(result)
        if (to.letters.size >= 8 && forbiddenEchoes.any { matchesTemplate(it.trim(), result, to.letters) }) {
            return reject(SakuraOutputRejectionReason.PROMPT_ECHO)
        }
        val from = TextUnits(source)
        val canBeCopy = from.kana > 0 && from.letters.isNotEmpty() && to.letters.isNotEmpty()
        val hasResidue = to.kana >= 2 && to.kana * 5L >= to.letters.size
        if (canBeCopy || hasResidue) {
            if (canBeCopy && from.letters.contentEquals(to.letters)) return retry(SakuraOutputRejectionReason.SOURCE_COPY)
            val combined = from.letters.size.toLong() + to.letters.size
            val commonMax = minOf(from.letters.size, to.letters.size)
            // Lengths alone often rule out both thresholds, avoiding quadratic alignment for unrelated output.
            if (combined > 0 && commonMax * 2.0 / combined >= 0.78) {
                val overlap = commonLength(from.letters, to.letters) * 2.0 / combined
                if (canBeCopy && commonMax >= 4 && overlap >= 0.82) return retry(SakuraOutputRejectionReason.SOURCE_COPY)
                if (hasResidue && overlap >= 0.78) return retry(SakuraOutputRejectionReason.JAPANESE_RESIDUE)
            }
        }
        if (to.units.size >= maxOf(12L, from.units.size * 3L)) {
            val after = repetition(to.units)
            if (after.score >= 0.70 && (after.run >= 6 || after.pattern >= 0.70) &&
                after.score - repetition(from.units).score >= 0.35
            ) return reject(SakuraOutputRejectionReason.DEGENERATE_REPETITION)
        }
        if (to.units.size > maxOf(32L, from.units.size * 6L)) return reject(SakuraOutputRejectionReason.TOO_LONG)
        return SakuraLineValidation(result, disposition = SakuraOutputDisposition.ACCEPTED)
    }

    private class TextUnits(text: String) {
        val units = text.codePoints().filter { !Character.isWhitespace(it) }.toArray()
        val letters = java.util.Arrays.stream(units).filter(Character::isLetterOrDigit).map(Character::toLowerCase).toArray()
        val kana = units.count { cp ->
            val script = Character.UnicodeScript.of(cp)
            script == Character.UnicodeScript.KATAKANA || script == Character.UnicodeScript.HIRAGANA
        }
    }

    private fun matchesTemplate(template: String, output: String, letters: IntArray): Boolean {
        if (template.length >= 8 && template in output) return true
        val needle = template.codePoints().filter(Character::isLetterOrDigit).map(Character::toLowerCase).toArray()
        if (needle.size !in 8..64) return false
        val matched = commonLength(letters, needle)
        return matched >= 8 && matched.toDouble() / needle.size >= 0.68
    }

    // Dynamic programming keeps a single row for the shorter sequence.
    private fun commonLength(first: IntArray, second: IntArray): Int {
        if (first.size < second.size) return commonLength(second, first)
        val row = IntArray(second.size + 1)
        for (cp in first) {
            var previousDiagonal = 0
            for (i in second.indices) {
                val above = row[i + 1]
                row[i + 1] = if (cp == second[i]) previousDiagonal + 1 else maxOf(row[i], above)
                previousDiagonal = above
            }
        }
        return row.last()
    }

    private data class Repeats(val score: Double, val pattern: Double, val run: Int)

    private fun repetition(points: IntArray): Repeats {
        if (points.isEmpty()) return Repeats(0.0, 0.0, 0)
        val counts = HashMap<Int, Int>()
        var dominant = 0
        for (cp in points) {
            val count = (counts[cp] ?: 0) + 1
            counts[cp] = count
            dominant = maxOf(dominant, count)
        }
        // If consecutive pairs agree at distance p, that run repeats a motif of p symbols.
        var best = 0
        var longest = 1
        for (period in 1..minOf(4, points.size / 3)) {
            var matches = 0
            for (index in period until points.size) {
                matches = if (points[index] == points[index - period]) matches + 1 else 0
                if (period == 1) longest = maxOf(longest, matches + 1)
                if (matches >= period * 2) best = maxOf(best, (matches / period + 1) * period)
            }
        }
        val pattern = best.toDouble() / points.size
        return Repeats(maxOf(pattern, dominant.toDouble() / points.size), pattern, longest)
    }
}
