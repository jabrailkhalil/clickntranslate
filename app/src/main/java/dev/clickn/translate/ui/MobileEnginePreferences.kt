package dev.clickn.translate.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import dev.clickn.translate.R
import dev.clickn.translate.data.*
import dev.clickn.translate.llm.LocalLlmDeviceCapability

internal val onlineTranslationEngines = listOf(TranslatorEngine.GOOGLE, TranslatorEngine.LINGVA,
    TranslatorEngine.MYMEMORY, TranslatorEngine.LIBRETRANSLATE)

internal fun mobileTranslationOptions(
    localLlmSupported: Boolean = LocalLlmDeviceCapability.supportsNativeInference(),
): List<TranslatorEngine> =
    (onlineTranslationEngines + offlineTranslationEngines +
        TranslatorEngine.entries.filterNot { it in onlineTranslationEngines || it in offlineTranslationEngines })
        .filter { localLlmSupported || !isLocalLlmEngine(it) }

@Composable
internal fun ocrChoiceName(engine: OcrEngineKind): String {
    val label = stringResource(OcrEngineCatalog.option(engine).labelRes)
    return when (engine) {
        OcrEngineKind.ML_KIT_LATIN, OcrEngineKind.ML_KIT_CHINESE, OcrEngineKind.ML_KIT_KOREAN,
        OcrEngineKind.ML_KIT_JAPANESE -> "ML Kit ($label)"
        else -> label
    }
}

private fun translationGroup(engine: TranslatorEngine): Int = when (engine) {
    in onlineTranslationEngines -> R.string.dictionary_mode_online
    in offlineTranslationEngines -> R.string.mobile_offline
    else -> R.string.mobile_api_services
}

private fun ocrGroup(engine: OcrEngineKind): Int = when (OcrEngineCatalog.option(engine).group) {
    OcrEngineGroup.ON_DEVICE -> R.string.settings_ocr_group_local
    OcrEngineGroup.LOCAL -> R.string.settings_ocr_group_local_http
    OcrEngineGroup.CLOUD -> R.string.settings_ocr_group_cloud
}

@Composable
internal fun MobileEngineFields(current: Settings, onTranslation: (TranslatorEngine) -> Unit,
    onOcr: (OcrEngineKind) -> Unit, onAdvanced: (String) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        val engine = current.translatorEngine
        EngineDropdown(stringResource(R.string.mobile_provider), engine,
            remember { mobileTranslationOptions() }, { providerName(it) }, { translationGroup(it) },
            "translation-engine", onTranslation)
        if (engine in offlineTranslationEngines) {
            TextButton(onClick = { onAdvanced("translate") }) { Text(stringResource(R.string.mobile_manage_models)) }
        } else if (engine != TranslatorEngine.GOOGLE) {
            TextButton(onClick = { onTranslation(engine) }) { Text(stringResource(R.string.engine_edit_connection)) }
        }
        if (engine == TranslatorEngine.YOUDAO_PICTRANS) {
            Text(stringResource(R.string.settings_ocr_disabled_by_pictrans), style = MaterialTheme.typography.bodyMedium)
        } else {
            EngineDropdown(stringResource(R.string.settings_section_ocr), current.ocrEngine,
                remember { OcrEngineCatalog.options.map { it.engine } }, { ocrChoiceName(it) }, { ocrGroup(it) },
                "ocr-engine", onOcr)
            if (ocrConnectionFields(current.ocrEngine).isNotEmpty()) {
                TextButton(onClick = { onOcr(current.ocrEngine) }) { Text(stringResource(R.string.engine_edit_connection)) }
            } else if (current.ocrEngine in setOf(OcrEngineKind.PADDLE_ONNX, OcrEngineKind.MANGA_OCR_JA, OcrEngineKind.TESSERACT_ARABIC)) {
                TextButton(onClick = { onAdvanced("ocr") }) { Text(stringResource(R.string.mobile_manage_models)) }
            }
        }
    }
}

@Composable
private fun <T> EngineDropdown(label: String, value: T, options: List<T>, name: @Composable (T) -> String,
    group: (T) -> Int, tag: String, choose: (T) -> Unit) {
    SettingsDropdownContent(label, value, options, name, { true }, false, Modifier.testTag(tag),
        optionGroup = group, onValueChange = choose, menuText = { Text(name(it)) })
}

