package dev.clickn.translate.service

import org.junit.Assert.*
import org.junit.Test
import timber.log.Timber

class CaptureTraceTest {
    @Test fun nativeSamplingWorkStartsOnlyWhenACaptureLoggerIsInstalled() {
        val existing = Timber.forest()
        Timber.uprootAll()
        try {
            var askedForPixels = 0
            captureTrace { askedForPixels++ }
            assertEquals(0, askedForPixels)
            val sink = object: Timber.Tree() {
                override fun log(priority: Int, tag: String?, message: String, t: Throwable?) = Unit
            }
            Timber.plant(sink)
            captureTrace { askedForPixels++ }
            assertEquals(1, askedForPixels)
            Timber.uproot(sink)
            captureTrace { askedForPixels++ }
            assertEquals(1, askedForPixels)
        } finally {
            Timber.uprootAll()
            existing.forEach(Timber::plant)
        }
    }
}
