package dev.clickn.translate.shizuku

import java.io.ByteArrayOutputStream
import java.io.Closeable
import java.io.IOException
import java.io.InputStream
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import rikka.shizuku.ShizukuRemoteProcess

internal data class PermissionCommandResult(val exitCode: Int, val output: String)

internal fun waitForPermissionProcess(process: Process, timeoutMillis: Long): Boolean {
    require(process is ShizukuRemoteProcess)
    return process.waitForTimeout(timeoutMillis, TimeUnit.MILLISECONDS)
}

private const val MAX_PIPE_BYTES = 64 * 1024

private fun drain(input: InputStream, collect: Boolean): String {
    val text = if (collect) ByteArrayOutputStream() else null
    val chunk = ByteArray(4096)
    var remaining = MAX_PIPE_BYTES
    while (true) {
        val size = input.read(chunk)
        if (size < 0) break
        if (size > remaining) throw IOException("Permission command output exceeds limit")
        remaining -= size
        text?.write(chunk, 0, size)
    }
    return text?.toString(Charsets.UTF_8.name()).orEmpty()
}

private fun Closeable.closeQuietly() {
    try { close() } catch (_: Exception) { }
}

internal suspend fun runPermissionCommand(
    process: Process, timeoutMillis: Long = 5_000,
    waitForProcess: (Process, Long) -> Boolean = ::waitForPermissionProcess,
): PermissionCommandResult? {
    var outputPipe: InputStream? = null
    var errorPipe: InputStream? = null
    var released = false
    fun release() {
        if (released) return
        released = true
        try { process.destroy() } finally {
            outputPipe?.closeQuietly()
            errorPipe?.closeQuietly()
        }
    }
    try {
        return withContext(Dispatchers.IO) {
            val stdout = process.inputStream.also { outputPipe = it }
            val stderr = process.errorStream.also { errorPipe = it }
            process.outputStream.closeQuietly()
            withTimeoutOrNull(timeoutMillis) {
                coroutineScope {
                    try {
                        val value = async(Dispatchers.IO) { drain(stdout, collect = true) }
                        val errors = async(Dispatchers.IO) { drain(stderr, collect = false) }
                        do {
                            currentCoroutineContext().ensureActive()
                        } while (!waitForProcess(process, minOf(100L, timeoutMillis)))
                        errors.await()
                        PermissionCommandResult(process.exitValue(), value.await().trim())
                    } finally {
                        // Release the pipes before coroutineScope joins its readers.
                        release()
                    }
                }
            }
        }
    } finally {
        release()
    }
}
