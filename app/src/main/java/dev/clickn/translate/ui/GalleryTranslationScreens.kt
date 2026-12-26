package dev.clickn.translate.ui

import android.annotation.SuppressLint
import android.app.Activity
import android.net.Uri
import android.text.format.DateUtils
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.rememberTransformableState
import androidx.compose.foundation.gestures.transformable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.AddPhotoAlternate
import androidx.compose.material.icons.filled.Cancel
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SecondaryTabRow
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.key
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.Hyphens
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import android.content.Context
import android.content.ContextWrapper
import androidx.lifecycle.viewModelScope
import dev.clickn.translate.R
import dev.clickn.translate.util.copyTextOrNotify
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.SecureSettingsUnavailableException
import dev.clickn.translate.data.TranslationPreset
import dev.clickn.translate.data.TranslationPresetCatalog
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.gallery.GalleryImageDecoder
import dev.clickn.translate.gallery.GalleryExportProgress
import dev.clickn.translate.gallery.GalleryExportRenderMode
import dev.clickn.translate.gallery.GalleryExportReceipts
import dev.clickn.translate.gallery.GalleryExportRecoveryStatus
import dev.clickn.translate.gallery.GalleryItemStatus
import dev.clickn.translate.gallery.GalleryTaskStatus
import dev.clickn.translate.gallery.GalleryTranslationExporter
import dev.clickn.translate.gallery.GalleryTranslationItemEntity
import dev.clickn.translate.gallery.GalleryTranslationManager
import dev.clickn.translate.gallery.GalleryTranslationRepository
import dev.clickn.translate.gallery.GalleryTranslationTaskEntity
import dev.clickn.translate.gallery.GalleryTranslationWorkPolicy
import dev.clickn.translate.gallery.GalleryTaskSnapshotException
import dev.clickn.translate.gallery.GalleryTranslatedPreviewStore
import dev.clickn.translate.gallery.galleryCanExport
import dev.clickn.translate.gallery.loadGalleryBitmap
import dagger.hilt.android.lifecycle.HiltViewModel
import java.text.DateFormat
import java.util.Date
import javax.inject.Inject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch
import kotlin.math.floor

internal class GallerySubmission(val uris: List<String>, val settings: Settings)

/** The reviewed settings may contain credentials, so retain them only in the ViewModel. */
internal class GalleryImportSession(
    private val owner: CoroutineScope,
    private val create: suspend (GallerySubmission) -> String,
) {
    var pendingSubmission by mutableStateOf<GallerySubmission?>(null)
    var preparation by mutableStateOf<Deferred<String>?>(null)
        private set

    fun start(submission: GallerySubmission) {
        if (preparation != null) return
        pendingSubmission = null
        preparation = owner.async { create(submission) }
    }

    fun consume(request: Deferred<String>): Boolean {
        if (preparation !== request) return false
        preparation = null
        return true
    }

    fun close() {
        pendingSubmission = null
        preparation?.cancel()
        preparation = null
    }
}

@Composable
fun GalleryTranslationConfirmScreen(
    selectedUris: List<String>,
    onSelectionChanged: (List<String>) -> Unit,
    onBack: () -> Unit,
    onCreated: (String) -> Unit,
    viewModel: GalleryTranslationViewModel = hiltViewModel(),
    presetViewModel: MainViewModel = hiltViewModel(),
) {
    val settings by viewModel.settings.collectAsState(initial = null)
    GalleryTranslationConfirmContent(settings, selectedUris, onSelectionChanged, onBack, onCreated, viewModel, presetViewModel)
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun GalleryTranslationConfirmContent(
    settings: Settings?,
    selectedUris: List<String>,
    onSelectionChanged: (List<String>) -> Unit,
    onBack: () -> Unit,
    onCreated: (String) -> Unit,
    viewModel: GalleryTranslationViewModel,
    presetViewModel: MainViewModel,
) {
    val context = LocalContext.current
    val importSession = viewModel.importSession
    val preparation = importSession.preparation
    val creating = preparation != null
    val currentOnCreated by rememberUpdatedState(onCreated)
    var errorMessage by remember { mutableStateOf("") }
    var previewIndex by rememberSaveable { mutableStateOf<Int?>(null) }
    var pickerRefresh by remember { mutableStateOf(GalleryPickerRefresh()) }
    var showPresetSwitcher by rememberSaveable { mutableStateOf(false) }
    val snackbarHostState = remember { SnackbarHostState() }
    val picker = rememberLauncherForActivityResult(
        ActivityResultContracts.PickMultipleVisualMedia(
            GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK
        )
    ) { uris ->
        if (uris.isNotEmpty()) {
            val additions = uris.map(Uri::toString)
            val selection = GalleryTranslationWorkPolicy.mergeSelection(selectedUris, additions)
            pickerRefresh = pickerRefresh.afterPicker(selection, additions)
            onSelectionChanged(selection)
        }
    }
    val activity = remember(context) { galleryHostActivity(context) }
    DisposableEffect(importSession, activity) {
        onDispose { if (activity?.isChangingConfigurations != true) importSession.close() }
    }
    fun leave() {
        importSession.close()
        onBack()
    }
    BackHandler(onBack = ::leave)
    fun startSubmission(submission: GallerySubmission) {
        errorMessage = ""
        importSession.start(submission)
    }
    LaunchedEffect(preparation) {
        val request = preparation ?: return@LaunchedEffect
        val taskId = try {
            request.await()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: Exception) {
            if (importSession.consume(request)) {
                errorMessage = if (error is SecureSettingsUnavailableException) {
                    context.getString(R.string.settings_secure_storage_unavailable)
                } else error.message ?: error.javaClass.simpleName
            }
            return@LaunchedEffect
        }
        if (importSession.consume(request)) currentOnCreated(taskId)
    }
    previewIndex?.let { initialPage ->
        GalleryImagePreviewDialog(
            sources = selectedUris.mapIndexed { index, uri ->
                GalleryPreviewSource(
                    sourceUri = uri,
                    localPath = "",
                    loadRevision = pickerRefresh.revisionOf(uri),
                    displayName = context.getString(
                        R.string.gallery_preview_selected_name,
                        index + 1,
                    ),
                )
            },
            initialPage = initialPage,
            imageDecoder = viewModel.imageDecoder,
            onDismiss = { previewIndex = null },
        )
    }
    importSession.pendingSubmission?.let { submission ->
        CatalystAlertDialog(
            onDismissRequest = { importSession.pendingSubmission = null },
            title = {
                Text(stringResource(R.string.gallery_confirm_create_dialog_title))
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(pluralStringResource(
                        R.plurals.gallery_confirm_create_dialog_message,
                        submission.uris.size,
                        submission.uris.size,
                    ))
                    Text(stringResource(R.string.gallery_confirm_language,
                        Languages.nameOf(context, submission.settings.sourceLang),
                        Languages.nameOf(context, submission.settings.targetLang)))
                    Text(stringResource(R.string.gallery_confirm_translator,
                        galleryTranslatorName(submission.settings.translatorEngine,
                            submission.settings.sourceLang, submission.settings.targetLang)))
                    GalleryImageNotice(submission.settings)
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        startSubmission(submission)
                    }
                ) {
                    Text(stringResource(R.string.gallery_confirm_create_dialog_confirm))
                }
            },
            dismissButton = {
                TextButton(onClick = { importSession.pendingSubmission = null }) {
                    Text(stringResource(android.R.string.cancel))
                }
            },
        )
    }

    Scaffold(snackbarHost = { SnackbarHost(snackbarHostState) }, topBar = {
        GalleryTopBar(stringResource(R.string.gallery_confirm_title), ::leave)
    }) { insets ->
        Column(Modifier.fillMaxSize().padding(insets).padding(16.dp)) {
            LazyColumn(modifier = Modifier.weight(1f), contentPadding = androidx.compose.foundation.layout.PaddingValues(bottom = 16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp)) {
                item("settings") {
                    Card(modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(8.dp),
                        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            Text(stringResource(R.string.gallery_confirm_settings), style = MaterialTheme.typography.titleMedium,
                                fontWeight = FontWeight.SemiBold)
                            val current = settings
                            if (current == null) CircularProgressIndicator(Modifier.size(24.dp)) else {
                                Text(stringResource(R.string.gallery_confirm_language, Languages.nameOf(context, current.sourceLang),
                                    Languages.nameOf(context, current.targetLang)))
                                Text(stringResource(R.string.gallery_confirm_ocr,
                                    galleryRecognizerName(current.ocrEngine, current.translatorEngine)))
                                Text(stringResource(R.string.gallery_confirm_translator,
                                    galleryTranslatorName(current.translatorEngine, current.sourceLang, current.targetLang)))
                                MobileLanguageWarning(current)
                                GalleryImageNotice(current)
                            }
                            GalleryPresetDisclosure(showPresetSwitcher, !creating, content = {
                                GalleryPresetSwitcher(settings, presetViewModel, snackbarHostState, !creating)
                            }) { showPresetSwitcher = !showPresetSwitcher }
                        }
                    }
                }
                item("count") {
                    Text(pluralStringResource(R.plurals.gallery_confirm_count, selectedUris.size, selectedUris.size),
                        style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold)
                }
                item("photos") {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (selectedUris.isEmpty()) Text(stringResource(R.string.gallery_confirm_empty_selection),
                            color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
                        BoxWithConstraints(Modifier.fillMaxWidth()) {
                            val columnCount = galleryThumbnailColumnCount(maxWidth.value)
                            val tile = Modifier.width(galleryThumbnailWidthDp(maxWidth.value, columnCount).dp)
                            FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp), maxItemsInEachRow = columnCount) {
                                selectedUris.forEachIndexed { index, uri -> key(uri) {
                                    GallerySelectedThumbnail(uri, index, !creating, viewModel.imageDecoder, pickerRefresh.revisionOf(uri), tile,
                                        onPreview = { previewIndex = index },
                                        onRemove = { onSelectionChanged(GalleryTranslationWorkPolicy.removeSelection(selectedUris, uri)) })
                                } }
                                if (selectedUris.size < GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK)
                                    GalleryAddImageTile(tile, !creating) {
                                        picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                                    }
                            }
                        }
                    }
                }
                if (errorMessage.isNotBlank()) item("error") {
                    Text(stringResource(R.string.gallery_confirm_error, errorMessage), color = MaterialTheme.colorScheme.error,
                        style = MaterialTheme.typography.bodyMedium)
                }
            }
            Button(onClick = {
                val current = settings ?: return@Button
                val submission = GallerySubmission(selectedUris.toList(), current)
                if (submission.uris.size >= GalleryTranslationWorkPolicy.FOREGROUND_IMAGE_THRESHOLD)
                    importSession.pendingSubmission = submission
                else startSubmission(submission)
            }, modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp), enabled = !creating && selectedUris.isNotEmpty() && setupLanguagePairReady(settings)) {
                if (creating) {
                    CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
                    Text(stringResource(R.string.gallery_confirm_creating), Modifier.padding(start = 10.dp))
                } else Text(stringResource(R.string.gallery_confirm_create))
            }
        }
    }
}

