package dev.clickn.translate.gallery

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.DashPathEffect
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.Typeface
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.BorderStyle
import dev.clickn.translate.data.OverlayFontManager
import dev.clickn.translate.data.OverlayPlacement
import dev.clickn.translate.data.OverlayTextAlignment
import dev.clickn.translate.data.OverlayTextStyle
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.effectiveOverlayRenderSettings
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.ocr.TextOrientation
import dev.clickn.translate.overlay.ADAPTIVE_MIN_TEXT_SIZE_SP
import dev.clickn.translate.overlay.AdaptiveOverlayStyle
import dev.clickn.translate.overlay.AdaptiveOverlayStyleAnalyzer
import dev.clickn.translate.overlay.VerticalTextDrawer
import dev.clickn.translate.overlay.horizontalRtlDisplayText
import dev.clickn.translate.overlay.normalizeVerticalOverlayText
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.min
import kotlin.math.roundToInt

@Singleton
class GalleryTranslatedImageRenderer @Inject constructor(
    @ApplicationContext private val context: Context,
    private val overlayFontManager: OverlayFontManager,
) {
    private data class Block(val input: GalleryTranslationSegment, val text: String, val original: Rect,
                             val erase: List<Rect>, val orientation: TextOrientation, val output: Rect)

    fun render(source: Bitmap, processedWidth: Int, processedHeight: Int,
               segments: List<GalleryTranslationSegment>, settings: Settings): Bitmap {
        require(!source.isRecycled && source.width > 0 && source.height > 0)
        val mode = galleryExportRenderMode(settings)
        require(mode != GalleryExportRenderMode.UNSUPPORTED_FLOATING) { "Floating-window tasks do not support translated-image export." }
        val w = processedWidth.takeIf { it > 0 } ?: source.width
        val h = processedHeight.takeIf { it > 0 } ?: source.height
        val sx = source.width.toFloat() / w
        val sy = source.height.toFloat() / h
        fun scale(rect: GalleryRect) = scaledGalleryRect(rect, w, h, source.width, source.height)
        val blocks = segments.mapNotNull { segment ->
            val text = normalizeGalleryExportText(segment.translatedText)
            if (text.isEmpty()) return@mapNotNull null
            val original = scale(segment.boundingBox)?.toAndroidRect() ?: return@mapNotNull null
            val erase = segment.sourceBoxes.ifEmpty { listOf(segment.boundingBox) }.mapNotNull { box ->
                scale(box)?.let { expandedGalleryEraseRect(it, source.width, source.height).toAndroidRect() }
            }.ifEmpty { listOf(original) }
            Block(segment, text, original, erase, galleryExportOrientation(settings, segment.layoutOrientation), Rect(original))
        }
        val options = settings.effectiveOverlayRenderSettings()
        for (block in blocks) place(block, blocks, options, sx, sy, source.width, source.height)
        val result = requireNotNull(source.copy(Bitmap.Config.ARGB_8888, true)) { "Unable to create translated image." }
        if (blocks.isEmpty()) return result
        try {
            val metrics = context.resources.displayMetrics
            val scale = min(sx, sy)
            @Suppress("DEPRECATION")
            val sp = (metrics.scaledDensity * scale).coerceAtLeast(0.1f)
            val dp = metrics.density.coerceAtLeast(0.1f)
            val adaptive = if (mode == GalleryExportRenderMode.ADAPTIVE_BLOCKS) {
                val samples = blocks.map { block -> TextBlock(block.input.sourceText, block.original,
                    block.input.confidence, block.input.recognizedLanguage, sourceBoxes = block.erase) }
                AdaptiveOverlayStyleAnalyzer.analyze(source, samples, sp)
            } else emptyList()
            val palette = galleryExportPalette(settings, dp, scale)
            val canvas = Canvas(result)
            val surface = Surface(canvas, palette, dp * scale)
            for ((index, block) in blocks.withIndex()) surface.draw(block, adaptive.getOrNull(index))
            val lettering = Lettering(canvas, options.overlayTextStyle.normalized(), overlayFontManager.typefaceFor(settings), dp * scale)
            for ((index, block) in blocks.withIndex()) {
                val adaptiveStyle = adaptive.getOrNull(index)
                val color = adaptiveStyle?.foregroundColor ?: palette.foregroundColor
                val maxSp = adaptiveStyle?.maxTextSizeSp ?: options.overlayTextSizeSp.toFloat()
                val high = (maxSp * sp).roundToInt().coerceAtLeast(1)
                val low = (ADAPTIVE_MIN_TEXT_SIZE_SP * sp).roundToInt().coerceIn(1, high)
                lettering.write(block, color, low, high, options.overlayAllowWrap)
            }
            return result
        } catch (failure: Throwable) {
            result.recycle()
            throw failure
        }
    }

    private fun place(block: Block, page: List<Block>, options: Settings, sx: Float, sy: Float, width: Int, height: Int) {
        val target = block.output
        val source = block.original
        val side = galleryExportPlacement(options.overlayPlacement, block.orientation)
        val dy = when (side) {
            OverlayPlacement.ABOVE -> -source.height()
            OverlayPlacement.BELOW -> source.height()
            OverlayPlacement.OVERLAP -> 0
        }
        target.offset((options.overlayOffsetX * sx).roundToInt(), dy + (options.overlayOffsetY * sy).roundToInt())
        if (side != OverlayPlacement.OVERLAP && options.overlayAvoidCollision) {
            val gap = (4 * min(sx, sy)).roundToInt().coerceAtLeast(1)
            var boundary = if (side == OverlayPlacement.BELOW) target.bottom else target.top
            for (other in page) {
                val obstacle = other.original
                if (obstacle == source || obstacle.right <= target.left || target.right <= obstacle.left) continue
                if (side == OverlayPlacement.BELOW && obstacle.top >= source.bottom) boundary = minOf(boundary, obstacle.top)
                if (side == OverlayPlacement.ABOVE && obstacle.bottom <= source.top) boundary = maxOf(boundary, obstacle.bottom)
            }
            if (side == OverlayPlacement.BELOW && boundary < target.bottom) target.bottom = maxOf(target.top + 1, boundary - gap)
            if (side == OverlayPlacement.ABOVE && boundary > target.top) target.top = minOf(target.bottom - 1, boundary + gap)
        }
        val boxWidth = target.width().coerceIn(1, width)
        val boxHeight = target.height().coerceIn(1, height)
        val left = target.left.coerceIn(0, width - boxWidth)
        val top = target.top.coerceIn(0, height - boxHeight)
        target.set(left, top, left + boxWidth, top + boxHeight)
    }

    private class Surface(private val canvas: Canvas, private val palette: GalleryExportPalette, scale: Float) {
        private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
        private val stroke = if (palette.borderWidthPx <= 0 || palette.borderColor ushr 24 == 0) null else Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = palette.borderColor
            style = Paint.Style.STROKE
            strokeWidth = palette.borderWidthPx.toFloat()
            pathEffect = when (palette.borderStyle) {
                BorderStyle.DOTTED -> DashPathEffect(floatArrayOf(2 * scale, 3 * scale), 0f)
                BorderStyle.DASHED -> DashPathEffect(floatArrayOf(8 * scale, 5 * scale), 0f)
                else -> null
            }
        }

        fun draw(block: Block, style: AdaptiveOverlayStyle?) {
            if (style != null) {
                fill.color = style.backgroundColor
                for (box in block.erase) drawBox(box, fill)
            } else {
                fill.color = palette.backgroundColor
                drawBox(block.output, fill)
                stroke?.let { drawBox(block.output, it, it.strokeWidth / 2f) }
            }
        }

        private fun drawBox(rect: Rect, paint: Paint, inset: Float = 0f) {
            val r = min(rect.width(), rect.height()) * 0.08f
            canvas.drawRoundRect(rect.left + inset, rect.top + inset, rect.right - inset, rect.bottom - inset, r, r, paint)
        }
    }

    private class Lettering(private val canvas: Canvas, private val textStyle: OverlayTextStyle, base: Typeface?, private val scale: Float) {
        private val font = Typeface.create(base ?: Typeface.DEFAULT,
            (if (textStyle.bold) Typeface.BOLD else 0) or (if (textStyle.italic) Typeface.ITALIC else 0))
        private val alignment = when (textStyle.alignment) {
            OverlayTextAlignment.START -> Layout.Alignment.ALIGN_NORMAL
            OverlayTextAlignment.CENTER -> Layout.Alignment.ALIGN_CENTER
            OverlayTextAlignment.END -> Layout.Alignment.ALIGN_OPPOSITE
        }

        fun write(block: Block, foreground: Int, minimum: Int, maximum: Int, wrap: Boolean) {
            val rect = block.output
            val padding = (min(rect.width(), rect.height()) * 0.05f).roundToInt().coerceIn(2, 16)
            val width = (rect.width() - 2 * padding).coerceAtLeast(1)
            val height = (rect.height() - 2 * padding).coerceAtLeast(1)
            val high = minOf(maximum, maxOf(width, height)).coerceAtLeast(minimum)
            val checkpoint = canvas.save()
            try {
                canvas.clipRect(rect)
                canvas.translate((rect.left + padding).toFloat(), (rect.top + padding).toFloat())
                if (block.orientation.isGalleryVertical()) {
                    val text = normalizeVerticalOverlayText(block.text)
                    val paint = Paint(Paint.ANTI_ALIAS_FLAG)
                    configure(paint, foreground)
                    val size = largestFittingTextSize(minimum, high) { px ->
                        paint.textSize = px.toFloat()
                        val (w, h) = VerticalTextDrawer.measure(text, paint, height, textStyle.letterSpacingEm, textStyle.lineSpacingMultiplier)
                        w <= width && h <= height
                    }
                    paint.textSize = size.toFloat()
                    applyEffects(paint, foreground) {
                        VerticalTextDrawer.draw(canvas, text, paint, width.toFloat(), height.toFloat(),
                            block.orientation == TextOrientation.VERTICAL_LTR, textStyle.letterSpacingEm, textStyle.lineSpacingMultiplier, textStyle.alignment)
                    }
                } else {
                    val bidi = if (block.orientation == TextOrientation.HORIZONTAL_RTL) horizontalRtlDisplayText(block.text) else block.text
                    val text = if (wrap) bidi else bidi.replace('\n', ' ')
                    val paint = TextPaint(Paint.ANTI_ALIAS_FLAG)
                    configure(paint, foreground)
                    paint.letterSpacing = textStyle.letterSpacingEm
                    fun layout(px: Int): StaticLayout {
                        paint.textSize = px.toFloat()
                        val builder = StaticLayout.Builder.obtain(text, 0, text.length, paint, width)
                            .setIncludePad(false).setAlignment(alignment).setLineSpacing(0f, textStyle.lineSpacingMultiplier)
                        if (!wrap) builder.setMaxLines(1)
                        return builder.build()
                    }
                    var accepted: StaticLayout? = null
                    var acceptedSize = 0
                    val size = largestFittingTextSize(minimum, high) { px ->
                        val candidate = layout(px)
                        val fits = candidate.height <= height &&
                            (wrap || candidate.lineCount == 1 && candidate.getLineEnd(0) >= text.length && candidate.getLineWidth(0) <= width)
                        if (fits) { accepted = candidate; acceptedSize = px }
                        fits
                    }
                    val final = if (acceptedSize == size) requireNotNull(accepted) else layout(size)
                    paint.textSize = size.toFloat()
                    canvas.translate(0f, (height - final.height).coerceAtLeast(0) / 2f)
                    applyEffects(paint, foreground) { final.draw(canvas) }
                }
            } finally { canvas.restoreToCount(checkpoint) }
        }

        private fun configure(paint: Paint, foreground: Int) {
            paint.color = foreground
            paint.typeface = font
            paint.isUnderlineText = textStyle.underline
        }

        private inline fun applyEffects(paint: Paint, color: Int, render: () -> Unit) {
            val alpha = (color ushr 24) / 255f
            if (textStyle.strokeEnabled) {
                paint.clearShadowLayer()
                paint.style = Paint.Style.STROKE
                paint.strokeWidth = textStyle.strokeWidthDp * scale
                paint.color = galleryColorWithMultipliedAlpha(textStyle.strokeColor, alpha)
                render()
            }
            paint.style = Paint.Style.FILL
            paint.color = color
            if (textStyle.shadowEnabled) {
                paint.setShadowLayer(textStyle.shadowRadiusDp * scale, textStyle.shadowOffsetXDp * scale,
                    textStyle.shadowOffsetYDp * scale, galleryColorWithMultipliedAlpha(textStyle.shadowColor, alpha))
            } else paint.clearShadowLayer()
            render()
        }
    }
}

