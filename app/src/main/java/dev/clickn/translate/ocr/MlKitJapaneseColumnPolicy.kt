package dev.clickn.translate.ocr

import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.sqrt

internal data class MlKitGeometryRect(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val width get() = (right - left).coerceAtLeast(0)
    val height get() = (bottom - top).coerceAtLeast(0)
    val centerX get() = (left + right) * .5f
    val centerY get() = (top + bottom) * .5f
    val isEmpty get() = width == 0 || height == 0
}

internal data class MlKitJapaneseGlyph(val bounds: MlKitGeometryRect, val sourceLineIndex: Int)

internal data class MlKitJapaneseColumnCandidate(
    val memberIndices: List<Int>, val sourceLineIndices: List<Int>, val bounds: MlKitGeometryRect, val medianGlyphSize: Float,
)

internal data class MlKitJapaneseColumnPlan(
    val columns: List<MlKitJapaneseColumnCandidate>,
    val verticalCoverage: Float,
    val horizontalCoverage: Float,
    val verticalScore: Float,
    val horizontalScore: Float,
    val horizontalLineRatio: Float,
    val shouldRunShadowRecognition: Boolean,
    val reason: String,
)

private val columnOrder = compareByDescending<MlKitJapaneseColumnCandidate> { it.memberIndices.size }
    .thenByDescending { it.bounds.centerX }.thenBy { it.bounds.top }

private class JapaneseGlyphGroups(size: Int) {
    private val parent = IntArray(size) { it }

    fun find(index: Int): Int {
        var i = index
        while (parent[i] != i) {
            parent[i] = parent[parent[i]]
            i = parent[i]
        }
        return i
    }

    fun union(a: Int, b: Int) {
        parent[find(b)] = find(a)
    }

    fun members(): Collection<List<Int>> {
        val groups = LinkedHashMap<Int, MutableList<Int>>()
        for (i in parent.indices) groups.getOrPut(find(i)) { ArrayList() }.add(i)
        return groups.values
    }
}

private fun median(values: FloatArray): Float {
    values.sort()
    val mid = values.size / 2
    return if (values.size % 2 == 0) (values[mid - 1] + values[mid]) * .5f else values[mid]
}

private fun encompassing(a: MlKitGeometryRect, b: MlKitGeometryRect) = MlKitGeometryRect(
    minOf(a.left, b.left), minOf(a.top, b.top), maxOf(a.right, b.right), maxOf(a.bottom, b.bottom),
)

internal object MlKitJapaneseColumnPolicy {
    private class AxisRuns(val columns: List<MlKitJapaneseColumnCandidate>, val coverage: Float, val score: Float)

    fun plan(glyphs: List<MlKitJapaneseGlyph>, lineOrientations: List<TextOrientation?>): MlKitJapaneseColumnPlan {
        val valid = glyphs.filter { !it.bounds.isEmpty }
        if (valid.size < 6) return MlKitJapaneseColumnPlan(emptyList(), 0f, 0f, 0f, 0f, 0f, false, "insufficient-glyphs")
        val sizes = FloatArray(valid.size) { i ->
            val bounds = valid[i].bounds
            sqrt(bounds.width.toFloat() * bounds.height)
        }
        val typical = median(sizes.copyOf())
        val vertical = JapaneseGlyphGroups(valid.size)
        val horizontal = JapaneseGlyphGroups(valid.size)
        val nearColumn = typical * .72f
        val nearLine = typical * 1.85f
        // A large page usually contains many columns. Once the next left edge clears both
        // link distances, every later glyph is also too far to join either direction.
        val exactCoordinates = -(1 shl 22)..(1 shl 22)
        val ordered = if (valid.size >= 128 && valid.all {
                it.bounds.left in exactCoordinates && it.bounds.right in exactCoordinates
            }) {
            // Sorting by coordinate then original index fits both integers in a primitive key.
            LongArray(valid.size) { i -> (valid[i].bounds.left.toLong() shl 32) or i.toLong() }.apply { sort() }
        } else null
        for (position in valid.indices) {
            val i = if (ordered == null) position else ordered[position].toInt()
            val a = valid[i].bounds
            val rightLimit = maxOf(a.right + nearLine, a.centerX + nearColumn)
            for (next in position + 1 until valid.size) {
                val j = if (ordered == null) next else ordered[next].toInt()
                val b = valid[j].bounds
                if (ordered != null && b.left > rightLimit) break
                if (minOf(sizes[i], sizes[j]) / maxOf(sizes[i], sizes[j]) < .38f) continue
                if (abs(a.centerX - b.centerX) <= nearColumn &&
                    maxOf(a.top - b.bottom, b.top - a.bottom) <= nearLine) vertical.union(i, j)
                if (abs(a.centerY - b.centerY) <= nearColumn &&
                    maxOf(a.left - b.right, b.left - a.right) <= nearLine) horizontal.union(i, j)
            }
        }
        val v = runs(valid, sizes, vertical, typical, true)
        val h = runs(valid, sizes, horizontal, typical, false)
        var known = 0
        var horizontalLines = 0
        for (orientation in lineOrientations) {
            if (orientation == null || orientation == TextOrientation.UNKNOWN) continue
            known++
            if (orientation == TextOrientation.HORIZONTAL_LTR || orientation == TextOrientation.HORIZONTAL_RTL) horizontalLines++
        }
        val lineRatio = horizontalLines.toFloat() / known.coerceAtLeast(1)
        val strongVertical = v.coverage >= .45f && v.score >= h.score + .08f
        val denseGrid = v.coverage >= .75f && v.score >= .82f && v.score + .03f >= h.score
        val reason = when {
            v.columns.isEmpty() -> "no-vertical-runs"
            !strongVertical && !denseGrid -> "vertical-evidence-not-dominant"
            lineRatio < .6f -> "first-pass-not-horizontal"
            else -> "vertical-geometry-conflicts-with-first-pass"
        }
        return MlKitJapaneseColumnPlan(v.columns, v.coverage, h.coverage, v.score, h.score, lineRatio,
            reason == "vertical-geometry-conflicts-with-first-pass", reason)
    }

