package dev.clickn.translate.overlay

import org.junit.Assert.*
import org.junit.Test

class FloatingBallMetricsTest {
    @Test fun smallScreensCanStartAndOpenMenusWithoutInvalidClampRanges() {
        for (density in listOf(.75f, 1f, 2.75f, 4f)) {
            for (size in listOf(28,56,128)) {
                val b = BallMetrics.of(size,density)
                for ((w,h) in listOf(1 to 1, 160 to 64, 360 to 640, 1000 to 500, 2200 to 1600)) {
                    val initial = b.initial(w,h,-1,-1,16)
                    val y = b.allowedY(h,80,100)
                    assertTrue(initial.first in 0..(w - b.windowWidth).coerceAtLeast(0))
                    assertTrue(initial.second in 0..(h - b.windowHeight).coerceAtLeast(0))
                    assertTrue(y.first <= y.last)
                    assertTrue(y.first >= 0 && y.last <= (h-b.windowHeight).coerceAtLeast(0))
                    for(n in 1..6) for ((x,t) in ArcMenuGeometry.positions(b,n,initial.first,initial.second,w,h)) {
                        assertTrue(x in 0..(w-b.itemSize).coerceAtLeast(0))
                        assertTrue(t in 0..(h-b.itemSize).coerceAtLeast(0))
                    }
                }
            }
        }
    }
    @Test fun halfCircleFacesInwardAtBothDockedEdgesAndFollowsReadingOrder() {
        val b = BallMetrics.of(56,1f)
        val left = ArcMenuGeometry.positions(b,6,40,470,720,940)
        val right = ArcMenuGeometry.positions(b,6,680,470,720,940)
        assertEquals(6,left.distinct().size)
        assertEquals(6,right.distinct().size)
        assertEquals(left.map { it.second }.sorted(),left.map { it.second })
        assertEquals(right.map { it.second }.sorted(),right.map { it.second })
        assertTrue(left.all { it.first < 160 })
        assertTrue(right.all { it.first > 530 })
    }
}
