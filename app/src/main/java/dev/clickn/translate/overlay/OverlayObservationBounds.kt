package dev.clickn.translate.overlay

import android.graphics.Rect
import android.view.View
import kotlin.math.ceil

internal fun View.observationBounds(): Rect? {
    if (!isShown) return null
    var ancestor: View? = this
    while (ancestor != null) {
        if (ancestor.alpha <= 0f) return null
        ancestor = ancestor.parent as? View
    }
    val bounds = Rect()
    if (!getGlobalVisibleRect(bounds) || bounds.isEmpty) return null
    val screenOrigin = IntArray(2).also { rootView.getLocationOnScreen(it) }
    bounds.offset(screenOrigin[0], screenOrigin[1])
    val shadow = ceil(2.0 * (resources.displayMetrics.density + elevation.coerceAtLeast(0f))).toInt()
    bounds.inset(-shadow, -shadow)
    return bounds
}
