package dev.clickn.translate.download

import dev.clickn.translate.network.HttpBodyLogPolicy
import dev.clickn.translate.util.HttpResumePolicy
import dev.clickn.translate.util.lowercaseHex
import dev.clickn.translate.util.sha256Hex
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.InterruptedIOException
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest
import java.util.Properties
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.job
import kotlinx.coroutines.launch
import kotlinx.coroutines.runInterruptible
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response

internal class ModelDownloadHttpException(val code: Int) : IOException("HTTP $code")
internal class ModelDownloadFileException(message: String, cause: Throwable? = null) : IOException(message, cause)
internal class ModelDownloadResumeException(message: String) : IOException(message)

@Singleton
class ModelFileDownloader @Inject constructor(baseClient: OkHttpClient) {
    private val client = baseClient.newBuilder().callTimeout(0, TimeUnit.MILLISECONDS).build()

    internal data class Metadata(
        val key: String,
        val etag: String?,
        val total: Long,
        val sha256: String?,
        val completedHash: String? = null,
    )

    suspend fun download(
        url: String,
        destination: File,
        validate: (File) -> String?,
        onProgress: (Long, Long) -> Unit,
    ): Unit = withContext(Dispatchers.IO) {
        val path = disk { destination.canonicalPath }
        val slot = synchronized(destinations) {
            destinations.getOrPut(path) { Destination() }.also { it.users++ }
        }
        try {
            slot.mutex.withLock {
                val staged = Partial(destination, currentCoroutineContext().job)
                val key = sha256Hex(url.toByteArray(Charsets.UTF_8))
                val request = Request.Builder().url(url).header("Accept-Encoding", "identity")
                    .tag(HttpBodyLogPolicy::class.java, HttpBodyLogPolicy.METADATA_ONLY)
                    .build()
                transfer(request, staged, key, validate, onProgress)
                val size = destination.length()
                onProgress(size, size)
            }
        } finally {
            synchronized(destinations) {
                if (--slot.users == 0) destinations.remove(path)
            }
        }
    }

    private suspend fun transfer(
        base: Request, partial: Partial, key: String,
        validate: (File) -> String?, progress: (Long, Long) -> Unit,
    ) {
        val prior = partial.read()
        val head = if (partial.data.length() > 0) inspect(base, key)?.withKnownDetails(prior) else null
        if (partial.promoteIfVerified(head, prior, validate)) return
        val identityKnown = if (head == null) prior?.key == key && prior.etag != null else sameRepresentation(head, prior)
        var known = head ?: prior?.takeIf { it.key == key }
        val size = known?.total ?: -1
        var offset = partial.data.length().takeIf { identityKnown && (size <= 0 || it < size) } ?: 0L

        repeat(2) { attempt ->
            val request = base.newBuilder().apply {
                if (offset > 0) {
                    header("Range", "bytes=$offset-")
                    (head?.etag ?: prior?.etag)?.let { header("If-Range", it) }
                }
            }.build()
            try {
                val unsatisfied = exchange(request) { response ->
                    val description = response.description(key)
                    if (response.code == 416) {
                        description.copy(total = HttpResumePolicy.unsatisfiedTotal(response.header("Content-Range")) ?: -1)
                    } else {
                        if (!response.isSuccessful) throw ModelDownloadHttpException(response.code)
                        val encoding = response.header("Content-Encoding")
                        if (encoding != null && !encoding.equals("identity", true)) {
                            throw ModelDownloadResumeException("Unexpected content encoding for a model")
                        }
                        val body = response.body ?: throw IOException("Empty model response")
                        val plan = HttpResumePolicy.checkedResponsePlan(offset, response.code,
                            body.contentLength(), response.header("Content-Range"))
                            ?: throw ModelDownloadResumeException("Invalid range for model download")
                        // A 206 response to If-Range may omit ETag. Preserve the strong
                        // validator actually sent so a second interruption can still resume.
                        val usedValidator = if (plan.append && response.header("ETag") == null)
                            strongEtag(response.request.header("If-Range")) else null
                        val record = description.copy(
                            etag = description.etag ?: usedValidator,
                            total = plan.expectedTotal,
                            sha256 = description.sha256 ?: if (attempt > 0 && description.etag == null) known?.sha256 else null,
                        ).withKnownDetails(known, plan.append)
                        if (response.code == 206 && record.total < 0 && record.sha256 == null) {
                            throw ModelDownloadResumeException("Partial model has neither size nor checksum")
                        }
                        // A retry starts at zero, but still has to verify the same model version.
                        known = record
                        partial.receive(body.byteStream(), plan.initialDownloaded, record, validate, progress)
                        null
                    }
                }
                if (unsatisfied == null || partial.promoteIfVerified(unsatisfied, prior, validate)) return
                if (unsatisfied.total < 0 && partial.promoteIfVerified(inspect(base, key), prior, validate)) return
                if (offset == 0L || attempt > 0) throw ModelDownloadHttpException(416)
            } catch (e: ModelDownloadResumeException) {
                if (attempt > 0) throw e
            }
            partial.restart()
            offset = 0L
        }
    }

