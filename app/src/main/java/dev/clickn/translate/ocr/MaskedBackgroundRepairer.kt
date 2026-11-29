package dev.clickn.translate.ocr

import kotlin.math.abs
import kotlin.math.roundToInt
import kotlin.math.sqrt

internal object MaskedBackgroundRepairer {
    enum class Reason { REPAIRED, INSUFFICIENT_BOUNDARY_SAMPLES, BACKGROUND_TOO_COMPLEX, BACKGROUND_NOT_FLAT }
    enum class Mode { NONE, DOMINANT_FILL, DIRECTIONAL_INTERPOLATION, SPATIAL_INTERPOLATION }

    data class ComponentDecision(
        val componentIndex: Int, val accepted: Boolean, val reason: Reason, val mode: Mode,
        val erasePixels: Int, val boundarySamples: Int, val dominantInlierFraction: Float, val colorSpread: Float,
        val referenceColor: Int? = null, val foregroundColor: Int? = null, val boundaryLuminanceMin: Int = 0,
        val boundaryLuminanceMax: Int = 0, val outputLuminanceMin: Int = 0, val outputLuminanceMax: Int = 0,
    )
    data class Result(val pixels: IntArray, val repairedMask: BooleanArray, val decisions: List<ComponentDecision>) {
        val acceptedComponentCount get() = decisions.count(ComponentDecision::accepted)
        val rejectedComponentCount get() = decisions.size - acceptedComponentCount
        val repairedPixelCount get() = repairedMask.count { it }
        val dominantFillComponentCount get() = decisions.count { it.mode == Mode.DOMINANT_FILL }
    }

    private class Labels(width: Int, height: Int, mask: BooleanArray) {
        val group = IntArray(mask.size) { -1 }
        val members = ArrayList<IntArray>()

        init {
            val queue = IntArray(mask.size)
            for (start in mask.indices) {
                if (!mask[start] || group[start] >= 0) continue
                val id = members.size
                group[start] = id
                queue[0] = start
                var used = 1
                var next = 0
                while (next < used) {
                    val pos = queue[next++]
                    val x = pos % width
                    val y = pos / width
                    for (row in maxOf(y - 1, 0)..minOf(y + 1, height - 1)) {
                        val left = row * width + maxOf(x - 1, 0)
                        val right = row * width + minOf(x + 1, width - 1)
                        for (i in left..right) if (mask[i] && group[i] < 0) {
                            group[i] = id
                            queue[used++] = i
                        }
                    }
                }
                members.add(queue.copyOf(used))
            }
        }
    }

    private fun channel(color: Int, shift: Int) = color ushr shift and 255
    private fun difference(a: Int, b: Int): Int {
        val red = channel(a, 16) - channel(b, 16)
        val green = channel(a, 8) - channel(b, 8)
        val blue = channel(a, 0) - channel(b, 0)
        return red * red + green * green + blue * blue
    }
    private fun luminance(argb: Int) = (299 * channel(argb, 16) + 587 * channel(argb, 8) + 114 * channel(argb, 0)) / 1000
    private inline fun compose(read: (Int) -> Int) = (read(24) shl 24) or (read(16) shl 16) or (read(8) shl 8) or read(0)

    private data class Model(val color: Int, val support: Float, val spread: Float)
    private class Samples(val values: IntArray, val source: IntArray) {
        private val bins = IntArray(4096)
        init {
            for (i in values) {
                val c = source[i]
                val bin = (c ushr 12 and 0xf00) or (c ushr 8 and 0xf0) or (c ushr 4 and 15)
                bins[bin]++
            }
        }
        private fun center(bin: Int): Int = 0xff080808.toInt() or
            ((bin and 0xf00) shl 12) or ((bin and 0xf0) shl 8) or ((bin and 15) shl 4)

        fun model(contrastWith: Int? = null): Model {
            var best = 0
            var score = -1L
            for (bin in bins.indices) {
                val n = bins[bin]
                if (n == 0) continue
                val weight = n.toLong() * (contrastWith?.let { difference(center(bin), it) } ?: 1)
                if (weight > score || (weight == score && n > bins[best])) {
                    best = bin
                    score = weight
                }
            }
            val cluster = IntArray(values.size)
            val middle = center(best)
            var n = 0
            for (i in values) if (difference(source[i], middle) <= 48 * 48) cluster[n++] = i
            val color = if (n == 0) middle else ArgbChannelMedian.fromIndexedColors(source, cluster.copyOf(n))
            var inliers = 0
            var deviation = 0.0
            for (i in values) {
                val squared = difference(color, source[i])
                if (squared <= 48 * 48) {
                    deviation += sqrt(squared.toDouble())
                    inliers++
                }
            }
            return Model(color, inliers.toFloat() / values.size,
                if (inliers == 0) Float.POSITIVE_INFINITY else deviation.toFloat() / inliers)
        }
    }

