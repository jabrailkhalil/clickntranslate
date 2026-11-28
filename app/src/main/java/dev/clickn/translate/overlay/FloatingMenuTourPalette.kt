package dev.clickn.translate.overlay

internal data class FloatingMenuTourColors(
    val surface: Int, val text: Int, val secondaryText: Int, val accent: Int, val actionText: Int, val border: Int,
)

internal object FloatingMenuTourPalette {
    private const val INK = 0xFF18181B.toInt()
    private const val PAPER = 0xFFFAFAFA.toInt()
    private const val SILVER = 0xFFD4D4D8.toInt()
    private const val SLATE = 0xFF52525B.toInt()
    private val dark = FloatingMenuTourColors(surface = INK, text = PAPER, secondaryText = 0xFFA1A1AA.toInt(),
        accent = SILVER, actionText = INK, border = SLATE)
    private val light = FloatingMenuTourColors(surface = PAPER, text = INK, secondaryText = SLATE,
        accent = 0xFF3F3F46.toInt(), actionText = -1, border = SILVER)

    fun colors(nightMode: Boolean): FloatingMenuTourColors = if (nightMode) dark else light
}
