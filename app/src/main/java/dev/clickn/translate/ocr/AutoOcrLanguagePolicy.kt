package dev.clickn.translate.ocr

import dev.clickn.translate.data.AutoOcrSettings

internal data class LanguageScore(val language: String, val confidence: Float)
internal data class AutoOcrEvidence(val text: String, val language: String?, val confidence: Float)

internal object AutoOcrLanguagePolicy {
    fun choose(text: String, candidates: List<LanguageScore>): String? {
        var best: String? = null
        var first = Float.NEGATIVE_INFINITY
        var second = Float.NEGATIVE_INFINITY
        for (candidate in candidates) {
            val confidence = candidate.confidence
            if (!confidence.isFinite()) continue
            val tag = AutoOcrSettings.languageKey(candidate.language)
            if (candidate.language == "und") continue
            if (confidence > first) {
                second = first
                first = confidence
                best = tag
            } else if (confidence > second) {
                second = confidence
            }
        }
        val language = best ?: return null
        if (first < .65f || first - second < .15f) return null
        var letters = 0
        var han = 0
        var kana = false
        var hangul = false
        for (c in text) {
            if (c.isLetter()) letters++
            when (c.code) {
                in 0x3040..0x30ff, in 0xff65..0xff9f -> kana = true
                in 0x1100..0x11ff, in 0x3130..0x318f, in 0xac00..0xd7af -> hangul = true
                in 0x3400..0x9fff -> han++
            }
        }
        if (letters < (if (kana || hangul) 2 else 4)) return null
        if ((kana && language != "ja") || (hangul && language != "ko")) return null
        if (language == "ja" && !kana && letters < 8) return null
        if (han == letters && first < .85f) return null
        return language
    }

    fun weight(evidence: AutoOcrEvidence): Float {
        val confidence = evidence.confidence
        if (!confidence.isFinite()) return 0f
        return evidence.text.count(Char::isLetter).coerceAtMost(400) * confidence.coerceIn(0f, 1f)
    }

    fun score(evidence: List<AutoOcrEvidence>): Float {
        var total = 0.0
        for (sample in evidence) {
            val strength = weight(sample)
            total += if (sample.language == null) strength * .15f else strength
        }
        return total.toFloat()
    }

    fun dominant(evidence: List<AutoOcrEvidence>): String? {
        var total = 0.0
        val weights = linkedMapOf<String, Double>()
        for (sample in evidence) {
            val strength = weight(sample)
            total += strength
            val language = sample.language ?: continue
            weights[language] = (weights[language] ?: 0.0) + strength
        }
        if (total < 12f) return null
        val best = weights.maxByOrNull { it.value } ?: return null
        return best.key.takeIf { best.value / total >= .75f }
    }

    fun canRefine(original: List<AutoOcrEvidence>, refined: AutoOcrEvidence, language: String): Boolean {
        if (refined.language != language) return false
        if (refined.text.none(Char::isLetterOrDigit)) return false
        val letters = refined.text.count(Char::isLetter)
        return letters * 2L >= original.sumOf { if (it.language == language) it.text.count(Char::isLetter).toLong() else 0L }
    }
}
