package dev.clickn.translate.data

import java.util.Locale

object OverlayFontPolicy {
    const val MAX_FONT_BYTES = 50L * 1024 * 1024
    const val FONT_DIR_NAME = "overlay_fonts"
    val OPEN_DOCUMENT_MIME_TYPES: Array<String>
        get() = arrayOf("font/ttf", "application/x-font-ttf", "application/octet-stream")

    fun sanitizeDisplayName(rawName: String?): String {
        val text = rawName.orEmpty()
        val start = maxOf(text.lastIndexOf('/'), text.lastIndexOf('\\')) + 1
        return text.substring(start).filter { it >= ' ' }.trim().take(120).ifEmpty { "font.ttf" }
    }

    fun validateCandidate(displayName: String?, byteCount: Long): OverlayFontImportError? = when {
        !sanitizeDisplayName(displayName).endsWith(".ttf", ignoreCase = true) -> OverlayFontImportError.UNSUPPORTED_EXTENSION
        byteCount < 1 -> OverlayFontImportError.EMPTY_FILE
        byteCount > MAX_FONT_BYTES -> OverlayFontImportError.TOO_LARGE
        else -> null
    }

    private fun isDigest(text: String) =
        text.length == 64 && text.all { it in '0'..'9' || it in 'a'..'f' || it in 'A'..'F' }

    fun storedFileNameForSha256(sha256Hex: String): String {
        require(isDigest(sha256Hex)) { "Expected a SHA-256 digest" }
        return sha256Hex.lowercase(Locale.ROOT) + ".ttf"
    }

    fun normalizeStoredFileName(fileName: String): String? {
        val leaf = sanitizeDisplayName(fileName)
        if (leaf.length != 68 || !leaf.endsWith(".ttf", ignoreCase = true)) return null
        return leaf.lowercase(Locale.ROOT).takeIf { isDigest(it.dropLast(4)) }
    }

    private fun index(fonts: List<OverlayFontEntry>): LinkedHashMap<String, OverlayFontEntry> {
        val ordered = LinkedHashMap<String, OverlayFontEntry>()
        for (entry in fonts) {
            val key = normalizeStoredFileName(entry.fileName) ?: continue
            if (key !in ordered) ordered[key] = OverlayFontEntry(key, sanitizeDisplayName(entry.displayName))
        }
        return ordered
    }

    fun normalizeImportedFonts(fonts: List<OverlayFontEntry>): List<OverlayFontEntry> = index(fonts).values.toList()

    fun upsertImportedFont(fonts: List<OverlayFontEntry>, fileName: String, displayName: String): List<OverlayFontEntry> {
        val records = index(fonts)
        val key = normalizeStoredFileName(fileName)
        if (key != null) records[key] = OverlayFontEntry(key, sanitizeDisplayName(displayName))
        return records.values.toList()
    }

    fun removeImportedFont(fonts: List<OverlayFontEntry>, fileName: String): List<OverlayFontEntry> {
        val records = index(fonts)
        normalizeStoredFileName(fileName)?.let(records::remove)
        return records.values.toList()
    }
}

enum class OverlayFontImportError { UNSUPPORTED_EXTENSION, EMPTY_FILE, TOO_LARGE, UNREADABLE, INVALID_FONT, COPY_FAILED }

sealed class OverlayFontImportResult {
    data class Success(val fileName: String, val displayName: String) : OverlayFontImportResult()
    data class Failure(val error: OverlayFontImportError) : OverlayFontImportResult()
}
