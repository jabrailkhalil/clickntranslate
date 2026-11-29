// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.HelpOutline
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Apps
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.hilt.navigation.compose.hiltViewModel
import dev.clickn.translate.R
import dev.clickn.translate.appcontext.ForegroundApp
import dev.clickn.translate.appcontext.SELECTABLE_APP_ICON_SIZE_DP
import dev.clickn.translate.appcontext.SelectableApp
import dev.clickn.translate.appcontext.SelectableAppPolicy
import dev.clickn.translate.data.Languages
import dev.clickn.translate.glossary.GlossaryTermCategory
import dev.clickn.translate.glossary.GlossaryTermEntity
import dev.clickn.translate.glossary.normalizeGlossaryTerm
import dev.clickn.translate.translate.TranslationMemoryEntity
import kotlinx.coroutines.launch

private data class PendingGlossaryConflict(
    val pending: GlossaryTermEntity,
    val existing: GlossaryTermEntity,
)

private enum class TranslationLibraryTab {
    MODES,
    TERMS,
    PRESERVE_SOURCE,
    MEMORY,
}

private enum class GlossaryAddRoute {
    SINGLE,
    BATCH,
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GlossaryScreen(
    onBack: () -> Unit,
    viewModel: GlossaryViewModel = hiltViewModel(),
) {
    val scope = rememberCoroutineScope()
    val terms by viewModel.terms.collectAsState()
    val memories by viewModel.memories.collectAsState()
    val sourcePreservationEnabled by viewModel.sourcePreservationEnabled.collectAsState()
    val glossaryEnabled by viewModel.glossaryEnabled.collectAsState()
    val memoryEnabled by viewModel.memoryEnabled.collectAsState()
    val mangaSoundsEnabled by viewModel.mangaSoundsEnabled.collectAsState()
    var selectedTab by rememberSaveable { mutableStateOf(TranslationLibraryTab.MODES) }
    var currentApp by remember { mutableStateOf<ForegroundApp?>(null) }
    var defaultLanguages by remember { mutableStateOf("auto" to dev.clickn.translate.data.defaultTranslationTarget()) }
    var selectableApps by remember { mutableStateOf<List<SelectableApp>>(emptyList()) }
    var appsLoaded by remember { mutableStateOf(false) }
    val appsLoading = !appsLoaded
    var editingId by rememberSaveable { mutableStateOf<Long?>(null) }
    val editing = remember(terms, editingId) { editingId?.let { id -> terms.firstOrNull { it.id == id } } }
    var showEditor by rememberSaveable { mutableStateOf(false) }
    var showHelp by rememberSaveable { mutableStateOf(false) }
    var showFilter by rememberSaveable { mutableStateOf(false) }
    var showMemoryFilter by rememberSaveable { mutableStateOf(false) }
    var listFilter by remember { mutableStateOf(GlossaryListFilter()) }
    var preservationFilter by remember { mutableStateOf(GlossaryListFilter()) }
    var editingPreservation by rememberSaveable { mutableStateOf(false) }
    var memoryQuery by rememberSaveable { mutableStateOf("") }
    var pendingDelete by remember { mutableStateOf<GlossaryTermEntity?>(null) }
    var pendingConflict by remember { mutableStateOf<PendingGlossaryConflict?>(null) }
    var saveInProgress by remember { mutableStateOf(false) }
    var addRoute by rememberSaveable { mutableStateOf<GlossaryAddRoute?>(null) }
    var addMenuExpanded by rememberSaveable { mutableStateOf(false) }

    val categoryLabels = mapOf(
        GlossaryTermCategory.PERSON to stringResource(R.string.glossary_category_person),
        GlossaryTermCategory.PLACE to stringResource(R.string.glossary_category_place),
        GlossaryTermCategory.ORGANIZATION to stringResource(R.string.glossary_category_organization),
        GlossaryTermCategory.TERM to stringResource(R.string.glossary_category_term),
        GlossaryTermCategory.PRESERVE_SOURCE to
            stringResource(R.string.source_preservation_category),
    )
    val globalScopeLabel = stringResource(R.string.glossary_scope_global)
    val (preservationTerms, glossaryTerms) = remember(terms) {
        terms.partition { it.category == GlossaryTermCategory.PRESERVE_SOURCE }
    }
    val visibleTerms = remember(glossaryTerms, listFilter, categoryLabels, globalScopeLabel) {
        GlossaryListFilterPolicy.filter(
            terms = glossaryTerms,
            filter = listFilter,
            categoryLabels = categoryLabels,
            globalScopeLabel = globalScopeLabel,
        )
    }
    val visiblePreservationTerms = remember(
        preservationTerms,
        preservationFilter,
        categoryLabels,
        globalScopeLabel,
    ) {
        GlossaryListFilterPolicy.filter(
            terms = preservationTerms,
            filter = preservationFilter,
            categoryLabels = categoryLabels,
            globalScopeLabel = globalScopeLabel,
        )
    }

    LaunchedEffect(Unit) {
        currentApp = viewModel.currentApp()
        defaultLanguages = viewModel.defaultLanguages()
    }
    val needsAppList = showEditor || addRoute != null
    LaunchedEffect(needsAppList) {
        if (!needsAppList || appsLoaded) return@LaunchedEffect
        selectableApps = try {
            viewModel.selectableApps()
        } catch (cancelled: kotlinx.coroutines.CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            emptyList()
        }
        appsLoaded = true
    }
    LaunchedEffect(selectedTab) {
        addMenuExpanded = false
    }
    if (addRoute == GlossaryAddRoute.SINGLE) {
        GlossaryAddScreen(
            currentApp = currentApp,
            selectableApps = selectableApps,
            appsLoading = appsLoading,
            defaultSourceLang = defaultLanguages.first,
            defaultTargetLang = defaultLanguages.second,
            viewModel = viewModel,
            onBack = { addRoute = null },
        )
        return
    }
    if (addRoute == GlossaryAddRoute.BATCH) {
        GlossaryImportScreen(
            existingTerms = glossaryTerms,
            currentApp = currentApp,
            selectableApps = selectableApps,
            appsLoading = appsLoading,
            defaultSourceLang = defaultLanguages.first,
            defaultTargetLang = defaultLanguages.second,
            viewModel = viewModel,
            onBack = { addRoute = null },
        )
        return
    }

    fun navigateUp() {
        when {
            addMenuExpanded -> addMenuExpanded = false
            selectedTab != TranslationLibraryTab.MODES -> selectedTab = TranslationLibraryTab.MODES
            else -> onBack()
        }
    }
    BackHandler(onBack = ::navigateUp)

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        topBar = {
            TopAppBar(
                title = {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(stringResource(R.string.glossary_title))
                        IconButton(
                            onClick = { showHelp = true },
                            modifier = Modifier.size(40.dp),
                        ) {
                            Icon(
                                Icons.AutoMirrored.Outlined.HelpOutline,
                                stringResource(R.string.translation_library_help),
                                modifier = Modifier.size(20.dp),
                            )
                        }
                    }
                },
                navigationIcon = {
                    IconButton(onClick = ::navigateUp) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.common_back))
                    }
                },
                actions = {
                    if (selectedTab != TranslationLibraryTab.MODES) IconButton(
                        onClick = {
                            when (selectedTab) {
                                TranslationLibraryTab.MODES -> Unit
                                TranslationLibraryTab.TERMS -> showFilter = true
                                TranslationLibraryTab.PRESERVE_SOURCE -> showFilter = true
                                TranslationLibraryTab.MEMORY -> showMemoryFilter = true
                            }
                        },
                    ) {
                        val filterActive = when (selectedTab) {
                            TranslationLibraryTab.MODES -> false
                            TranslationLibraryTab.TERMS -> listFilter.isActive
                            TranslationLibraryTab.PRESERVE_SOURCE -> preservationFilter.isActive
                            TranslationLibraryTab.MEMORY -> memoryQuery.isNotBlank()
                        }
                        Icon(
                            Icons.Default.Search,
                            stringResource(
                                if (selectedTab == TranslationLibraryTab.MEMORY)
                                    R.string.translation_memory_filter
                                else R.string.glossary_filter
                            ),
                            tint = if (filterActive) {
                                MaterialTheme.colorScheme.primary
                            } else {
                                MaterialTheme.colorScheme.onSurface
                            },
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                ),
            )
        },
        floatingActionButton = {
            when (selectedTab) {
                TranslationLibraryTab.MODES -> Unit
                TranslationLibraryTab.TERMS -> GlossaryAddFabMenu(
                    expanded = addMenuExpanded,
                    onExpandedChange = { addMenuExpanded = it },
                    onSingleAdd = {
                        addMenuExpanded = false
                        addRoute = GlossaryAddRoute.SINGLE
                    },
                    onBatchImport = {
                        addMenuExpanded = false
                        addRoute = GlossaryAddRoute.BATCH
                    },
                )
                TranslationLibraryTab.PRESERVE_SOURCE -> {
                    FloatingActionButton(onClick = {
                        editingId = null
                        editingPreservation = true
                        showEditor = true
                    }) {
                        Icon(Icons.Default.Add, stringResource(R.string.glossary_add))
                    }
                }
                TranslationLibraryTab.MEMORY -> Unit
            }
        },
    ) { padding ->
        Box(modifier = Modifier.fillMaxSize().padding(padding)) {
            Column(modifier = Modifier.fillMaxSize()) {
            when (selectedTab) {
                TranslationLibraryTab.MODES -> GlossaryModesPane(
                    glossaryEnabled == true, memoryEnabled == true, sourcePreservationEnabled == true,
                    glossaryTerms.size, memories.size, preservationTerms.size,
                    viewModel::setGlossaryEnabled, viewModel::setMemoryEnabled,
                    viewModel::setSourcePreservationEnabled,
                    onTerms = { selectedTab = TranslationLibraryTab.TERMS },
                    onMemory = { selectedTab = TranslationLibraryTab.MEMORY },
                    onPreservation = { selectedTab = TranslationLibraryTab.PRESERVE_SOURCE },
                )
                TranslationLibraryTab.TERMS -> LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    glossaryEnabled?.let { enabled ->
                        item(key = "glossary-master") {
                            SourcePreservationMasterCard(
                                disableAll = !enabled,
                                onDisableAllChange = { viewModel.setGlossaryEnabled(!it) },
                                labelRes = R.string.translation_library_disable_all,
                                descriptionRes = null,
                            )
                        }
                    }
                    if (visibleTerms.isEmpty()) {
                        item {
                            Text(
                                text = stringResource(
                                    if (glossaryTerms.isEmpty()) {
                                        R.string.glossary_empty
                                    } else {
                                        R.string.glossary_filter_empty
                                    }
                                ),
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.fillMaxWidth().padding(24.dp),
                            )
                        }
                    }
                    items(visibleTerms, key = GlossaryTermEntity::id) { term ->
                        GlossaryTermCard(
                            term = term,
                            onEdit = {
                                editingId = term.id
                                editingPreservation = false
                                showEditor = true
                            },
                            onDelete = { pendingDelete = term },
                        )
                    }
                }
                TranslationLibraryTab.PRESERVE_SOURCE -> LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    sourcePreservationEnabled?.let { enabled ->
                        item(key = "source-preservation-master") {
                            SourcePreservationMasterCard(
                                disableAll = !enabled,
                                onDisableAllChange = { disableAll ->
                                    viewModel.setSourcePreservationEnabled(!disableAll)
                                },
                            )
                        }
                    }
                    item(key = "manga-sounds-pack") {
                        GlossaryModeCard(R.string.library_manga_pack, R.string.library_manga_pack_body,
                            mangaSoundsEnabled, viewModel::setMangaSoundsEnabled, null)
                    }
                    if (visiblePreservationTerms.isEmpty()) {
                        item {
                            Text(
                                text = stringResource(
                                    if (preservationTerms.isEmpty()) {
                                        R.string.source_preservation_empty
                                    } else {
                                        R.string.glossary_filter_empty
                                    }
                                ),
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.fillMaxWidth().padding(24.dp),
                            )
                        }
                    }
                    items(visiblePreservationTerms, key = GlossaryTermEntity::id) { term ->
                        GlossaryTermCard(
                            term = term,
                            onEdit = {
                                editingId = term.id
                                editingPreservation = true
                                showEditor = true
                            },
                            onDelete = { pendingDelete = term },
                        )
                    }
                }
                TranslationLibraryTab.MEMORY -> TranslationMemoryPane(
                    masterSwitch = {
                        memoryEnabled?.let { enabled ->
                            SourcePreservationMasterCard(
                                disableAll = !enabled,
                                onDisableAllChange = { viewModel.setMemoryEnabled(!it) },
                                labelRes = R.string.translation_library_disable_all,
                                descriptionRes = null,
                            )
                        }
                    },
                    entries = memories,
                    query = memoryQuery,
                    onUpdate = { id, correctedSource, correctedTranslation ->
                        scope.launch {
                            viewModel.updateMemory(id, correctedSource, correctedTranslation)
                        }
                    },
                    onDelete = { id ->
                        scope.launch { viewModel.deleteMemory(id) }
                    },
                )
            }
            }
            if (addMenuExpanded) {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .clickable(
                            interactionSource = remember { MutableInteractionSource() },
                            indication = null,
                        ) { addMenuExpanded = false },
                )
            }
        }
    }

    if (showHelp) {
        TranslationLibraryHelpDialog(onDismiss = { showHelp = false })
    }

    if (showEditor && (editingId == null || editing != null)) {
        GlossaryTermEditor(
            existing = editing,
            currentApp = currentApp,
            selectableApps = selectableApps,
            appsLoading = appsLoading,
            defaultSourceLang = defaultLanguages.first,
            defaultTargetLang = defaultLanguages.second,
            saving = saveInProgress,
            sourcePreservationMode = editingPreservation,
            onDismiss = { showEditor = false },
            onSave = { term ->
                if (saveInProgress) return@GlossaryTermEditor
                saveInProgress = true
                scope.launch {
                    try {
                        val conflict = viewModel.findConflict(term)
                        if (conflict == null) {
                            viewModel.upsert(term)
                            showEditor = false
                        } else {
                            pendingConflict = PendingGlossaryConflict(term, conflict)
                        }
                    } finally {
                        saveInProgress = false
                    }
                }
            },
        )
    }

    if (showFilter) {
        val filteringPreservation = selectedTab == TranslationLibraryTab.PRESERVE_SOURCE
        GlossaryFilterDialog(
            terms = if (filteringPreservation) preservationTerms else glossaryTerms,
            initial = if (filteringPreservation) preservationFilter else listFilter,
            categoryLabels = categoryLabels,
            availableCategories = if (filteringPreservation) {
                listOf(GlossaryTermCategory.PRESERVE_SOURCE)
            } else {
                GlossaryTermCategory.entries.filterNot {
                    it == GlossaryTermCategory.PRESERVE_SOURCE
                }
            },
            globalScopeLabel = globalScopeLabel,
            onDismiss = { showFilter = false },
            onApply = {
                if (filteringPreservation) preservationFilter = it else listFilter = it
                showFilter = false
            },
        )
    }

    if (showMemoryFilter) {
        TranslationMemoryFilterDialog(
            entries = memories,
            initialQuery = memoryQuery,
            onDismiss = { showMemoryFilter = false },
            onApply = {
                memoryQuery = it
                showMemoryFilter = false
            },
        )
    }

    pendingDelete?.let { term ->
        GlossaryConfirmationDialog(
            title = stringResource(
                if (term.category == GlossaryTermCategory.PRESERVE_SOURCE)
                    R.string.source_preservation_delete_title
                else R.string.glossary_delete_confirm_title
            ),
            message = if (term.category == GlossaryTermCategory.PRESERVE_SOURCE) {
                stringResource(R.string.source_preservation_delete_message, term.sourceTerm)
            } else {
                stringResource(
                    R.string.glossary_delete_confirm_message,
                    term.sourceTerm,
                    term.targetTerm,
                )
            },
            confirmLabel = stringResource(R.string.glossary_delete),
            destructive = true,
            onDismiss = { pendingDelete = null },
            onConfirm = {
                pendingDelete = null
                scope.launch { viewModel.delete(term.id) }
            },
        )
    }

    pendingConflict?.let { conflict ->
        GlossaryConfirmationDialog(
            title = stringResource(R.string.glossary_duplicate_title),
            message = stringResource(
                R.string.glossary_duplicate_message,
                conflict.existing.sourceTerm,
                conflict.existing.targetTerm,
                conflict.pending.targetTerm,
            ),
            confirmLabel = stringResource(R.string.glossary_duplicate_overwrite),
            destructive = false,
            onDismiss = { pendingConflict = null },
            onConfirm = {
                pendingConflict = null
                saveInProgress = true
                scope.launch {
                    try {
                        viewModel.overwriteConflict(conflict.pending)
                        showEditor = false
                    } finally {
                        saveInProgress = false
                    }
                }
            },
        )
    }
}

