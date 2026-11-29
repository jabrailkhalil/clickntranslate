// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dev.clickn.translate.appcontext.ForegroundApp
import dev.clickn.translate.appcontext.ForegroundAppResolver
import dev.clickn.translate.appcontext.InstalledAppCatalog
import dev.clickn.translate.appcontext.SelectableApp
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.glossary.GlossaryTermEntity
import dev.clickn.translate.glossary.GlossaryImportCommitResult
import dev.clickn.translate.glossary.GlossaryImportConflictPolicy
import dev.clickn.translate.glossary.TranslationGlossaryRepository
import dev.clickn.translate.translate.TranslationMemoryRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import dev.clickn.translate.data.Settings
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.shareIn
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

@HiltViewModel
class GlossaryViewModel @Inject constructor(
    private val glossaryRepository: TranslationGlossaryRepository,
    private val foregroundAppResolver: ForegroundAppResolver,
    private val installedAppCatalog: InstalledAppCatalog,
    private val settingsRepository: SettingsRepository,
    private val translationMemoryRepository: TranslationMemoryRepository,
) : ViewModel() {

    val terms = glossaryRepository.observeAll().stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = emptyList(),
    )

    val memories = translationMemoryRepository.observeAll().stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = emptyList(),
    )

    private val switches = GlossarySwitchStates(settingsRepository.settings, viewModelScope)
    val sourcePreservationEnabled = switches.preserveSource
    val mangaSoundsEnabled = switches.mangaSounds
    val glossaryEnabled = switches.glossary
    val memoryEnabled = switches.memory

    fun setMangaSoundsEnabled(enabled: Boolean) {
        viewModelScope.launch { settingsRepository.update { it.copy(mangaSoundEffectsEnabled = enabled) } }
    }

    suspend fun currentApp(): ForegroundApp? {
        val settings = settingsRepository.get()
        return foregroundAppResolver.resolve(settings.foregroundAppDetectionMode)
    }

    fun setGlossaryEnabled(enabled: Boolean) {
        viewModelScope.launch {
            settingsRepository.update { it.copy(translationGlossaryEnabled = enabled) }
        }
    }

    fun setMemoryEnabled(enabled: Boolean) {
        viewModelScope.launch {
            settingsRepository.update { it.copy(translationMemoryEnabled = enabled) }
        }
    }

    suspend fun defaultLanguages(): Pair<String, String> {
        val settings = settingsRepository.get()
        return settings.sourceLang to settings.targetLang
    }

    suspend fun selectableApps(): List<SelectableApp> = installedAppCatalog.launchableApps()

    suspend fun upsert(term: GlossaryTermEntity): Long = glossaryRepository.upsert(term)

    suspend fun findConflict(term: GlossaryTermEntity): GlossaryTermEntity? =
        glossaryRepository.findConflict(term)

    suspend fun overwriteConflict(term: GlossaryTermEntity): Long =
        glossaryRepository.overwriteConflict(term)

    suspend fun importTerms(
        terms: List<GlossaryTermEntity>,
        conflictPolicy: GlossaryImportConflictPolicy,
    ): GlossaryImportCommitResult = glossaryRepository.importUserTerms(terms, conflictPolicy)

    suspend fun delete(id: Long) = glossaryRepository.delete(id)

    fun setSourcePreservationEnabled(enabled: Boolean) {
        viewModelScope.launch {
            settingsRepository.update { settings ->
                settings.copy(sourcePreservationEnabled = enabled)
            }
        }
    }

    suspend fun updateMemory(
        id: Long,
        correctedSource: String,
        correctedTranslation: String,
    ): Boolean = translationMemoryRepository.updateCorrection(
        id = id,
        correctedSource = correctedSource,
        correctedTranslation = correctedTranslation,
    )

    suspend fun deleteMemory(id: Long) = translationMemoryRepository.delete(id)
}

internal class GlossarySwitchStates(settings: Flow<Settings>, scope: CoroutineScope) {
    private data class Flags(
        val preserveSource: Boolean,
        val mangaSounds: Boolean,
        val glossary: Boolean,
        val memory: Boolean,
    )

    // The four UI controls share one read of the encrypted settings snapshot.
    private val flags = settings.map {
        Flags(it.sourcePreservationEnabled, it.mangaSoundEffectsEnabled, it.translationGlossaryEnabled, it.translationMemoryEnabled)
    }.distinctUntilChanged().shareIn(scope, SharingStarted.WhileSubscribed(), replay = 1)

    private val lifetime = SharingStarted.WhileSubscribed(5_000)
    val preserveSource: StateFlow<Boolean?> = flags.map { it.preserveSource }.stateIn(scope, lifetime, null)
    val mangaSounds = flags.map { it.mangaSounds }.stateIn(scope, lifetime, false)
    val glossary: StateFlow<Boolean?> = flags.map { it.glossary }.stateIn(scope, lifetime, null)
    val memory: StateFlow<Boolean?> = flags.map { it.memory }.stateIn(scope, lifetime, null)
}
