package dev.clickn.translate.translate

internal object HyMt2GenerationBoundaryPolicy {
    fun maxOutputLines(source: String, requestHadBackground: Boolean): Int {
        if (!requestHadBackground) return 0
        var allowance = 2L
        var previous = '\u0000'
        for (ch in source) {
            when (ch) {
                '\r', '\u0085', '\u2028', '\u2029' -> allowance++
                '\n' -> if (previous != '\r') allowance++
            }
            previous = ch
        }
        return allowance.coerceAtMost(Int.MAX_VALUE.toLong()).toInt()
    }
}