@Composable
private fun galleryTranslatorName(selected: TranslatorEngine, source: String, target: String): String {
    val actual = GalleryTranslationWorkPolicy.resolvedTranslator(selected, source, target)
    val name = stringResource(translatorEngineLabelRes(actual))
    return if (actual == selected) name else stringResource(R.string.gallery_translator_text_fallback,
        name, stringResource(translatorEngineLabelRes(selected)))
}

@Composable
private fun galleryRecognizerName(ocr: OcrEngineKind, translator: TranslatorEngine?): String =
    if (translator == TranslatorEngine.YOUDAO_PICTRANS) stringResource(translatorEngineLabelRes(translator))
    else stringResource(ocrEngineLabelRes(ocr))

@Composable
private fun GalleryImageNotice(settings: Settings) {
    val recipients = mutableListOf<String>()
    for (engine in GalleryTranslationWorkPolicy.ocrRecipients(settings)) {
        recipients.add(stringResource(ocrEngineLabelRes(engine)))
    }
    if (GalleryTranslationWorkPolicy.sendsImageToTranslator(settings)) {
        recipients.add(stringResource(translatorEngineLabelRes(settings.translatorEngine)))
    }
    if (recipients.isEmpty()) return
    val locale = androidx.compose.ui.platform.LocalConfiguration.current.locales[0]
    val names = remember(locale, recipients) { android.icu.text.ListFormatter.getInstance(locale).format(recipients) }
    Text(stringResource(R.string.gallery_confirm_image_recipients, names), style = MaterialTheme.typography.bodyMedium,
        fontWeight = FontWeight.Medium)
}

internal tailrec fun galleryHostActivity(value: Context): Activity? = when (value) {
    is Activity -> value
    is ContextWrapper -> if (value.baseContext === value) null else galleryHostActivity(value.baseContext)
    else -> null
}

@Composable
private fun GalleryTopBar(title: String, onBack: () -> Unit, actions: @Composable RowScope.() -> Unit = {}) {
    val density = LocalDensity.current
    val minimum = TopAppBarDefaults.TopAppBarExpandedHeight
    var height by remember(title, density) { mutableStateOf(minimum) }
    TopAppBar(
        expandedHeight = height,
        title = {
            Text(title, style = MaterialTheme.typography.titleLarge.copy(hyphens = Hyphens.Auto), onTextLayout = {
                // The app bar constrains the label box. The paragraph retains its full line height.
                val lines = with(density) { it.multiParagraph.height.toDp() }
                height = maxOf(minimum, lines + 8.dp)
            })
        },
        navigationIcon = {
            IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.common_back)) }
        },
        actions = actions,
    )
}

