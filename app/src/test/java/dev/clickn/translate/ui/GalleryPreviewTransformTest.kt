package dev.clickn.translate.ui

import androidx.compose.ui.geometry.Offset
import org.junit.Assert.*
import org.junit.Test

class GalleryPreviewTransformTest {
    @Test fun resizingTheViewportFitsPanningBoundsAgain() {
        val limits = galleryPreviewPanLimit(1200f,400f,800f,800f,2f)
        assertEquals(Offset(0f,200f),limits)
        assertEquals(Offset(0f,-200f),galleryClampedPan(Offset(200f,-500f),limits))
        assertEquals(Offset.Zero,galleryClampedPan(Offset(100f,80f),galleryPreviewPanLimit(400f,400f,200f,300f,1f)))
    }
    @Test fun transientInvalidEventsNeverPoisonSubsequentGestures() {
        assertEquals(2f,galleryPreviewScale(2f, Float.NaN),.001f)
        assertEquals(1f,galleryPreviewScale(Float.NaN, 1f),.001f)
        assertEquals(Offset.Zero,galleryPreviewPanLimit(100f,Float.POSITIVE_INFINITY,10f,4f,2f))
        assertEquals(Offset(0f,15f),galleryClampedPan(Offset(Float.NaN,15f), Offset(80f,20f)))
    }
}
