package dev.clickn.translate.translate

import dev.clickn.translate.llm.LlamaMultiSequence
import org.junit.Assert.*
import org.junit.Test

class NativeModelOutputMarkerTest {
    @Test fun truncationIsRejectedEvenWhenRetryJoinsTheMarkerDirectlyToTheAnswer() {
        val markers = mapOf(LlamaMultiSequence.TOKEN_LIMIT_SENTINEL to "NATIVE_TOKEN_LIMIT",
            LlamaMultiSequence.LINE_LIMIT_SENTINEL to "NATIVE_LINE_LIMIT")
        for ((marker, reason) in markers) {
            for (delimiter in listOf("", "\n", "\r\n")) {
                assertEquals(reason, nativeTruncationMarker("生成", "translated$delimiter$marker"))
            }
            assertNull(nativeTruncationMarker("The marker is $marker", "El marcador es $marker"))
            assertEquals(reason, nativeTruncationMarker("The marker is $marker", "El marcador es $marker\n$marker"))
        }
        assertNull(nativeTruncationMarker("生成", "translated"))
        assertNull(nativeTruncationMarker("生成", "<|clicktranslate_example|>"))
    }
}