    private val annulus = buildList {
        for (dy in -7..7) for (dx in -7..7) if (dx * dx + dy * dy in 4..49) add(dx to dy)
    }
    private val rays = arrayOf(-1 to 0, 1 to 0, 0 to -1, 0 to 1, -1 to -1, 1 to -1, -1 to 1, 1 to 1)

    private class Image(val width: Int, val height: Int, val source: IntArray, val erase: BooleanArray,
        val allowed: BooleanArray) {
        private val marks = IntArray(erase.size) { -1 }
        private val sampleBuffer = IntArray(minOf(8192, erase.size))
        fun samples(id: Int, part: IntArray): IntArray {
            var used = 0
            for (at in part) {
                val x = at % width
                val y = at / width
                if (x > 0 && x + 1 < width && y > 0 && y + 1 < height &&
                    erase[at - 1] && erase[at + 1] && erase[at - width] && erase[at + width]) continue
                for ((dx, dy) in annulus) {
                    val xx = x + dx
                    val yy = y + dy
                    if (xx !in 0 until width || yy !in 0 until height) continue
                    val p = yy * width + xx
                    if (marks[p] == id || erase[p] || !allowed[p]) continue
                    marks[p] = id
                    sampleBuffer[used++] = p
                    if (used == sampleBuffer.size) return sampleBuffer.copyOf()
                }
            }
            return sampleBuffer.copyOf(used)
        }

        fun choose(id: Int, part: IntArray, directional: Boolean, complex: Boolean, ink: BooleanArray?): ComponentDecision {
            val nearby = samples(id, part)
            fun reject(reason: Reason, model: Model? = null) = ComponentDecision(id, false, reason, Mode.NONE,
                part.size, nearby.size, model?.support ?: 0f, model?.spread ?: 0f)
            val needed = (1.5 * sqrt(part.size.toDouble())).roundToInt().coerceIn(16, 96)
            if (nearby.size < needed) return reject(Reason.INSUFFICIENT_BOUNDARY_SAMPLES)
            val palette = Samples(nearby, source)
            var model = palette.model()
            val textured = model.support < .62f || model.spread > 26f
            if (textured && !complex) return reject(Reason.BACKGROUND_TOO_COMPLEX, model)
            val inkPixels = ink?.let { mask -> part.filter { mask[it] }.toIntArray() }
            val foreground = inkPixels?.takeIf { it.isNotEmpty() }?.let { Samples(it, source).model().color }
            if (textured && foreground != null) model = palette.model(foreground)
            if (model.spread > 9f && !directional) return reject(Reason.BACKGROUND_NOT_FLAT, model)
            val mode = when {
                textured -> Mode.SPATIAL_INTERPOLATION
                model.spread > 9f -> Mode.DIRECTIONAL_INTERPOLATION
                else -> Mode.DOMINANT_FILL
            }
            var reference = model.color
            if (textured) {
                val median = ArgbChannelMedian.fromIndexedColors(source, nearby)
                if (foreground == null || difference(median, foreground) >= 48 * 48 ||
                    difference(model.color, foreground) < 48 * 48) reference = median
            }
            return ComponentDecision(id, true, Reason.REPAIRED, mode, part.size, nearby.size, model.support, model.spread,
                reference, foreground, nearby.minOf { luminance(source[it]) }, nearby.maxOf { luminance(source[it]) })
        }

        fun directional(at: Int, reference: Int): Int {
            val x = at % width
            val y = at / width
            var weight = 0.0
            val sums = DoubleArray(4)
            for ((dx,dy) in rays) {
                for (d in 1..28) {
                    val xx = x + dx * d
                    val yy = y + dy * d
                    if (xx !in 0 until width || yy !in 0 until height) break
                    val p = yy * width + xx
                    if (erase[p] || !allowed[p] || difference(source[p], reference) > 64 * 64) continue
                    val w = 1.0 / (d * d)
                    for (c in sums.indices) sums[c] += channel(source[p], c * 8) * w
                    weight += w
                    break
                }
            }
            return if (weight == 0.0) reference else compose { shift -> (sums[shift / 8] / weight).roundToInt() }
        }
    }

    /** Sorted clean samples on each scan line. Both coordinate indexes are built only when a
     * component actually needs texture interpolation; all samples refer to the original image. */
    private class SpatialIndex(private val image: Image) {
        val rows: Array<IntArray>
        val columns: Array<IntArray>
        init {
            val xCounts = IntArray(image.width)
            val yCounts = IntArray(image.height)
            for (p in image.erase.indices) if (!image.erase[p] && image.allowed[p]) {
                xCounts[p % image.width]++
                yCounts[p / image.width]++
            }
            rows = Array(yCounts.size) { IntArray(yCounts[it]) }
            columns = Array(xCounts.size) { IntArray(xCounts[it]) }
            xCounts.fill(0)
            yCounts.fill(0)
            for (p in image.erase.indices) if (!image.erase[p] && image.allowed[p]) {
                val x = p % image.width
                val y = p / image.width
                columns[x][xCounts[x]++] = p
                rows[y][yCounts[y]++] = p
            }
        }

        private data class Axis(val color: Int, val mismatch: Int, val distance: Int, val single: Boolean)

