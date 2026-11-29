package dev.clickn.translate.service

import dev.clickn.translate.capture.LoopFramePostOcrDecision
import org.junit.Assert.*
import org.junit.Test

class CapturePageCommitTest {
    @Test fun bothImageTranslationAndPlainOcrShareWaitDuplicateAndCommitSemantics() {
        for (decision in LoopFramePostOcrDecision.entries) for (duplicate in listOf(false, true)) {
            var stored = 0
            val render = commitStableCapture(decision, duplicate) { stored++ }
            assertEquals(if (decision == LoopFramePostOcrDecision.WAIT_FOR_STABLE_TEXT) 0 else 1, stored)
            assertEquals(!duplicate && decision == LoopFramePostOcrDecision.TRANSLATE, render)
        }
    }
}
