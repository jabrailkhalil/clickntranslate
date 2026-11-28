package dev.clickn.translate.overlay

import android.view.View
import android.widget.ImageButton
import dev.clickn.translate.R
import dev.clickn.translate.tts.TtsPlaybackButtonMode
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch

internal fun ImageButton.bindTtsPlaybackState(action: TtsPlaybackAction, speakContentDescription: String) {
    val previous = getTag(R.id.tts_playback_binding) as? View.OnAttachStateChangeListener
    if (previous != null) {
        previous.onViewDetachedFromWindow(this)
        removeOnAttachStateChangeListener(previous)
    }

    var displayed: TtsPlaybackButtonMode? = null
    fun render(mode: TtsPlaybackButtonMode) {
        if (displayed == mode) return
        displayed = mode
        val icon = when (mode) {
            TtsPlaybackButtonMode.SPEAK -> R.drawable.ic_volume_up
            TtsPlaybackButtonMode.RESUME -> R.drawable.ic_play_arrow
            TtsPlaybackButtonMode.PAUSE -> R.drawable.ic_pause
        }
        contentDescription = when (mode) {
            TtsPlaybackButtonMode.SPEAK -> speakContentDescription
            TtsPlaybackButtonMode.RESUME -> context.getString(R.string.word_card_resume_speech)
            TtsPlaybackButtonMode.PAUSE -> context.getString(R.string.word_card_pause_speech)
        }
        setImageResource(icon)
        isActivated = mode != TtsPlaybackButtonMode.SPEAK
    }

    val attachment = object : View.OnAttachStateChangeListener {
        private var observer: Job? = null
        override fun onViewAttachedToWindow(view: View) {
            observer?.cancel()
            observer = CoroutineScope(Dispatchers.Main.immediate).launch {
                action.playbackState.map(action::mode).distinctUntilChanged().collect(::render)
            }
        }
        override fun onViewDetachedFromWindow(view: View) {
            observer?.cancel()
            observer = null
        }
    }
    render(action.mode(action.playbackState.value))
    addOnAttachStateChangeListener(attachment)
    setTag(R.id.tts_playback_binding, attachment)
    if (isAttachedToWindow) attachment.onViewAttachedToWindow(this)
}
