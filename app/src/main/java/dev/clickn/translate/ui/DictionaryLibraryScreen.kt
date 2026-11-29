package dev.clickn.translate.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import dev.clickn.translate.R
import dev.clickn.translate.data.DictionaryLookupMode
import dev.clickn.translate.dictionary.DictionaryPackFailureKind
import dev.clickn.translate.dictionary.DictionaryPackId
import dev.clickn.translate.dictionary.DictionaryPackInstallResult
import dev.clickn.translate.dictionary.DictionaryPackStatus
import dev.clickn.translate.dictionary.supportsOnlineDictionaryLookup

import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DictionaryLibraryScreen(
    onBack: () -> Unit,
    viewModel: DictionaryLibraryViewModel = hiltViewModel(),
) {
    val scope = rememberCoroutineScope()
    val messages = remember { SnackbarHostState() }
    val context = LocalContext.current
    val settings by viewModel.settings.collectAsState()
    val statuses by viewModel.packStatuses.collectAsState()
    val visibleStatuses = remember(statuses) { visibleDictionaryPackStatuses(statuses) }
    var requestedPack by rememberSaveable { mutableStateOf<String?>(null) }
    var transfer by remember { mutableStateOf<Job?>(null) }

    fun notify(message: Int) {
        scope.launch { messages.showSnackbar(context.getString(message)) }
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { document ->
        val pack = DictionaryPackId.entries.find { it.name == requestedPack }
        requestedPack = null
        if (document != null && pack != null && transfer == null) {
            // Publish the job before executing it, even when the provider responds synchronously.
            val work = scope.launch(start = CoroutineStart.LAZY) {
                try {
                    val message = when (val outcome = viewModel.importPack(document, pack)) {
                        is DictionaryPackInstallResult.Success -> R.string.dictionary_pack_imported
                        is DictionaryPackInstallResult.Failure -> dictionaryPackFailureMessageResource(outcome.kind)
                    }
                    notify(message)
                } finally {
                    transfer = null
                    viewModel.refresh()
                }
            }
            transfer = work
            work.start()
        }
    }

    Scaffold(
        snackbarHost = { SnackbarHost(hostState = messages) },
        topBar = {
            TopAppBar(
                navigationIcon = {
                    IconButton(onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.common_back)) }
                },
                title = { Text(text = stringResource(R.string.dictionary_library_title)) },
                actions = {
                    transfer?.let { job ->
                        TextButton(onClick = { job.cancel() }) { Text(stringResource(android.R.string.cancel)) }
                    }
                },
            )
        },
    ) { insets ->
        LazyColumn(
            Modifier.fillMaxSize().padding(insets),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
        ) {
            item(key = "mode") {
                DictionaryModeGroup(
                    settings.dictionaryLookupMode,
                    supportsOnlineDictionaryLookup(settings.translatorEngine),
                    settings.dictionaryTapLookupEnabled,
                    viewModel::setTapLookupEnabled,
                ) { choice ->
                    scope.launch {
                        if (!viewModel.selectMode(choice)) notify(R.string.dictionary_online_unavailable)
                    }
                }
            }
            if (transfer != null) item(key = "progress") { LinearProgressIndicator(Modifier.fillMaxWidth()) }
            item(key = "packs") {
                DictionaryPackGroup(
                    statuses = visibleStatuses,
                    canEdit = transfer == null && requestedPack == null,
                    importPack = { id ->
                        if (requestedPack == null && transfer == null) {
                            requestedPack = id.name
                            picker.launch(arrayOf("*/*"))
                        }
                    },
                    removePack = { id ->
                        scope.launch {
                            val success = viewModel.deletePack(id)
                            notify(if (success) R.string.dictionary_pack_deleted else R.string.dictionary_pack_delete_failed)
                        }
                    },
                )
            }
        }
    }
}

@Composable
private fun DictionaryModeGroup(
    selected: DictionaryLookupMode,
    onlineAvailable: Boolean,
    tapEnabled: Boolean,
    updateTap: (Boolean) -> Unit,
    choose: (DictionaryLookupMode) -> Unit,
) {
    DictionarySectionCard(R.string.dictionary_lookup_source) {
        Column {
            SwitchRow(
                label = stringResource(R.string.dictionary_tap_lookup_enabled),
                checked = tapEnabled,
                onChange = updateTap,
                helpText = stringResource(R.string.dictionary_tap_lookup_enabled_summary),
            )
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            DictionaryLookupMode.entries.forEachIndexed { index, entry ->
                if (index > 0) DictionaryDivider(44)
                DictionaryModeRow(entry, selected == entry, onlineAvailable) { choose(entry) }
            }
        }
    }
}

