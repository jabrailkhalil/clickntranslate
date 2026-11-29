package dev.clickn.translate.llm

import android.content.Context
import android.os.Build
import android.system.ErrnoException
import android.system.Os
import com.arm.aichat.AiChat
import com.arm.aichat.InferenceEngine
import com.arm.aichat.UnsupportedArchitectureException
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.BuildConfig
import dev.clickn.translate.R
import dev.clickn.translate.util.CpuThreadPolicy
import java.io.File
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.isActive
import timber.log.Timber

/** An atomic install creates a different inode, even if it preserves size and timestamps. */
internal fun installedGgufFingerprint(file: File): String? {
    val stat = try {
        Os.stat(file.absolutePath)
    } catch (_: ErrnoException) {
        return null
    }
    return listOf(
        stat.st_dev, stat.st_ino, stat.st_size,
        stat.st_mtime, stat.st_ctime,
        if (Build.VERSION.SDK_INT >= 27) stat.st_mtim.tv_nsec else 0L,
        if (Build.VERSION.SDK_INT >= 27) stat.st_ctim.tv_nsec else 0L,
    ).joinToString("/")
}

@Singleton
class LlamaEngineHolder @Inject constructor(
    @ApplicationContext private val context: Context,
    private val installer: LlmModelInstaller,
    private val deviceCapability: LocalLlmDeviceCapability,
) {
    private data class Session(val kind: LlmModelKind, val fileIdentity: String, val prompt: String?)

    private val lifecycleGate = LlamaEngineLifecycleGate()
    private val idleScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val idleLock = Any()

    // Only lifecycleGate owners call native methods. Idle requests can also arrive on cache hits.
    private var engine: InferenceEngine? = null
    @Volatile private var loaded: Session? = null
    private var idleJob: Job? = null
    private var idleGeneration = 0L

    fun isDeviceCapable(): Boolean = deviceCapability.isSupported()

    val currentKind: LlmModelKind? get() = loaded?.kind

    fun isModelInstalled(kind: LlmModelKind): Boolean = installer.checkInstalled(kind) != null

    fun installedModelFingerprint(kind: LlmModelKind): String? =
        installedGgufFingerprint(File(installer.modelsDir, kind.fileName))

    /** Identity of the file backing an acquired session, even if an import has since replaced its path. */
    internal fun loadedModelFingerprint(kind: LlmModelKind): String {
        val session = checkNotNull(loaded) { "No local model session is running" }
        check(session.kind == kind) { "The active model does not match the requested model" }
        return session.fileIdentity
    }

    suspend fun <T> withEngineSession(
        kind: LlmModelKind,
        systemPrompt: String? = null,
        action: suspend (InferenceEngine) -> T,
    ): T = lifecycleGate.withSession {
        try {
            action(ensureLoaded(kind, systemPrompt))
        } finally {
            if (currentCoroutineContext().isActive) touch() else releaseWhenIdle()
        }
    }

    private suspend fun ensureLoaded(kind: LlmModelKind, systemPrompt: String?): InferenceEngine {
        currentCoroutineContext().ensureActive()
        if (!isDeviceCapable()) throw unsupported()
        val prompt = systemPrompt?.takeUnless(String::isBlank)

        // An import may commit while the native loader has the previous file open.
        repeat(2) {
            val identity = installedModelFingerprint(kind)
            if (identity == null) {
                if (loaded?.kind == kind) release()
                throw missing(kind)
            }
            val requested = Session(kind, identity, prompt)
            val previous = loaded
            val active = engine
            if (requested == previous && active != null && active.state.value == InferenceEngine.State.ModelReady) {
                return active
            }
            val file = installer.checkInstalled(kind)
            if (file == null) {
                if (previous?.kind == kind) release()
                throw missing(kind)
            }
            val runtime = active ?: try {
                AiChat.getInferenceEngine(context)
            } catch (_: UnsupportedArchitectureException) {
                throw unsupported()
            }
            cancelIdle()
            loaded = null
            engine = null
            val started = System.nanoTime()
            if (llamaEngineLoadPreparation(runtime.state.value) == LlamaEngineLoadPreparation.RESET_THEN_LOAD) {
                runtime.cleanUp()
            }
            try {
                configure(kind)
                runtime.loadModel(file.absolutePath)
                currentCoroutineContext().ensureActive()
                if (prompt != null) runtime.setSystemPrompt(prompt)
                currentCoroutineContext().ensureActive()
            } catch (failure: Throwable) {
                // A cancelled prompt can leave a fully loaded native model without its instructions.
                try {
                    runtime.cleanUp()
                } catch (cleanup: Exception) {
                    failure.addSuppressed(cleanup)
                }
                if (failure is UnsupportedArchitectureException) throw unsupported()
                throw failure
            }

            engine = runtime
            if (identity == installedModelFingerprint(kind)) {
                loaded = requested
                Timber.d("Loaded local model %s in %d ms", kind, (System.nanoTime() - started) / 1_000_000)
                return runtime
            }
            runtime.cleanUp()
        }
        throw missing(kind)
    }

    private fun configure(kind: LlmModelKind) {
        Os.setenv(LocalLlmAccelerationPolicy.VULKAN_OFFLOAD_ENV, LocalLlmAccelerationPolicy.nativeFlag(kind), true)
        LocalLlmSamplingPolicy.nativeEnvironment(kind).forEach { (name, value) ->
            Os.setenv(name, value, true)
        }
        val threads = LocalLlmThreadPolicy.select(
            CpuThreadPolicy.availableProcessors(),
            BuildConfig.LOCAL_LLM_GENERATION_THREADS,
        )
        LocalLlmThreadPolicy.nativeEnvironment(threads).forEach { (name, value) -> Os.setenv(name, value, true) }
    }

    private fun unsupported() = LlmModelNotReadyException(context.getString(R.string.err_llm_device_unsupported))

    private fun missing(kind: LlmModelKind) =
        LlmModelNotReadyException(context.getString(R.string.err_llm_not_ready, kind.displayName))

    fun touch() = scheduleIdleRelease(IDLE_TIMEOUT_MS)

    /** Stop requests queue behind native work without blocking the service main thread. */
    fun releaseWhenIdle() = scheduleIdleRelease(0)

    private fun scheduleIdleRelease(delayMillis: Long) {
        synchronized(idleLock) {
            val session = loaded ?: return
            idleJob?.cancel()
            val generation = ++idleGeneration
            idleJob = idleScope.launch {
                if (delayMillis > 0) delay(delayMillis)
                lifecycleGate.withSession {
                    val expires = synchronized(idleLock) {
                        if (generation == idleGeneration && loaded === session) {
                            loaded = null
                            idleJob = null
                            true
                        } else {
                            false
                        }
                    }
                    if (expires) {
                        try {
                            engine?.cleanUp()
                        } catch (failure: Exception) {
                            engine = null
                            Timber.w(failure, "Local model idle cleanup failed")
                        }
                    }
                }
            }
        }
    }

    suspend fun unload() = lifecycleGate.withSession {
        release()
    }

    private fun release() {
        val hadModel = loaded != null
        loaded = null
        cancelIdle()
        if (hadModel) engine?.cleanUp()
    }

    private fun cancelIdle() {
        synchronized(idleLock) {
            idleGeneration++
            idleJob?.cancel()
            idleJob = null
        }
    }

    companion object {
        const val IDLE_TIMEOUT_MS = 5 * 60 * 1000L
    }
}

internal enum class LlamaEngineLoadPreparation { LOAD, RESET_THEN_LOAD }

internal fun llamaEngineLoadPreparation(state: InferenceEngine.State): LlamaEngineLoadPreparation =
    when (state) {
        InferenceEngine.State.ModelReady, is InferenceEngine.State.Error -> LlamaEngineLoadPreparation.RESET_THEN_LOAD
        else -> LlamaEngineLoadPreparation.LOAD
    }
