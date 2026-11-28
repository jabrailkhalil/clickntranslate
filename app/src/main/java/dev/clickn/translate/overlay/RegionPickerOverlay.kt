package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.Rect
import dev.clickn.translate.capture.RegionPickerPanel
import dev.clickn.translate.capture.RegionPickerView
import dev.clickn.translate.data.AppLocalePrefs

class RegionPickerOverlay(context: Context) {
    private val localized = AppLocalePrefs.live(context)
    private val window = SelectionWindowHost(localized)

    fun isShown(): Boolean = window.isShown
    fun dismiss() = window.dismiss()

    fun show(initial: Rect?, onConfirm: (Rect) -> Unit, onCancel: () -> Unit, onClearAll: () -> Unit = onCancel) {
        if (isShown()) return
        val cancel = { dismiss(); onCancel() }
        val picker = RegionPickerView(localized, initial, cancel, { dismiss(); onClearAll() })
        val panel = RegionPickerPanel(localized, picker, cancel, { selection -> dismiss(); onConfirm(selection) })
        AppLocalePrefs.observe(panel, panel::updateLabels)
        window.show(panel, onCancel)
    }
}
