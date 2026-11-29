// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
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
import androidx.compose.material3.IconButton
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import dev.clickn.translate.R
import dev.clickn.translate.data.Language
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.prioritizeLanguages
import java.text.Collator
import kotlinx.coroutines.launch

/** Equivalent case variants retain the position of the user's first pin. */
internal fun indexedLanguageCodes(codes: Iterable<String>): Map<String, Int> = buildMap {
    for (raw in codes) {
        val code = raw.trim().lowercase()
        if (code.isNotEmpty()) putIfAbsent(code, size)
    }
}

internal enum class LanguagePickerRowTapAction {
    SELECT,
    DISABLED_ACTION,
    NONE,
}

internal fun languagePickerRowTapAction(
    disabled: Boolean,
    hasDisabledAction: Boolean,
): LanguagePickerRowTapAction = when {
    !disabled -> LanguagePickerRowTapAction.SELECT
    hasDisabledAction -> LanguagePickerRowTapAction.DISABLED_ACTION
    else -> LanguagePickerRowTapAction.NONE
}

/**
 * 检索式语言选择器。视觉模仿 Google 翻译网页的语言面板：
 * - 收起状态：一个 OutlinedButton 风格的行，左侧 label，右侧当前语言名 + 下拉箭头
 * - 展开状态：ModalBottomSheet，顶部搜索框（自动聚焦），下方 LazyColumn 列出 [Languages.ALL]
 *   按 name/code 模糊匹配的子集；当前选中项左侧打勾。
 *
 * 单选语义：点击任意项 → [onSelect] + 关闭 sheet。
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LanguagePicker(
    label: String,
    currentCode: String,
    onSelect: (String) -> Unit,
    pinned: List<String> = emptyList(),
    onTogglePin: ((String) -> Unit)? = null,
    allowAuto: Boolean = true,
    allowedLanguageCodes: Set<String>? = null,
    disabledLanguageCodes: Set<String> = emptySet(),
    disabledStatusLabel: String? = null,
    onDisabledSelect: ((String) -> Unit)? = null,
    modifier: Modifier = Modifier
) {
    var expanded by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val currentName = Languages.nameOf(context, currentCode)

    // 收起状态：触发按钮
    Row(
        modifier = modifier
            .fillMaxWidth()
            .background(
                MaterialTheme.colorScheme.surface,
                shape = RoundedCornerShape(8.dp)
            )
            .padding(horizontal = 1.dp)
            .clickable { expanded = true }
            .padding(horizontal = 12.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                label,
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Text(
                currentName,
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurface
            )
        }
        Text(
            currentCode,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(end = 8.dp)
        )
        Icon(
            Icons.Default.ExpandMore,
            contentDescription = null,
            tint = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }

    if (expanded) {
        LanguagePickerSheet(
            currentCode = currentCode,
            pinned = pinned,
            allowAuto = allowAuto,
            allowedLanguageCodes = allowedLanguageCodes,
            disabledLanguageCodes = disabledLanguageCodes,
            disabledStatusLabel = disabledStatusLabel,
            onDisabledSelect = onDisabledSelect?.let { callback ->
                { code ->
                    callback(code)
                    expanded = false
                }
            },
            onSelect = { code ->
                onSelect(code)
                expanded = false
            },
            onTogglePin = onTogglePin,
            onDismiss = { expanded = false }
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun LanguagePickerSheet(
    currentCode: String,
    pinned: List<String>,
    allowAuto: Boolean,
    allowedLanguageCodes: Set<String>?,
    priorityCodes: List<String> = emptyList(),
    badgedLanguageCodes: Set<String> = emptySet(),
    badgeLabel: String? = null,
    unbadgedStatusLabel: String? = null,
    disabledLanguageCodes: Set<String> = emptySet(),
    disabledStatusLabel: String? = null,
    onDisabledSelect: ((String) -> Unit)? = null,
    onSelect: (String) -> Unit,
    onTogglePin: ((String) -> Unit)?,
    onDismiss: () -> Unit
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var query by remember { mutableStateOf("") }
    val focusRequester = remember { FocusRequester() }
    val listState = rememberLazyListState()
    val disabledCodes = remember(disabledLanguageCodes) { indexedLanguageCodes(disabledLanguageCodes).keys }
    val allowedCodes = remember(allowedLanguageCodes) { allowedLanguageCodes?.let { indexedLanguageCodes(it).keys } }
    val installedCodes = remember(badgedLanguageCodes) { indexedLanguageCodes(badgedLanguageCodes).keys }
    val pinnedCodes = remember(pinned) { indexedLanguageCodes(pinned).keys }

    val results = remember(
        context,
        context.resources.configuration.locales.toLanguageTags(),
        query,
        pinned,
        allowAuto,
        allowedLanguageCodes,
        priorityCodes,
    ) {
        val matched = Languages.search(context, query).filter { language ->
            (allowAuto || !language.code.equals(Languages.AUTO.code, ignoreCase = true)) &&
                (allowedCodes == null || language.code.lowercase() in allowedCodes)
        }
        if (query.isBlank()) prioritizeLanguages(matched, pinned + priorityCodes) else matched
    }

    LaunchedEffect(query) { listState.scrollToItem(0) }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = MaterialTheme.colorScheme.surface
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 320.dp, max = 600.dp)
                .padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                placeholder = { Text(stringResource(R.string.lang_picker_search_placeholder)) },
                singleLine = true,
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                modifier = Modifier
                    .fillMaxWidth()
                    .focusSearchOnPlacement(focusRequester),
                colors = TextFieldDefaults.colors(
                    focusedContainerColor = MaterialTheme.colorScheme.surface,
                    unfocusedContainerColor = MaterialTheme.colorScheme.surface
                )
            )
            HorizontalDivider()
            if (results.isEmpty()) {
                Box(
                    modifier = Modifier.fillMaxWidth().height(80.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        stringResource(R.string.lang_picker_no_match),
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            } else {
                LazyColumn(state = listState) {
                    items(results, key = { it.code }) { lang ->
                        val disabled = lang.code.lowercase() in disabledCodes
                        val tapAction = languagePickerRowTapAction(
                            disabled = disabled,
                            hasDisabledAction = onDisabledSelect != null,
                        )
                        LanguageRow(
                            lang = lang,
                            isPinned = lang.code.lowercase() in pinnedCodes,
                            isSelected = lang.code.equals(currentCode, ignoreCase = true),
                            enabled = !disabled,
                            clickEnabled = tapAction != LanguagePickerRowTapAction.NONE,
                            statusLabel = if (disabled) {
                                disabledStatusLabel
                            } else if (lang.code.lowercase() in installedCodes) {
                                badgeLabel
                            } else {
                                unbadgedStatusLabel
                            },
                            onClick = {
                                scope.launch {
                                    sheetState.hide()
                                    when (tapAction) {
                                        LanguagePickerRowTapAction.SELECT -> onSelect(lang.code)
                                        LanguagePickerRowTapAction.DISABLED_ACTION ->
                                            onDisabledSelect?.invoke(lang.code)
                                        LanguagePickerRowTapAction.NONE -> Unit
                                    }
                                }
                            },
                            onTogglePin = onTogglePin?.let { cb -> { cb(lang.code) } }
                        )
                    }
                }
            }
        }
    }
}

/**
 * 枚举型语言选择器（OCR language_type / LanguageType 等场景）。结构跟 [LanguagePicker]
 * 一致：收起按钮 + 展开 sheet 含搜索 / 星标 / 当前选中高亮。
 *
 * 与 [LanguagePicker] 的差异：
 * - 选项是任意 enum（如 BaiduOcrLanguage / TencentOcrLanguage），不限定 BCP-47
 * - [bcp47Of] 返回 null 表示该枚举值不对应单一源语言（如 AUTO / CHN_ENG）→ 不显示星标按钮
 * - [pinnedBcp47] 与翻译目标语言共享同一份星标列表，按 bcp47 联动置顶
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun <T : Enum<T>> EnumLanguagePicker(
    label: String,
    current: T,
    options: List<T>,
    labelResOf: (T) -> Int,
    bcp47Of: (T) -> String? = { null },
    onSelect: (T) -> Unit,
    pinnedBcp47: List<String> = emptyList(),
    onTogglePin: ((String) -> Unit)? = null,
    modifier: Modifier = Modifier
) {
    var expanded by remember { mutableStateOf(false) }
    val currentLabel = stringResource(labelResOf(current))

    Row(
        modifier = modifier
            .fillMaxWidth()
            .background(MaterialTheme.colorScheme.surface, shape = RoundedCornerShape(8.dp))
            .padding(horizontal = 1.dp)
            .clickable { expanded = true }
            .padding(horizontal = 12.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                label,
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Text(
                currentLabel,
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurface
            )
        }
        bcp47Of(current)?.let { code ->
            Text(
                code,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(end = 8.dp)
            )
        }
        Icon(
            Icons.Default.ExpandMore,
            contentDescription = null,
            tint = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }

    if (expanded) {
        EnumLanguagePickerSheet(
            current = current,
            options = options,
            labelResOf = labelResOf,
            bcp47Of = bcp47Of,
            pinnedBcp47 = pinnedBcp47,
            onSelect = {
                onSelect(it)
                expanded = false
            },
            onTogglePin = onTogglePin,
            onDismiss = { expanded = false }
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun <T : Enum<T>> EnumLanguagePickerSheet(
    current: T,
    options: List<T>,
    labelResOf: (T) -> Int,
    bcp47Of: (T) -> String?,
    pinnedBcp47: List<String>,
    onSelect: (T) -> Unit,
    onTogglePin: ((String) -> Unit)?,
    onDismiss: () -> Unit
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var query by remember { mutableStateOf("") }
    val focusRequester = remember { FocusRequester() }
    val listState = rememberLazyListState()

    val locale = androidx.compose.ui.platform.LocalConfiguration.current.locales[0]
    val pinnedOrder = remember(pinnedBcp47) { indexedLanguageCodes(pinnedBcp47) }
    val results = remember(query, pinnedOrder, options, locale, labelResOf, bcp47Of) {
        val term = query.trim()
        val names = options.associateWith { context.getString(labelResOf(it)) }
        val codes = options.associateWith { bcp47Of(it)?.lowercase() }
        val matching = options.filter {
            term.isEmpty() || names.getValue(it).contains(term, ignoreCase = true) ||
                (codes[it] ?: it.name).contains(term, ignoreCase = true)
        }
        val collation = Collator.getInstance(locale)
        matching.sortedWith(compareBy<T> { term.isNotEmpty() && !codes[it].equals(term, ignoreCase = true) }
            .thenBy { labelResOf(it) != R.string.ocr_lang_auto_detect }
            .thenBy { if (term.isEmpty()) pinnedOrder[codes[it]] ?: Int.MAX_VALUE else 0 }
            .thenBy(collation) { names.getValue(it) }
            .thenBy { it.name })
    }

    LaunchedEffect(query) { listState.scrollToItem(0) }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = MaterialTheme.colorScheme.surface
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 320.dp, max = 600.dp)
                .padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                placeholder = { Text(stringResource(R.string.lang_picker_search_placeholder)) },
                singleLine = true,
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                modifier = Modifier
                    .fillMaxWidth()
                    .focusSearchOnPlacement(focusRequester),
                colors = TextFieldDefaults.colors(
                    focusedContainerColor = MaterialTheme.colorScheme.surface,
                    unfocusedContainerColor = MaterialTheme.colorScheme.surface
                )
            )
            HorizontalDivider()
            if (results.isEmpty()) {
                Box(
                    modifier = Modifier.fillMaxWidth().height(80.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        stringResource(R.string.lang_picker_no_match),
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            } else {
                LazyColumn(state = listState) {
                    items(results, key = { it.name }) { item ->
                        EnumLanguageRow(
                            item = item,
                            labelResOf = labelResOf,
                            bcp47Of = bcp47Of,
                            isPinned = bcp47Of(item)?.lowercase() in pinnedOrder,
                            isSelected = item == current,
                            onClick = {
                                scope.launch {
                                    sheetState.hide()
                                    onSelect(item)
                                }
                            },
                            onTogglePin = onTogglePin?.let { cb ->
                                bcp47Of(item)?.let { code -> { cb(code) } }
                            }
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun <T : Enum<T>> EnumLanguageRow(
    item: T,
    labelResOf: (T) -> Int,
    bcp47Of: (T) -> String?,
    isPinned: Boolean,
    isSelected: Boolean,
    onClick: () -> Unit,
    onTogglePin: (() -> Unit)?
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(
                if (isSelected) MaterialTheme.colorScheme.primaryContainer
                else MaterialTheme.colorScheme.surface
            )
            .clickable(onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(modifier = Modifier.size(24.dp), contentAlignment = Alignment.Center) {
            if (isSelected) {
                Icon(
                    Icons.Default.Check,
                    contentDescription = stringResource(R.string.lang_picker_selected),
                    tint = MaterialTheme.colorScheme.primary
                )
            }
        }
        Text(
            stringResource(labelResOf(item)),
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier
                .weight(1f)
                .padding(horizontal = 12.dp),
            color = if (isSelected) MaterialTheme.colorScheme.onPrimaryContainer
            else MaterialTheme.colorScheme.onSurface
        )
        bcp47Of(item)?.let { code ->
            Text(
                code,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(end = 4.dp)
            )
        }
        if (onTogglePin != null) {
            IconButton(onClick = onTogglePin) {
                Icon(
                    if (isPinned) Icons.Default.Star else Icons.Outlined.StarOutline,
                    contentDescription = stringResource(
                        if (isPinned) R.string.lang_picker_unpin else R.string.lang_picker_pin
                    ),
                    tint = if (isPinned) MaterialTheme.colorScheme.primary
                    else MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

@Composable
private fun LanguageRow(
    lang: Language,
    isPinned: Boolean,
    isSelected: Boolean,
    enabled: Boolean,
    clickEnabled: Boolean = enabled,
    statusLabel: String? = null,
    onClick: () -> Unit,
    onTogglePin: (() -> Unit)?
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(
                when {
                    !enabled -> MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.72f)
                    isSelected -> MaterialTheme.colorScheme.primaryContainer
                    else -> MaterialTheme.colorScheme.surface
                }
            )
            .clickable(enabled = clickEnabled, onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(modifier = Modifier.size(24.dp), contentAlignment = Alignment.Center) {
            if (!enabled) {
                Icon(
                    Icons.Default.Block,
                    contentDescription = statusLabel,
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else if (isSelected) {
                Icon(
                    Icons.Default.Check,
                    contentDescription = stringResource(R.string.lang_picker_selected),
                    tint = if (enabled) {
                        MaterialTheme.colorScheme.primary
                    } else {
                        MaterialTheme.colorScheme.onSurfaceVariant
                    }
                )
            }
        }
        Text(
            stringResource(lang.nameRes),
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier
                .weight(1f)
                .padding(horizontal = 12.dp),
            color = if (!enabled) {
                MaterialTheme.colorScheme.onSurfaceVariant
            } else if (isSelected) {
                MaterialTheme.colorScheme.onPrimaryContainer
            } else {
                MaterialTheme.colorScheme.onSurface
            }
        )
        Text(
            lang.code,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(end = 4.dp)
        )
        statusLabel?.let { label ->
            Text(
                label,
                style = MaterialTheme.typography.labelSmall,
                color = if (enabled) {
                    MaterialTheme.colorScheme.primary
                } else {
                    MaterialTheme.colorScheme.onSurfaceVariant
                },
                textAlign = TextAlign.End,
                modifier = Modifier
                    .width(92.dp)
                    .background(
                        color = if (enabled) {
                            MaterialTheme.colorScheme.surface
                        } else {
                            MaterialTheme.colorScheme.onSurface.copy(alpha = 0.08f)
                        },
                        shape = RoundedCornerShape(50),
                    )
                    .padding(horizontal = 8.dp, vertical = 4.dp)
                    .padding(end = 4.dp),
            )
        }
        if (onTogglePin != null) {
            IconButton(onClick = onTogglePin) {
                Icon(
                    if (isPinned) Icons.Default.Star else Icons.Outlined.StarOutline,
                    contentDescription = stringResource(
                        if (isPinned) R.string.lang_picker_unpin else R.string.lang_picker_pin
                    ),
                    tint = if (isPinned) MaterialTheme.colorScheme.primary
                    else MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

@Composable
private fun Modifier.focusSearchOnPlacement(requester: FocusRequester): Modifier {
    var requested by remember(requester) { mutableStateOf(false) }
    return focusRequester(requester).onGloballyPositioned { field ->
        if (!requested && field.isAttached && field.size.width > 0 && field.size.height > 0) {
            requested = true
            requester.requestFocus()
        }
    }
}
