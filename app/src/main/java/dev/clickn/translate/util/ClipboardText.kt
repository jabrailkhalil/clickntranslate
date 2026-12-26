package dev.clickn.translate.util

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.widget.Toast
import dev.clickn.translate.AppBrand
import dev.clickn.translate.R

/** Service lookup and the Binder write can both fail, even while the app is in the foreground. */
internal fun Context.tryCopyText(text: String, label: String = AppBrand.DISPLAY_NAME): Boolean {
    return try {
        val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager ?: return false
        clipboard.setPrimaryClip(ClipData.newPlainText(label, text))
        true
    } catch (_: Exception) {
        false
    }
}

internal fun Context.copyTextOrNotify(text: String, label: String = AppBrand.DISPLAY_NAME): Boolean {
    val accepted = tryCopyText(text, label)
    if (!accepted) Toast.makeText(this, R.string.mobile_copy_failed, Toast.LENGTH_SHORT).show()
    return accepted
}