    private suspend fun inspect(base: Request, key: String): Metadata? = exchange(base.newBuilder().head().build()) {
        when (it.code) {
            200 -> it.description(key)
            405, 501 -> null
            else -> throw ModelDownloadHttpException(it.code)
        }
    }

    private suspend fun <T> exchange(request: Request, consume: (Response) -> T): T = coroutineScope {
        val call = client.newCall(request)
        // Closing a socket wakes a real OkHttp read. runInterruptible also wakes blocking custom sources.
        val cancellation = launch(start = CoroutineStart.UNDISPATCHED) {
            try { awaitCancellation() } finally { call.cancel() }
        }
        try {
            runInterruptible(Dispatchers.IO) { call.execute().use(consume) }
        } catch (e: IOException) {
            currentCoroutineContext().ensureActive()
            throw e
        } finally {
            cancellation.cancel()
        }
    }

    private fun Response.description(key: String): Metadata {
        val origin = generateSequence(this) { it.priorResponse }.firstOrNull {
            it.request.url.host in modelHosts && it.header("X-Linked-ETag") != null
        }
        val sha = origin?.header("X-Linked-ETag")?.trim('"')?.lowercase()?.takeIf(::validHash)
        val size = header("Content-Length")?.toLongOrNull() ?: origin?.header("X-Linked-Size")?.toLongOrNull() ?: -1L
        return Metadata(key, strongEtag(header("ETag")), size, sha)
    }

    private fun Metadata.withKnownDetails(previous: Metadata?, appending: Boolean = false): Metadata {
        if (previous == null) return this
        if (!sameRepresentation(this, previous)) {
            if (!appending) return this
            if (etag != null && previous.etag != null || sha256 != null && previous.sha256 != null) {
                throw ModelDownloadResumeException("Model version changed")
            }
        }
        if (appending && total >= 0 && previous.total >= 0 && total != previous.total) {
            throw ModelDownloadResumeException("Model size changed")
        }
        return copy(total = if (total >= 0) total else previous.total, sha256 = sha256 ?: previous.sha256)
    }

    private class Partial(private val installed: File, private val operation: Job) {
        val data = File(installed.path + ".tmp")
        private val checkpoint = File(data.path + ".metadata")

        fun read(): Metadata? {
            if (!checkpoint.isFile || checkpoint.length() > 16 * 1024) return null
            val saved = try {
                Properties().also { properties -> checkpoint.inputStream().use(properties::load) }
            } catch (_: IOException) {
                return null
            } catch (_: IllegalArgumentException) {
                return null
            }
            return Metadata(
                saved.getProperty("key") ?: return null, strongEtag(saved.getProperty("etag")),
                saved.getProperty("total")?.toLongOrNull() ?: -1L, saved.getProperty("sha256")?.takeIf(::validHash),
                saved.getProperty("completedHash")?.takeIf(::validHash),
            )
        }

        private fun save(record: Metadata) = disk {
            val properties = Properties().apply {
                setProperty("key", record.key)
                setProperty("total", record.total.toString())
                record.etag?.let { setProperty("etag", it) }
                record.sha256?.let { setProperty("sha256", it) }
                record.completedHash?.let { setProperty("completedHash", it) }
            }
            val next = File(checkpoint.path + ".new")
            try {
                next.outputStream().use { properties.store(it, null) }
                move(next, checkpoint)
            } finally {
                next.delete()
            }
        }

        fun restart() = disk {
            data.outputStream().close()
            checkpoint.delete()
            Unit
        }

