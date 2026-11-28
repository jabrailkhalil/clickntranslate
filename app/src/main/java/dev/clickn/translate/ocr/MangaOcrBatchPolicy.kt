package dev.clickn.translate.ocr

import java.nio.FloatBuffer
import java.nio.LongBuffer

internal object MangaOcrBatchPolicy {
    const val DEFAULT_BATCH_SIZE = 4
    val benchmarkCandidates = listOf(1, 2, DEFAULT_BATCH_SIZE)

    fun effectiveBatchSize(requested: Int): Int {
        require(requested in benchmarkCandidates)
        return requested
    }
}

internal object MangaHiddenRowCompactor {
    fun copyRows(
        source: FloatBuffer,
        sourceRowCount: Int,
        elementsPerRow: Int,
        selectedRows: IntArray,
        destination: FloatBuffer,
    ) {
        require(selectedRows.isNotEmpty() && sourceRowCount > 0 && elementsPerRow > 0)
        require(sourceRowCount.toLong() * elementsPerRow <= source.remaining())
        require(selectedRows.size.toLong() * elementsPerRow <= destination.remaining())

        // Batches normally have one to four rows. Larger callers use a bitmap for duplicate checks.
        val visited = if (selectedRows.size > 8) BooleanArray(sourceRowCount) else null
        for (i in selectedRows.indices) {
            val row = selectedRows[i]
            require(row in 0 until sourceRowCount)
            if (visited == null) {
                for (prior in 0 until i) require(selectedRows[prior] != row)
            } else {
                require(!visited[row])
                visited[row] = true
            }
        }

        val view = source.duplicate()
        val origin = source.position()
        var first = 0
        while (first < selectedRows.size) {
            var end = first + 1
            while (end < selectedRows.size && selectedRows[end] == selectedRows[end - 1] + 1) end++
            val from = origin + selectedRows[first] * elementsPerRow
            view.limit(source.limit())
            view.position(from)
            view.limit(from + (end - first) * elementsPerRow)
            destination.put(view)
            first = end
        }
    }
}

internal class MangaGreedyBatchState(
    val rowCount: Int,
    private val maxTokens: Int,
    startTokenId: Int,
    private val endTokenId: Int,
) {
    init {
        require(rowCount > 0 && maxTokens > 0)
    }

    private val tokens = Array(rowCount) { IntArray(maxTokens + 1).apply { this[0] = startTokenId } }
    private val lengths = IntArray(rowCount) { 1 }
    private val remainingRows = IntArray(rowCount) { it }

    var inputLength = 1
        private set
    var activeRowCount = rowCount
        private set
    val isComplete: Boolean get() = activeRowCount == 0

    fun activeRows(): IntArray = remainingRows.copyOf(activeRowCount)

    private fun validateRows(rows: IntArray) {
        require(rows.size == activeRowCount)
        for (i in rows.indices) require(rows[i] == remainingRows[i])
    }

    fun writeInput(buffer: LongBuffer, activeRows: IntArray) {
        validateRows(activeRows)
        for (row in activeRows) {
            val prefix = tokens[row]
            for (i in 0 until inputLength) buffer.put(prefix[i].toLong())
        }
    }

    fun accept(activeRows: IntArray, nextTokenIds: IntArray) {
        check(!isComplete)
        validateRows(activeRows)
        require(nextTokenIds.size == activeRows.size)

        var keep = 0
        for (i in activeRows.indices) {
            val token = nextTokenIds[i]
            if (token == endTokenId) continue
            val row = activeRows[i]
            tokens[row][inputLength] = token
            lengths[row] = inputLength + 1
            if (inputLength < maxTokens) remainingRows[keep++] = row
        }
        activeRowCount = keep
        inputLength++
    }

    fun tokenIds(row: Int): IntArray = tokens[row]
    fun tokenLength(row: Int): Int = lengths[row]
}
