package dev.clickn.translate.data

import androidx.annotation.StringRes
import dev.clickn.translate.R
import java.util.EnumMap

enum class OcrEngineGroup { ON_DEVICE, LOCAL, CLOUD }

data class OcrEngineOption(val engine: OcrEngineKind, @param:StringRes val labelRes: Int, val group: OcrEngineGroup)

object OcrEngineCatalog {
    private fun OcrEngineGroup.choices(vararg rows: Pair<OcrEngineKind, Int>) = this to
        buildList { for ((kind, label) in rows) add(OcrEngineOption(kind, label, this@choices)) }

    private val groups = mapOf(
        OcrEngineGroup.ON_DEVICE.choices(
            OcrEngineKind.ML_KIT_AUTO to R.string.settings_ocr_chip_auto,
            OcrEngineKind.ML_KIT_JAPANESE to R.string.settings_ocr_chip_japanese,
            OcrEngineKind.ML_KIT_KOREAN to R.string.settings_ocr_chip_korean,
            OcrEngineKind.ML_KIT_CHINESE to R.string.settings_ocr_chip_chinese,
            OcrEngineKind.ML_KIT_LATIN to R.string.settings_ocr_chip_latin,
            OcrEngineKind.PADDLE_ONNX to R.string.settings_ocr_chip_paddle,
            OcrEngineKind.MANGA_OCR_JA to R.string.settings_ocr_chip_manga_ocr_ja,
            OcrEngineKind.TESSERACT_ARABIC to R.string.settings_ocr_chip_tesseract_arabic,
        ),
        OcrEngineGroup.LOCAL.choices(
            OcrEngineKind.UMI_OCR to R.string.settings_ocr_chip_umi,
            OcrEngineKind.LUNA_OCR to R.string.settings_ocr_chip_luna,
        ),
        OcrEngineGroup.CLOUD.choices(
            OcrEngineKind.BAIDU to R.string.settings_ocr_chip_baidu,
            OcrEngineKind.TENCENT to R.string.settings_ocr_chip_tencent,
            OcrEngineKind.YOUDAO to R.string.settings_ocr_chip_youdao,
            OcrEngineKind.PADDLE_AI_STUDIO to R.string.settings_ocr_chip_paddle_ai_studio,
        ),
    )

    val options: List<OcrEngineOption> = buildList { groups.values.forEach(::addAll) }
    private val lookup = EnumMap<OcrEngineKind, OcrEngineOption>(OcrEngineKind::class.java).apply {
        for (entry in options) put(entry.engine, entry)
    }
    private val automatic by lazy {
        buildList {
            options.asSequence().map { it.engine }.filterNot { it == OcrEngineKind.ML_KIT_AUTO }.forEach { kind ->
                if (kind == OcrEngineKind.PADDLE_ONNX) {
                    PaddleModelVersion.entries.mapTo(this) { AutoOcrRoute(kind, it) }
                } else add(AutoOcrRoute(kind))
            }
        }
    }

    fun option(engine: OcrEngineKind) = lookup.getValue(engine)
    fun optionsIn(group: OcrEngineGroup): List<OcrEngineOption> = groups.getValue(group)
    fun automaticRoutes(): List<AutoOcrRoute> = automatic
}
