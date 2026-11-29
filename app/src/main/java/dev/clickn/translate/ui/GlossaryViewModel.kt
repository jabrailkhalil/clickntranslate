package dev.clickn.translate.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import dev.clickn.translate.appcontext.ForegroundApp
import dev.clickn.translate.appcontext.ForegroundAppResolver
import dev.clickn.translate.appcontext.InstalledAppCatalog
import dev.clickn.translate.appcontext.SelectableApp
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.glossary.GlossaryImportCommitResult
import dev.clickn.translate.glossary.GlossaryImportConflictPolicy
import dev.clickn.translate.glossary.GlossaryTermEntity
import dev.clickn.translate.glossary.TranslationGlossaryRepository
import dev.clickn.translate.translate.TranslationMemoryRepository
import javax.inject.Inject
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.shareIn
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

private val libraryScreenLifetime = SharingStarted.WhileSubscribed(stopTimeoutMillis = 5_000)

@HiltViewModel
class GlossaryViewModel @Inject constructor(
    private val glossaryRepository: TranslationGlossaryRepository,
    private val foregroundAppResolver: ForegroundAppResolver,
    private val installedAppCatalog: InstalledAppCatalog,
    private val settingsRepository: SettingsRepository,
    private val translationMemoryRepository: TranslationMemoryRepository,
) : ViewModel() {
    private fun <T> libraryRows(changes: Flow<List<T>>): StateFlow<List<T>> =
        changes.stateIn(viewModelScope, libraryScreenLifetime, emptyList())

    val terms = libraryRows(glossaryRepository.observeAll())
    val memories = libraryRows(translationMemoryRepository.observeAll())

    private val switches = GlossarySwitchStates(settingsRepository.settings, viewModelScope)
    val glossaryEnabled = switches.glossary
    val memoryEnabled = switches.memory
    val sourcePreservationEnabled = switches.preserveSource
    val mangaSoundsEnabled = switches.mangaSounds

    private fun changeSetting(edit: (Settings) -> Settings) {
        viewModelScope.launch { settingsRepository.update(edit) }
    }
    fun setSourcePreservationEnabled(enabled: Boolean) = changeSetting { it.copy(sourcePreservationEnabled = enabled) }
    fun setMangaSoundsEnabled(enabled: Boolean) = changeSetting { it.copy(mangaSoundEffectsEnabled = enabled) }
    fun setGlossaryEnabled(enabled: Boolean) = changeSetting { it.copy(translationGlossaryEnabled = enabled) }
    fun setMemoryEnabled(enabled: Boolean) = changeSetting { it.copy(translationMemoryEnabled = enabled) }

    internal suspend fun loadEditorContext(): GlossaryEditorContext =
        readGlossaryEditorContext(settingsRepository::get, foregroundAppResolver::resolve)

    suspend fun selectableApps(): List<SelectableApp> = installedAppCatalog.launchableApps()

    suspend fun findConflict(term: GlossaryTermEntity) = glossaryRepository.findConflict(term)
    suspend fun overwriteConflict(term: GlossaryTermEntity) = glossaryRepository.overwriteConflict(term)
    suspend fun upsert(term: GlossaryTermEntity) = glossaryRepository.upsert(term)
    suspend fun delete(id: Long) = glossaryRepository.delete(id)
    suspend fun importTerms(terms: List<GlossaryTermEntity>, conflictPolicy: GlossaryImportConflictPolicy): GlossaryImportCommitResult =
        glossaryRepository.importUserTerms(terms, conflictPolicy)

    suspend fun deleteMemory(id: Long) = translationMemoryRepository.delete(id)
    suspend fun updateMemory(id: Long, correctedSource: String, correctedTranslation: String): Boolean =
        translationMemoryRepository.updateCorrection(id, correctedSource, correctedTranslation)
}

internal data class GlossaryEditorContext(val source: String, val target: String, val app: ForegroundApp?)

internal suspend fun readGlossaryEditorContext(
    preferences: suspend () -> Settings,
    foreground: suspend (dev.clickn.translate.data.ForegroundAppDetectionMode) -> ForegroundApp?,
): GlossaryEditorContext {
    val saved = preferences()
    val app = try {
        foreground(saved.foregroundAppDetectionMode)
    } catch (cancelled: kotlinx.coroutines.CancellationException) {
        throw cancelled
    } catch (unavailable: Exception) {
        timber.log.Timber.w(unavailable, "Foreground app unavailable while opening glossary")
        null
    }
    return GlossaryEditorContext(saved.sourceLang, saved.targetLang, app)
}

internal class GlossarySwitchStates(settings: Flow<Settings>, private val scope: CoroutineScope) {
    private data class Flags(val preserve: Boolean, val sounds: Boolean, val glossary: Boolean, val memory: Boolean)

    // Cache just the visible booleans; a full Settings snapshot can include API credentials.
    private val source = settings.map { current ->
        Flags(current.sourcePreservationEnabled, current.mangaSoundEffectsEnabled,
              current.translationGlossaryEnabled, current.translationMemoryEnabled)
    }.distinctUntilChanged().shareIn(scope, SharingStarted.WhileSubscribed(), replay = 1)

    private fun <T> observe(initial: T, read: (Flags) -> T): StateFlow<T> =
        source.map { read(it) }.stateIn(scope, libraryScreenLifetime, initial)

    val preserveSource = observe<Boolean?>(null, Flags::preserve)
    val mangaSounds = observe(false, Flags::sounds)
    val glossary = observe<Boolean?>(null, Flags::glossary)
    val memory = observe<Boolean?>(null, Flags::memory)
}
