package dev.clickn.translate.ocr

import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.ocr.DBPostprocessor.Quad
import kotlin.math.hypot

internal object PaddleMultiScaleDetectionPolicy {
    data class Selection(val quads: List<Quad>, val recovered: List<Quad>, val replacedCount: Int)

    fun coarseLimit(version: PaddleModelVersion?, normalPlan: PaddleDetectionResizePlan): Int? {
        if (version != PaddleModelVersion.V5_KOREAN || minOf(normalPlan.targetWidth, normalPlan.targetHeight) < 64) return null
        val limit = maxOf(normalPlan.targetWidth, normalPlan.targetHeight) / 64 * 32
        return limit.takeIf { it >= 64 }
    }

    private class Bounds(var left: Float = 0f, var top: Float = 0f, var right: Float = 0f, var bottom: Float = 0f) {
        val width get() = right - left
        val height get() = bottom - top
        val centerY get() = (top + bottom) * 0.5f
        val valid get() = left.isFinite() && top.isFinite() && right.isFinite() && bottom.isFinite() && width > 0f && height > 0f
        fun overlapFraction(other: Bounds, includeOtherArea: Boolean = false): Float {
            val w = (minOf(right, other.right) - maxOf(left, other.left)).coerceAtLeast(0f)
            val h = (minOf(bottom, other.bottom) - maxOf(top, other.top)).coerceAtLeast(0f)
            val area = width * height
            val denominator = if (includeOtherArea) minOf(area, other.width * other.height) else area
            return w * h / denominator.coerceAtLeast(1e-6f)
        }
    }

    // Measure fragments along the long edge of the proposed text region, including rotated captions.
    private class Frame(q: Quad) {
        private val x0 = q.p0.x
        private val y0 = q.p0.y
        private val ux: Float
        private val uy: Float
        val bounds: Bounds

        init {
            val ax = q.p1.x - x0
            val ay = q.p1.y - y0
            val bx = q.p3.x - x0
            val by = q.p3.y - y0
            val a = hypot(ax, ay)
            val b = hypot(bx, by)
            if (a >= b) {
                ux = ax / a
                uy = ay / a
            } else {
                ux = bx / b
                uy = by / b
            }
            bounds = project(q)
        }

        fun project(q: Quad, result: Bounds = Bounds()): Bounds {
            val x = q.p0.x - x0
            val y = q.p0.y - y0
            val u = x * ux + y * uy
            val v = y * ux - x * uy
            result.left = u
            result.right = u
            result.top = v
            result.bottom = v
            for (i in 1..3) {
                val p = when (i) { 1 -> q.p1; 2 -> q.p2; else -> q.p3 }
                val dx = p.x - x0
                val dy = p.y - y0
                val along = dx * ux + dy * uy
                val across = dy * ux - dx * uy
                result.left = minOf(result.left, along)
                result.top = minOf(result.top, across)
                result.right = maxOf(result.right, along)
                result.bottom = maxOf(result.bottom, across)
            }
            return result
        }
    }

    private class Member(val index: Int, val crop: Bounds)
    private val leftOrder = compareBy<Member> { it.crop.left }
    private val lineOrder = compareBy<Member> { it.crop.centerY }.thenBy { it.index }
    private val candidateOrder = compareBy<Quad> { it.width * it.height }.thenBy { it.centerY }.thenBy { it.centerX }

    fun select(normal: List<Quad>, coarse: List<Quad>): Selection {
        if (normal.size < 2 || coarse.isEmpty()) return Selection(normal, emptyList(), 0)
        val used = BooleanArray(normal.size)
        val recovered = ArrayList<Quad>()
        val candidates = if (coarse.size == 1) coarse else coarse.sortedWith(candidateOrder)
        val members = ArrayList<Member>()
        val crop = Bounds()
        val supportBounds = Bounds()
        val geometricallyValid = BooleanArray(normal.size) { normal[it].width > 0f && normal[it].height > 0f }
        var count = 0
        for (candidate in candidates) {
            val frame = Frame(candidate)
            val parent = frame.bounds
            if (!parent.valid) continue
            // Earlier, smaller proposals own their accepted recognition crops.
            if (recovered.any { frame.project(it, crop).overlapFraction(parent, includeOtherArea = true) > 0.10f }) continue
            members.clear()
            var ambiguous = false
            for (i in normal.indices) {
                val quad = normal[i]
                if (!geometricallyValid[i]) continue
                frame.project(quad, crop)
                if (!crop.valid) continue
                val support = quad.support?.let { frame.project(it, supportBounds) }?.takeIf { it.valid } ?: crop
                val coverage = support.overlapFraction(parent)
                if (coverage <= 0.10f) continue
                if (coverage < 0.90f || used[i]) {
                    ambiguous = true
                    break
                }
                members.add(Member(i, Bounds(crop.left, crop.top, crop.right, crop.bottom)))
            }
            if (ambiguous || members.size < 2 || !fragmented(members, parent)) continue
            for (member in members) used[member.index] = true
            count += members.size
            recovered.add(candidate)
        }
        if (count == 0) return Selection(normal, emptyList(), 0)
        val output = ArrayList<Quad>(normal.size - count + recovered.size)
        for (i in normal.indices) if (!used[i]) output.add(normal[i])
        output.addAll(recovered)
        return Selection(output, recovered, count)
    }

    private fun fragmented(members: ArrayList<Member>, parent: Bounds): Boolean {
        var tallest = 0f
        var right = Float.NEGATIVE_INFINITY
        for (member in members) {
            tallest = maxOf(tallest, member.crop.height)
            right = maxOf(right, member.crop.right)
        }
        if (parent.height < 1.6f * tallest || parent.height > 4f * tallest) return false
        members.sortWith(leftOrder)
        if (right - members[0].crop.left < parent.width * 0.5f) return false
        for (i in 1 until members.size) {
            if (members[i].crop.left - members[i - 1].crop.right > tallest * 1.5f) return false
        }

        // A row must fit every member vertically. Two full rows indicate separate lines of text.
        members.sortWith(lineOrder)
        val line = ArrayList<Member>()
        var completeLines = 0
        for (member in members) {
            val center = member.crop.centerY
            val startsNewLine = line.any { prior ->
                center - prior.crop.centerY > 0.65f * minOf(member.crop.height, prior.crop.height)
            }
            if (startsNewLine) {
                if (coveredWidth(line) >= parent.width * 0.5f && ++completeLines == 2) return false
                line.clear()
            }
            line.add(member)
        }
        return completeLines == 0 || coveredWidth(line) < parent.width * 0.5f
    }

    private fun coveredWidth(line: ArrayList<Member>): Float {
        line.sortWith(leftOrder)
        var edge = Float.NEGATIVE_INFINITY
        var covered = 0f
        for (member in line) {
            val crop = member.crop
            covered += (crop.right - maxOf(crop.left, edge)).coerceAtLeast(0f)
            edge = maxOf(edge, crop.right)
        }
        return covered
    }
}