@Composable
private fun GlossaryAddFabMenu(
    expanded: Boolean,
    onExpandedChange: (Boolean) -> Unit,
    onSingleAdd: () -> Unit,
    onBatchImport: () -> Unit,
) {
    Column(
        horizontalAlignment = Alignment.End,
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        AnimatedVisibility(
            visible = expanded,
            enter = fadeIn() + slideInVertically(initialOffsetY = { it / 2 }),
            exit = fadeOut() + slideOutVertically(targetOffsetY = { it / 2 }),
        ) {
            Column(
                horizontalAlignment = Alignment.End,
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                ExtendedFloatingActionButton(
                    text = { Text(stringResource(R.string.glossary_add_mode_batch)) },
                    icon = { Icon(Icons.Default.Description, contentDescription = null) },
                    onClick = onBatchImport,
                )
                ExtendedFloatingActionButton(
                    text = { Text(stringResource(R.string.glossary_add_mode_single)) },
                    icon = { Icon(Icons.Default.Edit, contentDescription = null) },
                    onClick = onSingleAdd,
                )
            }
        }
        FloatingActionButton(onClick = { onExpandedChange(!expanded) }) {
            Icon(
                imageVector = if (expanded) Icons.Default.Close else Icons.Default.Add,
                contentDescription = stringResource(
                    if (expanded) R.string.glossary_add_menu_close else R.string.glossary_add
                ),
            )
        }
    }
}

