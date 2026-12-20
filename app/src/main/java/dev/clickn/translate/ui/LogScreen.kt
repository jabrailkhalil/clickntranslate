package dev.clickn.translate.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.BitmapFactory
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import dagger.hilt.android.lifecycle.HiltViewModel
import dev.clickn.translate.R
import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.util.GraphemeBreaks
import java.io.File
import java.io.FileNotFoundException
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import javax.inject.Inject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@HiltViewModel
class LogViewModel @Inject constructor(private val repo: LogRepository) : ViewModel() {
    val entries = repo.entries
    fun clear() = repo.clear()
}

private enum class LogFilter {
    ALL, OCR, TRANSLATION, ERRORS;

    fun accepts(entry: LogRepository.Entry): Boolean = when (this) {
        ALL -> true
        OCR -> entry.category == LogRepository.Category.OCR
        TRANSLATION -> entry.category == LogRepository.Category.TRANSLATE
        ERRORS -> entry.level != LogRepository.Level.INFO
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LogScreen(onBack: () -> Unit, viewModel: LogViewModel = hiltViewModel()) {
    val entries by viewModel.entries.collectAsState()
    var filter by rememberSaveable { mutableStateOf(LogFilter.ALL) }
    val filtered = remember(entries, filter) { entries.asReversed().filter(filter::accepts) }
    val host = remember { SnackbarHostState() }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var showExport by rememberSaveable { mutableStateOf(false) }
    var imageDialog by rememberSaveable { mutableStateOf<String?>(null) }
    val share: (List<LogRepository.Entry>, Boolean, String?) -> Unit = { selection, withImages, singleMessage ->
        scope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching { sendLogExport(context, singleMessage, selection, withImages) }
            }
            result.mapCatching { context.startActivity(it) }.onFailure {
                host.showSnackbar(context.getString(R.string.gallery_export_failed, it.localizedMessage ?: it.javaClass.simpleName))
            }
        }
    }
    val copy: (List<LogRepository.Entry>, String?) -> Unit = { selection, singleMessage ->
        scope.launch {
            val text = singleMessage ?: withContext(Dispatchers.Default) { formatLogExport(context, selection) }
            val message = when (copyLogText(text) { copyLog(context, it) }) {
                LogCopyResult.FAILED -> context.getString(R.string.log_snack_copy_failed)
                LogCopyResult.PREFIX -> context.getString(R.string.log_snack_copied_summary)
                LogCopyResult.FULL -> if (singleMessage != null) {
                    context.getString(R.string.log_snack_copied_full)
                } else {
                    context.getString(R.string.log_snack_copied_format, selection.size)
                }
            }
            host.showSnackbar(message)
        }
    }
    Scaffold(
        topBar = {
            TopAppBar(
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
                title = { Text(stringResource(R.string.log_title)) },
                navigationIcon = {
                    IconButton(onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.common_back)) }
                },
                actions = {
                    IconButton(onClick = { copy(filtered, null) }, enabled = filtered.isNotEmpty()) {
                        Icon(Icons.Filled.ContentCopy, stringResource(R.string.log_copy))
                    }
                    IconButton(onClick = { showExport = true }, enabled = filtered.isNotEmpty()) {
                        Icon(Icons.Filled.Share, stringResource(R.string.log_share))
                    }
                    IconButton(onClick = viewModel::clear) { Icon(Icons.Filled.Delete, stringResource(R.string.log_clear)) }
                },
            )
        },
        snackbarHost = { SnackbarHost(host) },
    ) { padding ->
        Column(Modifier.fillMaxSize().padding(padding)) {
            FlowRow(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                for (item in LogFilter.entries) {
                    val label = when (item) {
                        LogFilter.ALL -> stringResource(R.string.log_filter_all_format, entries.size)
                        LogFilter.OCR -> stringResource(R.string.log_category_ocr)
                        LogFilter.TRANSLATION -> stringResource(R.string.log_filter_translate)
                        LogFilter.ERRORS -> stringResource(R.string.log_filter_errors)
                    }
                    FilterChip(selected = item == filter, onClick = { filter = item }, label = { Text(label) })
                }
            }
            if (filtered.isEmpty()) {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Text(
                        stringResource(if (entries.isEmpty()) R.string.log_empty_no_logs else R.string.log_empty_no_match),
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            } else key(filter) {
                LogEntries(
                    filtered, onImage = { imageDialog = it },
                    onCopy = { copy(emptyList(), it) }, onShare = { share(emptyList(), false, it) },
                )
            }
        }
    }
    if (showExport) {
        val hasImages = filtered.any { !it.imagePath.isNullOrEmpty() }
        LogExportOptions(hasImages, onDismiss = { showExport = false }) { include ->
            showExport = false
            share(filtered, include, null)
        }
    }
    imageDialog?.let { path -> LogImageDialog(path) { imageDialog = null } }
}

