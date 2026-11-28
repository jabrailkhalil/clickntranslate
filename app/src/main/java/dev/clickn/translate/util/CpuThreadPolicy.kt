package dev.clickn.translate.util

/** CPU inference shares the device with screen capture, composition and the foreground app. */
internal object CpuThreadPolicy {
    const val MAX_INFERENCE_THREADS = 6

    fun availableProcessors(): Int = Runtime.getRuntime().availableProcessors().coerceAtLeast(1)
    fun current(): Int = select(availableProcessors())

    fun select(availableProcessors: Int): Int = when {
        availableProcessors >= 7 -> MAX_INFERENCE_THREADS
        availableProcessors >= 5 -> 4
        else -> availableProcessors.coerceIn(1, 2)
    }
}
