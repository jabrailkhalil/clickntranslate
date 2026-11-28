package dev.clickn.translate.data

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.content.Context
import android.os.Build
import androidx.annotation.RequiresApi
import dev.clickn.translate.BuildConfig
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.PrintWriter
import java.security.MessageDigest
import timber.log.Timber

object CrashRecorder {
    private const val HISTORY_LIMIT = 5
    private const val INPUT_LIMIT = 65536
    private const val TEXT_LIMIT = 16384
    private const val REPORT_LIMIT = 262144
    private const val EXIT_TIME = "last_exit_check"
    private const val EXIT_IDENTITIES = "last_exit_identities"
    @Volatile private var settingsSummary: String? = null

    fun updateSettingsSummary(summary: String) { settingsSummary = summary }

    fun formatSettings(s: Settings): String = SettingsFieldPolicy.formatDiagnostics(s)

    @Synchronized fun install(context: Context) {
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        if (previous !is ReportHandler) {
            Thread.setDefaultUncaughtExceptionHandler(ReportHandler(context.applicationContext, previous))
        }
    }

    private class ReportHandler(
        private val app: Context,
        private val delegate: Thread.UncaughtExceptionHandler?,
    ) : Thread.UncaughtExceptionHandler {
        override fun uncaughtException(thread: Thread, error: Throwable) {
            try {
                persist(app, thread, error)
            } catch (failure: Throwable) {
                Timber.e(failure, "Could not record the crash")
            } finally {
                delegate?.uncaughtException(thread, error)
            }
        }
    }

    private fun persist(app: Context, thread: Thread, error: Throwable) {
        val directory = File(app.filesDir, "crash")
        if (!directory.isDirectory && !directory.mkdirs() && !directory.isDirectory) return
        val timestamp = System.currentTimeMillis()
        // The random suffix separates reports from different threads or processes in the same millisecond.
        val pending = File.createTempFile("$timestamp-", ".pending", directory)
        try {
            val display = app.resources.displayMetrics
            PrintWriter(pending.bufferedWriter()).use { writer ->
                with(writer) {
                    println("Time: $timestamp")
                    println("Device: ${Build.MANUFACTURER} ${Build.MODEL} (brand=${Build.BRAND}, device=${Build.DEVICE})")
                    println("OS: Android ${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT}) / build ${Build.DISPLAY}")
                    println("Screen: ${display.widthPixels}x${display.heightPixels} density=${display.density} densityDpi=${display.densityDpi}")
                    println("App: ${BuildConfig.VERSION_NAME} (versionCode ${BuildConfig.VERSION_CODE}, debug=${BuildConfig.DEBUG})")
                    println("Thread: ${thread.name}")
                    println("Settings:")
                    val snapshot = settingsSummary
                    if (snapshot == null) println("  <not captured yet>")
                    else {
                        print(snapshot)
                        if (!snapshot.endsWith('\n')) println()
                    }
                    println("Stacktrace:")
                    error.printStackTrace(this)
                    if (checkError()) throw IOException("Could not finish the crash report")
                }
            }
            val finished = File(directory, pending.nameWithoutExtension + ".crash")
            if (!pending.renameTo(finished)) throw IOException("Could not publish the crash report")
        } finally {
            pending.delete()
        }
    }

    @Synchronized fun loadPendingCrashes(context: Context, logRepository: LogRepository) {
        val directory = File(context.applicationContext.filesDir, "crash")
        val saved = directory.listFiles { f -> f.extension == "crash" && f.isFile } ?: return
        val byTime = saved.sortedWith(compareBy<File>({ crashTimestamp(it.name, it.lastModified(), 0) }, File::getName))
        val first = (byTime.size - HISTORY_LIMIT).coerceAtLeast(0)
        for ((index, file) in byTime.withIndex()) {
            if (index >= first) {
                val body = try {
                    file.bufferedReader().use { reader ->
                        val buffer = CharArray(4096)
                        buildString {
                            while (length < REPORT_LIMIT) {
                                val n = reader.read(buffer, 0, minOf(buffer.size, REPORT_LIMIT - length))
                                if (n <= 0) break
                                append(buffer, 0, n)
                            }
                            if (length == REPORT_LIMIT && reader.read() != -1) append("\n<crash report truncated>")
                        }
                    }
                } catch (e: IOException) {
                    Timber.w(e, "Could not read a saved crash report")
                    continue
                }
                logRepository.error(LogRepository.Category.CRASH, "[CRASH] $body", timestamp = crashTimestamp(file.name, file.lastModified()))
            }
            if (!file.delete() && file.exists()) Timber.w("Could not retire a saved crash report")
        }
    }

    internal fun crashTimestamp(fileName: String, lastModified: Long, fallbackNow: Long = System.currentTimeMillis()): Long {
        val prefix = fileName.removeSuffix(".crash").substringBefore('-').toLongOrNull()
        return prefix?.takeIf { it > 0 } ?: lastModified.takeIf { it > 0 } ?: fallbackNow
    }