/** Shared by the first-run guide and Settings. Each picker edits the settings used by the live pipeline. */
@Composable
internal fun LanguageEnginePreferences(current: Settings, viewModel: MobileViewModel, onAdvanced: (String) -> Unit,
    onPairEdited: () -> Unit = {}) {
    var language by rememberSaveable { mutableStateOf<String?>(null) }
    val provider by viewModel.providerEditor.collectAsState()
    val ocr by viewModel.ocrConnection.collectAsState()
    Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
        LanguagePair(current, { language = "source" }, { language = "target" }, {
            if (current.sourceLang != "auto") {
                onPairEdited()
                viewModel.resetTranslation()
                viewModel.selectTranslation { it.copy(sourceLang = current.targetLang, targetLang = current.sourceLang) }
            }
        })
        if (!setupLanguagePairReady(current)) {
            Text(stringResource(R.string.mobile_explicit_source), color = MaterialTheme.colorScheme.error)
        }
        MobileEngineFields(current, onTranslation = { engine ->
            if (engine == TranslatorEngine.GOOGLE || engine in offlineTranslationEngines) {
                viewModel.resetTranslation()
                viewModel.selectTranslation { if (engine == TranslatorEngine.GOOGLE_ML_KIT) mobileMlKitPair(it)
                    else it.copy(translatorEngine = engine) }
            } else viewModel.openProvider(current, engine)
        }, onOcr = { engine ->
            if (ocrConnectionFields(engine).isEmpty()) viewModel.update { it.copy(ocrEngine = engine) }
            else viewModel.openOcrConnection(current, engine)
        }, onAdvanced)
    }
    language?.let {
        val source = it == "source"
        ModalBottomSheet(onDismissRequest = { language = null },
            sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
            SheetSystemBars()
            LanguageSheet(source, if (source) current.sourceLang else current.targetLang,
                allowAuto = current.translatorEngine !in setOf(TranslatorEngine.MYMEMORY, TranslatorEngine.GOOGLE_ML_KIT),
                mlKitOnly = current.translatorEngine == TranslatorEngine.GOOGLE_ML_KIT, pinned = current.pinnedLanguages) { code ->
                onPairEdited()
                viewModel.resetTranslation()
                viewModel.selectTranslation { mobileLanguagePair(it, source, code) }
                language = null
            }
        }
    }
    provider?.let { ProviderSheet(it, viewModel, onDismiss = viewModel::closeProvider, onAdvanced = {
        viewModel.closeProvider()
        onAdvanced("translate")
    }) }
    ocr?.let { connection ->
        val status by viewModel.ocrSaveStatus.collectAsState()
        val saving = status == ProviderSaveStatus.SAVING
        val dismiss = { if (!saving) viewModel.closeOcrConnection() }
        ModalBottomSheet(onDismissRequest = dismiss,
            sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true, confirmValueChange = { !saving || it != SheetValue.Hidden })) {
            SheetSystemBars()
            Column(Modifier.fillMaxWidth().imePadding().verticalScroll(rememberScrollState()).padding(24.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(ocrChoiceName(connection.engine), style = MaterialTheme.typography.headlineSmall)
                ProviderFields(connection.fields, *ocrConnectionFields(connection.engine).toTypedArray(), enabled = !saving)
                status.errorMessage?.let { Text(stringResource(it), color = MaterialTheme.colorScheme.error) }
                Button(onClick = { viewModel.saveOcrConnection(connection) }, enabled = !saving && connection.ready(current),
                    modifier = Modifier.fillMaxWidth().testTag("ocr-connection-save")) {
                    Text(stringResource(if (saving) R.string.mobile_provider_saving else R.string.mobile_save))
                }
            }
        }
    }
}

@Composable
internal fun MobileEngineSettingsScreen(onBack: () -> Unit, onAdvanced: (String) -> Unit,
    viewModel: MobileViewModel = hiltViewModel()) {
    val settings by viewModel.settings.collectAsState()
    BackHandler(onBack = onBack)
    Scaffold(topBar = { TopAppBar(title = { Text(stringResource(R.string.engine_preferences)) },
        navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Outlined.ArrowBack,
            stringResource(R.string.setup_previous)) } }) }) { padding ->
        Box(Modifier.fillMaxSize().padding(padding), contentAlignment = Alignment.TopCenter) {
            Column(Modifier.widthIn(max = 640.dp).fillMaxWidth().verticalScroll(rememberScrollState()).padding(20.dp)) {
                settings?.let { LanguageEnginePreferences(it, viewModel, onAdvanced) }
            }
        }
    }
}
