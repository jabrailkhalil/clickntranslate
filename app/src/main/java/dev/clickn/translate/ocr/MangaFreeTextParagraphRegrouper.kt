package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.Bubble
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.MangaOcrBubbleGroupingPolicy.Entry

internal object MangaFreeTextParagraphRegrouper {
    data class Result(val entries: List<Entry>, val mergedOriginalEntryIndices: List<List<Int>>)

    private class Edge(val first: Int, val second: Int, val gap: Int)

    fun regroup(entries: List<Entry>, memberBounds: List<IntRect>): Result {
        if (entries.size < 2 || memberBounds.isEmpty()) return Result(entries, emptyList())
        val active = ArrayList<Int>()
        val widths = arrayOfNulls<IntArray>(entries.size)
        for (i in entries.indices) {
            val entry = entries[i]
            if (entry.guidedSource != BubbleModelRegrouper.Source.LEGACY_FALLBACK ||
                entry.modelBubbleIndex != null || entry.regionGranularity != TextRegionGranularity.FREE_TEXT) continue
            val ids = entry.bubble.memberIndices
            val values = IntArray(ids.size)
            var count = 0
            var hasMembers = false
            var direction = 0
            for (id in ids) {
                val rect = memberBounds.getOrNull(id) ?: continue
                val width = rect.width.coerceAtLeast(1)
                val height = rect.height.coerceAtLeast(1)
                hasMembers = true
                if (rect.width > 0) values[count++] = width
                if (width >= height * 1.2f) direction--
                if (height >= width * 1.2f) direction++
            }
            if (hasMembers && direction >= 0) {
                val sorted = if (count == values.size) values else values.copyOf(count)
                sorted.sort()
                widths[i] = sorted
                active.add(i)
            }
        }
        if (active.size < 2) return Result(entries, emptyList())

        val edges = ArrayList<Edge>()
        for (i in active.indices) {
            val first = active[i]
            val a = entries[first].bubble.contentRect
            for (j in i + 1 until active.size) {
                val second = active[j]
                val b = entries[second].bubble.contentRect
                val columnWidth = medianWidth(widths[first]!!, widths[second]!!)
                if (columnWidth == 0) continue
                val overlap = minOf(a.bottom, b.bottom) - maxOf(a.top, b.top)
                val gap = maxOf(0, a.left - b.right, b.left - a.right)
                if (overlap >= 2f * columnWidth && overlap >= 0.7f * minOf(a.height, b.height) &&
                    gap <= 0.35f * columnWidth) {
                    edges.add(Edge(first, second, gap))
                }
            }
        }
        if (edges.isEmpty()) return Result(entries, emptyList())
        edges.sortWith { a, b -> a.gap.compareTo(b.gap) }

        val parent = IntArray(entries.size) { it }
        fun find(i: Int): Int {
            var curr = i
            while (parent[curr] != curr) {
                parent[curr] = parent[parent[curr]]
                curr = parent[curr]
            }
            return curr
        }
        val members = arrayOfNulls<MutableSet<Int>>(entries.size)
        for (edge in edges) {
            val a = find(edge.first)
            val b = find(edge.second)
            if (a == b) continue
            val left = members[a] ?: entries[a].bubble.memberIndices.toMutableSet().also { members[a] = it }
            val right = members[b] ?: entries[b].bubble.memberIndices.toMutableSet().also { members[b] = it }
            var size = left.size
            for (id in right) if (id !in left) size++
            if (size <= MangaOcrCropPlanner.MAX_TEXT_BANDS_PER_CROP) {
                left.addAll(right)
                parent[b] = a
            }
        }

        val groups = LinkedHashMap<Int, MutableList<Int>>()
        for (i in entries.indices) groups.getOrPut(find(i)) { ArrayList() }.add(i)
        if (groups.size == entries.size) return Result(entries, emptyList())
        val merged = ArrayList<List<Int>>()
        val result = ArrayList<Entry>(groups.size)
        for ((root, indices) in groups) {
            val entry = entries[indices[0]]
            if (indices.size == 1) {
                result.add(entry)
                continue
            }
            val ids = members[root]!!.sorted()
            var content: IntRect? = null
            for (id in ids) {
                val rect = memberBounds.getOrNull(id) ?: continue
                content = content?.let { union(it, rect) } ?: rect
            }
            val textBounds = checkNotNull(content)
            var crop = textBounds
            for (index in indices) crop = union(crop, entries[index].bubble.rect)
            result.add(entry.copy(bubble = Bubble(crop, textBounds, ids), paragraphRegrouped = true))
            merged.add(indices)
        }
        return Result(result, merged)
    }

    // Each entry already has sorted member widths. Read the upper median without copying both lists.
    private fun medianWidth(a: IntArray, b: IntArray): Int {
        if (a.isEmpty() && b.isEmpty()) return 0
        if (a.size == 1 && b.size == 1) return maxOf(a[0], b[0])
        val midpoint = (a.size + b.size) / 2
        var first = 0
        var second = 0
        repeat(midpoint) {
            if (second == b.size || (first < a.size && a[first] <= b[second])) first++ else second++
        }
        return when {
            first == a.size -> b[second]
            second == b.size -> a[first]
            else -> minOf(a[first], b[second])
        }
    }

    private fun union(a: IntRect, b: IntRect): IntRect = IntRect(
        minOf(a.left, b.left), minOf(a.top, b.top), maxOf(a.right, b.right), maxOf(a.bottom, b.bottom),
    )
}
