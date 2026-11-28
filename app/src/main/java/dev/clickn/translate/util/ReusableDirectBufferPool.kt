package dev.clickn.translate.util

import java.io.Closeable
import java.nio.Buffer
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import java.nio.LongBuffer

/** Direct buffers back ONNX tensors. A checked-out buffer belongs exclusively to its lease. */
internal class ReusableDirectBufferPool(
    maxRetainedFloatBuffers: Int = 4,
    maxRetainedLongBuffers: Int = 2,
) {
    private val floats = Available<FloatBuffer>(maxRetainedFloatBuffers)
    private val longs = Available<LongBuffer>(maxRetainedLongBuffers)

    fun acquireFloat(requiredElements: Int): FloatLease {
        val bytes = byteCount(requiredElements, Float.SIZE_BYTES)
        val cached = floats.take(requiredElements)
        val buffer = cached ?: allocate(bytes).asFloatBuffer()
        buffer.clear()
        buffer.limit(requiredElements)
        return FloatLease(this, buffer, cached != null, requiredElements)
    }

    fun acquireLong(requiredElements: Int): LongLease {
        val bytes = byteCount(requiredElements, Long.SIZE_BYTES)
        val cached = longs.take(requiredElements)
        val buffer = cached ?: allocate(bytes).asLongBuffer()
        buffer.clear()
        buffer.limit(requiredElements)
        return LongLease(this, buffer, cached != null, requiredElements)
    }

    fun clear() {
        floats.clear()
        longs.clear()
    }

    private fun byteCount(elements: Int, stride: Int): Int {
        require(elements in 1..Int.MAX_VALUE / stride) { "Invalid direct buffer size: $elements elements of $stride bytes" }
        return elements * stride
    }

    private fun allocate(bytes: Int) = ByteBuffer.allocateDirect(bytes).order(ByteOrder.nativeOrder())

    /** Only free buffers enter the size-ordered list. Native allocations happen outside this lock. */
    private class Available<B : Buffer>(private val limit: Int) {
        init { require(limit >= 0) }
        private val free = ArrayList<B>()

        @Synchronized fun take(size: Int): B? {
            val index = free.indexOfFirst { it.capacity() >= size }
            return if (index < 0) null else free.removeAt(index)
        }

        @Synchronized fun offer(buffer: B) {
            if (free.size >= limit) return
            val index = free.indexOfFirst { it.capacity() > buffer.capacity() }
            free.add(if (index < 0) free.size else index, buffer)
        }

        @Synchronized fun clear() = free.clear()
    }

    internal class FloatLease internal constructor(
        private var owner: ReusableDirectBufferPool?,
        val buffer: FloatBuffer,
        val reused: Boolean,
        val requiredElements: Int,
    ) : Closeable {
        val capacityElements: Int get() = buffer.capacity()

        @Synchronized override fun close() {
            owner?.floats?.offer(buffer)
            owner = null
        }
    }

    internal class LongLease internal constructor(
        private var owner: ReusableDirectBufferPool?,
        val buffer: LongBuffer,
        val reused: Boolean,
        val requiredElements: Int,
    ) : Closeable {
        val capacityElements: Int get() = buffer.capacity()

        @Synchronized override fun close() {
            owner?.longs?.offer(buffer)
            owner = null
        }
    }
}
