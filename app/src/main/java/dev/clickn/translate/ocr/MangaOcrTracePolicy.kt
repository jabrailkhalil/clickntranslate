package dev.clickn.translate.ocr

internal enum class MangaOcrTraceStage(val label: String, val requiresBubbleIndex: Boolean) {
    RUN("run", false),
    DETECT("detect", false),
    CLUSTER("cluster", false),
    BUBBLE("bubble", true),
    ENCODER("encoder", true),
    DECODER("decoder", true);

    internal val sectionPrefix = "MangaOCR/" + label
}

internal object MangaOcrTracePolicy {
    fun sectionName(stage: MangaOcrTraceStage, bubbleIndex: Int? = null): String {
        if (!stage.requiresBubbleIndex) return stage.sectionPrefix
        val index = (bubbleIndex ?: 0).coerceAtLeast(0)
        return stage.sectionPrefix + "[" + index + "]"
    }
}
