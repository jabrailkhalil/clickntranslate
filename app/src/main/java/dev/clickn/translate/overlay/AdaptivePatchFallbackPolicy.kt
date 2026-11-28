package dev.clickn.translate.overlay

internal object AdaptivePatchFallbackPolicy {
    fun unresolvedBlockIndices(translatedBlockIndices: Set<Int>, displayedPatchBlockIndices: Set<Int>): Set<Int> {
        if (translatedBlockIndices.isEmpty()) return emptySet()
        return buildSet {
            for (index in translatedBlockIndices) if (index >= 0 && !displayedPatchBlockIndices.contains(index)) add(index)
        }
    }
}
