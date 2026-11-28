package dev.clickn.translate.tts

import androidx.annotation.StringRes
import dev.clickn.translate.R
import dev.clickn.translate.data.TtsProvider

@get:StringRes
internal val TtsProvider.labelResource: Int
    get() = when (this) {
        TtsProvider.SYSTEM -> R.string.settings_tts_provider_system
        TtsProvider.MIMO -> R.string.settings_tts_provider_mimo
        TtsProvider.MINIMAX -> R.string.settings_tts_provider_minimax
        TtsProvider.VOLCENGINE -> R.string.settings_tts_provider_volc
        TtsProvider.GENERIC_HTTP -> R.string.settings_tts_provider_generic_http
    }

@StringRes
internal fun ttsPresetSummaryLabelRes(enabled: Boolean, provider: TtsProvider): Int =
    if (enabled) provider.labelResource else R.string.main_status_disabled