        private fun along(samples: IntArray, at: Int, stride: Int, ink: Int?): Axis? {
            val found = samples.binarySearch(at)
            val split = if (found < 0) -1 - found else found
            var previous = split - 1
            var next = split
            val source = image.source
            if (ink != null) {
                while (previous >= 0 && difference(source[samples[previous]], ink) <= 40 * 40) previous--
                while (next < samples.size && difference(source[samples[next]], ink) <= 40 * 40) next++
            }
            val a = samples.getOrNull(previous)
            val b = samples.getOrNull(next)
            if (a == null || b == null) {
                val only = a ?: b ?: return null
                return Axis(source[only], Int.MAX_VALUE, abs(only - at) / stride, true)
            }
            val d1 = (at - a) / stride
            val d2 = (b - at) / stride
            val span = d1 + d2
            val blend = compose { shift ->
                ((channel(source[a], shift).toLong() * d2 + channel(source[b], shift).toLong() * d1) / span).toInt()
            }
            return Axis(blend, difference(source[a], source[b]), span, false)
        }

        fun sample(at: Int, reference: Int, foreground: Int?): Int {
            val ink = foreground?.takeIf { difference(it, reference) >= 48 * 48 }
            val row = along(rows[at / image.width], at, 1, ink)
            val column = along(columns[at % image.width], at, image.width, ink)
            if (row == null) return column?.color ?: reference
            if (column == null) return row.color
            val chooseRow = when {
                row.single != column.single -> !row.single
                row.mismatch != column.mismatch -> row.mismatch < column.mismatch
                else -> row.distance <= column.distance
            }
            return if (chooseRow) row.color else column.color
        }
    }

    fun repair(width: Int, height: Int, sourceArgb: IntArray, eraseMask: BooleanArray,
        allowedSampleMask: BooleanArray, flatCompletionMask: BooleanArray = eraseMask,
        allowDirectionalInterpolation: Boolean = false, allowComplexBackgroundInterpolation: Boolean = false,
        foregroundReferenceMask: BooleanArray? = null): Result {
        val size = sourceArgb.size
        require(width > 0 && height > 0 && width.toLong() * height == size.toLong())
        require(eraseMask.size == size && allowedSampleMask.size == size && flatCompletionMask.size == size)
        require(foregroundReferenceMask == null || foregroundReferenceMask.size == size)
        val output = sourceArgb.copyOf()
        val changed = BooleanArray(size)
        if (!eraseMask.any { it }) return Result(output, changed, emptyList())
        val image = Image(width, height, sourceArgb, eraseMask, allowedSampleMask)
        val core = Labels(width, height, eraseMask)
        val expanded = if (eraseMask === flatCompletionMask) core else Labels(width, height, flatCompletionMask)
        val decisions = core.members.mapIndexed { index, pixels ->
            image.choose(index, pixels, allowDirectionalInterpolation, allowComplexBackgroundInterpolation, foregroundReferenceMask)
        }.toMutableList()

        // An expansion touching two erase groups is safe only if every owner has a flat fill.
        // Choose the first such owner deterministically, and paint each expansion exactly once.
        val owner = IntArray(expanded.members.size) { -1 }
        for ((id, group) in core.members.withIndex()) {
            for (index in group) {
                val label = expanded.group[index]
                if (label < 0) continue
                if (decisions[id].mode != Mode.DOMINANT_FILL) owner[label] = -2
                else if (owner[label] == -1) owner[label] = id
            }
        }
        fun write(index: Int, value: Int) {
            output[index] = value
            changed[index] = true
        }
        for ((label, id) in owner.withIndex()) {
            if (id < 0) continue
            val color = requireNotNull(decisions[id].referenceColor)
            for (index in expanded.members[label]) if (allowedSampleMask[index]) write(index, color)
        }
        var spatial: SpatialIndex? = null
        for ((id, group) in core.members.withIndex()) {
            val decision = decisions[id]
            val color = decision.referenceColor ?: continue
            if (decision.mode == Mode.SPATIAL_INTERPOLATION && spatial == null) spatial = SpatialIndex(image)
            var minimum = 255
            var maximum = -1
            for (index in group) {
                when (decision.mode) {
                    Mode.DOMINANT_FILL -> {
                        val label = expanded.group[index]
                        if (label < 0 || owner[label] < 0) write(index, color)
                    }
                    Mode.SPATIAL_INTERPOLATION -> write(index, requireNotNull(spatial).sample(index, color, decision.foregroundColor))
                    Mode.DIRECTIONAL_INTERPOLATION -> write(index, image.directional(index, color))
                    Mode.NONE -> Unit
                }
                if (changed[index]) {
                    val light = luminance(output[index])
                    minimum = minOf(minimum, light)
                    maximum = maxOf(maximum, light)
                }
            }
            if (maximum >= 0) decisions[id] = decision.copy(outputLuminanceMin = minimum, outputLuminanceMax = maximum)
        }
        return Result(output, changed, decisions)
    }
}
