package dev.clickn.translate.data

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

@Singleton
class LogRepository @Inject constructor() {
    enum class Level { INFO, WARN, ERROR }
    enum class Category { CAPTURE, OCR, TRANSLATE, CRASH }

    data class Entry(
        val id: Long, val timestamp: Long, val level: Level, val category: Category, val message: String,
        val elapsedMs: Long? = null, val imagePath: String? = null, val source: String? = null, val translated: String? = null,
    )

    @Volatile internal var verboseEnabled = true
    private val published = MutableStateFlow<List<Entry>>(emptyList())
    val entries: StateFlow<List<Entry>> = published.asStateFlow()
    private var serial = 0L

    internal fun configureVerbose(developerOptionsEnabled: Boolean) {
        verboseEnabled = RuntimeLogPolicy.verboseEnabled(false, developerOptionsEnabled)
    }

    fun info(category: Category, message: String, elapsedMs: Long? = null, imagePath: String? = null, timestamp: Long = System.currentTimeMillis()) {
        if (verboseEnabled) append { Entry(it, timestamp, Level.INFO, category, message, elapsedMs, imagePath) }
    }

    fun warn(category: Category, message: String, elapsedMs: Long? = null, imagePath: String? = null, timestamp: Long = System.currentTimeMillis()) =
        append { Entry(it, timestamp, Level.WARN, category, message, elapsedMs, imagePath) }

    fun error(category: Category, message: String, t: Throwable? = null, elapsedMs: Long? = null, timestamp: Long = System.currentTimeMillis()) {
        val detail = t?.let { "$message: ${it.javaClass.simpleName}: ${it.message}" } ?: message
        append { Entry(it, timestamp, Level.ERROR, category, detail, elapsedMs) }
    }

    fun pair(category: Category, source: String, translated: String, elapsedMs: Long? = null) {
        if (verboseEnabled) append {
            Entry(it, System.currentTimeMillis(), Level.INFO, category, "原文 → 译文", elapsedMs, source = source, translated = translated)
        }
    }

    @Synchronized fun clear() { published.value = emptyList() }

    private inline fun append(entry: (Long) -> Entry) {
        synchronized(this) {
            val previous = published.value
            val size = minOf(200, previous.size + 1)
            val first = previous.size - (size - 1)
            val snapshot = ArrayList<Entry>(size)
            for (index in first until previous.size) snapshot.add(previous[index])
            snapshot.add(entry(++serial))
            published.value = snapshot
        }
    }
}

internal object RuntimeLogPolicy {
    @Suppress("UNUSED_PARAMETER")
    fun verboseEnabled(debugBuild: Boolean, developerOptionsEnabled: Boolean): Boolean = true
}
