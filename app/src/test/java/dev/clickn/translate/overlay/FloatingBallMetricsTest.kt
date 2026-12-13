package dev.clickn.translate.overlay

import org.junit.Assert.*
import org.junit.Test

class FloatingBallMetricsTest {
    @Test fun visibleArcActionsNeverOverlapAtEitherEdgeOrWithALargeButton() {
        for (density in listOf(1f, 1.625f, 2.25f, 2.75f, 4f)) {
            for (size in listOf(32, 40, 56, 72, 96)) {
                for ((width, height) in listOf(320 to 560, 600 to 236, 640 to 208, 800 to 360)) {
                    val w = (width * density).toInt()
                    val h = (height * density).toInt()
                    val m = BallMetrics.of(size, density).fitMenu(minOf(w, h))
                    val yRange = m.allowedY(h, 0, 0)
                    for (left in listOf(true, false)) for (top in listOf(true, false)) {
                        val cx = if (left) m.diameter / 2 else w - m.diameter / 2
                        val cy = (if (top) yRange.first else yRange.last) + m.windowHeight / 2
                        for (count in 1..6) {
                            val controls = ArcMenuGeometry.positions(m, count, cx, cy, w, h)
                            for ((i, p) in controls.withIndex()) {
                                assertTrue(p.first in 0..w - m.itemSize && p.second in 0..h - m.itemSize)
                                for (other in controls.drop(i + 1)) {
                                    val distance = kotlin.math.hypot((p.first - other.first).toDouble(), (p.second - other.second).toDouble())
                                    assertTrue("$m at $cx,$cy with $count actions $controls", distance >= m.itemSize)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    @Test fun changingOrientationKeepsTheChosenDockAndHeightWithinTheMenuArea() {
        val portrait = BallTravel(636, 151..1217)
        val landscape = BallTravel(1356, 151..495)
        val right = portrait.anchor(636, 1138, LiquidFloatingContainer.DockSide.RIGHT)
        val rotated = landscape.place(right, inset = 11)
        assertEquals(1345, rotated.first)
        assertTrue(rotated.second in 460..475)
        assertEquals(636 to 1138, portrait.place(right, inset = 0))
        val left = portrait.anchor(8, 151, LiquidFloatingContainer.DockSide.LEFT)
        assertEquals(11 to 151, landscape.place(left, inset = 11))
    }

    @Test fun undockedPositionsRemainProportionalAndCollapsedAxesAreSafe() {
        val full = BallTravel(600, 100..1300)
        val free = full.anchor(150, 1000, LiquidFloatingContainer.DockSide.NONE)
        assertEquals(300 to 390, BallTravel(1200, 90..490).place(free, inset = 10))
        val tiny = BallTravel(0, 4..4)
        assertEquals(0 to 4, tiny.place(free, inset = 500))
        assertEquals(300 to 700, full.place(tiny.anchor(0, 4, LiquidFloatingContainer.DockSide.NONE), 0))
        val docked = tiny.anchor(0, 4, LiquidFloatingContainer.DockSide.RIGHT)
        assertEquals(0 to 4, tiny.place(docked, inset = 500))
        assertEquals(595 to 700, full.place(docked, inset = 5))
    }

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
