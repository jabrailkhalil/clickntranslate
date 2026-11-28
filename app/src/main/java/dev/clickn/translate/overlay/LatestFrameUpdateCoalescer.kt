package dev.clickn.translate.overlay

internal data class FrameUpdateStats(val received: Int, val published: Int) {
    val coalesced get() = received - published
}

/** Owned by the overlay's main thread. The same callback drains successive frame updates. */
internal class LatestFrameUpdateCoalescer<T>(
    private val scheduleFrame: (Runnable) -> Unit,
    private val publish: (T) -> Unit,
) {
    private var submissions = 0
    private var deliveries = 0
    private var next: T? = null
    private var scheduled = false

    private val drain = Runnable {
        scheduled = false
        val value = next
        next = null
        if (value != null) {
            deliveries++
            publish(value)
        }
    }

    fun submit(value: T) {
        submissions++
        next = value
        if (!scheduled) {
            scheduled = true
            scheduleFrame(drain)
        }
    }

    fun discardPending() { next = null }
    fun stats() = FrameUpdateStats(submissions, deliveries)
}