@Composable
private fun TranslationLibraryHelpDialog(onDismiss: () -> Unit) {
    LibraryDialog(stringResource(R.string.translation_library_help_title), onDismiss, footer = {
        Button(onClick = onDismiss) { Text(stringResource(R.string.translation_library_help_close)) }
    }) {
        TranslationLibraryHelpSection(R.string.translation_library_help_terms_title, R.string.translation_library_help_terms_body)
        TranslationLibraryHelpSection(R.string.translation_library_help_memory_title, R.string.translation_library_help_memory_body)
        TranslationLibraryHelpSection(R.string.translation_library_help_priority_title, R.string.translation_library_help_priority_body)
        TranslationLibraryHelpSection(R.string.translation_library_help_add_title, R.string.translation_library_help_add_body,
            illustration = { TranslationReviewHelpIllustration() })
        TranslationLibraryHelpSection(R.string.translation_library_help_manage_title, R.string.translation_library_help_manage_body)
    }
}

@Composable
private fun TranslationLibraryHelpSection(title: Int, body: Int, illustration: (@Composable () -> Unit)? = null) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(stringResource(title), style = MaterialTheme.typography.titleMedium)
        Text(stringResource(body), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        illustration?.invoke()
    }
}

@Composable
private fun LibraryDialog(
    title: String,
    close: () -> Unit,
    confirmation: Boolean = false,
    footer: @Composable () -> Unit,
    content: @Composable () -> Unit,
) {
    LibraryWindow(title, close, confirmation) {
        Column(
            Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()).padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) { content() }
        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.CenterVertically) { footer() }
    }
}

