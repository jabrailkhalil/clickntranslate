package dev.clickn.translate.gallery

import dev.clickn.translate.data.AutoOcrSettings
import dev.clickn.translate.data.TranslationPreset
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.encodeToJsonElement
import kotlinx.serialization.json.jsonObject

internal enum class GallerySnapshotProblem { MISSING, INVALID, WRONG_OWNER_OR_ROUTE }

internal class GalleryTaskSnapshotException(val problem: GallerySnapshotProblem) : IllegalStateException(
    "Saved image-task settings are unavailable or invalid. Create a new task."
)

private const val AUTOMATIC_ROUTES = "galleryAutoOcr"

internal data class GalleryTaskConfiguration(val preset: TranslationPreset, val automatic: AutoOcrSettings)

/** Extend only gallery JSON. The shared preset format and its hash stay unchanged. */
internal fun encodeGalleryTaskSnapshot(preset: TranslationPreset, automatic: AutoOcrSettings, json: Json): String {
    val fields = json.encodeToJsonElement(preset).jsonObject
    return JsonObject(fields + (AUTOMATIC_ROUTES to json.encodeToJsonElement(automatic))).toString()
}

internal fun decodeGalleryTaskSnapshot(task: GalleryTranslationTaskEntity, json: Json): TranslationPreset =
    decodeGalleryTaskConfiguration(task, json).preset

/** Schema 1 and the original 1.8.2 writer both require a gallery_<taskId> snapshot. */
internal fun decodeGalleryTaskConfiguration(task: GalleryTranslationTaskEntity, json: Json): GalleryTaskConfiguration {
    if (task.settingsSnapshotJson.isBlank()) throw GalleryTaskSnapshotException(GallerySnapshotProblem.MISSING)
    val configuration = try {
        val fields = json.parseToJsonElement(task.settingsSnapshotJson).jsonObject
        val preset = json.decodeFromJsonElement<TranslationPreset>(JsonObject(fields - AUTOMATIC_ROUTES))
        val automatic = fields[AUTOMATIC_ROUTES]?.let { json.decodeFromJsonElement<AutoOcrSettings>(it) }
            ?: AutoOcrSettings()
        GalleryTaskConfiguration(preset, automatic)
    } catch (_: Exception) {
        // Parser diagnostics can contain stored prompt/endpoint fragments; do not expose them.
        throw GalleryTaskSnapshotException(GallerySnapshotProblem.INVALID)
    }
    val snapshot = configuration.preset
    if (snapshot.id != "gallery_${task.id}" ||
        !snapshot.sourceLang.equals(task.sourceLang, ignoreCase = true) ||
        !snapshot.targetLang.equals(task.targetLang, ignoreCase = true) ||
        snapshot.ocrEngine.name != task.ocrEngine || snapshot.translatorEngine.name != task.translatorEngine
    ) throw GalleryTaskSnapshotException(GallerySnapshotProblem.WRONG_OWNER_OR_ROUTE)
    return configuration
}
