package dev.clickn.translate.ocr

import android.graphics.PointF
import dev.clickn.translate.ocr.DBPostprocessor.Quad

internal fun paddlePointF(x: Float, y: Float): PointF = PointF().also { point ->
    point.x = x
    point.y = y
}

internal fun Quad.offsetBy(dx: Float, dy: Float): Quad {
    fun moved(point: PointF) = paddlePointF(point.x + dx, point.y + dy)
    return Quad(moved(p0), moved(p1), moved(p2), moved(p3), support?.offsetBy(dx, dy))
}

private class Footprint(val quad: Quad) {
    private val left = minOf(quad.p0.x, quad.p1.x, quad.p2.x, quad.p3.x).toInt()
    private val right = maxOf(quad.p0.x, quad.p1.x, quad.p2.x, quad.p3.x).toInt()
    private val top = minOf(quad.p0.y, quad.p1.y, quad.p2.y, quad.p3.y).toInt()
    private val bottom = maxOf(quad.p0.y, quad.p1.y, quad.p2.y, quad.p3.y).toInt()
    private val boundsArea = (right.toDouble() - left) * (bottom.toDouble() - top)
    val cx = quad.centerX
    val cy = quad.centerY

    fun duplicates(other: Footprint): Boolean {
        val overlapWidth = minOf(right, other.right).toDouble() - maxOf(left, other.left)
        val overlapHeight = minOf(bottom, other.bottom).toDouble() - maxOf(top, other.top)
        if (overlapWidth > 0 && overlapHeight > 0) {
            val shared = overlapWidth * overlapHeight
            if (shared >= 0.72 * (boundsArea + other.boundsArea - shared)) return true
        }
        val dx = cx - other.cx
        val dy = cy - other.cy
        val larger = maxOf(boundsArea, other.boundsArea)
        return dx * dx + dy * dy <= 256f && larger > 0.0 && minOf(boundsArea, other.boundsArea) >= larger * 0.75
    }
}

internal fun paddleQuadsAreDuplicate(a: Quad, b: Quad): Boolean = Footprint(a).duplicates(Footprint(b))

internal fun dedupePaddleQuads(quads: List<Quad>): List<Quad> {
    if (quads.size < 2) return quads
    val accepted = ArrayList<Footprint>()
    for (box in quads) {
        val candidate = Footprint(box)
        if (accepted.none { it.duplicates(candidate) }) accepted.add(candidate)
    }
    accepted.sortWith(compareBy(Footprint::cy, Footprint::cx))
    return accepted.map { it.quad }
}
