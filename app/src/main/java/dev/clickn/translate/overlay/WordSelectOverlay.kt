package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.Rect
import dev.clickn.translate.R
import dev.clickn.translate.capture.RegionPickerPanel
import dev.clickn.translate.capture.RegionPickerView
import dev.clickn.translate.data.AppLocalePrefs

class WordSelectOverlay(context: Context) {
    private val localized = AppLocalePrefs.live(context)
    private val window = SelectionWindowHost(localized)

    fun isShown() = window.isShown
    fun dismiss() = window.dismiss()

    fun show(onTranslate: (Rect) -> Unit, onCancel: () -> Unit, initial: Rect? = null,
             skipAdjustment: Boolean = false, extractTextOnly: Boolean = false) {
        if (isShown()) return
        val cancel = { dismiss(); onCancel() }
        val submit: (Rect) -> Unit = { screenArea -> dismiss(); onTranslate(screenArea) }
        val picker = RegionPickerView(localized, initial, onCancel = cancel, onClearAllRequested = cancel,
            skipAdjustment = skipAdjustment)
        picker.onDrawingComplete = submit
        val action = if (extractTextOnly) R.string.word_select_btn_extract else R.string.word_select_btn_translate
        val panel = RegionPickerPanel(localized, picker, cancel, submit,
            R.string.word_select_btn_redraw, R.string.word_select_btn_cancel, action)
        AppLocalePrefs.observe(panel, panel::updateLabels)
        window.show(panel, onCancel)
    }
}
