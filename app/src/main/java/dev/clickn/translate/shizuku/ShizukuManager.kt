// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.shizuku

import android.content.pm.PackageManager
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.CancellationException
import rikka.shizuku.Shizuku
import timber.log.Timber
import kotlin.coroutines.resume

/** State confirmed on one Binder connection must not leak into its replacement. */
internal class BinderPrivilegeStatus(initial: Boolean) {
    private var generation = 0L
    private val connection = MutableStateFlow(initial)
    private val privilege = MutableStateFlow(false)
    val alive: StateFlow<Boolean> = connection.asStateFlow()
    val shell: StateFlow<Boolean> = privilege.asStateFlow()

    @Synchronized fun changed(connected: Boolean) {
        generation++
        privilege.value = false
        connection.value = connected
    }

    @Synchronized fun ticket(): Long = generation

    @Synchronized fun observed(ticket: Long, connected: Boolean, authorized: Boolean) {
        if (ticket != generation) return
        if (!connected) privilege.value = false
        connection.value = connected
        privilege.value = connected && authorized
    }

    @Synchronized fun denied() { privilege.value = false }
}

@Singleton
class ShizukuManager @Inject constructor() {
    private val state = BinderPrivilegeStatus(isServiceRunning())
    val binderAlive get() = state.alive
    val shellPrivilegeOk get() = state.shell

    private val callbacks = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val verification = Mutex()
    private val permissionMutex = Mutex()
    private val permissionRequests = AtomicInteger(0xC4A)

    init {
        // Sticky delivery covers a connection arriving between the synchronous probe and registration.
        runCatching {
            Shizuku.addBinderDeadListener { state.changed(false) }
            Shizuku.addBinderReceivedListenerSticky {
                state.changed(true)
                refreshShellPrivilege()
            }
        }
    }

    fun isServiceRunning() = runCatching { Shizuku.pingBinder() }.getOrDefault(false)

    fun hasPermission() = isServiceRunning() && runCatching {
        Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED
    }.getOrDefault(false)

    fun refreshShellPrivilege() { callbacks.launch { verifyShellPrivilegeAsync() } }

    suspend fun verifyShellPrivilegeAsync() = withContext(Dispatchers.IO) {
        verification.withLock {
            val ticket = state.ticket()
            val authorized = hasPermission() && runCatching {
                when (Shizuku.getUid()) { 0, 2000 -> true; else -> false }
            }.getOrDefault(false)
            state.observed(ticket, isServiceRunning(), authorized && hasPermission())
        }
    }

    suspend fun ensureReady(): Boolean {
        if (requestPermission()) {
            verifyShellPrivilegeAsync()
            return shellPrivilegeOk.value
        }
        return false
    }

    suspend fun grantOverlayPermission(packageName: String, user: String = "current"): Boolean =
        executePermissionCommand(overlayPermissionAppOpsCommand(packageName, user)) != null

    internal suspend fun executeSettingsCommand(command: Array<String>): String? {
        // This adapter only owns the current profile's accessibility-service list.
        require(command.size in 6..7 && command[0] == "settings" && command[1] == "--user" &&
            command[2].toIntOrNull()?.let { it >= 0 } == true && command[4] == "secure" &&
            command[5] == "enabled_accessibility_services" &&
            (command[3] == "get" && command.size == 6 || command[3] == "put" && command.size == 7))
        return executePermissionCommand(command)
    }

    private suspend fun executePermissionCommand(command: Array<String>): String? = withContext(Dispatchers.IO) {
        if (!shellPrivilegeOk.value || !hasPermission()) return@withContext null
        val ticket = state.ticket()
        try {
            val process = openProcess(command) ?: return@withContext null
            val reply = runPermissionCommand(process)
            if (reply == null || reply.exitCode != 0 || ticket != state.ticket()) null else reply.output
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (error: Exception) {
            Timber.w(error, "Shizuku permission request failed: %s", command.first())
            null
        }
    }

    private fun openProcess(arguments: Array<String>): Process? =
        processMethod?.invoke(null, arguments, null, null) as? Process

    private companion object {
        // Older Shizuku clients expose this direct-argv overload only on the binary API.
        val processMethod by lazy {
            runCatching {
                Shizuku::class.java.getDeclaredMethod("newProcess", Array<String>::class.java,
                    Array<String>::class.java, String::class.java).apply { isAccessible = true }
            }.getOrNull()
        }
    }

    suspend fun requestPermission(): Boolean = permissionMutex.withLock {
        withContext(Dispatchers.Main.immediate) {
            if (!isServiceRunning()) return@withContext false
            if (hasPermission()) return@withContext true
            // The official API uses this value for "deny and do not ask again".
            if (runCatching { Shizuku.shouldShowRequestPermissionRationale() }.getOrDefault(true)) {
                return@withContext false
            }
            // A canceled request's late reply must not satisfy the next request.
            val request = permissionRequests.getAndIncrement()
            var removeListeners: (() -> Unit)? = null
            try {
                suspendCancellableCoroutine { continuation ->
                    val delivered = AtomicBoolean(false)
                    fun finish(granted: Boolean) {
                        if (!delivered.compareAndSet(false, true)) return
                        if (!granted) state.denied()
                        continuation.resume(granted)
                    }
                    val permission = Shizuku.OnRequestPermissionResultListener { code, result ->
                        if (code == request) finish(result == PackageManager.PERMISSION_GRANTED)
                    }
                    val death = Shizuku.OnBinderDeadListener { finish(false) }
                    removeListeners = {
                        runCatching { Shizuku.removeRequestPermissionResultListener(permission) }
                        runCatching { Shizuku.removeBinderDeadListener(death) }
                        Unit
                    }
                    Shizuku.addRequestPermissionResultListener(permission)
                    Shizuku.addBinderDeadListener(death)
                    if (continuation.isActive && isServiceRunning()) Shizuku.requestPermission(request)
                    else finish(false)
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                state.denied()
                false
            } finally {
                // Cleanup on the main dispatcher also covers cancellation or partial listener registration.
                removeListeners?.invoke()
            }
        }
    }
}
