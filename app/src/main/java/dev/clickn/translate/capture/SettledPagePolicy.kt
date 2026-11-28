package dev.clickn.translate.capture

/** An observation can start work once. Each retry receives its own ticket. */
internal class SettledPagePolicy {
    data class Decision(val revision: Long, val invalidatePrevious: Boolean, val replaceAnchor: Boolean, val ready: Boolean)
    data class AttemptTicket(val revision: Long, val attemptId: Long)

    private class Page(var stableFrom: Long?) {
        var ready = false
        var submitted: AttemptTicket? = null
        var failures = 0
        var nextTry = Long.MIN_VALUE
    }

    private var page: Page? = null
    private var revision = 0L
    private var sequence = 0L
    private var lastTime: Long? = null

    @Synchronized
    fun observe(sameAsAnchor: Boolean, contextUnchanged: Boolean, nowMs: Long, stableDurationMs: Long): Decision {
        val current = page
        val previousTime = lastTime
        lastTime = nowMs
        if (current == null || !contextUnchanged || !sameAsAnchor || (previousTime != null && previousTime > nowMs)) {
            page = Page(nowMs)
            revision++
            return Decision(revision, invalidatePrevious = current != null, replaceAnchor = true, ready = false)
        }
        val start = current.stableFrom ?: nowMs.also { current.stableFrom = it }
        current.ready = current.submitted == null && nowMs >= current.nextTry &&
            nowMs - start >= stableDurationMs.coerceAtLeast(1)
        return Decision(revision, invalidatePrevious = false, replaceAnchor = false, ready = current.ready)
    }

    fun claim(expectedRevision: Long): Boolean = claimAttempt(expectedRevision) != null

    @Synchronized
    fun claimAttempt(expectedRevision: Long): AttemptTicket? {
        val current = page ?: return null
        if (revision != expectedRevision || !current.ready || current.submitted != null) return null
        return AttemptTicket(revision, ++sequence).also {
            current.submitted = it
            current.ready = false
        }
    }

    @Synchronized
    fun retryAfterFailure(ticket: AttemptTicket, nowMs: Long): Boolean {
        val current = page ?: return false
        if (current.submitted != ticket || lastTime?.let { nowMs < it } == true) return false
        current.submitted = null
        current.ready = false
        val delay = minOf(30_000L, 1_000L shl current.failures.coerceAtMost(5))
        current.failures = minOf(current.failures + 1, 5)
        current.nextTry = if (nowMs > Long.MAX_VALUE - delay) Long.MAX_VALUE else nowMs + delay
        lastTime = nowMs
        return true
    }

    @Synchronized
    fun accepts(expectedRevision: Long): Boolean = page != null && expectedRevision == revision

    @Synchronized
    fun pauseObservation(nowMs: Long) {
        page?.let {
            it.stableFrom = null
            it.ready = false
        }
        lastTime = nowMs
    }

    @Synchronized
    fun reset() {
        revision++
        page = null
        lastTime = null
    }
}