@Composable
private fun LibraryWindow(
    title: String,
    close: () -> Unit,
    confirmation: Boolean = false,
    body: @Composable ColumnScope.() -> Unit,
) {
    val base = MaterialTheme.colorScheme
    val zinc = glossaryEditorZincPalette(base.background.luminance() < 0.5f)
    val colors = base.copy(
        surface = zinc.surface, background = zinc.surface, surfaceVariant = zinc.mutedSurface,
        surfaceContainer = zinc.surface, surfaceContainerHigh = zinc.mutedSurface, surfaceContainerHighest = zinc.border,
        outlineVariant = zinc.border, outline = zinc.outline,
    )
    Dialog(onDismissRequest = close, properties = DialogProperties(usePlatformDefaultWidth = confirmation)) {
        MaterialTheme(colorScheme = colors) {
            val bounds = if (confirmation) Modifier.fillMaxWidth() else Modifier.padding(16.dp).widthIn(max = 528.dp).fillMaxWidth()
            Surface(bounds, shape = RoundedCornerShape(8.dp), color = zinc.surface,
                border = BorderStroke(1.dp, zinc.border), shadowElevation = 8.dp) {
                Column(Modifier.heightIn(max = 640.dp)) {
                    Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 8.dp, top = 8.dp, bottom = 8.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
                        if (!confirmation) IconButton(onClick = close) {
                            Icon(Icons.Default.Close, stringResource(R.string.settings_color_cancel))
                        }
                    }
                    HorizontalDivider(color = zinc.border)
                    body()
                }
            }
        }
    }
}

