package dev.clickn.translate.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Block
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.outlined.StarOutline
import androidx.compose.material.icons.outlined.SwapHoriz
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import dev.clickn.translate.R
import dev.clickn.translate.data.Language
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.prioritizeLanguages
import java.text.Collator
import java.util.Locale
import kotlinx.coroutines.launch

internal fun indexedLanguageCodes(codes: Iterable<String>): Map<String, Int> = buildMap {
    codes.forEach { raw ->
        val normal = raw.trim().lowercase(Locale.ROOT)
        if (normal.isNotEmpty()) putIfAbsent(normal, size)
    }
}

internal enum class LanguagePickerRowTapAction { SELECT, DISABLED_ACTION, NONE }

internal fun languagePickerRowTapAction(disabled: Boolean, hasDisabledAction: Boolean) = when {
    !disabled -> LanguagePickerRowTapAction.SELECT
    hasDisabledAction -> LanguagePickerRowTapAction.DISABLED_ACTION
    else -> LanguagePickerRowTapAction.NONE
}

@Composable
private fun PickerField(label: String, name: String, code: String?, modifier: Modifier, open: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    Row(modifier.fillMaxWidth().background(colors.surface, RoundedCornerShape(8.dp))
        .padding(horizontal = 1.dp).clickable(onClick = open).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(label, style = MaterialTheme.typography.labelMedium, color = colors.onSurfaceVariant)
            Text(name, style = MaterialTheme.typography.bodyLarge, color = colors.onSurface)
        }
        if (code != null) Text(code, Modifier.padding(end = 8.dp), style = MaterialTheme.typography.labelSmall, color = colors.onSurfaceVariant)
        Icon(Icons.Default.ExpandMore, null, tint = colors.onSurfaceVariant)
    }
}