@Composable
private fun GalleryTasksBar(onBack: () -> Unit, onCreate: () -> Unit) {
    val title = stringResource(R.string.gallery_tasks_title)
    val add = stringResource(R.string.gallery_tasks_new)
    val measure = rememberTextMeasurer()
    val labels = measure.measure(title, MaterialTheme.typography.titleLarge, softWrap = false).size.width +
        measure.measure(add, MaterialTheme.typography.labelLarge, softWrap = false).size.width
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        // Reserve the navigation slot, icon and button padding before showing both labels.
        val showLabel = with(LocalDensity.current) { labels.toDp() + 116.dp <= maxWidth }
        GalleryTopBar(title, onBack) {
            if (showLabel) TextButton(onClick = onCreate) {
                Icon(Icons.Default.AddPhotoAlternate, null)
                Text(add, Modifier.padding(start = 4.dp))
            } else IconButton(onClick = onCreate) {
                Icon(Icons.Default.AddPhotoAlternate, add)
            }
        }
    }
}

@Composable
internal fun GalleryPresetDisclosure(expanded: Boolean, enabled: Boolean, content: @Composable () -> Unit, toggle: () -> Unit) {
    Column {
        HorizontalDivider()
        val transition = tween<androidx.compose.ui.unit.IntSize>(durationMillis = 220, easing = FastOutSlowInEasing)
        AnimatedVisibility(expanded, enter = expandVertically(animationSpec = transition, expandFrom = Alignment.Top),
            exit = shrinkVertically(animationSpec = transition, shrinkTowards = Alignment.Top)) {
            Column { Spacer(modifier = Modifier.height(10.dp)); content() }
        }
        Spacer(modifier = Modifier.height(10.dp))
        Row(Modifier.fillMaxWidth().clickable(enabled = enabled, role = Role.Button,
            interactionSource = remember { MutableInteractionSource() }, indication = null, onClick = toggle).padding(vertical = 2.dp),
            horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
            Icon(if (expanded) Icons.Default.KeyboardArrowUp else Icons.Default.KeyboardArrowDown, null,
                Modifier.size(20.dp), tint = MaterialTheme.colorScheme.primary)
            Text(stringResource(if (expanded) R.string.gallery_confirm_hide_presets else R.string.gallery_confirm_show_presets),
                Modifier.padding(start = 2.dp), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
        }
    }
}

@Composable
private fun GalleryPresetSwitcher(
    settings: Settings?,
    viewModel: MainViewModel,
    snackbarHostState: SnackbarHostState,
    enabled: Boolean = true,
) {
    val picker = rememberHomePresetPicker(settings, viewModel, snackbarHostState, enabled)
    PresetCarousel(picker.entries, picker.active, picker.issues, picker.select, picker.blocked)
}

internal fun galleryThumbnailColumnCount(
    availableWidthDp: Float,
    minThumbnailWidthDp: Float = 96f,
    spacingDp: Float = 8f,
): Int {
    if (!availableWidthDp.isFinite() || availableWidthDp <= 0f) return 1
    val minimum = minThumbnailWidthDp.takeIf { it.isFinite() && it > 0f } ?: 96f
    val spacing = spacingDp.takeIf { it.isFinite() && it >= 0f } ?: 8f
    return floor((availableWidthDp + spacing) / (minimum + spacing))
        .toInt()
        .coerceAtLeast(1)
}

internal fun galleryThumbnailWidthDp(
    availableWidthDp: Float,
    columnCount: Int,
    spacingDp: Float = 8f,
): Float {
    if (!availableWidthDp.isFinite() || availableWidthDp <= 0f) return 0f
    val columns = columnCount.coerceAtLeast(1)
    val spacing = spacingDp.takeIf { it.isFinite() && it >= 0f } ?: 8f
    return ((availableWidthDp - spacing * (columns - 1)) / columns).coerceAtLeast(0f)
}

@SuppressLint("ProduceStateDoesNotAssignValue")
@Composable
private fun GallerySelectedThumbnail(
    uriString: String,
    index: Int,
    enabled: Boolean,
    imageDecoder: GalleryImageDecoder,
    loadRevision: Long,
    modifier: Modifier = Modifier,
    onPreview: () -> Unit,
    onRemove: () -> Unit,
) {
    val bitmap by key(loadRevision) {
        produceState<android.graphics.Bitmap?>(null, uriString, imageDecoder) {
            value = loadGalleryBitmap { imageDecoder.decodeThumbnail(uriString, "") }
        }
    }
    val label = stringResource(R.string.gallery_preview_selected_name, index + 1)
    Card(onClick = onPreview, enabled = enabled, modifier = modifier.aspectRatio(1f).semantics { contentDescription = label },
        shape = RoundedCornerShape(8.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
        Box(Modifier.fillMaxSize()) {
            bitmap?.let { Image(it.asImageBitmap(), null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop) }
            IconButton(onClick = onRemove, enabled = enabled, modifier = Modifier.align(Alignment.TopEnd).size(36.dp)) {
                Icon(Icons.Default.Delete, stringResource(R.string.gallery_confirm_remove_photo, index + 1), tint = MaterialTheme.colorScheme.error)
            }
        }
    }
}

@Composable
private fun GalleryAddImageTile(modifier: Modifier, enabled: Boolean, onClick: () -> Unit) {
    val line = MaterialTheme.colorScheme.outlineVariant
    Surface(onClick = onClick, enabled = enabled, modifier = modifier.aspectRatio(1f),
        shape = RoundedCornerShape(8.dp), color = MaterialTheme.colorScheme.surface) {
        Box(Modifier.fillMaxSize().drawBehind {
            val strokeWidth = 1.dp.toPx()
            val half = strokeWidth / 2
            drawRoundRect(line, Offset(half, half), Size((size.width-strokeWidth).coerceAtLeast(0f), (size.height-strokeWidth).coerceAtLeast(0f)),
                CornerRadius(8.dp.toPx()), style = Stroke(strokeWidth, pathEffect = PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 4.dp.toPx()))))
        }, contentAlignment = Alignment.Center) {
            Icon(imageVector = Icons.Default.Add, contentDescription = stringResource(R.string.gallery_confirm_add_photos),
                modifier = Modifier.size(28.dp), tint = MaterialTheme.colorScheme.primary)
        }
    }
}

@Composable
fun GalleryTranslationTasksScreen(
    onBack: () -> Unit,
    onImagesSelected: (List<String>) -> Unit,
    onOpenTask: (String) -> Unit,
    viewModel: GalleryTranslationViewModel = hiltViewModel(),
) {
    val history by viewModel.tasks.collectAsStateWithLifecycle<List<GalleryTranslationTaskEntity>?>(initialValue = null)
    val tasks = history
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK)) {
        if (it.isNotEmpty()) onImagesSelected(it.map(Uri::toString))
    }
    BackHandler(onBack = onBack)
    Scaffold(topBar = {
        GalleryTasksBar(onBack) { picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }
    }) { padding ->
        Column(Modifier.fillMaxSize().padding(padding)) {
            GalleryExportRecoverySection(viewModel, modifier = Modifier.padding(horizontal = 16.dp))
            if (tasks == null) Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                CircularProgressIndicator()
            } else if (tasks.isEmpty()) Box(Modifier.weight(1f).fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) {
                Text(stringResource(R.string.gallery_tasks_empty), color = MaterialTheme.colorScheme.onSurfaceVariant)
            } else LazyColumn(Modifier.weight(1f).fillMaxWidth(), contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                items(tasks, key = GalleryTranslationTaskEntity::id) { task -> GalleryTaskCard(task) { onOpenTask(task.id) } }
            }
        }
    }
}