@Composable
private fun TranslationMemoryFilterDialog(
    entries: List<TranslationMemoryEntity>, initialQuery: String, onDismiss: () -> Unit, onApply: (String) -> Unit,
) {
    var query by rememberSaveable(initialQuery) { mutableStateOf(initialQuery) }
    val total = remember(entries, query) { TranslationMemoryListFilterPolicy.filter(entries, query).size }
    LibraryDialog(stringResource(R.string.translation_memory_filter_title), onDismiss, footer = {
        FilterActions(reset = { query = "" }, cancel = onDismiss, apply = { onApply(query) })
    }) {
        FilterSearch(query, { query = it }, R.string.translation_memory_search_hint, R.string.translation_memory_clear_search)
        ResultCount(R.string.translation_memory_filter_result_count, total)
    }
}

@Composable
private fun FilterActions(reset: () -> Unit, cancel: () -> Unit, apply: () -> Unit) {
    TextButton(onClick = reset) { Text(stringResource(R.string.glossary_filter_reset)) }
    TextButton(onClick = cancel) { Text(stringResource(R.string.settings_color_cancel)) }
    Button(onClick = apply) { Text(stringResource(R.string.glossary_filter_apply)) }
}

@Composable
private fun FilterSearch(query: String, edit: (String) -> Unit, hint: Int, clear: Int) {
    OutlinedTextField(
        value = query, onValueChange = edit, modifier = Modifier.fillMaxWidth(), singleLine = true,
        placeholder = { Text(stringResource(hint)) }, leadingIcon = { Icon(Icons.Default.Search, null) },
        trailingIcon = {
            if (query.isNotEmpty()) IconButton(onClick = { edit("") }) {
                Icon(Icons.Default.Close, stringResource(clear))
            }
        },
    )
}

@Composable
private fun ResultCount(label: Int, total: Int) {
    Text(stringResource(label, total), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun GlossaryFilterDialog(
    terms: List<GlossaryTermEntity>, initial: GlossaryListFilter,
    categoryLabels: Map<GlossaryTermCategory, String>, availableCategories: List<GlossaryTermCategory>,
    globalScopeLabel: String, onDismiss: () -> Unit, onApply: (GlossaryListFilter) -> Unit,
) {
    var query by rememberSaveable(initial.query) { mutableStateOf(initial.query) }
    var selected by rememberSaveable(initial.categories) { mutableStateOf(initial.categories.map { it.name }.toTypedArray()) }
    val categories = availableCategories.filterTo(mutableSetOf()) { it.name in selected }
    var status by rememberSaveable(initial.status) { mutableStateOf(initial.status) }
    val draft = GlossaryListFilter(query = query, categories = categories, status = status)
    val count = remember(terms, draft, categoryLabels, globalScopeLabel) {
        GlossaryListFilterPolicy.filter(terms, draft, categoryLabels, globalScopeLabel).size
    }
    LibraryDialog(stringResource(R.string.glossary_filter_title), onDismiss, footer = {
        FilterActions(reset = {
            query = ""
            selected = emptyArray()
            status = GlossaryStatusFilter.ALL
        }, cancel = onDismiss, apply = { onApply(draft) })
    }) {
        FilterSearch(query, { query = it }, R.string.glossary_filter_search_hint, R.string.glossary_app_picker_clear_search)
        Text(stringResource(R.string.glossary_filter_status), style = MaterialTheme.typography.labelLarge)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            for (choice in GlossaryStatusFilter.entries) {
                val label = when (choice) {
                    GlossaryStatusFilter.ALL -> R.string.glossary_filter_all_statuses
                    GlossaryStatusFilter.ENABLED -> R.string.glossary_status_enabled
                    GlossaryStatusFilter.DISABLED -> R.string.glossary_status_disabled
                }
                EngineChip(status, choice, stringResource(label)) { status = it }
            }
        }
        Text(stringResource(R.string.glossary_category), style = MaterialTheme.typography.labelLarge)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = categories.isEmpty(), onClick = { selected = emptyArray() },
                label = { Text(stringResource(R.string.glossary_filter_all_categories)) })
            for (category in availableCategories) {
                FilterChip(selected = category in categories, onClick = {
                    val next = if (category in categories) categories - category else categories + category
                    selected = next.map { it.name }.toTypedArray()
                }, label = { Text(categoryLabels.getValue(category)) })
            }
        }
        ResultCount(R.string.glossary_filter_result_count, count)
    }
}

