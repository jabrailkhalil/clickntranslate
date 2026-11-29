package dev.clickn.translate.service

import dev.clickn.translate.ocr.OrientationResult
import dev.clickn.translate.ocr.TextOrientation
import org.junit.Assert.*
import org.junit.Test

class CapturePageOrientationTest {
    private fun result(orientation: TextOrientation, stage: String) = OrientationResult(orientation, 0.65f, 180, stage)

    @Test fun concretePostLayoutWinsAndItsRotationEvidenceIsPreserved() {
        for (direction in TextOrientation.entries.filter { it != TextOrientation.UNKNOWN }) {
            val post = result(direction, "text-line")
            assertSame(post, chooseCaptureOrientation(post, result(TextOrientation.STACKED, "boxes"),
                result(TextOrientation.HORIZONTAL_LTR, "document")))
        }
    }

    @Test fun ambiguousPostLayoutUsesTheBoxSignalThenTheKnownPreliminaryLayout() {
        val post = result(TextOrientation.UNKNOWN, "post")
        val boxes = result(TextOrientation.VERTICAL_RTL, "boxes")
        val prior = result(TextOrientation.HORIZONTAL_RTL, "document")
        assertSame(boxes, chooseCaptureOrientation(post, boxes, prior))
        assertSame(prior, chooseCaptureOrientation(post, null, prior))
        assertSame(post, chooseCaptureOrientation(post, null, null))
        assertSame(post, chooseCaptureOrientation(post, null, result(TextOrientation.UNKNOWN, "unclassified")))
    }
}
