package dev.clickn.translate.overlay

import android.view.ActionMode
import android.view.Menu
import android.view.MenuItem
import android.widget.TextView
import dev.clickn.translate.R

internal fun TextView.enableSelectionSpeech(
    label: String,
    isEnabled: () -> Boolean = { true },
    correctionLabel: String? = null,
    correctionAction: () -> (() -> Unit)? = { null },
    onSpeak: (String) -> Unit,
) {
    customSelectionActionModeCallback = object : ActionMode.Callback {
        private val speech = R.id.action_speak_selected_text
        private val correction = R.id.action_correct_translation

        private fun selection() = selectedTextForSpeech(text, selectionStart, selectionEnd)

        override fun onCreateActionMode(mode: ActionMode, menu: Menu): Boolean {
            menu.add(0, speech, 100, label).also { item ->
                item.setIcon(R.drawable.ic_volume_up)
                item.setShowAsAction(MenuItem.SHOW_AS_ACTION_IF_ROOM)
            }
            if (correctionLabel != null) menu.add(0, correction, 101, correctionLabel)
                .setShowAsAction(MenuItem.SHOW_AS_ACTION_IF_ROOM)
            onPrepareActionMode(mode, menu)
            return true
        }

        override fun onPrepareActionMode(mode: ActionMode, menu: Menu): Boolean {
            val hasText = selection() != null
            fun adjust(id: Int, available: () -> Boolean): Boolean {
                val item = menu.findItem(id) ?: return false
                val visible = hasText && available()
                if (item.isVisible == visible) return false
                item.isVisible = visible
                return true
            }
            val speechChanged = adjust(speech, isEnabled)
            val correctionChanged = adjust(correction) { correctionAction() != null }
            return speechChanged || correctionChanged
        }

        override fun onActionItemClicked(mode: ActionMode, item: MenuItem): Boolean {
            when (item.itemId) {
                speech -> {
                    if (!isEnabled()) return false
                    val value = selection() ?: return false
                    onSpeak(value)
                    mode.finish()
                }
                correction -> {
                    if (selection() == null) return false
                    val execute = correctionAction() ?: return false
                    mode.finish()
                    execute()
                }
                else -> return false
            }
            return true
        }

        override fun onDestroyActionMode(mode: ActionMode) = Unit
    }
}
