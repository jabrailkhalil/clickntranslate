package dev.clickn.translate.tts

import dev.clickn.translate.data.MAX_TTS_PLAYBACK_GAIN_DB
import dev.clickn.translate.data.MIN_TTS_PLAYBACK_GAIN_DB
import dev.clickn.translate.data.TtsProvider

internal fun supportsTtsPlaybackGain(provider: TtsProvider): Boolean = when (provider) {
    TtsProvider.SYSTEM -> false
    TtsProvider.GENERIC_HTTP, TtsProvider.VOLCENGINE, TtsProvider.MINIMAX, TtsProvider.MIMO -> true
}

internal fun normalizedTtsPlaybackGainDb(value: Int) = value.coerceIn(MIN_TTS_PLAYBACK_GAIN_DB..MAX_TTS_PLAYBACK_GAIN_DB)

internal fun ttsPlaybackGainMillibels(value: Int): Int = 100 * normalizedTtsPlaybackGainDb(value)