    fun loadExitReasons(context: Context, logRepository: LogRepository) {
        if (Build.VERSION.SDK_INT >= 30) readSystemHistory(context.applicationContext, logRepository)
    }

    @RequiresApi(30)
    @Synchronized private fun readSystemHistory(app: Context, log: LogRepository) {
        val manager = app.getSystemService(Context.ACTIVITY_SERVICE) as? ActivityManager ?: return
        val exits = runCatching { manager.getHistoricalProcessExitReasons(app.packageName, 0, 10) }.getOrNull().orEmpty()
        if (exits.isEmpty()) return
        val prefs = app.getSharedPreferences("crash_recorder", Context.MODE_PRIVATE)
        val cutoff = prefs.getLong(EXIT_TIME, 0L)
        val atCutoff = prefs.getStringSet(EXIT_IDENTITIES, null)
        val latest = exits.maxOf { it.timestamp }.coerceAtLeast(cutoff)
        val latestKeys = if (latest == cutoff) atCutoff.orEmpty().toMutableSet() else mutableSetOf()
        for (record in exits.sortedBy { it.timestamp }) {
            val at = record.timestamp
            val key = "${record.pid}/${record.reason}/${record.status}/${record.processName}"
            if (at < cutoff || at == cutoff && (atCutoff == null || key in atCutoff)) {
                if (at == latest) latestKeys.add(key)
                continue
            }
            if (at == latest && !latestKeys.add(key)) continue
            val name = when (record.reason) {
                ApplicationExitInfo.REASON_CRASH -> "CRASH(Java)"
                ApplicationExitInfo.REASON_CRASH_NATIVE -> "CRASH_NATIVE"
                ApplicationExitInfo.REASON_ANR -> "ANR"
                ApplicationExitInfo.REASON_LOW_MEMORY -> "LOW_MEMORY"
                ApplicationExitInfo.REASON_SIGNALED -> "SIGNALED"
                ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE -> "EXCESSIVE_RESOURCE_USAGE"
                else -> continue
            }
            val trace = runCatching { formatExitTraceForLog(record.traceInputStream) }.getOrNull()
            val message = buildString {
                append("[CRASH-EXIT] $name status=${record.status} pid=${record.pid} process=${record.processName}")
                append(" importance=${record.importance} pssKb=${record.pss} rssKb=${record.rss}")
                record.description?.takeIf { it.isNotBlank() }?.let { append('\n').append(it) }
                if (trace != null) append("\nTrace:\n").append(trace)
            }
            log.error(LogRepository.Category.CRASH, message, timestamp = at)
        }
        if (latest != cutoff || latestKeys != atCutoff) prefs.edit()
            .putLong(EXIT_TIME, latest).putStringSet(EXIT_IDENTITIES, latestKeys).apply()
    }

    internal fun formatExitTraceForLog(input: InputStream?): String? = input?.use { source ->
        val bytes = ByteArrayOutputStream(1024)
        val chunk = ByteArray(4096)
        while (bytes.size() < INPUT_LIMIT) {
            val count = source.read(chunk, 0, minOf(chunk.size, INPUT_LIMIT - bytes.size()))
            when {
                count < 0 -> break
                count > 0 -> bytes.write(chunk, 0, count)
                else -> {
                    val next = source.read()
                    if (next < 0) break
                    bytes.write(next)
                }
            }
        }
        val more = bytes.size() == INPUT_LIMIT && source.read() != -1
        val description = formatExitTraceForLog(bytes.toByteArray()) ?: return@use null
        if (more) "$description\n<trace input truncated after $INPUT_LIMIT bytes>" else description
    }

    internal fun formatExitTraceForLog(bytes: ByteArray): String? {
        if (bytes.isEmpty()) return null
        var controls = 0
        val printable = bytes.all {
            val code = it.toInt() and 255
            if (code in 1..31 && code != 9 && code != 10 && code != 13) controls++
            code != 0 && controls <= bytes.size / 20
        }
        if (!printable) {
            val hash = hex(MessageDigest.getInstance("SHA-256").digest(bytes))
            val prefix = hex(bytes, limit = 16, separator = " ")
            return "<binary trace omitted: ${bytes.size} bytes, sha256=$hash, head=$prefix. " +
                "For the native stack, capture adb logcat -b crash.>"
        }
        val text = bytes.decodeToString().trim()
        if (text.isEmpty()) return null
        if (text.length <= TEXT_LIMIT) return text
        val end = if (text[TEXT_LIMIT - 1].isHighSurrogate() && text[TEXT_LIMIT].isLowSurrogate()) TEXT_LIMIT - 1 else TEXT_LIMIT
        return text.take(end) + "\n<truncated ${text.length - end} chars>"
    }

    private fun hex(data: ByteArray, limit: Int = data.size, separator: String = ""): String =
        buildString {
            val alphabet = "0123456789abcdef"
            for (i in 0 until minOf(data.size, limit)) {
                if (i > 0) append(separator)
                val n = data[i].toInt() and 255
                append(alphabet[n ushr 4]).append(alphabet[n and 15])
            }
        }
}
