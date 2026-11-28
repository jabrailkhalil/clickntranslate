package dev.clickn.translate.ocr

internal object ArgbChannelMedian {
    /** Pick the upper middle value of each channel, accounting for repeated sample indexes. */
    fun fromIndexedColors(sourceArgb: IntArray, sampleIndices: IntArray): Int {
        require(sampleIndices.isNotEmpty())
        if (sampleIndices.size == 1) return sourceArgb[sampleIndices[0]]
        val median = sampleIndices.size / 2
        var color = 0
        if (sampleIndices.size <= 8) {
            val values = IntArray(sampleIndices.size)
            for (shift in 0..24 step 8) {
                for (i in values.indices) values[i] = (sourceArgb[sampleIndices[i]] ushr shift) and 255
                values.sort()
                color = color or (values[median] shl shift)
            }
            return color
        }

        // Four consecutive 256-bin histograms share a single allocation.
        val bins = IntArray(1024)
        for (index in sampleIndices) {
            val pixel = sourceArgb[index]
            bins[pixel and 255]++
            bins[256 + ((pixel ushr 8) and 255)]++
            bins[512 + ((pixel ushr 16) and 255)]++
            bins[768 + (pixel ushr 24)]++
        }
        for (channel in 0..3) {
            val start = channel * 256
            var remaining = median
            var bin = start
            while (remaining >= bins[bin]) {
                remaining -= bins[bin]
                bin++
            }
            color = color or ((bin - start) shl (channel * 8))
        }
        return color
    }
}