/** Map the closed-open source rectangle outwards, using exact integer arithmetic. */
internal fun scaledGalleryRect(rect: GalleryRect, sourceWidth: Int, sourceHeight: Int, targetWidth: Int, targetHeight: Int): GalleryRect? {
    if (minOf(sourceWidth, sourceHeight, targetWidth, targetHeight) <= 0) return null
    fun edge(value: Int, source: Int, target: Int, upper: Boolean): Int {
        val numerator = value.coerceIn(0, source).toLong() * target
        return ((numerator + if (upper) source - 1L else 0L) / source).toInt()
    }
    if (rect.left >= rect.right || rect.top >= rect.bottom) return null
    val box = GalleryRect(edge(rect.left, sourceWidth, targetWidth, false), edge(rect.top, sourceHeight, targetHeight, false),
        edge(rect.right, sourceWidth, targetWidth, true), edge(rect.bottom, sourceHeight, targetHeight, true))
    return box.takeIf { it.left < it.right && it.top < it.bottom }
}

internal fun expandedGalleryEraseRect(rect: GalleryRect, imageWidth: Int, imageHeight: Int): GalleryRect {
    val shortSide = min(rect.right.toLong() - rect.left, rect.bottom.toLong() - rect.top)
    val bleed = (shortSide * 0.08f).roundToInt().coerceIn(2, 12)
    fun pad(pos: Int, extra: Int, size: Int) = (pos.toLong() + extra).coerceIn(0L, size.coerceAtLeast(0).toLong()).toInt()
    return GalleryRect(pad(rect.left, -bleed, imageWidth), pad(rect.top, -bleed, imageHeight),
        pad(rect.right, bleed, imageWidth), pad(rect.bottom, bleed, imageHeight))
}

internal fun normalizeGalleryExportText(text: String): String {
    val lines = text.lineSequence().map { it.trim() }
    return buildString(text.length) {
        for (line in lines) {
            if (isNotEmpty() || line.isNotEmpty()) append('\n')
            var space = false
            for (ch in line) {
                if (ch == ' ' || ch == '\t') {
                    if (!space) append(' ')
                    space = true
                } else {
                    append(ch)
                    space = false
                }
            }
        }
    }.trim()
}

internal fun largestFittingTextSize(minimum: Int, maximum: Int, fits: (Int) -> Boolean): Int {
    var left = minimum.coerceAtLeast(1).toLong()
    var right = maximum.toLong().coerceAtLeast(left)
    var result = left
    while (left <= right) {
        val mid = (left + right) ushr 1
        if (fits(mid.toInt())) { result = mid; left = mid + 1 } else right = mid - 1
    }
    return result.toInt()
}