@Composable
private fun LogEntries(
    entries: List<LogRepository.Entry>,
    onImage: (String) -> Unit,
    onCopy: (String) -> Unit,
    onShare: (String) -> Unit,
) {
    val state = rememberLazyListState()
    var limit by rememberSaveable { mutableIntStateOf(50) }
    val shown = minOf(entries.size, limit)
    val more by remember(state, shown, entries.size) {
        derivedStateOf { shouldLoadMoreLogs(state.layoutInfo.visibleItemsInfo.lastOrNull()?.index, shown, entries.size, 6) }
    }
    LaunchedEffect(more, shown) { if (more) limit = nextLogPageLimit(shown, entries.size, 50) }
    val locale = LocalConfiguration.current.locales[0]
    val clock = remember(locale) { SimpleDateFormat("HH:mm:ss", locale) }
    LazyColumn(
        state = state, modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        items(count = shown, key = { entries[it].id }) { index ->
            val log = entries[index]
            LogEntryCard(log, clock, onImage, onCopy, onShare)
        }
        item {
            Box(Modifier.fillMaxWidth().padding(vertical = 8.dp), contentAlignment = Alignment.Center) {
                if (shown < entries.size) {
                    TextButton(onClick = { limit = nextLogPageLimit(shown, entries.size, 50) }) {
                        Text(stringResource(R.string.log_load_more_format, shown, entries.size))
                    }
                } else Text(
                    stringResource(R.string.log_all_loaded_format, shown),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun LogEntryCard(
    entry: LogRepository.Entry,
    clock: SimpleDateFormat,
    onImage: (String) -> Unit,
    onCopy: (String) -> Unit,
    onShare: (String) -> Unit,
) {
    val palette = MaterialTheme.colorScheme
    val typography = MaterialTheme.typography
    val time = remember(clock, entry.timestamp) { clock.format(Date(entry.timestamp)) }
    val accent = when (entry.level) {
        LogRepository.Level.INFO -> palette.primary
        LogRepository.Level.WARN -> Color(0xffe6a23c)
        LogRepository.Level.ERROR -> palette.error
    }
    val pair = entry.source != null && entry.translated != null
    val message = if (pair) stringResource(R.string.log_message_pair) else entry.message
    val preview = remember(message) { previewLogText(message) }
    var expanded by rememberSaveable(entry.id) { mutableStateOf(false) }
    Card(
        modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = palette.surface),
        border = BorderStroke(1.dp, palette.outlineVariant),
    ) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(time, style = typography.labelSmall, fontFamily = FontFamily.Monospace, color = palette.onSurfaceVariant)
                Text(
                    stringResource(categoryLabel(entry.category)),
                    Modifier.background(accent.copy(alpha = 0.18f), RoundedCornerShape(4.dp)).padding(horizontal = 6.dp, vertical = 1.dp),
                    color = accent, style = typography.labelSmall, fontWeight = FontWeight.SemiBold,
                )
                entry.elapsedMs?.let {
                    Text(formatLogElapsedMs(it), style = typography.labelSmall, fontFamily = FontFamily.Monospace, color = palette.onSurfaceVariant)
                }
            }
            if (pair) {
                Text(stringResource(R.string.log_card_source_format, entry.source.orEmpty()), style = typography.bodySmall,
                    color = palette.onSurfaceVariant)
                Text(stringResource(R.string.log_card_translated_format, entry.translated.orEmpty()), style = typography.bodyMedium,
                    color = palette.onSurface)
            } else Text(
                if (expanded) message else preview.text, style = typography.bodyMedium,
                color = if (entry.level == LogRepository.Level.ERROR) palette.error else palette.onSurface,
            )
            entry.imagePath?.let { path -> LogImage(path, 720, Modifier.fillMaxWidth().heightIn(max = 180.dp).clickable { onImage(path) }) }
            if (preview.truncated) {
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
                    TextButton(onClick = { expanded = !expanded }) {
                        Text(stringResource(if (expanded) R.string.log_action_collapse else R.string.log_action_expand_full))
                    }
                    TextButton(onClick = { onCopy(message) }) { Text(stringResource(R.string.log_action_copy_full)) }
                    TextButton(onClick = { onShare(message) }) { Text(stringResource(R.string.log_action_share_full)) }
                }
            }
        }
    }
}

