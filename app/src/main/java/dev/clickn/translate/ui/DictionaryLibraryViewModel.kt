// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dev.clickn.translate.data.DictionaryLookupMode
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.dictionary.DictionaryPackId
import dev.clickn.translate.dictionary.DictionaryPackInstallResult
import dev.clickn.translate.dictionary.DictionaryPackInstaller
import dev.clickn.translate.dictionary.DictionaryPackStatus
import dev.clickn.translate.dictionary.supportsOnlineDictionaryLookup
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

@HiltViewModel
class DictionaryLibraryViewModel @Inject constructor(
    private val settingsRepository: SettingsRepository,
    private val installer: DictionaryPackInstaller,
) : ViewModel() {
    val settings: StateFlow<Settings> = settingsRepository.settings.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = Settings(),
    )

    private val inventory = MutableStateFlow<List<DictionaryPackStatus>>(emptyList())
    private val inventoryLock = Mutex()
    val packStatuses: StateFlow<List<DictionaryPackStatus>> = inventory

    init { refresh() }

    fun refresh() {
        viewModelScope.launch { inventoryLock.withLock { inventory.value = installer.statuses() } }
    }

    suspend fun selectMode(mode: DictionaryLookupMode): Boolean {
        var accepted = false
        settingsRepository.update { current ->
            accepted = mode != DictionaryLookupMode.ONLINE || supportsOnlineDictionaryLookup(current.translatorEngine)
            if (accepted) current.copy(dictionaryLookupMode = mode) else current
        }
        return accepted
    }

    fun setTapLookupEnabled(enabled: Boolean) {
        viewModelScope.launch {
            settingsRepository.update { it.copy(dictionaryTapLookupEnabled = enabled) }
        }
    }

    suspend fun importPack(uri: Uri, id: DictionaryPackId): DictionaryPackInstallResult = inventoryLock.withLock {
        val result = installer.importPack(uri, id)
        if (result is DictionaryPackInstallResult.Success) inventory.value = installer.statuses()
        result
    }

    suspend fun deletePack(id: DictionaryPackId): Boolean = inventoryLock.withLock {
        val removed = installer.delete(id)
        inventory.value = installer.statuses()
        removed
    }
}