internal class GalleryExportSession(private val scope: CoroutineScope) {
    class Report(val task: String, val result: dev.clickn.translate.gallery.GalleryExportResult?, val error: String?) {
        fun message(context: Context): String {
            val stats = result ?: return context.getString(R.string.gallery_export_failed, error)
            if (stats.total == 0) return context.getString(R.string.gallery_export_empty)
            // Both PNG and text-only tasks save files. Pluralize each outcome
            // independently and never report a successful save when all failed.
            return buildList {
                if (stats.exported > 0) add(context.resources.getQuantityString(
                    R.plurals.gallery_export_success, stats.exported, stats.exported))
                if (stats.failed > 0) add(context.resources.getQuantityString(
                    R.plurals.gallery_export_failed_count, stats.failed, stats.failed))
            }.joinToString(" ")
        }
    }
    var activeTask by mutableStateOf<String?>(null)
        private set
    var progress by mutableStateOf<GalleryExportProgress?>(null)
        private set
    var report by mutableStateOf<Report?>(null)
        private set
    fun start(task: String, estimate: Int,
        write: suspend ((GalleryExportProgress) -> Unit) -> dev.clickn.translate.gallery.GalleryExportResult): Boolean {
        if (activeTask != null) return false
        activeTask = task
        progress = GalleryExportProgress(0, estimate, "")
        report = null
        scope.launch {
            try {
                report = Report(task, write { progress = it }, null)
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (error: Exception) {
                report = Report(task, null, error.message ?: error.javaClass.simpleName)
            } finally { progress = null; activeTask = null }
        }
        return true
    }
    suspend fun present(value: Report, show: suspend () -> Unit) {
        if (report !== value) return
        show()
        consume(value)
    }

    fun consume(value: Report) { if (report === value) report = null }
}

internal data class GalleryTaskContents(
    val task: GalleryTranslationTaskEntity?,
    val items: List<GalleryTranslationItemEntity>,
)

internal fun galleryTaskContents(
    tasks: Flow<GalleryTranslationTaskEntity?>,
    items: Flow<List<GalleryTranslationItemEntity>>,
): Flow<GalleryTaskContents> = combine(tasks, items, ::GalleryTaskContents)

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun GalleryTranslationTaskDetailScreen(
    taskId: String,
    onBack: () -> Unit,
    onDeleted: () -> Unit,
    viewModel: GalleryTranslationViewModel = hiltViewModel(),
) {
    val contentsFlow = remember(taskId, viewModel) {
        galleryTaskContents(viewModel.observeTask(taskId), viewModel.observeItems(taskId))
    }
    val contents by contentsFlow.collectAsStateWithLifecycle<GalleryTaskContents?>(initialValue = null)
    val task = contents?.task
    val items = contents?.items.orEmpty()
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val snackbarHostState = remember { SnackbarHostState() }
    var showDeleteDialog by rememberSaveable(taskId) { mutableStateOf(false) }
    var showCancelDialog by rememberSaveable(taskId) { mutableStateOf(false) }
    var actionsExpanded by remember { mutableStateOf(false) }
    var previewItemId by rememberSaveable(taskId) { mutableStateOf<String?>(null) }
    var resultFilterIndex by rememberSaveable(taskId) { mutableIntStateOf(0) }
    val resultFilter = GalleryResultFilter.entries.getOrNull(resultFilterIndex) ?: GalleryResultFilter.ALL
    val filteredItems = remember(items, resultFilter) { items.filter { galleryResultFilterMatches(resultFilter, it.status) } }
    val previewItems = filteredItems.filterNot { galleryResultThumbnailShowsProcessing(it.status) }
    val exports = viewModel.exportSession
    val exportLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) exports.start(taskId, task?.successCount ?: 0) { progress -> viewModel.exportTask(taskId, uri, progress) }
    }
    val report = exports.report
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(report, taskId, lifecycle) {
        if (report == null || report.task != taskId) return@LaunchedEffect
        val message = report.message(context)
        lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            exports.present(report) { snackbarHostState.showSnackbar(message) }
        }
    }
    BackHandler(onBack = onBack)
    previewItemId?.let { selectedId ->
        val initialPage = previewItems.indexOfFirst { item -> item.id == selectedId }
        if (initialPage >= 0) {
            GalleryImagePreviewDialog(
                sources = previewItems.map { item ->
                    GalleryPreviewSource(
                        sourceUri = item.sourceUri,
                        localPath = item.localPath,
                        displayName = item.displayName,
                        resultItem = item,
                    )
                },
                initialPage = initialPage,
                imageDecoder = viewModel.imageDecoder,
                resultPreviewLoader = viewModel::loadResultPreview,
                onDismiss = { previewItemId = null },
            )
        }
    }

    if (showDeleteDialog) GalleryTaskDecision(R.string.gallery_task_delete_title, R.string.gallery_task_delete_message,
        R.string.gallery_task_delete, close = { showDeleteDialog = false }) {
        scope.launch { viewModel.delete(taskId); onDeleted() }
    }
    if (showCancelDialog) GalleryTaskDecision(R.string.gallery_task_cancel_title, R.string.gallery_task_cancel_message,
        R.string.gallery_task_cancel, close = { showCancelDialog = false }) { scope.launch { viewModel.cancel(taskId) } }

    val currentTask = task
    val exportRenderMode = currentTask?.let(viewModel::exportRenderModeForTask)
    val currentExportProgress = exports.progress.takeIf { exports.activeTask == taskId }
    val canExport = currentTask != null &&
        exportRenderMode != null &&
        galleryCanExport(currentTask.status, currentTask.successCount, exportRenderMode)

    Scaffold(snackbarHost = { SnackbarHost(snackbarHostState) }, topBar = {
        GalleryTopBar(stringResource(R.string.gallery_task_detail_title), onBack,
            actions = { Box {
                IconButton(onClick = { actionsExpanded = true }) { Icon(Icons.Default.MoreVert, stringResource(R.string.gallery_task_more_actions)) }
                DropdownMenu(expanded = actionsExpanded, onDismissRequest = { actionsExpanded = false }) {
                    val exportLabel = when {
                        currentExportProgress != null -> stringResource(R.string.gallery_exporting, currentExportProgress.completed, currentExportProgress.total)
                        exportRenderMode == GalleryExportRenderMode.UNSUPPORTED_FLOATING -> stringResource(R.string.gallery_export_text_action)
                        else -> stringResource(R.string.gallery_export_action)
                    }
                    DropdownMenuItem(text = { Text(exportLabel) }, enabled = canExport && exports.activeTask == null,
                        leadingIcon = { Icon(Icons.Default.Download, null) },
                        onClick = { actionsExpanded = false; exportLauncher.launch(null) })
                    DropdownMenuItem(text = { Text(stringResource(R.string.gallery_task_delete), color = MaterialTheme.colorScheme.error) },
                        leadingIcon = { Icon(Icons.Default.Delete, null, tint = MaterialTheme.colorScheme.error) },
                        onClick = { actionsExpanded = false; showDeleteDialog = true })
                }
            } })
    }) { padding ->
        if (currentTask == null) Box(Modifier.fillMaxSize().padding(padding), contentAlignment = Alignment.Center) {
            if (contents == null) CircularProgressIndicator() else Text(stringResource(R.string.gallery_task_missing))
        } else LazyColumn(Modifier.fillMaxSize().padding(padding), contentPadding = androidx.compose.foundation.layout.PaddingValues(vertical = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item("export-recovery") {
                GalleryExportRecoverySection(viewModel, enabled = exports.activeTask == null, modifier = Modifier.padding(horizontal = 16.dp))
            }
            item("summary") { Box(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
                GalleryTaskSummary(currentTask, onCancel = { showCancelDialog = true },
                    onRetry = { scope.launch { viewModel.retryFailed(taskId) } })
            } }
            stickyHeader(key = "gallery-result-tabs") {
                GalleryResultTabs(resultFilter, items) { resultFilterIndex = it.ordinal }
            }
            items(filteredItems, key = GalleryTranslationItemEntity::id) { item ->
                Box(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
                    GalleryResultItem(item, thumbnailLoader = viewModel::loadResultThumbnail, onPreview = { previewItemId = item.id })
                }
            }
        }
    }
}