@Composable
internal fun DictionaryModeRow(
    option: DictionaryLookupMode,
    selected: Boolean,
    onlineAvailable: Boolean,
    onClick: () -> Unit,
) {
    val offline = option == DictionaryLookupMode.OFFLINE
    val label = if (offline) R.string.dictionary_mode_offline else R.string.dictionary_mode_online
    val detail = when {
        offline -> R.string.dictionary_mode_offline_summary
        onlineAvailable -> R.string.dictionary_mode_online_summary
        else -> R.string.dictionary_online_unavailable
    }
    val touchArea = Modifier.fillMaxWidth()
        .selectable(selected, role = Role.RadioButton, onClick = onClick)
        .padding(vertical = 8.dp)
    Row(touchArea, verticalAlignment = Alignment.CenterVertically) {
        RadioButton(onClick = null, selected = selected)
        DictionaryLabels(
            Modifier.weight(1f).padding(horizontal = 8.dp),
            stringResource(label), stringResource(detail),
        )
    }
}

internal fun visibleDictionaryPackStatuses(statuses: List<DictionaryPackStatus>) =
    statuses.filter { pack -> pack.spec.id == DictionaryPackId.ECDICT }

@Composable
private fun DictionaryPackGroup(
    statuses: List<DictionaryPackStatus>,
    canEdit: Boolean,
    importPack: (DictionaryPackId) -> Unit,
    removePack: (DictionaryPackId) -> Unit,
) {
    DictionarySectionCard(R.string.dictionary_offline_packs) {
        Column {
            if (statuses.isEmpty()) {
                Text(
                    stringResource(R.string.dictionary_pack_checking), Modifier.padding(vertical = 8.dp),
                    style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            statuses.forEachIndexed { index, pack ->
                if (index > 0) DictionaryDivider(52)
                DictionaryPackRow(pack, canEdit, importPack, removePack)
            }
        }
    }
}

@Composable
private fun DictionaryPackRow(
    status: DictionaryPackStatus,
    canEdit: Boolean,
    importPack: (DictionaryPackId) -> Unit,
    removePack: (DictionaryPackId) -> Unit,
) {
    val id = status.spec.id
    val damaged = status.invalidReason != null || status.invalidKind != null
    val message = when {
        damaged -> stringResource(dictionaryPackFailureMessageResource(status.invalidKind ?: DictionaryPackFailureKind.UNKNOWN))
        status.installed -> stringResource(R.string.dictionary_pack_installed)
        else -> stringResource(R.string.dictionary_pack_not_installed)
    }
    val palette = MaterialTheme.colorScheme
    val tint = when {
        damaged -> palette.error
        status.installed -> palette.primary
        else -> palette.onSurfaceVariant
    }
    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        val badge = when (id) {
            DictionaryPackId.ECDICT -> "EN"
            DictionaryPackId.JMDICT -> "日"
            DictionaryPackId.KOREAN_BASIC -> "한"
        }
        Surface(modifier = Modifier.size(40.dp), shape = CircleShape,
            color = palette.secondaryContainer, contentColor = palette.onSecondaryContainer) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Text(badge, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.labelLarge)
            }
        }
        DictionaryLabels(Modifier.weight(1f).padding(start = 12.dp, end = 4.dp),
            status.spec.displayName, message, tint, compact = true)
        if (damaged || status.installed) {
            IconButton(onClick = { removePack(id) }, enabled = canEdit) {
                Icon(Icons.Default.DeleteOutline, stringResource(R.string.dictionary_pack_delete), tint = palette.onSurfaceVariant)
            }
        }
        val action = if (status.installed) R.string.dictionary_pack_action_replace else R.string.dictionary_pack_action_import
        TextButton(onClick = { importPack(id) }, enabled = canEdit) { Text(stringResource(action), maxLines = 1) }
    }
}

@Composable
private fun DictionaryLabels(
    modifier: Modifier, title: String, subtitle: String,
    color: androidx.compose.ui.graphics.Color = MaterialTheme.colorScheme.onSurfaceVariant,
    compact: Boolean = false,
) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(title, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Medium,
            maxLines = if (compact) 1 else Int.MAX_VALUE, overflow = TextOverflow.Ellipsis)
        Text(subtitle, style = MaterialTheme.typography.bodySmall, color = color,
            maxLines = if (compact) 1 else 2, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun DictionaryDivider(start: Int) {
    HorizontalDivider(Modifier.padding(start = start.dp), color = MaterialTheme.colorScheme.outlineVariant)
}

@Composable
private fun DictionarySectionCard(title: Int, content: @Composable () -> Unit) {
    val palette = MaterialTheme.colorScheme
    Card(
        modifier = Modifier.fillMaxWidth(),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
        colors = CardDefaults.cardColors(containerColor = palette.surface, contentColor = palette.onSurface),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(stringResource(title), fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.titleMedium)
            content()
        }
    }
}