    private fun runs(
        glyphs: List<MlKitJapaneseGlyph>, sizes: FloatArray, groups: JapaneseGlyphGroups, typical: Float, vertical: Boolean,
    ): AxisRuns {
        val columns = ArrayList<MlKitJapaneseColumnCandidate>()
        var count = 0
        var longest = 0
        for (members in groups.members()) {
            if (members.size < 3) continue
            val first = glyphs[members[0]].bounds
            var left = first.left
            var top = first.top
            var right = first.right
            var bottom = first.bottom
            for (k in 1 until members.size) {
                val box = glyphs[members[k]].bounds
                left = minOf(left, box.left)
                top = minOf(top, box.top)
                right = maxOf(right, box.right)
                bottom = maxOf(bottom, box.bottom)
            }
            val bounds = MlKitGeometryRect(left, top, right, bottom)
            val along = if (vertical) bounds.height else bounds.width
            val across = if (vertical) bounds.width else bounds.height
            if (along <= across || along < typical * 1.8f) continue
            count += members.size
            longest = maxOf(longest, members.size)
            if (vertical) columns.add(MlKitJapaneseColumnCandidate(
                members, members.map { glyphs[it].sourceLineIndex }.distinct().sorted(), bounds,
                median(FloatArray(members.size) { sizes[members[it]] }),
            ))
        }
        columns.sortWith(columnOrder)
        val coverage = count.toFloat() / glyphs.size
        val strength = coverage * .65f + (longest / 6f).coerceAtMost(1f) * .35f
        return AxisRuns(columns, coverage, strength)
    }
}

internal object MlKitJapaneseRegionPolicy {
    fun expand(columns: List<MlKitJapaneseColumnCandidate>, lineBounds: List<MlKitGeometryRect>): List<MlKitJapaneseColumnCandidate> {
        if (columns.isEmpty()) return emptyList()
        val owners = HashMap<Int, Int>()
        val groups = JapaneseGlyphGroups(columns.size)
        for ((i, column) in columns.withIndex()) {
            for (line in column.sourceLineIndices) {
                val previous = owners.putIfAbsent(line, i)
                if (previous != null) groups.union(i, previous)
            }
        }
        val output = ArrayList<MlKitJapaneseColumnCandidate>()
        for (members in groups.members()) {
            val ids = sortedSetOf<Int>()
            val lines = sortedSetOf<Int>()
            var bounds = columns[members[0]].bounds
            for (i in members) {
                val column = columns[i]
                bounds = encompassing(bounds, column.bounds)
                ids.addAll(column.memberIndices)
                lines.addAll(column.sourceLineIndices)
            }
            for (index in lines) {
                val line = lineBounds.getOrNull(index) ?: continue
                if (!line.isEmpty) bounds = encompassing(bounds, line)
            }
            output.add(MlKitJapaneseColumnCandidate(ids.toList(), lines.toList(), bounds,
                median(FloatArray(members.size) { columns[members[it]].medianGlyphSize })))
        }
        output.sortWith(columnOrder)
        return output
    }
}

internal data class MlKitJapaneseColumnCropPlan(val sourceBounds: MlKitGeometryRect, val outputWidth: Int, val outputHeight: Int) {
    val changed get() = outputWidth != sourceBounds.width || outputHeight != sourceBounds.height
}

internal object MlKitJapaneseColumnCropPolicy {
    fun plan(candidate: MlKitJapaneseColumnCandidate, imageWidth: Int, imageHeight: Int): MlKitJapaneseColumnCropPlan {
        require(imageWidth > 0 && imageHeight > 0)
        val box = candidate.bounds
        val pad = ceil(candidate.medianGlyphSize * .35f).toInt().coerceAtLeast(1)
        val source = MlKitGeometryRect((box.left - pad).coerceIn(0, imageWidth), (box.top - pad).coerceIn(0, imageHeight),
            (box.right + pad).coerceIn(0, imageWidth), (box.bottom + pad).coerceIn(0, imageHeight))
        val scale = minOf((20f / candidate.medianGlyphSize.coerceAtLeast(1f)).coerceIn(1f, 2.5f),
            1600f / maxOf(1, source.width, source.height))
        return MlKitJapaneseColumnCropPlan(source, (source.width * scale).toInt().coerceAtLeast(1),
            (source.height * scale).toInt().coerceAtLeast(1))
    }
}
