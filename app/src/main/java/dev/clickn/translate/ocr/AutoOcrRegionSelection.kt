package dev.clickn.translate.ocr

internal fun <T> selectAutoOcrRegions(
    candidates: List<T>,
    evidenceOf: (T) -> AutoOcrEvidence,
    overlaps: (T, T) -> Boolean,
): List<T> {
    if (candidates.isEmpty()) return emptyList()
    val ranked = ArrayList<Pair<T, Float>>(candidates.size)
    for (candidate in candidates) {
        val evidence = evidenceOf(candidate)
        val weight = AutoOcrLanguagePolicy.weight(evidence)
        val score = if (evidence.language == null) weight * 0.15f else weight
        if (score > 0f || evidence.text.any(Char::isLetterOrDigit)) ranked.add(candidate to score)
    }
    ranked.sortByDescending { it.second }
    return buildList {
        for ((candidate) in ranked) {
            if (none { overlaps(it, candidate) }) add(candidate)
        }
    }
}
