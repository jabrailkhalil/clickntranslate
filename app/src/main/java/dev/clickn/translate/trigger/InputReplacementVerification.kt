package dev.clickn.translate.trigger

import kotlinx.coroutines.delay

/** Android editors can acknowledge an accessibility action before updating their text. */
internal suspend fun awaitInputReplacement(
    pause: suspend (Long) -> Unit = { delay(it) },
    verify: suspend () -> Boolean,
): Boolean {
    if (verify()) return true
    repeat(10) {
        pause(120L)
        if (verify()) return true
    }
    return false
}
