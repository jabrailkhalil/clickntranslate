package dev.clickn.translate.data

data class RuntimeTranslationVisualContext(
    val mimeType: String,
    val base64Data: String,
    val width: Int,
    val height: Int,
    val byteCount: Int,
    val sha256: String,
    val items: List<RuntimeVisualTextItem>,
    val combineIntoSingleOutput: Boolean,
    val promptVersion: Int = CURRENT_PROMPT_VERSION,
) {
    override fun toString() = "VisualContext(${width}×${height}, bytes=$byteCount, items=${items.size}, version=$promptVersion)"

    companion object {
        const val CURRENT_PROMPT_VERSION = 3
    }
}

/** A source label and its coordinates in thousandths of the capture dimensions. */
data class RuntimeVisualTextItem(
    val id: Int,
    val source: String,
    val left: Int,
    val top: Int,
    val right: Int,
    val bottom: Int,
) {
    override fun toString() = "RuntimeVisualTextItem(id=$id, box=[$left,$top,$right,$bottom])"
}