        suspend fun promoteIfVerified(remote: Metadata?, old: Metadata?, validate: (File) -> String?): Boolean {
            if (remote == null || !data.isFile || data.length() == 0L) return false
            if (remote.total >= 0 && remote.total != data.length()) return false
            val checksum = remote.sha256 ?: old?.takeIf { sameRepresentation(remote, it) }?.completedHash ?: return false
            if (runInterruptible { disk { sha256(data) != checksum || validate(data) != null } }) return false
            install()
            return true
        }

        fun receive(
            body: InputStream, offset: Long, record: Metadata,
            validate: (File) -> String?, progress: (Long, Long) -> Unit,
        ) {
            val hash = MessageDigest.getInstance("SHA-256")
            val buffer = ByteArray(BUFFER_BYTES)
            if (offset > 0) {
                if (data.length() != offset) throw ModelDownloadResumeException("Local model length changed")
                disk { data.inputStream().use { feed(it, buffer, hash) } }
            }
            var count = offset
            var reported = offset
            // On a restart the old bytes must disappear before the new checkpoint describes the file.
            disk { data.outputStreamFor(offset) }.use { file ->
                save(record)
                progress(offset, record.total)
                while (true) {
                    checkRunning()
                    val n = body.read(buffer)
                    if (n < 0) break
                    if (n == 0) continue
                    count += n
                    if (record.total >= 0 && count > record.total) throw ModelDownloadResumeException("Model exceeds declared size")
                    disk { file.write(buffer, 0, n) }
                    hash.update(buffer, 0, n)
                    if (count - reported >= 200 * 1024) {
                        reported = count
                        progress(count, record.total)
                    }
                }
            }
            if (record.total >= 0 && count != record.total) throw IOException("Incomplete model download ($count of " + record.total + " bytes)")
            val actual = hash.digest().lowercaseHex()
            if (record.sha256 != null && actual != record.sha256) throw ModelDownloadResumeException("Model checksum mismatch")
            disk { validate(data) }?.let { throw ModelDownloadFileException("Invalid model " + installed.name + ": " + it) }
            save(record.copy(completedHash = actual))
            install()
        }

        private fun File.outputStreamFor(offset: Long) = java.io.FileOutputStream(this, offset > 0)
        private fun install() = disk {
            operation.ensureActive()
            move(data, installed)
            checkpoint.delete()
            Unit
        }
    }

    companion object {
        internal const val BUFFER_BYTES = 64 * 1024
        private val modelHosts = setOf("huggingface.co", "hf-mirror.com")
        private class Destination(val mutex: Mutex = Mutex(), var users: Int = 0)
        private val destinations = mutableMapOf<String, Destination>()

        internal fun strongEtag(value: String?): String? = value?.takeIf {
            it.length in 3..1024 && it.first() == '"' && it.last() == '"' &&
                it.substring(1, it.lastIndex).none { c -> c == '"' || c.code < 0x21 || c.code == 0x7f }
        }

        internal fun sameRepresentation(a: Metadata?, b: Metadata?): Boolean {
            if (a == null || b == null) return false
            return if (a.sha256 != null && b.sha256 != null) a.sha256 == b.sha256
            else a.key == b.key && a.etag != null && a.etag == b.etag
        }

        private fun validHash(value: String) = value.length == 64 && value.all { it in '0'..'9' || it in 'a'..'f' }

        internal fun sha256(file: File): String {
            val hash = MessageDigest.getInstance("SHA-256")
            file.inputStream().use { feed(it, ByteArray(BUFFER_BYTES), hash) }
            return hash.digest().lowercaseHex()
        }

        private fun feed(input: InputStream, buffer: ByteArray, hash: MessageDigest) {
            while (true) {
                checkRunning()
                val count = input.read(buffer)
                if (count < 0) return
                hash.update(buffer, 0, count)
            }
        }

        private fun checkRunning() {
            if (Thread.currentThread().isInterrupted) throw InterruptedIOException("Model download interrupted")
        }

        private fun move(from: File, to: File) {
            val source = from.toPath()
            val target = to.toPath()
            try {
                Files.move(source, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
            } catch (_: AtomicMoveNotSupportedException) {
                Files.move(source, target, StandardCopyOption.REPLACE_EXISTING)
            }
        }

        private inline fun <T> disk(block: () -> T): T = try {
            block()
        } catch (e: InterruptedIOException) {
            throw e
        } catch (e: IOException) {
            throw ModelDownloadFileException(e.message ?: "Unable to access model file", e)
        }
    }
}
