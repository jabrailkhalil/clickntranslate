package dev.clickn.translate.ocr

import kotlin.random.Random
import org.junit.Assert.*
import org.junit.Test

class HorizontalParagraphGreedyParityTest {
    @Test fun holesMarginsAndInterleavedBubblesKeepTheEstablishedReadingOrder() {
        val rng = Random(192854)
        repeat(500) {
            val rects = List(rng.nextInt(1,60)) {
                val x = rng.nextInt(-40,70); val y = rng.nextInt(-30,200)
                MergeDebugRect(x,y,x+rng.nextInt(1,85),y+rng.nextInt(1,72))
            }
            val ids = rects.map { rng.nextInt(-1,3).takeIf { it >= 0 } }
            val ratio = listOf(-.1f,0f,.2f,.9f,2f,Float.NaN)[rng.nextInt(6)]
            val share = rng.nextFloat()
            val rest = rects.indices.sortedWith(compareBy({rects[it].top},{rects[it].left})).toMutableList()
            val expected = mutableListOf<List<Int>>()
            while (rest.isNotEmpty()) {
                val line = mutableListOf(rest.removeAt(0))
                val scan = rest.iterator()
                while (scan.hasNext()) {
                    val next = scan.next()
                    val tail = line.last(); val a = rects[tail]; val b = rects[next]
                    if (ids[tail] != ids[next]) continue
                    val h = minOf(a.height,b.height)
                    if ((b.top + b.bottom - a.top - a.bottom)/2f < h * .25f || b.top - a.bottom > h * ratio) continue
                    val overlap = minOf(a.right,b.right) - maxOf(a.left,b.left)
                    if (overlap <= 0 || overlap.toFloat() / minOf(a.width,b.width) < share) continue
                    line.add(next); scan.remove()
                }
                expected.add(line)
            }
            assertEquals(expected, groupHorizontalParagraphRects(rects,ids,ratio,share))
        }
    }
}