@Composable
private fun GalleryTaskDecision(title: Int, message: Int, accept: Int, close: () -> Unit, perform: () -> Unit) {
    CatalystAlertDialog(onDismissRequest = close, title = { Text(stringResource(title)) }, text = { Text(stringResource(message)) },
        confirmButton = { TextButton(onClick = { close(); perform() }) { Text(stringResource(accept), color = MaterialTheme.colorScheme.error) } },
        dismissButton = { TextButton(onClick = close) { Text(stringResource(android.R.string.cancel)) } })
}

@Composable
private fun GalleryExportRecoverySection(
    viewModel: GalleryTranslationViewModel,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
) {
    val status by viewModel.exportRecovery.collectAsState()
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    fun runAction(action: suspend () -> GalleryExportRecoveryStatus) {
        scope.launch {
            busy = true
            failed = false
            try {
                failed = !action().journalAvailable
            } catch (cancellation: CancellationException) {
                throw cancellation
            } catch (_: Exception) {
                failed = true // Never show provider exception messages/URIs.
            } finally {
                busy = false
            }
        }
    }
    GalleryExportRecoveryNotice(status, busy || !enabled, failed,
        onRecheck = { runAction(viewModel::checkExportRecovery) },
        onKeep = { token -> runAction { viewModel.keepExportFiles(token) } }, modifier = modifier)
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun GalleryExportRecoveryNotice(
    status: GalleryExportRecoveryStatus,
    busy: Boolean,
    failed: Boolean,
    onRecheck: () -> Unit,
    onKeep: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    var confirmingToken by remember { mutableStateOf<String?>(null) }
    if (status.allClean) return
    Card(modifier.fillMaxWidth(), colors = CardDefaults.cardColors(
        containerColor = MaterialTheme.colorScheme.surfaceVariant)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.gallery_export_recovery_title), style = MaterialTheme.typography.titleSmall)
            Text(when {
                failed -> stringResource(R.string.gallery_export_recovery_error)
                !status.journalAvailable -> stringResource(R.string.gallery_export_recovery_unavailable)
                status.reviewCount > 0 -> stringResource(R.string.gallery_export_recovery_pending, status.reviewCount)
                else -> stringResource(R.string.gallery_export_recovery_cleanup)
            }, style = MaterialTheme.typography.bodyMedium)
            if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = onRecheck, enabled = !busy) {
                    Text(stringResource(R.string.gallery_export_recovery_check))
                }
                if (status.reviewToken != null && status.reviewCount > 0) {
                    TextButton(onClick = { confirmingToken = status.reviewToken }, enabled = !busy) {
                        Text(stringResource(R.string.gallery_export_recovery_keep))
                    }
                }
            }
        }
    }
    val token = confirmingToken
    if (token != null && token == status.reviewToken) {
        CatalystAlertDialog(
            onDismissRequest = { confirmingToken = null },
            title = { Text(stringResource(R.string.gallery_export_recovery_keep_title)) },
            text = { Text(stringResource(R.string.gallery_export_recovery_keep_message)) },
            confirmButton = {
                TextButton(enabled = !busy, onClick = { confirmingToken = null; onKeep(token) }) {
                    Text(stringResource(R.string.gallery_export_recovery_keep_confirm))
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmingToken = null }) { Text(stringResource(android.R.string.cancel)) }
            },
        )
    }
}

@Composable
private fun GalleryOutline(onOpen: (() -> Unit)? = null, content: @Composable androidx.compose.foundation.layout.ColumnScope.() -> Unit) {
    val shape = RoundedCornerShape(8.dp)
    val colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface, contentColor = MaterialTheme.colorScheme.onSurface)
    val border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
    val elevation = CardDefaults.cardElevation(defaultElevation = 0.dp)
    if (onOpen == null) Card(Modifier.fillMaxWidth(), shape, colors, elevation, border, content = content)
    else Card(onClick = onOpen, modifier = Modifier.fillMaxWidth(), shape = shape, colors = colors, elevation = elevation,
        border = border, content = content)
}

@Composable
private fun GalleryTaskCard(task: GalleryTranslationTaskEntity, onOpen: () -> Unit) {
    GalleryOutline(onOpen) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            GalleryTaskHeading(task, showTime = false)
            GalleryTaskSettingsSummary(task)
            GalleryTaskProgressSummary(task)
        }
    }
}