@Composable
fun LanguagePicker(label: String, currentCode: String, onSelect: (String) -> Unit,
    pinned: List<String> = emptyList(), onTogglePin: ((String) -> Unit)? = null, allowAuto: Boolean = true,
    allowedLanguageCodes: Set<String>? = null, disabledLanguageCodes: Set<String> = emptySet(),
    disabledStatusLabel: String? = null, onDisabledSelect: ((String) -> Unit)? = null, modifier: Modifier = Modifier) {
    var open by rememberSaveable { mutableStateOf(false) }
    PickerField(label, Languages.nameOf(LocalContext.current, currentCode), currentCode, modifier) { open = true }
    if (open) LanguagePickerSheet(currentCode, pinned, allowAuto, allowedLanguageCodes,
        disabledLanguageCodes = disabledLanguageCodes, disabledStatusLabel = disabledStatusLabel,
        onDisabledSelect = onDisabledSelect?.let { act -> { code -> open = false; act(code) } },
        onSelect = { code -> open = false; onSelect(code) }, onTogglePin = onTogglePin, onDismiss = { open = false })
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun <T> SearchSheet(
    onDismiss: () -> Unit, itemsFor: @Composable (String) -> List<T>, key: (T) -> String,
    draw: @Composable (T, (() -> Unit) -> Unit) -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val list = rememberLazyListState()
    var query by rememberSaveable { mutableStateOf("") }
    var selecting by remember { mutableStateOf(false) }
    val results = itemsFor(query)
    val requester = remember { FocusRequester() }
    var focused by remember { mutableStateOf(false) }
    val colors = MaterialTheme.colorScheme
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = sheetState, containerColor = colors.surface) {
        SheetSystemBars()
        Column(Modifier.fillMaxWidth().heightIn(min = 320.dp, max = 600.dp).padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(value = query, onValueChange = {
                query = it
                list.requestScrollToItem(0)
            }, singleLine = true,
                placeholder = { Text(stringResource(R.string.lang_picker_search_placeholder)) },
                leadingIcon = { Icon(Icons.Default.Search, null) },
                modifier = Modifier.fillMaxWidth().focusRequester(requester).onGloballyPositioned { field ->
                    if (!focused && field.isAttached && field.size.width > 0 && field.size.height > 0) {
                        focused = true
                        requester.requestFocus()
                    }
                },
                colors = TextFieldDefaults.colors(focusedContainerColor = colors.surface, unfocusedContainerColor = colors.surface))
            HorizontalDivider()
            if (results.isEmpty()) {
                Box(Modifier.fillMaxWidth().height(80.dp), contentAlignment = Alignment.Center) {
                    Text(stringResource(R.string.lang_picker_no_match), color = colors.onSurfaceVariant)
                }
            } else LazyColumn(state = list) {
                items(results, key = key) { entry ->
                    draw(entry) { choose ->
                        if (!selecting) {
                            selecting = true
                            scope.launch {
                                try { sheetState.hide(); choose() } finally { selecting = false }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
internal fun LanguagePickerSheet(
    currentCode: String, pinned: List<String>, allowAuto: Boolean, allowedLanguageCodes: Set<String>?,
    priorityCodes: List<String> = emptyList(), badgedLanguageCodes: Set<String> = emptySet(), badgeLabel: String? = null,
    unbadgedStatusLabel: String? = null, disabledLanguageCodes: Set<String> = emptySet(), disabledStatusLabel: String? = null,
    onDisabledSelect: ((String) -> Unit)? = null, onSelect: (String) -> Unit, onTogglePin: ((String) -> Unit)?, onDismiss: () -> Unit,
) {
    val context = LocalContext.current
    val locale = LocalConfiguration.current.locales.toLanguageTags()
    val allowed = remember(allowedLanguageCodes) { allowedLanguageCodes?.let(::indexedLanguageCodes)?.keys }
    val disabledSet = remember(disabledLanguageCodes) { indexedLanguageCodes(disabledLanguageCodes).keys }
    val installed = remember(badgedLanguageCodes) { indexedLanguageCodes(badgedLanguageCodes).keys }
    val stars = remember(pinned) { indexedLanguageCodes(pinned) }
    SearchSheet(onDismiss, itemsFor = { query ->
        remember(context, locale, query, allowAuto, allowed, pinned, priorityCodes) {
            val matches = Languages.search(context, query).filter {
                (allowAuto || !it.code.equals(Languages.AUTO.code, true)) && (allowed == null || it.code.lowercase(Locale.ROOT) in allowed)
            }
            if (query.isBlank()) prioritizeLanguages(matches, pinned + priorityCodes) else matches
        }
    }, key = Language::code) { lang, finish ->
        val code = lang.code.lowercase(Locale.ROOT)
        val disabled = code in disabledSet
        val tapAction = languagePickerRowTapAction(disabled, onDisabledSelect != null)
        val status = when { disabled -> disabledStatusLabel; code in installed -> badgeLabel; else -> unbadgedStatusLabel }
        LanguageRow(stringResource(lang.nameRes), lang.code, currentCode.equals(lang.code, true), code in stars,
            enabled = !disabled, clickEnabled = tapAction != LanguagePickerRowTapAction.NONE, status = status,
            onClick = { finish {
                when (tapAction) {
                    LanguagePickerRowTapAction.SELECT -> onSelect(lang.code)
                    LanguagePickerRowTapAction.DISABLED_ACTION -> onDisabledSelect?.invoke(lang.code)
                    LanguagePickerRowTapAction.NONE -> Unit
                }
            } }, onTogglePin = onTogglePin?.let { pin -> { pin(lang.code) } })
    }
}

@Composable
fun <T : Enum<T>> EnumLanguagePicker(
    label: String, current: T, options: List<T>, labelResOf: (T) -> Int, bcp47Of: (T) -> String? = { null },
    onSelect: (T) -> Unit, pinnedBcp47: List<String> = emptyList(), onTogglePin: ((String) -> Unit)? = null,
    modifier: Modifier = Modifier,
) {
    var opened by rememberSaveable { mutableStateOf(false) }
    PickerField(label, stringResource(labelResOf(current)), bcp47Of(current), modifier) { opened = true }
    if (!opened) return
    val context = LocalContext.current
    val locale = LocalConfiguration.current.locales[0]
    val pins = remember(pinnedBcp47) { indexedLanguageCodes(pinnedBcp47) }
    val labels = remember(context, locale, options, labelResOf) { options.associateWith { context.getString(labelResOf(it)) } }
    val codes = remember(options, bcp47Of) { options.associateWith { bcp47Of(it)?.lowercase(Locale.ROOT) } }
    val collator = remember(locale) { Collator.getInstance(locale) }
    SearchSheet(onDismiss = { opened = false }, itemsFor = { query ->
        remember(labels, codes, query, pins, collator, options, labelResOf) {
            val term = query.trim()
            options.filter { item -> labels.getValue(item).contains(term, true) || (codes[item] ?: item.name).contains(term, true) }
                .sortedWith(compareBy<T> { term.isNotEmpty() && !codes[it].equals(term, true) }
                    .thenBy { labelResOf(it) != R.string.ocr_lang_auto_detect }
                    .thenBy { if (term.isEmpty()) pins[codes[it]] ?: Int.MAX_VALUE else 0 }
                    .thenBy(collator) { labels.getValue(it) }.thenBy { it.name })
        }
    }, key = { it.name }) { entry, finish ->
        val tag = bcp47Of(entry)
        LanguageRow(labels.getValue(entry), tag, entry == current, codes[entry] in pins, enabled = true, clickEnabled = true,
            status = null, onClick = { finish { opened = false; onSelect(entry) } },
            onTogglePin = if (tag != null && onTogglePin != null) { { onTogglePin(tag) } } else null)
    }
}

@Composable
private fun LanguageRow(name: String, code: String?, selected: Boolean, pinned: Boolean, enabled: Boolean, clickEnabled: Boolean,
    status: String?, onClick: () -> Unit, onTogglePin: (() -> Unit)?) {
    val colors = MaterialTheme.colorScheme
    val backdrop = when { !enabled -> colors.surfaceVariant.copy(alpha = .72f); selected -> colors.primaryContainer; else -> colors.surface }
    val labelInk = when { !enabled -> colors.onSurfaceVariant; selected -> colors.onPrimaryContainer; else -> colors.onSurface }
    Row(Modifier.fillMaxWidth().background(backdrop).clickable(enabled = clickEnabled, onClick = onClick)
        .padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(24.dp), contentAlignment = Alignment.Center) {
            if (!enabled && clickEnabled) Icon(Icons.Outlined.SwapHoriz, stringResource(R.string.mobile_swap), tint = colors.primary)
            else if (!enabled) Icon(Icons.Default.Block, null, tint = colors.onSurfaceVariant)
            else if (selected) Icon(Icons.Default.Check, stringResource(R.string.lang_picker_selected), tint = colors.primary)
        }
        Column(Modifier.weight(1f).padding(horizontal = 12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(name, Modifier.fillMaxWidth(), style = MaterialTheme.typography.bodyMedium, color = labelInk)
            if (status != null) {
                val fill = if (enabled) colors.surface else colors.onSurface.copy(alpha = .08f)
                Text(status, Modifier.background(fill, RoundedCornerShape(8.dp)).padding(horizontal = 8.dp, vertical = 3.dp),
                    style = MaterialTheme.typography.labelSmall, color = if (enabled) colors.primary else colors.onSurfaceVariant)
            }
        }
        if (code != null) Text(code, Modifier.padding(end = 4.dp), style = MaterialTheme.typography.labelSmall, color = colors.onSurfaceVariant)
        if (onTogglePin != null) IconButton(onClick = onTogglePin) {
            Icon(if (pinned) Icons.Default.Star else Icons.Outlined.StarOutline,
                stringResource(if (pinned) R.string.lang_picker_unpin else R.string.lang_picker_pin),
                tint = if (pinned) colors.primary else colors.onSurfaceVariant)
        }
    }
}
