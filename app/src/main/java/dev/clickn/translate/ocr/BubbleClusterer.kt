package dev.clickn.translate.ocr

object BubbleClusterer {
    data class IntRect(val left: Int, val top: Int, val right: Int, val bottom: Int) {
        val width: Int get() = right - left
        val height: Int get() = bottom - top
    }

    data class Bubble(val rect: IntRect, val contentRect: IntRect, val memberIndices: List<Int>)

    fun cluster(rects: List<IntRect>, imgW: Int, imgH: Int, pad: Int = 0, gap: Int = 18): List<Bubble> {
        if (rects.isEmpty()) return emptyList()
        val limit = gap.coerceAtLeast(0)
        val parents = IntArray(rects.size) { it }
        fun root(member: Int): Int {
            var node = member
            while (parents[node] != node) {
                parents[node] = parents[parents[node]]
                node = parents[node]
            }
            return node
        }

        fun adjacent(a: IntRect, b: IntRect): Boolean {
            val dx = if (b.left > a.right) b.left - a.right else a.left - b.right
            val dy = if (b.top > a.bottom) b.top - a.bottom else a.top - b.bottom
            return dx <= limit && dy <= limit && !bridgesScales(a, b)
        }

        val widest = rects.maxOf { it.width }
        val horizontalSpan = rects.maxOf { it.left }.toLong() - rects.minOf { it.left }
        val sparse = rects.size >= 32 && widest * 4L < horizontalSpan &&
            rects.all { it.width > 0 && it.height > 0 }
        if (!sparse) {
            for (i in rects.indices) for (j in i + 1 until rects.size) {
                if (adjacent(rects[i], rects[j])) parents[root(i)] = root(j)
            }
        } else {
            // Restrict pair tests to a horizontal strip. Retain input order for equal-position crops.
            val byLeft = LongArray(rects.size) { (rects[it].left.toLong() shl 32) or it.toLong() }
            byLeft.sort()
            val neighbors = IntArray(rects.size)
            for ((i, box) in rects.withIndex()) {
                val lower = box.left.toLong() - limit - widest
                val upper = box.right.toLong() + limit
                var lo = 0
                var hi = byLeft.size
                while (lo < hi) {
                    val middle = (lo + hi) ushr 1
                    if ((byLeft[middle] shr 32) < lower) lo = middle + 1 else hi = middle
                }
                var count = 0
                while (lo < byLeft.size && (byLeft[lo] shr 32) <= upper) {
                    val j = byLeft[lo++].toInt()
                    if (j > i && adjacent(box, rects[j])) neighbors[count++] = j
                }
                neighbors.sort(0, count)
                for (n in 0 until count) parents[root(i)] = root(neighbors[n])
            }
        }

        val byRoot = arrayOfNulls<MutableList<Int>>(rects.size)
        for (member in rects.indices) {
            val root = root(member)
            val members = byRoot[root] ?: ArrayList<Int>().also { byRoot[root] = it }
            members.add(member)
        }
        val bubbles = ArrayList<Bubble>()
        for (members in byRoot) {
            if (members == null) continue
            var left = Int.MAX_VALUE
            var top = Int.MAX_VALUE
            var right = Int.MIN_VALUE
            var bottom = Int.MIN_VALUE
            for (i in members) {
                val box = rects[i]
                left = minOf(left, box.left)
                top = minOf(top, box.top)
                right = maxOf(right, box.right)
                bottom = maxOf(bottom, box.bottom)
            }
            val crop = IntRect(
                maxOf(0, left - pad), maxOf(0, top - pad),
                minOf(imgW, right + pad), minOf(imgH, bottom + pad),
            )
            val content = IntRect(
                left.coerceIn(0, imgW), top.coerceIn(0, imgH),
                right.coerceIn(0, imgW), bottom.coerceIn(0, imgH),
            )
            bubbles.add(Bubble(crop, content, members))
        }
        bubbles.sortWith { first, second ->
            val byTop = first.rect.top.compareTo(second.rect.top)
            if (byTop != 0) byTop else first.rect.left.compareTo(second.rect.left)
        }
        return bubbles
    }

    private fun bridgesScales(first: IntRect, second: IntRect): Boolean {
        val aw = first.width
        val ah = first.height
        val bw = second.width
        val bh = second.height
        val firstRow = aw >= 2f * ah
        val otherRow = bw >= 2f * bh
        val firstColumn = ah >= 2f * aw
        val otherColumn = bh >= 2f * bw
        return firstRow && !otherRow && bh >= 2.5f * ah ||
            otherRow && !firstRow && ah >= 2.5f * bh ||
            firstColumn && !otherColumn && bw >= 2.5f * aw ||
            otherColumn && !firstColumn && aw >= 2.5f * bw
    }
}