private fun categoryLabel(category: LogRepository.Category) = when (category) {
    LogRepository.Category.CAPTURE -> R.string.log_category_capture
    LogRepository.Category.OCR -> R.string.log_category_ocr
    LogRepository.Category.TRANSLATE -> R.string.log_category_translate
    LogRepository.Category.CRASH -> R.string.log_category_crash
}

@Composable
private fun LogExportOptions(hasImages: Boolean, onDismiss: () -> Unit, onExport: (Boolean) -> Unit) {
    var includeImages by rememberSaveable { mutableStateOf(false) }
    CatalystAlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.log_export_options_title)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(stringResource(R.string.log_export_options_message))
                Row(
                    Modifier.fillMaxWidth().clickable(enabled = hasImages) { includeImages = !includeImages },
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Checkbox(checked = hasImages && includeImages, onCheckedChange = { includeImages = it }, enabled = hasImages)
                    Spacer(Modifier.width(8.dp))
                    Text(
                        stringResource(if (hasImages) R.string.log_export_include_images else R.string.log_export_include_images_unavailable),
                        color = if (hasImages) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        },
        confirmButton = {
            TextButton(onClick = { onExport(hasImages && includeImages) }) { Text(stringResource(R.string.log_export_action)) }
        },
        dismissButton = { TextButton(onDismiss) { Text(stringResource(R.string.log_export_cancel)) } },
    )
}

@Composable
private fun LogImageDialog(path: String, dismiss: () -> Unit) {
    CatalystAlertDialog(
        onDismissRequest = dismiss,
        title = { Text(stringResource(R.string.log_capture_image_dialog_title)) },
        text = { LogImage(path, 1600, Modifier.fillMaxWidth().heightIn(max = 500.dp)) },
        confirmButton = { TextButton(dismiss) { Text(stringResource(R.string.common_close)) } },
    )
}

