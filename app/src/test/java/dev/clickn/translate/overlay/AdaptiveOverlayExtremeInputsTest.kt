package dev.clickn.translate.overlay

import org.junit.Assert.*
import org.junit.Test

class AdaptiveOverlayExtremeInputsTest {
    @Test(timeout = 1500) fun sizeSearchTerminatesAtMaximumIntAndReusesMeasurements() {
        val seen = mutableSetOf<Int>()
        val edge = adaptiveLargestFittingTextSizePx(1, Int.MAX_VALUE) { require(seen.add(it)); true }
        assertEquals(Int.MAX_VALUE, edge.sizePx)
        assertTrue(edge.probes <= 32)
        seen.clear()
        assertEquals(17, adaptiveLargestFittingTextSizePx(1, 30) { require(seen.add(it)); it <= 17 }.sizePx)
        assertEquals(null, adaptiveAutoSizeMaxSp(Float.NaN))
    }

    @Test fun largeLineHeightsAndInvalidDensitiesProduceFiniteTextSizes() {
        val sample = AdaptiveOverlayStylePolicy.estimateTextSize(180, 60, 3, 1f, intArrayOf(Int.MAX_VALUE, Int.MAX_VALUE - 1))
        assertEquals(28f, sample.maxTextSizeSp, 0f)
        assertTrue(sample.sourceLineMedianPx!! > 2_000_000_000f)
        assertEquals(AdaptiveTextSizeSource.SAFE_DEFAULT, AdaptiveOverlayStylePolicy.estimateTextSize(200, 100, 1, Float.NaN).source)
        assertEquals(AdaptiveTextLayoutPhase.PLACEHOLDER, resolveAdaptiveTextLayoutPhase(StringBuilder("…")))
        assertEquals(100, adaptiveHorizontalOverflowHeight(80, -100, Int.MAX_VALUE, 0, 100, 100, 0))
    }

    @Test fun denseAndSparseVotesPreserveTheFirstColorToReachTheHighestCount() {
        val red = 0xffdf1122.toInt()
        val blue = 0xff1133ee.toInt()
        for (n in listOf(16, 124, 1024, 4096)) {
            val colors = IntArray(n) { if (it % 2 == 0) red else blue }
            val result = AdaptiveOverlayStylePolicy.resolve(AdaptiveStyleSample(colors, 40, 50, 6, 2f))
            assertEquals(red, result.backgroundColor)
        }
    }
}