@Composable
internal fun GlossaryConfirmationDialog(
    title: String, message: String, confirmLabel: String, destructive: Boolean,
    onDismiss: () -> Unit, onConfirm: () -> Unit,
) {
    LibraryDialog(title, onDismiss, confirmation = true, footer = {
        TextButton(onClick = onDismiss) { Text(stringResource(R.string.settings_color_cancel)) }
        if (destructive) DestructiveTextButton(label = confirmLabel, onClick = onConfirm)
        else Button(onClick = onConfirm) { Text(confirmLabel) }
    }) { Text(message, style = MaterialTheme.typography.bodyMedium) }
}

@Composable
private fun SourcePreservationMasterCard(
    disableAll: Boolean,
    onDisableAllChange: (Boolean) -> Unit,
    labelRes: Int = R.string.source_preservation_disable_all,
    descriptionRes: Int? = R.string.source_preservation_disable_all_description,
) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(8.dp),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surfaceVariant,
        ),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Column(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            SwitchRow(
                label = stringResource(labelRes),
                checked = disableAll,
                onChange = onDisableAllChange,
            )
            if (descriptionRes != null) Text(
                text = stringResource(descriptionRes),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun GlossaryTermCard(
    term: GlossaryTermEntity,
    onEdit: () -> Unit,
    onDelete: () -> Unit,
) {
    val context = LocalContext.current
    val sourcePreservation = term.category == GlossaryTermCategory.PRESERVE_SOURCE
    val scopeLabel = term.appLabel.ifBlank { stringResource(R.string.glossary_scope_global) }
    val categoryLabel = glossaryCategoryLabel(term.category)
    val sourceLanguage = Languages.nameOf(context, term.sourceLang)
    val targetLanguage = if (sourcePreservation) "" else Languages.nameOf(context, term.targetLang)
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(8.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Text(
                    text = term.sourceTerm,
                    style = MaterialTheme.typography.bodyLarge.copy(textDirection = TextDirection.Content),
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                if (!sourcePreservation) {
                    Text(
                        text = term.targetTerm,
                        style = MaterialTheme.typography.bodyMedium.copy(textDirection = TextDirection.Content),
                        color = MaterialTheme.colorScheme.primary,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                Text(
                    text = "$scopeLabel | $categoryLabel",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                if (sourcePreservation) {
                    Text(
                        text = sourceLanguage,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                } else {
                    Text(
                        text = "$sourceLanguage -> $targetLanguage",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            GlossaryTermStatus(term.enabled)
            IconButton(onClick = onEdit) {
                Icon(Icons.Default.Edit, stringResource(R.string.glossary_edit))
            }
            IconButton(onClick = onDelete) {
                Icon(Icons.Default.Delete, stringResource(R.string.glossary_delete))
            }
        }
    }
}

@Composable
private fun GlossaryTermStatus(enabled: Boolean) {
    val color = if (enabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error
    Row(
        modifier = Modifier.padding(start = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(3.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            imageVector = if (enabled) Icons.Default.Check else Icons.Default.Close,
            contentDescription = null,
            modifier = Modifier.size(16.dp),
            tint = color,
        )
        Text(
            text = stringResource(
                if (enabled) R.string.glossary_status_enabled else R.string.glossary_status_disabled
            ),
            style = MaterialTheme.typography.bodySmall,
            color = color,
            maxLines = 1,
        )
    }
}

internal data class GlossaryEditorDraft(
    val source: String,
    val target: String,
    val from: String,
    val to: String,
    val category: GlossaryTermCategory,
    val caseSensitive: Boolean,
    val enabled: Boolean,
) {
    fun hasTerms(preserve: Boolean) = source.isNotBlank() && (preserve || target.isNotBlank())

    fun entry(original: GlossaryTermEntity?, preserve: Boolean, app: SelectableApp?): GlossaryTermEntity {
        val now = System.currentTimeMillis()
        return GlossaryTermEntity(
            id = original?.id ?: 0L,
            scopePackage = app?.packageName.orEmpty(),
            appLabel = app?.displayName.orEmpty(),
            sourceLang = from,
            targetLang = if (preserve) "*" else to,
            sourceTerm = source,
            normalizedSourceTerm = normalizeGlossaryTerm(source, caseSensitive),
            targetTerm = if (preserve) source else target,
            category = if (preserve) GlossaryTermCategory.PRESERVE_SOURCE else category,
            caseSensitive = caseSensitive,
            enabled = enabled,
            createdAtMs = original?.createdAtMs ?: now,
            updatedAtMs = original?.updatedAtMs ?: now,
        )
    }

    companion object {
        fun open(term: GlossaryTermEntity?, defaultSource: String, defaultTarget: String) = GlossaryEditorDraft(
            source = term?.sourceTerm.orEmpty(), target = term?.targetTerm.orEmpty(),
            from = term?.sourceLang ?: defaultSource, to = term?.targetLang ?: defaultTarget,
            category = term?.category ?: GlossaryTermCategory.TERM,
            caseSensitive = term?.caseSensitive == true, enabled = term?.enabled != false,
        )

        val saver = listSaver<GlossaryEditorDraft, Any>(
            save = { listOf(it.source, it.target, it.from, it.to, it.category.name, it.caseSensitive, it.enabled) },
            restore = {
                GlossaryEditorDraft(it[0] as String, it[1] as String, it[2] as String, it[3] as String,
                    GlossaryTermCategory.valueOf(it[4] as String), it[5] as Boolean, it[6] as Boolean)
            },
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun GlossaryTermEditor(
    existing: GlossaryTermEntity?,
    currentApp: ForegroundApp?,
    selectableApps: List<SelectableApp>,
    appsLoading: Boolean,
    defaultSourceLang: String,
    defaultTargetLang: String,
    saving: Boolean,
    sourcePreservationMode: Boolean,
    onDismiss: () -> Unit,
    onSave: (GlossaryTermEntity) -> Unit,
) {
    var form by rememberSaveable(existing?.id, sourcePreservationMode, stateSaver = GlossaryEditorDraft.saver) {
        mutableStateOf(GlossaryEditorDraft.open(existing, defaultSourceLang, defaultTargetLang))
    }
    val current = remember(currentApp) { currentApp?.let { SelectableApp(it.packageName, it.displayName) } }
    val initial = remember(existing, current) {
        GlossaryScopePolicy.initialSelection(existing?.scopePackage.orEmpty(), existing?.appLabel.orEmpty(), current)
    }
    var chosenScope by rememberSaveable(existing?.id) { mutableStateOf<GlossaryScopeMode?>(null) }
    var packageName by rememberSaveable(existing?.id) { mutableStateOf<String?>(null) }
    var packageLabel by rememberSaveable(existing?.id) { mutableStateOf("") }
    var picking by rememberSaveable { mutableStateOf(false) }
    val scope = chosenScope ?: initial.mode
    val selected = packageName?.let { SelectableApp(it, packageLabel) } ?: initial.selectedApp
    val allowed = !saving && form.hasTerms(sourcePreservationMode) && GlossaryScopePolicy.isValid(scope, current, selected)
    val title = when {
        sourcePreservationMode && existing == null -> R.string.source_preservation_add
        sourcePreservationMode -> R.string.source_preservation_edit
        existing == null -> R.string.glossary_add
        else -> R.string.glossary_edit
    }
    LibraryDialog(stringResource(title), onDismiss, footer = {
        TextButton(onClick = onDismiss) { Text(stringResource(R.string.settings_color_cancel)) }
        Button(enabled = allowed, onClick = {
            onSave(form.entry(existing, sourcePreservationMode, GlossaryScopePolicy.scopedApp(scope, current, selected)))
        }) { Text(stringResource(R.string.settings_save)) }
    }) {
        val sourceLabel = if (sourcePreservationMode) R.string.source_preservation_source else R.string.glossary_source_term
        GlossaryTermField(form.source, sourceLabel) { form = form.copy(source = it) }
        if (!sourcePreservationMode) {
            GlossaryTermField(form.target, R.string.glossary_target_term) { form = form.copy(target = it) }
        }
        LanguagePicker(label = stringResource(R.string.glossary_source_language), currentCode = form.from,
            onSelect = { form = form.copy(from = it) })
        if (!sourcePreservationMode) {
            LanguagePicker(label = stringResource(R.string.glossary_target_language), currentCode = form.to,
                onSelect = { form = form.copy(to = it) })
        }
        Text(stringResource(R.string.glossary_scope), style = MaterialTheme.typography.labelLarge)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            EngineChip(scope, GlossaryScopeMode.GLOBAL, stringResource(R.string.glossary_scope_global)) { chosenScope = it }
            EngineChip(scope, GlossaryScopeMode.CURRENT_APP, current?.displayName ?: stringResource(R.string.glossary_current_app_unknown),
                enabled = current != null) { chosenScope = it }
            EngineChip(scope, GlossaryScopeMode.SELECTED_APP, stringResource(R.string.glossary_scope_select_app)) { picking = true }
        }
        if (scope == GlossaryScopeMode.SELECTED_APP && selected != null) {
            Surface(onClick = { picking = true }, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(8.dp),
                color = MaterialTheme.colorScheme.surfaceVariant, border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
                Row(Modifier.padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    AppIdentity(selected, Modifier.weight(1f))
                    Icon(Icons.Default.Edit, stringResource(R.string.glossary_scope_select_app))
                }
            }
        }
        if (!sourcePreservationMode) {
            Text(stringResource(R.string.glossary_category), style = MaterialTheme.typography.labelLarge)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                GlossaryTermCategory.entries.filterNot { it == GlossaryTermCategory.PRESERVE_SOURCE }.forEach { option ->
                    EngineChip(form.category, option, glossaryCategoryLabel(option)) { form = form.copy(category = it) }
                }
            }
        }
        SwitchRow(stringResource(R.string.glossary_case_sensitive), form.caseSensitive) { form = form.copy(caseSensitive = it) }
        SwitchRow(stringResource(R.string.glossary_enabled), form.enabled) { form = form.copy(enabled = it) }
    }
    if (picking) {
        GlossaryAppPickerDialog(selectableApps, appsLoading, selected?.packageName, onDismiss = { picking = false }) { app ->
            packageName = app.packageName
            packageLabel = app.displayName
            chosenScope = GlossaryScopeMode.SELECTED_APP
            picking = false
        }
    }
}

@Composable
private fun GlossaryTermField(value: String, label: Int, edit: (String) -> Unit) {
    OutlinedTextField(
        value = value, onValueChange = edit, modifier = Modifier.fillMaxWidth(), singleLine = true,
        textStyle = MaterialTheme.typography.bodyLarge.copy(textDirection = TextDirection.Content),
        label = { Text(stringResource(label)) },
    )
}

@Composable
internal fun GlossaryAppPickerDialog(
    apps: List<SelectableApp>, isLoading: Boolean, selectedPackage: String?,
    onDismiss: () -> Unit, onSelect: (SelectableApp) -> Unit,
) {
    var query by rememberSaveable { mutableStateOf("") }
    val filteredApps = remember(apps, query) { SelectableAppPolicy.filter(apps, query) }
    LibraryWindow(stringResource(R.string.glossary_app_picker_title), onDismiss) {
        Box(Modifier.padding(12.dp)) {
            FilterSearch(query, { query = it }, R.string.glossary_app_picker_search_hint, R.string.glossary_app_picker_clear_search)
        }
        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
        LazyColumn(Modifier.weight(1f, fill = false)) {
            when {
                isLoading -> item { PickerMessage(stringResource(R.string.glossary_app_picker_loading)) }
                filteredApps.isEmpty() -> item { PickerMessage(stringResource(R.string.glossary_app_picker_empty)) }
                else -> items(filteredApps, key = SelectableApp::packageName) { app ->
                    val selected = app.packageName == selectedPackage
                    Surface(onClick = { onSelect(app) },
                        color = if (selected) MaterialTheme.colorScheme.surfaceVariant else Color.Transparent) {
                        Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.size(SELECTABLE_APP_ICON_SIZE_DP.dp), contentAlignment = Alignment.Center) {
                                val icon = app.icon
                                if (icon == null) {
                                    Icon(imageVector = Icons.Default.Apps, contentDescription = null, modifier = Modifier.size(24.dp),
                                        tint = MaterialTheme.colorScheme.onSurfaceVariant)
                                } else {
                                    Image(remember(icon) { icon.asImageBitmap() }, null, Modifier.fillMaxSize())
                                }
                            }
                            AppIdentity(app, Modifier.weight(1f).padding(start = 12.dp))
                            if (selected) Icon(Icons.Default.Check, stringResource(R.string.lang_picker_selected))
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun AppIdentity(app: SelectableApp, modifier: Modifier) {
    Column(modifier) {
        Text(app.displayName, style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(app.packageName, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun PickerMessage(text: String) {
    Box(
        modifier = Modifier.fillMaxWidth().padding(24.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(text = text, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

private data class GlossaryEditorZincPalette(
    val surface: Color,
    val mutedSurface: Color,
    val border: Color,
    val outline: Color,
)

private fun glossaryEditorZincPalette(dark: Boolean): GlossaryEditorZincPalette = if (dark) {
    GlossaryEditorZincPalette(
        surface = Color(0xFF18181B),
        mutedSurface = Color(0xFF27272A),
        border = Color(0xFF3F3F46),
        outline = Color(0xFF71717A),
    )
} else {
    GlossaryEditorZincPalette(
        surface = Color(0xFFFAFAFA),
        mutedSurface = Color(0xFFF4F4F5),
        border = Color(0xFFE4E4E7),
        outline = Color(0xFFA1A1AA),
    )
}

@Composable
private fun glossaryCategoryLabel(category: GlossaryTermCategory): String = when (category) {
    GlossaryTermCategory.PERSON -> stringResource(R.string.glossary_category_person)
    GlossaryTermCategory.PLACE -> stringResource(R.string.glossary_category_place)
    GlossaryTermCategory.ORGANIZATION -> stringResource(R.string.glossary_category_organization)
    GlossaryTermCategory.TERM -> stringResource(R.string.glossary_category_term)
    GlossaryTermCategory.PRESERVE_SOURCE ->
        stringResource(R.string.source_preservation_category)
}


@Composable
internal fun TranslationReviewHelpIllustration() {
    val description = stringResource(R.string.translation_library_help_add_image_description)
    androidx.compose.material3.Surface(
        Modifier.fillMaxWidth().semantics(mergeDescendants = true) { contentDescription = description },
        shape = MaterialTheme.shapes.small, color = MaterialTheme.colorScheme.surfaceContainer,
        border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Row(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Default.Edit, null, tint = MaterialTheme.colorScheme.primary)
            Text(stringResource(R.string.translation_correction_action), style = MaterialTheme.typography.labelLarge)
        }
    }
}