@Composable
private fun LogImage(path: String, maxDimension: Int, modifier: Modifier) {
    var decoded by remember(path, maxDimension) {
        mutableStateOf<Pair<Boolean, ImageBitmap?>>(false to null)
    }
    LaunchedEffect(path, maxDimension) {
        val image = withContext(Dispatchers.IO) {
            val metadata = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeFile(path, metadata)
            if (metadata.outWidth <= 0 || metadata.outHeight <= 0) return@withContext null
            val options = BitmapFactory.Options().apply {
                inSampleSize = calculateImagePreviewSampleSize(metadata.outWidth, metadata.outHeight, maxDimension)
            }
            BitmapFactory.decodeFile(path, options)?.asImageBitmap()
        }
        decoded = true to image
    }
    val bitmap = decoded.second
    if (bitmap != null) {
        Image(bitmap, stringResource(R.string.log_capture_image_content_description), modifier, contentScale = ContentScale.Fit)
    } else if (decoded.first) {
        Text(stringResource(R.string.log_capture_image_missing_format, path),
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

private fun sendLogExport(
    context: Context, singleMessage: String?, entries: List<LogRepository.Entry>, withImages: Boolean,
): Intent {
    val text = if (withImages) null else singleMessage ?: formatLogExport(context, entries)
    val send = Intent(Intent.ACTION_SEND)
    send.putExtra(Intent.EXTRA_SUBJECT, context.getString(R.string.log_share_subject))
    if (text != null && !shouldShareLogAsFile(text)) {
        send.type = "text/plain"
        send.putExtra(Intent.EXTRA_TEXT, text)
    } else {
        val directory = File(context.cacheDir, "log_exports")
        check(directory.isDirectory || directory.mkdirs())
        val output = File.createTempFile("logs-", if (withImages) ".zip" else ".txt", directory)
        try {
            if (text == null) {
                writeLogArchive(output, context, entries)
                send.type = "application/zip"
            } else {
                output.writeText(text)
                send.type = "text/plain"
            }
            val displayName = "clickntranslate-log-${System.currentTimeMillis()}.${output.extension}"
            val uri = FileProvider.getUriForFile(context, "${context.packageName}.logfileprovider", output, displayName)
            send.putExtra(Intent.EXTRA_STREAM, uri)
            send.clipData = ClipData.newRawUri(context.getString(R.string.log_share_subject), uri)
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } catch (error: Exception) {
            output.delete()
            throw error
        }
    }
    return Intent.createChooser(send, context.getString(R.string.log_share_chooser))
}

private fun writeLogArchive(output: File, context: Context, entries: List<LogRepository.Entry>) {
    ZipOutputStream(output.outputStream().buffered()).use { zip ->
        val names = mutableSetOf("clickntranslate-log.txt")
        val included = mutableMapOf<Long, String>()
        for (entry in entries) {
            val path = entry.imagePath ?: continue
            val image = File(path)
            if (!image.isFile) continue
            // Capture files may expire between listing a log and requesting its export.
            val source = try { image.inputStream() } catch (_: FileNotFoundException) { continue }
            source.use { stream ->
                val name = uniqueZipEntryName(zipImageEntryName(entry.id, path), names)
                zip.putNextEntry(ZipEntry(name))
                stream.copyTo(zip)
                zip.closeEntry()
                included[entry.id] = name
            }
        }
        zip.putNextEntry(ZipEntry("clickntranslate-log.txt"))
        zip.write(formatLogExport(context, entries, included).toByteArray())
        zip.closeEntry()
    }
}

private fun formatLogExport(
    context: Context, entries: List<LogRepository.Entry>, includedImages: Map<Long, String>? = null,
): String {
    val locale = context.resources.configuration.locales[0]
    val timestamp = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", locale)
    return buildString {
        // Android resource compilation can discard trailing whitespace from labels.
        fun field(label: Int, value: String, indent: Boolean = true) {
            if (indent) append("  ")
            append(context.getString(label).trimEnd()).append(' ').appendLine(value)
        }
        appendLine(context.getString(R.string.log_export_header_format, entries.size))
        field(R.string.log_export_export_time, timestamp.format(Date()), indent = false)
        appendLine("─".repeat(40))
        for (entry in entries) {
            append(timestamp.format(Date(entry.timestamp))).append(" [")
            append(context.getString(categoryLabel(entry.category))).append('/').append(entry.level.name).append("] ")
            entry.elapsedMs?.let { append('[').append(formatLogElapsedMs(it)).append("] ") }
            appendLine(if (entry.source != null && entry.translated != null) context.getString(R.string.log_message_pair) else entry.message)
            entry.source?.let { field(R.string.log_export_source, it) }
            entry.translated?.let { field(R.string.log_export_translated, it) }
            val imageName = if (includedImages == null) {
                entry.imagePath?.substringAfterLast('/')?.substringAfterLast('\\')
            } else {
                includedImages[entry.id]
            }
            imageName?.let { field(R.string.log_export_image, it) }
        }
    }
}

private fun copyLog(context: Context, text: String): Boolean = try {
    val clipboard = context.getSystemService(ClipboardManager::class.java)
    clipboard?.setPrimaryClip(ClipData.newPlainText(context.getString(R.string.log_clipboard_label), text))
    clipboard != null
} catch (_: RuntimeException) {
    false
}

internal enum class LogCopyResult { FULL, PREFIX, FAILED }

internal fun copyLogText(text: String, write: (String) -> Boolean): LogCopyResult {
    if (!shouldShareLogAsFile(text) && write(text)) return LogCopyResult.FULL
    val limit = 64 * 1024
    if (text.length <= limit) return LogCopyResult.FAILED
    val end = GraphemeBreaks.prefixEnd(text, limit)
    if (end == 0 || !write(text.substring(0, end))) return LogCopyResult.FAILED
    return LogCopyResult.PREFIX
}

internal data class LogPreview(val text: String, val truncated: Boolean, val omittedChars: Int)

internal fun previewLogText(text: String, maxChars: Int = 2048, maxLines: Int = 80): LogPreview {
    if (maxChars < 0 || maxLines <= 0) return LogPreview("", true, text.length)
    var end = minOf(text.length, maxChars)
    var lines = 1
    for (i in 0 until end) {
        if (text[i] == '\n' && ++lines > maxLines) {
            end = i
            break
        }
    }
    if (end == text.length) return LogPreview(text, false, 0)
    end = GraphemeBreaks.prefixEnd(text, end)
    while (end > 0 && text[end - 1].isWhitespace()) end--
    return LogPreview(text.substring(0, end), true, text.length - end)
}

internal fun shouldShareLogAsFile(text: String): Boolean = text.length > 256 * 1024

internal fun nextLogPageLimit(currentLimit: Int, totalCount: Int, pageSize: Int): Int {
    val total = totalCount.coerceAtLeast(0)
    if (pageSize <= 0) return total
    val current = currentLimit.coerceIn(0, total)
    return current + minOf(pageSize, total - current)
}

internal fun shouldLoadMoreLogs(
    lastVisibleItemIndex: Int?, displayedCount: Int, totalCount: Int, prefetchThreshold: Int,
): Boolean {
    if (lastVisibleItemIndex == null || displayedCount <= 0 || displayedCount >= totalCount) return false
    return lastVisibleItemIndex >= displayedCount - prefetchThreshold.coerceIn(0, displayedCount)
}

internal fun formatLogElapsedMs(elapsedMs: Long): String {
    val ms = elapsedMs.coerceAtLeast(0)
    if (ms < 1_000) return "${ms}ms"
    if (ms < 10_000) {
        val tenths = (ms + 50) / 100
        return "${tenths / 10}.${tenths % 10}s"
    }
    val roundedSeconds = ms / 1_000 + if (ms % 1_000 >= 500) 1 else 0
    return "${roundedSeconds}s"
}

internal fun calculateImagePreviewSampleSize(width: Int, height: Int, maxDimension: Int): Int {
    if (minOf(width, height, maxDimension) <= 0) return 1
    val ratio = maxOf(width, height) / maxDimension
    return Integer.highestOneBit(ratio).coerceAtLeast(1)
}

internal fun zipImageEntryName(logId: Long, imagePath: String): String =
    "images/$logId-${sanitizeZipFileName(imagePath.substringAfterLast('/').substringAfterLast('\\'))}"

internal fun sanitizeZipFileName(rawName: String): String {
    val safe = buildString(rawName.length) {
        for (c in rawName) append(if (c.isLetterOrDigit() || c == '_' || c == '-' || c == '.') c else '-')
    }
    return safe.trim('-').ifEmpty { "image.png" }
}

internal fun uniqueZipEntryName(preferred: String, usedNames: MutableSet<String>): String {
    if (usedNames.add(preferred)) return preferred
    val dot = preferred.lastIndexOf('.')
    val stem = if (dot > 0) preferred.substring(0, dot) else preferred
    val extension = if (dot > 0) preferred.substring(dot) else ""
    var suffix = 2
    while (true) {
        val name = "$stem-${suffix++}$extension"
        if (usedNames.add(name)) return name
    }
}