@Composable
private fun GalleryTaskHeading(task: GalleryTranslationTaskEntity, showTime: Boolean) {
    val context = LocalContext.current
    val locale = androidx.compose.ui.platform.LocalConfiguration.current.locales[0]
    val date = remember(locale, task.createdAtMs) { DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT, locale).format(Date(task.createdAtMs)) }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = if (showTime) Alignment.Top else Alignment.CenterVertically) {
        Text(date, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
        Column(horizontalAlignment = Alignment.End) {
            GalleryStatusText(task.status)
            if (showTime && task.startedAtMs != null) {
                var seconds by remember(task.startedAtMs, task.finishedAtMs, task.status) {
                    mutableStateOf(galleryTaskElapsedSeconds(task.startedAtMs, task.finishedAtMs, System.currentTimeMillis()))
                }
                LaunchedEffect(task.startedAtMs, task.finishedAtMs, task.status) {
                    while (task.finishedAtMs == null && task.status in activeTaskStatuses) {
                        delay(1_000L)
                        seconds = galleryTaskElapsedSeconds(task.startedAtMs, null, System.currentTimeMillis())
                    }
                }
                seconds?.let { Text(context.getString(R.string.gallery_task_duration, DateUtils.formatElapsedTime(it)),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            }
        }
    }
}

@Composable
private fun GalleryTaskSettingsSummary(task: GalleryTranslationTaskEntity) {
    val context = LocalContext.current
    val recognizer = remember(task.ocrEngine) { OcrEngineKind.entries.find { it.name == task.ocrEngine } }
    val translator = remember(task.translatorEngine) { TranslatorEngine.entries.find { it.name == task.translatorEngine } }
    val engine = recognizer?.let { galleryRecognizerName(it, translator) } ?: task.ocrEngine
    val backend = translator?.let { galleryTranslatorName(it, task.sourceLang, task.targetLang) } ?: task.translatorEngine
    Text(stringResource(R.string.gallery_task_settings_summary, engine, backend,
        Languages.nameOf(context, task.sourceLang), Languages.nameOf(context, task.targetLang)),
        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
private fun GalleryTaskSummary(task: GalleryTranslationTaskEntity, onCancel: () -> Unit, onRetry: () -> Unit) {
    val working = task.status in activeTaskStatuses
    GalleryOutline {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            GalleryTaskHeading(task, showTime = true)
            GalleryTaskSettingsSummary(task)
            GalleryTaskProgressSummary(task, showOutcomes = false)
            if (working && task.totalCount > 0 && task.currentItemName.isNotBlank())
                Text(task.currentItemName, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (working || task.failedCount > 0) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (working) OutlinedButton(onClick = onCancel, modifier = Modifier.weight(1f)) {
                    Icon(Icons.Default.Cancel, null)
                    Text(stringResource(R.string.gallery_task_cancel), Modifier.padding(start = 4.dp))
                } else FilledTonalButton(onClick = onRetry, modifier = Modifier.weight(1f)) {
                    Icon(Icons.Default.Refresh, null)
                    Text(stringResource(R.string.gallery_task_retry), Modifier.padding(start = 4.dp))
                }
            }
        }
    }
}

@Composable
private fun GalleryTaskProgressSummary(task: GalleryTranslationTaskEntity, showOutcomes: Boolean = true) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
        Text(stringResource(R.string.gallery_task_progress_label), style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(stringResource(R.string.gallery_task_progress_value, task.completedCount, task.totalCount),
            style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
    }
    if (task.totalCount > 0 && task.status in activeTaskStatuses) LinearProgressIndicator(
        progress = { (task.completedCount.toFloat() / task.totalCount).coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth())
    if (showOutcomes) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(stringResource(R.string.gallery_task_success_count, task.successCount), style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.primary)
        Text(stringResource(R.string.gallery_task_failed_count, task.failedCount), style = MaterialTheme.typography.bodySmall,
            color = if (task.failedCount > 0) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun GalleryResultTabs(selected: GalleryResultFilter, items: List<GalleryTranslationItemEntity>, onSelected: (GalleryResultFilter) -> Unit) {
    val counts = remember(items) { items.groupingBy { it.status }.eachCount() }
    Surface(color = MaterialTheme.colorScheme.background) {
        SecondaryTabRow(selected.ordinal, modifier = Modifier.fillMaxWidth()) {
            for (filter in GalleryResultFilter.entries) {
                val (res, n) = when (filter) {
                    GalleryResultFilter.SUCCEEDED -> R.string.gallery_task_success_count to (counts[GalleryItemStatus.SUCCEEDED] ?: 0)
                    GalleryResultFilter.FAILED -> R.string.gallery_task_failed_count to (counts[GalleryItemStatus.FAILED] ?: 0)
                    GalleryResultFilter.ALL -> R.string.gallery_task_all_count to items.size
                }
                Tab(selected == filter, onClick = { onSelected(filter) }, text = { Text(stringResource(res, n)) })
            }
        }
    }
}

internal enum class GalleryResultFilter {
    ALL,
    SUCCEEDED,
    FAILED,
}

internal fun galleryResultFilterMatches(
    filter: GalleryResultFilter,
    status: GalleryItemStatus,
): Boolean = when (filter) {
    GalleryResultFilter.ALL -> true
    GalleryResultFilter.SUCCEEDED -> status == GalleryItemStatus.SUCCEEDED
    GalleryResultFilter.FAILED -> status == GalleryItemStatus.FAILED
}

@Composable
internal fun GalleryResultItem(
    item: GalleryTranslationItemEntity,
    thumbnailLoader: suspend (GalleryTranslationItemEntity) -> android.graphics.Bitmap?,
    onPreview: () -> Unit,
) {
    val thumbnailRatio = galleryResultThumbnailRatio(item.processedWidth, item.processedHeight)
    val textPaneHeight = galleryResultTextPaneHeightDp(thumbnailRatio, LocalDensity.current.fontScale).dp
    val failed = item.status == GalleryItemStatus.FAILED
    val hasResult = item.status == GalleryItemStatus.SUCCEEDED || (failed && item.translatedText.isNotBlank())
    val showText = hasResult || (failed && item.sourceText.isNotBlank())
    GalleryOutline {
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.Top) {
            GalleryResultThumbnail(item, thumbnailRatio, thumbnailLoader, onPreview)
            val height = if (showText) Modifier.height(textPaneHeight + if (failed) 80.dp else 0.dp) else Modifier
            Column(Modifier.weight(1f).then(height), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.Top) {
                    Text(item.displayName, Modifier.weight(1f).padding(end = 8.dp), style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    GalleryItemStatusText(item.status, hasResult)
                }
                if (failed) Text(stringResource(R.string.gallery_item_error, item.errorMessage), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.error)
                if (showText) Column(Modifier.weight(1f)) {
                    GalleryResultTextSection(title = stringResource(R.string.gallery_item_source), text = item.sourceText,
                        modifier = Modifier.weight(1f),
                    )
                    HorizontalDivider(thickness = 1.dp, color = MaterialTheme.colorScheme.outlineVariant)
                    GalleryResultTextSection(title = stringResource(R.string.gallery_item_translation), text = item.translatedText,
                        emptyText = stringResource(R.string.gallery_item_no_translation), modifier = Modifier.weight(1f),
                    )
                }
            }
        }
    }
}

@Composable
private fun GalleryResultTextSection(
    title: String,
    text: String,
    modifier: Modifier = Modifier,
    emptyText: String = "",
) {
    val context = LocalContext.current
    var textActions by remember(text) { mutableStateOf(false) }
    val share = shareTranslationAction(text)
    val scrollState = rememberScrollState()
    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 8.dp, vertical = 4.dp),
    ) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(title, Modifier.weight(1f), style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            Box {
                IconButton(onClick = { textActions = true }, enabled = text.isNotBlank()) {
                    Icon(Icons.Default.MoreVert, contentDescription = stringResource(R.string.gallery_text_actions))
                }
                DropdownMenu(expanded = textActions, onDismissRequest = { textActions = false }) {
                    DropdownMenuItem(text = { Text(stringResource(R.string.gallery_text_copy)) }, onClick = {
                        textActions = false
                        context.copyTextOrNotify(text, title)
                    })
                    DropdownMenuItem(text = { Text(stringResource(R.string.gallery_text_share)) }, onClick = {
                        textActions = false
                        share()
                    })
                }
            }
        }
        Box(
            modifier = Modifier
                .weight(1f)
                .verticalScroll(scrollState),
        ) {
            if (text.isBlank()) {
                Text(emptyText, style = MaterialTheme.typography.bodySmall)
            } else SelectionContainer {
                Text(text, style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

internal fun galleryTaskElapsedSeconds(
    startedAtMs: Long?,
    finishedAtMs: Long?,
    nowMs: Long,
): Long? {
    val started = startedAtMs ?: return null
    val ended = finishedAtMs ?: nowMs
    return (ended - started).coerceAtLeast(0L) / 1_000L
}

@SuppressLint("ProduceStateDoesNotAssignValue")
@Composable
private fun GalleryResultThumbnail(
    item: GalleryTranslationItemEntity,
    aspectRatio: Float,
    thumbnailLoader: suspend (GalleryTranslationItemEntity) -> android.graphics.Bitmap?,
    onPreview: () -> Unit,
) {
    val showProcessingPlaceholder = galleryResultThumbnailShowsProcessing(item.status)
    val description = item.displayName.ifBlank { stringResource(R.string.gallery_preview_selected_name, item.position + 1) }
    val thumbnailShape = RoundedCornerShape(4.dp)
    val bitmap by key(item.id, item.updatedAtMs, item.status) {
        produceState<android.graphics.Bitmap?>(null) {
            if (!showProcessingPlaceholder) value = loadGalleryBitmap { thumbnailLoader(item) }
        }
    }
    Box(Modifier.width(112.dp).aspectRatio(aspectRatio).clip(thumbnailShape)
        .border(width = 1.dp, color = MaterialTheme.colorScheme.outlineVariant, shape = thumbnailShape)
        .clickable(enabled = !showProcessingPlaceholder, onClick = onPreview)
        .semantics { contentDescription = description }, contentAlignment = Alignment.Center) {
        if (showProcessingPlaceholder) Text(stringResource(R.string.gallery_item_processing),
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center)
        else bitmap?.let { Image(it.asImageBitmap(), null, Modifier.fillMaxSize(), contentScale = ContentScale.FillBounds) }
    }
}

internal fun galleryResultThumbnailShowsProcessing(status: GalleryItemStatus) =
    status == GalleryItemStatus.RUNNING || status == GalleryItemStatus.QUEUED

private data class GalleryPreviewSource(
    val sourceUri: String,
    val localPath: String,
    val displayName: String,
    val resultItem: GalleryTranslationItemEntity? = null,
    val loadRevision: Long = 0L,
)

private data class GalleryPreviewLoadState(
    val loading: Boolean = true,
    val bitmap: android.graphics.Bitmap? = null,
)

@Composable
private fun GalleryImagePreviewDialog(
    sources: List<GalleryPreviewSource>,
    initialPage: Int,
    imageDecoder: GalleryImageDecoder,
    resultPreviewLoader: (suspend (GalleryTranslationItemEntity) -> android.graphics.Bitmap?)? = null,
    onDismiss: () -> Unit,
) {
    if (sources.isEmpty()) return
    val pagerState = rememberPagerState(initialPage = galleryPreviewInitialPage(initialPage, sources.size)) { sources.size }
    val title = sources[galleryPreviewInitialPage(pagerState.currentPage, sources.size)].displayName
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false,
        decorFitsSystemWindows = false, dismissOnClickOutside = false)) {
        FullScreenDialogBars(lightBackground = false)
        Column(Modifier.fillMaxSize().background(Color.Black).safeDrawingPadding()) {
            Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp, top = 4.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Text(title, Modifier.weight(1f), color = Color.White, style = MaterialTheme.typography.titleMedium,
                    maxLines = 1, overflow = TextOverflow.Ellipsis)
                IconButton(onClick = onDismiss) {
                    Icon(Icons.Default.Close, stringResource(R.string.gallery_preview_close), tint = Color.White)
                }
            }
            HorizontalPager(state = pagerState, modifier = Modifier.weight(1f).fillMaxWidth(), key = { i -> "${sources[i].sourceUri}#$i" }) {
                GalleryImagePreviewPage(sources[it], imageDecoder, resultPreviewLoader)
            }
        }
    }
}

@Composable
@OptIn(ExperimentalFoundationApi::class)
private fun GalleryImagePreviewPage(source: GalleryPreviewSource, imageDecoder: GalleryImageDecoder,
    resultPreviewLoader: (suspend (GalleryTranslationItemEntity) -> android.graphics.Bitmap?)?) = key(source) {
    var image by remember { mutableStateOf(GalleryPreviewLoadState()) }
    LaunchedEffect(source) {
        val resultItem = source.resultItem
        val resultLoader = resultPreviewLoader
        val bitmap = loadGalleryBitmap {
            if (resultItem != null && resultLoader != null) resultLoader(resultItem)
            else imageDecoder.decodePreview(source.sourceUri, source.localPath)
        }
        image = GalleryPreviewLoadState(false, bitmap)
    }
    val bitmap = image.bitmap
    var scale by remember { mutableStateOf(GALLERY_PREVIEW_MIN_SCALE) }
    var offset by remember { mutableStateOf(Offset.Zero) }
    var viewport by remember { mutableStateOf(IntSize.Zero) }
    fun limit(value: Float) = galleryPreviewPanLimit(viewport.width.toFloat(), viewport.height.toFloat(),
        bitmap?.width?.toFloat() ?: 0f, bitmap?.height?.toFloat() ?: 0f, value)
    val gesture = rememberTransformableState { zoom, pan, _ ->
        scale = galleryPreviewScale(scale, zoom)
        offset = galleryClampedPan(offset + pan, limit(scale))
    }
    LaunchedEffect(viewport, bitmap) { offset = galleryClampedPan(offset, limit(scale)) }
    Box(Modifier.fillMaxSize().padding(12.dp).onSizeChanged { viewport = it }
        .transformable(state = gesture, canPan = { scale > GALLERY_PREVIEW_MIN_SCALE }, lockRotationOnZoomPan = true),
        contentAlignment = Alignment.Center) {
        if (bitmap != null) Image(bitmap.asImageBitmap(), source.displayName, Modifier.fillMaxSize().graphicsLayer {
            scaleX = scale
            scaleY = scale
            translationX = offset.x
            translationY = offset.y
        }, contentScale = ContentScale.Fit)
        else if (image.loading) CircularProgressIndicator(color = Color.White)
        else Text(stringResource(R.string.gallery_preview_failed), color = Color.White, style = MaterialTheme.typography.bodyLarge)
    }
}

private const val GALLERY_PREVIEW_MIN_SCALE = 1f
private const val GALLERY_PREVIEW_MAX_SCALE = 5f

internal fun galleryPreviewScale(currentScale: Float, zoomChange: Float): Float {
    val current = if (currentScale.isFinite()) currentScale else 1f
    val zoom = if (zoomChange.isFinite()) zoomChange else 1f
    return (current * zoom).coerceIn(GALLERY_PREVIEW_MIN_SCALE, GALLERY_PREVIEW_MAX_SCALE)
}

internal fun galleryPreviewPanLimit(viewportWidth: Float, viewportHeight: Float, imageWidth: Float, imageHeight: Float,
    scale: Float): Offset {
    if (!(viewportWidth > 0 && viewportHeight > 0 && imageWidth > 0 && imageHeight > 0) ||
        !viewportWidth.isFinite() || !viewportHeight.isFinite() || !imageWidth.isFinite() || !imageHeight.isFinite()) return Offset.Zero
    val fit = minOf(viewportWidth.toDouble() / imageWidth, viewportHeight.toDouble() / imageHeight)
    val resized = fit * galleryPreviewScale(scale, 1f)
    return Offset(((imageWidth * resized - viewportWidth) * .5).toFloat().coerceAtLeast(0f),
        ((imageHeight * resized - viewportHeight) * .5).toFloat().coerceAtLeast(0f))
}

internal fun galleryClampedPan(offset: Offset, bounds: Offset): Offset {
    fun axis(value: Float, maximum: Float) = if (value.isFinite()) value.coerceIn(-maximum, maximum) else 0f
    return Offset(axis(offset.x, bounds.x), axis(offset.y, bounds.y))
}

internal fun galleryPreviewInitialPage(requestedPage: Int, pageCount: Int) = requestedPage.coerceIn(0, (pageCount - 1).coerceAtLeast(0))

@Composable
private fun GalleryStatusText(status: GalleryTaskStatus) {
    val color = when (status) {
        GalleryTaskStatus.SUCCEEDED -> MaterialTheme.colorScheme.primary
        GalleryTaskStatus.PARTIAL,
        GalleryTaskStatus.FAILED -> MaterialTheme.colorScheme.error
        GalleryTaskStatus.CANCELED -> MaterialTheme.colorScheme.onSurfaceVariant
        else -> MaterialTheme.colorScheme.tertiary
    }
    Text(
        stringResource(status.labelRes()),
        color = color,
        style = MaterialTheme.typography.labelLarge,
        fontWeight = FontWeight.Medium,
    )
}

@Composable
private fun GalleryItemStatusText(status: GalleryItemStatus, hasResult: Boolean = false) {
    val taskStatus = when (status) {
        GalleryItemStatus.QUEUED -> GalleryTaskStatus.QUEUED
        GalleryItemStatus.RUNNING -> GalleryTaskStatus.RUNNING
        GalleryItemStatus.SUCCEEDED -> GalleryTaskStatus.SUCCEEDED
        GalleryItemStatus.FAILED -> if (hasResult) GalleryTaskStatus.PARTIAL else GalleryTaskStatus.FAILED
        GalleryItemStatus.CANCELED -> GalleryTaskStatus.CANCELED
    }
    GalleryStatusText(taskStatus)
}

private fun GalleryTaskStatus.labelRes(): Int = when (this) {
    GalleryTaskStatus.QUEUED -> R.string.gallery_status_queued
    GalleryTaskStatus.RUNNING -> R.string.gallery_status_running
    GalleryTaskStatus.WAITING_RETRY -> R.string.gallery_status_waiting_retry
    GalleryTaskStatus.PARTIAL -> R.string.gallery_status_partial
    GalleryTaskStatus.SUCCEEDED -> R.string.gallery_status_succeeded
    GalleryTaskStatus.FAILED -> R.string.gallery_status_failed
    GalleryTaskStatus.CANCELED -> R.string.gallery_status_canceled
}

private val activeTaskStatuses = setOf(
    GalleryTaskStatus.QUEUED,
    GalleryTaskStatus.RUNNING,
    GalleryTaskStatus.WAITING_RETRY,
)

@HiltViewModel
class GalleryTranslationViewModel @Inject constructor(
    private val repository: GalleryTranslationRepository,
    private val manager: GalleryTranslationManager,
    private val exporter: GalleryTranslationExporter,
    private val translatedPreviewStore: GalleryTranslatedPreviewStore,
    private val exportReceipts: GalleryExportReceipts,
    settingsRepository: SettingsRepository,
    val imageDecoder: GalleryImageDecoder,
) : ViewModel() {
    val settings = settingsRepository.settings
    val tasks = repository.observeTasks()
    internal val exportSession = GalleryExportSession(viewModelScope)
    val exportRecovery = exportReceipts.status
    internal val importSession = GalleryImportSession(viewModelScope) { submission ->
        createAndEnqueue(submission.uris, submission.settings)
    }

    suspend fun checkExportRecovery() = exportReceipts.recoverPending()

    suspend fun keepExportFiles(reviewToken: String) = exportReceipts.keepFiles(reviewToken)

    fun observeTask(taskId: String): Flow<GalleryTranslationTaskEntity?> =
        repository.observeTask(taskId)

    fun observeItems(taskId: String): Flow<List<GalleryTranslationItemEntity>> =
        repository.observeItems(taskId)

    suspend fun createAndEnqueue(uriStrings: List<String>, settingsSnapshot: Settings? = null): String {
        val task = repository.createTask(uriStrings, settingsSnapshot = settingsSnapshot)
        kotlinx.coroutines.withContext(kotlinx.coroutines.NonCancellable) {
            try {
                manager.enqueue(task)
            } catch (failure: Exception) {
                repository.failTaskConfiguration(task.id, failure.localizedMessage ?: failure.javaClass.simpleName)
                throw failure
            }
        }
        return task.id
    }

    suspend fun cancel(taskId: String) = manager.cancel(taskId)

    suspend fun retryFailed(taskId: String): Boolean = manager.retryFailed(taskId)

    suspend fun delete(taskId: String) = manager.delete(taskId)

    suspend fun exportTask(
        taskId: String,
        treeUri: Uri,
        onProgress: (GalleryExportProgress) -> Unit,
    ) = exporter.exportTask(taskId, treeUri, onProgress)

    internal fun exportRenderModeForTask(task: GalleryTranslationTaskEntity): GalleryExportRenderMode =
        repository.exportRenderModeForTask(task)

    suspend fun loadResultThumbnail(item: GalleryTranslationItemEntity): android.graphics.Bitmap? {
        val task = repository.getTask(item.taskId)
        val translated = try { task?.let {
            translatedPreviewStore.loadTranslatedThumbnail(
                item = item,
                settings = repository.settingsForTask(it),
            )
        } } catch (_: GalleryTaskSnapshotException) { null }
        return translated ?: imageDecoder.decodeThumbnail(item.sourceUri, item.localPath)
    }

    suspend fun loadResultPreview(item: GalleryTranslationItemEntity): android.graphics.Bitmap? {
        val task = repository.getTask(item.taskId)
        val translated = try { task?.let {
            translatedPreviewStore.loadTranslatedPreview(
                item = item,
                settings = repository.settingsForTask(it),
            )
        } } catch (_: GalleryTaskSnapshotException) { null }
        return translated ?: imageDecoder.decodePreview(item.sourceUri, item.localPath)
    }

}

internal fun galleryResultThumbnailRatio(
    processedWidth: Int,
    processedHeight: Int,
): Float = if (processedWidth > 0 && processedHeight > 0) {
    (processedWidth.toFloat() / processedHeight).coerceIn(0.45f, 2.2f)
} else {
    1f
}

internal fun galleryResultTextPaneHeightDp(thumbnailRatio: Float, fontScale: Float = 1f): Float =
    // Two 48dp action rows and the filename must leave readable space for both text bodies.
    (112f / thumbnailRatio).coerceAtLeast(240f * fontScale.coerceAtLeast(1f))
