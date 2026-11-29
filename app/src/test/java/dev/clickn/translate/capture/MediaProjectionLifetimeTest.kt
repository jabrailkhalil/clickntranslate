package dev.clickn.translate.capture

import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference
import org.junit.Assert.*
import org.junit.Test

/** Tests the actual resource-owner relay; does not fake a platform MediaProjection or VD. */
class MediaProjectionLifetimeTest {
    @Test fun systemStopClosesResourcesBeforeNotifyingTheOwnerExactlyOnce() {
        val events = mutableListOf<String>()
        lateinit var lifetime: MediaProjectionLifetime
        lifetime = MediaProjectionLifetime({
            assertTrue(lifetime.isReleased)
            events += "resources"
        }, { events += "owner" })
        assertFalse(lifetime.isReleased)
        lifetime.systemStopped(); lifetime.systemStopped(); lifetime.release()
        assertEquals(listOf("resources", "owner"), events)
    }

    @Test fun normalOwnerReleaseSuppressesAnAlreadyQueuedPlatformStop() {
        var releases = 0; var notifications = 0
        val lifetime = MediaProjectionLifetime({ releases++ }, { notifications++ })
        lifetime.release(); lifetime.systemStopped(); lifetime.release()
        assertEquals(1, releases); assertEquals(0, notifications)
        assertTrue(lifetime.isReleased)
    }

    @Test fun resourceCleanupFailureStillNotifiesTheOwnerAndCannotReopenTheSession() {
        val failure = IllegalStateException("owned cleanup failure")
        var notifications = 0
        val lifetime = MediaProjectionLifetime({ throw failure }, { notifications++ })
        assertSame(failure, assertThrows(IllegalStateException::class.java) { lifetime.systemStopped() })
        assertTrue(lifetime.isReleased); assertEquals(1, notifications)
        lifetime.systemStopped(); lifetime.release()
        assertEquals(1, notifications)
    }

    @Test fun queuedServiceReleaseDuringSystemCallbackCannotDoubleCloseOrNotifyBeforeCleanup() {
        val entered = CountDownLatch(1); val finish = CountDownLatch(1)
        val releases = AtomicInteger(); val notifications = AtomicInteger()
        val callbackFailure = AtomicReference<Throwable>()
        val lifetime = MediaProjectionLifetime({
            releases.incrementAndGet(); entered.countDown()
            assertTrue(finish.await(5, TimeUnit.SECONDS))
        }, { notifications.incrementAndGet() })
        val callback = Thread {
            try { lifetime.systemStopped() }
            catch (failure: Throwable) { callbackFailure.set(failure) }
        }
        callback.start()
        try {
            assertTrue(entered.await(5, TimeUnit.SECONDS))
            lifetime.release(); lifetime.systemStopped()
            assertTrue(lifetime.isReleased)
            assertEquals(1, releases.get()); assertEquals(0, notifications.get())
        } finally {
            finish.countDown(); callback.join(5_000)
        }
        assertFalse(callback.isAlive)
        assertNull("Callback failed", callbackFailure.get())
        assertEquals(1, releases.get()); assertEquals(1, notifications.get())
    }
    @Test fun failedNewSurfaceRetiresOnlyCandidateAndRestoresWorkingReader() {
        val calls = mutableListOf<String>()
        val ok = rebindProjectionReader("old", "new", attach = {
            calls += "attach $it"
            if (it == "new") throw IllegalStateException()
        }, dispose = { calls += "close $it" }, onLostSurface = { calls += "stop" }) { calls += "publish $it" }
        org.junit.Assert.assertFalse(ok)
        org.junit.Assert.assertEquals(listOf("attach new", "attach old", "close new"), calls)
    }

    @Test fun rejectedRestoreStopsTheProjectionWhileSuccessPublishesBeforeClosing() {
        val events = mutableListOf<String>()
        val failed = rebindProjectionReader(1, 2, attach = { throw IllegalStateException() },
            dispose = { events += "close$it" }, onLostSurface = { events += "stop" }) { events += "publish$it" }
        org.junit.Assert.assertFalse(failed)
        org.junit.Assert.assertEquals(listOf("stop", "close2"), events)
        events.clear()
        val success = rebindProjectionReader(1, 2, attach = { events += "attach$it" },
            dispose = { events += "close$it" }, onLostSurface = { events += "stop" }) { events += "publish$it" }
        org.junit.Assert.assertTrue(success)
        org.junit.Assert.assertEquals(listOf("attach2", "publish2", "close1"), events)
    }
}
