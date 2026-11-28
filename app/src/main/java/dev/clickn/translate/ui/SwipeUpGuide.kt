package dev.clickn.translate.ui

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.unit.dp

internal data class SwipeUpGuideFrame(
    val handOffsetFraction: Float,
    val handAlpha: Float,
    val touchRingAlpha: Float,
    val touchRingScale: Float,
    val trailAlpha: Float,
)

internal data class SwipeHorizontalGuideFrame(
    val handOffsetFraction: Float,
    val handAlpha: Float,
    val touchRingAlpha: Float,
    val touchRingScale: Float,
    val trailAlpha: Float,
)

private fun Float.ramp(start: Float, end: Float): Float =
    ((this - start) / (end - start)).coerceIn(0f, 1f)

private fun Float.opacity(start: Float, visible: Float, fade: Float, end: Float): Float =
    ramp(start, visible) * (1f - ramp(fade, end))

internal fun swipeUpGuideFrame(progress: Float): SwipeUpGuideFrame {
    val time = if (progress.isNaN()) 0f else progress
    return SwipeUpGuideFrame(
        handOffsetFraction = time.ramp(.24f, .72f),
        handAlpha = time.opacity(0f, .16f, .72f, .86f),
        touchRingAlpha = time.opacity(.10f, .18f, .18f, .34f),
        touchRingScale = .70f + .80f * time.ramp(.10f, .34f),
        trailAlpha = time.opacity(.18f, .30f, .68f, .86f),
    )
}

internal fun swipeHorizontalGuideFrame(progress: Float): SwipeHorizontalGuideFrame {
    val time = if (progress.isNaN()) 0f else progress
    return SwipeHorizontalGuideFrame(
        handOffsetFraction = time.ramp(.20f, .48f) - 2f * time.ramp(.48f, .80f),
        handAlpha = time.opacity(0f, .14f, .82f, .94f),
        touchRingAlpha = time.opacity(.08f, .16f, .16f, .30f),
        touchRingScale = .70f + .80f * time.ramp(.08f, .30f),
        trailAlpha = time.opacity(.16f, .28f, .78f, .94f),
    )
}

@Suppress("UNUSED_PARAMETER")
internal fun swipeUpGuideAccent(themePrimary: Color): Color = Color(0xff1976d2)

internal data class SwipeUpGuideGeometry(
    val restingTop: Float,
    val travel: Float,
    val arrowTop: Float,
    val arrowBottom: Float,
)

internal fun swipeUpGuideGeometry(scale: Float) =
    SwipeUpGuideGeometry(restingTop = 60f * scale, travel = 60f * scale, arrowTop = 0f, arrowBottom = 92f * scale)

internal data class SwipeHorizontalGuideGeometry(
    val centerHandLeft: Float,
    val handTravel: Float,
    val arrowLeft: Float,
    val arrowRight: Float,
)

internal fun swipeHorizontalGuideGeometry(canvasWidth: Float, scale: Float) =
    SwipeHorizontalGuideGeometry(centerHandLeft = canvasWidth / 2f - 31f * scale,
        handTravel = 66f * scale, arrowLeft = 7f * scale, arrowRight = canvasWidth - 7f * scale)

@Composable
internal fun SwipeUpGuide(modifier: Modifier = Modifier) = SwipeGuide(modifier, horizontal = false)

@Composable
internal fun SwipeHorizontalGuide(modifier: Modifier = Modifier) = SwipeGuide(modifier, horizontal = true)

