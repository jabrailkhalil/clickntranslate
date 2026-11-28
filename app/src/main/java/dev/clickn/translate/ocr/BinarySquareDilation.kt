package dev.clickn.translate.ocr

/** A pixel is in the dilation if its clipped square contains at least one source pixel. */
internal object BinarySquareDilation {
    fun dilate(input: BooleanArray, width: Int, height: Int, radius: Int): BooleanArray {
        require(width > 0 && height > 0 && width.toLong() * height == input.size.toLong())
        require(radius >= 0)
        if (radius == 0) return input.copyOf()

        val dx = minOf(radius, width - 1)
        val dy = minOf(radius, height - 1)
        val columns = IntArray(width)
        fun addRow(y: Int, delta: Int) {
            val first = y * width
            for (x in 0 until width) {
                if (input[first + x]) columns[x] += delta
            }
        }

        for (y in 0..dy) addRow(y, 1)
        val output = BooleanArray(input.size)
        for (y in 0 until height) {
            val first = y * width
            var population = 0
            for (x in 0..dx) population += columns[x]
            for (x in 0 until width) {
                output[first + x] = population != 0
                if (x >= dx) population -= columns[x - dx]
                if (x < width - dx - 1) population += columns[x + dx + 1]
            }
            if (y >= dy) addRow(y - dy, -1)
            if (y < height - dy - 1) addRow(y + dy + 1, 1)
        }
        return output
    }
}
