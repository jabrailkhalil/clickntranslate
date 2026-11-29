package dev.clickn.translate.overlay

import org.junit.Assert.*
import org.junit.Test
import java.util.Random

class PositionedPageTest {
    @Test fun aRightEdgeOrTinyScreenNeverDemandsTheUsual120PixelMinimum() {
        val boxes = listOf(OverlayIntRect(295, 5, 327, 28), OverlayIntRect(304, 9, 330, 42))
        assertEquals(1, PositionedPage(boxes, 300, 100).space(0, true).width)
        assertEquals(PositionedPage.Space(1, 1), PositionedPage(boxes, 0, 0).space(0, true))
    }

    @Test fun spatialIndexAgreesWithDirectSearchAtSixtyDifferentScrollOffsets() {
        val random = Random(45)
        repeat(60) {
            val xOrigin = random.nextInt(200) - 100
            val yOrigin = random.nextInt(100) - 50
            val boxes = List(80) {
                val x = xOrigin + random.nextInt(370)
                val y = yOrigin + random.nextInt(850)
                OverlayIntRect(x, y, x + 1 + random.nextInt(120), y + 1 + random.nextInt(40))
            }
            val page = PositionedPage(boxes, 360, 800)
            boxes.forEachIndexed { index, here ->
                val start = here.left.coerceIn(0, 359)
                val usable = (360 - start - 8).coerceAtLeast(1)
                val other = boxes.filter { it != here }
                val right = minOf(360, other.filter { kotlin.math.abs(it.top - here.top) <= maxOf(30, (1.5 * here.height).toInt()) &&
                    it.left > here.right - 10 }.minOfOrNull { it.left } ?: 360)
                val width = minOf(usable, maxOf(right - start - 8, 120, here.width))
                val bottom = (other.filter { it.top > here.bottom - 4 && it.right > start && it.left < start + width }
                    .minOfOrNull { it.top } ?: 800).coerceIn(0, 800)
                assertEquals(PositionedPage.Space(width,bottom), page.space(index,true))
                assertEquals(PositionedPage.Space(usable,800), page.space(index,false))
            }
        }
    }
}
