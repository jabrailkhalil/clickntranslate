package dev.clickn.translate.service

import kotlinx.coroutines.CancellationException
import org.junit.Assert.*
import org.junit.Test

class CaptureImageOwnershipTest {
    @Test fun fullCropAndNoOpPreprocessKeepBorrowedPixelsUsable() {
        val original = Any()
        val read = useCaptureDerivative(original, { it }, { fail("Caller image recycled") }) { crop ->
            useCaptureDerivative(crop, { it }, { fail("Crop alias recycled") }) { assertSame(original, it); 42 }
        }
        assertEquals(42, read)
    }

    @Test fun aSecondStageFailureReleasesBothPrivateImagesInReverseOrder() {
        val original = Any()
        val region = Any()
        val processed = Any()
        for (failure in listOf(IllegalStateException("OCR"), CancellationException("cancelled"))) {
            val released = mutableListOf<Any>()
            try {
                useCaptureDerivative(original, { region }, released::add) { crop ->
                    useCaptureDerivative(crop, { processed }, released::add) { throw failure }
                }
            } catch (error: Exception) { assertSame(failure, error) }
            assertEquals(listOf(processed, region), released)
        }
    }

    @Test fun failingSecondTransformReleasesItsParentButNeverTheSource() {
        val original = Any()
        val crop = Any()
        val released = mutableListOf<Any>()
        val failure = IllegalArgumentException("bad transform")
        try {
            useCaptureDerivative(original, { crop }, released::add) { region ->
                useCaptureDerivative(region, { throw failure }, released::add) { fail() }
            }
        } catch (error: IllegalArgumentException) { assertSame(failure, error) }
        assertEquals(listOf(crop), released)
    }
}