@Composable
private fun SwipeGuide(modifier: Modifier, horizontal: Boolean) {
    val accent = swipeUpGuideAccent(MaterialTheme.colorScheme.primary)
    val hand = remember { pointerSilhouette() }
    val transition = rememberInfiniteTransition(label = "swipe instruction")
    val progress by transition.animateFloat(
        initialValue = 0f, targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(if (horizontal) 1700 else 1400, easing = LinearEasing),
            repeatMode = RepeatMode.Restart,
        ),
        label = "gesture progress",
    )
    val defaultSize = if (horizontal) Modifier.size(200.dp, 84.dp) else Modifier.size(68.dp, 156.dp)
    Canvas(modifier.then(defaultSize)) {
        if (horizontal) {
            val unit = minOf(size.width / 200f, size.height / 84f)
            if (unit <= 0f) return@Canvas
            val geometry = swipeHorizontalGuideGeometry(size.width, unit)
            val frame = swipeHorizontalGuideFrame(progress)
            val top = (size.height - 64f * unit) / 2f
            val tip = Offset(geometry.centerHandLeft + 26f * unit, top + 3f * unit)
            arrowTrack(Offset(geometry.arrowLeft, tip.y), Offset(geometry.arrowRight, tip.y),
                accent.copy(alpha = frame.trailAlpha), unit, doubleEnded = true)
            contactRing(tip, unit, frame.touchRingScale, accent.copy(alpha = frame.touchRingAlpha))
            paintPointer(hand, unit, geometry.centerHandLeft + frame.handOffsetFraction * geometry.handTravel,
                top, frame.handAlpha)
        } else {
            val unit = minOf(size.width / 68f, size.height / 156f)
            if (unit <= 0f) return@Canvas
            val geometry = swipeUpGuideGeometry(unit)
            val frame = swipeUpGuideFrame(progress)
            val left = (size.width - 62f * unit) / 2f
            val tip = Offset(left + 26f * unit, geometry.restingTop + 3f * unit)
            arrowTrack(Offset(tip.x, geometry.arrowBottom), Offset(tip.x, geometry.arrowTop),
                accent.copy(alpha = frame.trailAlpha), unit, doubleEnded = false)
            contactRing(tip, unit, frame.touchRingScale, accent.copy(alpha = frame.touchRingAlpha))
            paintPointer(hand, unit, left, geometry.restingTop - frame.handOffsetFraction * geometry.travel, frame.handAlpha)
        }
    }
}

private fun DrawScope.arrowTrack(from: Offset, to: Offset, color: Color, unit: Float, doubleEnded: Boolean) {
    if (color.alpha <= 0f) return
    val width = 3f * unit
    val dash = if (doubleEnded) 6f else 5f
    drawLine(color, from, to, width, StrokeCap.Round,
        pathEffect = PathEffect.dashPathEffect(floatArrayOf(dash * unit, 5f * unit)))
    val direction = (to - from) / (to - from).getDistance()
    fun head(at: Offset, pointing: Offset) {
        val side = Offset(-pointing.y, pointing.x) * (5f * unit)
        val base = at - pointing * (7f * unit)
        drawLine(color, at, base + side, width, StrokeCap.Round)
        drawLine(color, at, base - side, width, StrokeCap.Round)
    }
    head(to, direction)
    if (doubleEnded) head(from, -direction)
}

private fun DrawScope.contactRing(center: Offset, unit: Float, expansion: Float, color: Color) {
    if (color.alpha > 0f) drawCircle(color, center = center, radius = 6f * unit * expansion,
        style = Stroke(2.5f * unit))
}

private fun pointerSilhouette() = Path().apply {
    moveTo(19f, 35f)
    lineTo(19f, 9f)
    cubicTo(19f, -1.5f, 33f, -1.5f, 33f, 9f)
    lineTo(33f, 34f)
    lineTo(33f, 26f)
    cubicTo(33f, 16f, 47f, 16f, 47f, 26f)
    lineTo(47f, 36f)
    lineTo(47f, 30f)
    cubicTo(47f, 22f, 60f, 22f, 60f, 31f)
    lineTo(60f, 50f)
    cubicTo(60f, 58f, 54f, 64f, 47f, 64f)
    lineTo(28f, 64f)
    cubicTo(22f, 64f, 18f, 61f, 14f, 56f)
    lineTo(3f, 43f)
    cubicTo(-4f, 34f, 2f, 25f, 10f, 27f)
    cubicTo(13f, 28f, 15f, 31f, 19f, 35f)
    close()
}

private fun DrawScope.paintPointer(hand: Path, unit: Float, x: Float, y: Float, alpha: Float) {
    if (alpha <= 0f) return
    withTransform({
        translate(x, y)
        scale(unit, unit, pivot = Offset.Zero)
    }) {
        drawPath(hand, Color.White, alpha = alpha)
        drawPath(hand, Color(0xff101318), alpha = alpha, style = Stroke(3f, cap = StrokeCap.Round, join = StrokeJoin.Round))
    }
}
