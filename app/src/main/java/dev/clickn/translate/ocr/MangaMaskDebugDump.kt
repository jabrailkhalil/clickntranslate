package dev.clickn.translate.ocr

import android.content.Context
import android.graphics.Bitmap
import dev.clickn.translate.ocr.BubbleClusterer.Bubble
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.BubbleSegmentationPostprocessor.Detection
import dev.clickn.translate.ocr.BubbleSegmentationPostprocessor.InstanceMask
import java.io.File
import java.util.Locale
import kotlin.math.ceil
import kotlin.math.floor
import kotlinx.coroutines.CancellationException
import timber.log.Timber

internal object MangaMaskDebugDumpPolicy {
    const val MAX_SETS_PER_PROCESS = 4
    const val MAX_RETAINED_SETS = 4
    data class StoredFile(val name: String, val length: Long)
    data class BatchId(val timestampMs: Long, val setIndex: Int)
    fun isEnabled(developerOptionsEnabled: Boolean, screenshotSavingEnabled: Boolean) =
        developerOptionsEnabled && screenshotSavingEnabled
    fun shouldDump(developerOptionsEnabled: Boolean, screenshotSavingEnabled: Boolean, setIndex: Int) =
        setIndex in 1..MAX_SETS_PER_PROCESS && isEnabled(developerOptionsEnabled, screenshotSavingEnabled)

    fun fileName(batchTimestampMs: Long, setIndex: Int, label: String, width: Int, height: Int): String {
        val normalized = buildString {
            for (c in label.lowercase(Locale.US)) append(if (c.isLetterOrDigit()) c else '-')
        }.trim('-').ifEmpty { "mask" }
        return "manga-mask-" + batchTimestampMs + "-s" + setIndex + "-" + normalized + "-" + width + "x" + height + ".png"
    }
    private val archiveEntry = Regex("""manga-mask-([0-9]+)-s([0-9]+)-.+-[0-9]+x[0-9]+\.png""")
    fun batchId(fileName: String): BatchId? {
        val result = archiveEntry.matchEntire(fileName) ?: return null
        return BatchId(result.groupValues[1].toLongOrNull() ?: return null, result.groupValues[2].toIntOrNull() ?: return null)
    }
    fun filesToDeleteBeforeWriting(files: List<StoredFile>, incomingBatch: BatchId,
        maximumRetainedSets: Int = MAX_RETAINED_SETS): List<StoredFile> {
        require(maximumRetainedSets > 0)
        val candidates = files.mapNotNull { f -> batchId(f.name)?.takeUnless { it == incomingBatch }?.let { it to f } }
        val epochs = candidates.map { it.first }.distinct().sortedWith(compareBy<BatchId> { it.timestampMs }.thenBy { it.setIndex })
        val expired = epochs.dropLast(minOf(epochs.size, maximumRetainedSets - 1)).toSet()
        return candidates.filter { it.first in expired }.map { it.second }.sortedBy { it.name }
    }
    fun shouldRunLegacyBubbleHeuristic(saveCurrentDebugSet: Boolean) = saveCurrentDebugSet
}

internal object MangaShapeAwareFramePolicy {
    data class Decision(val analyzeFrame: Boolean, val createDelayedSession: Boolean, val saveDebugArtifacts: Boolean,
        val useDetectorGuidedPatches: Boolean, val runBoxDetector: Boolean, val runLegacySegmentation: Boolean)
    fun decide(shapeAwareRenderingEnabled: Boolean, developerOptionsEnabled: Boolean, screenshotSavingEnabled: Boolean,
        bubbleDetectorAvailable: Boolean, localSegmentationModelAvailable: Boolean): Decision {
        val guided = bubbleDetectorAvailable && shapeAwareRenderingEnabled
        val prototype = !guided && localSegmentationModelAvailable && developerOptionsEnabled
        val saveDebugArtifacts = false
        return Decision(guided || prototype, guided || prototype, saveDebugArtifacts, guided, guided, prototype)
    }
}

internal data class MangaMaskDebugArtifact(val label: String, val file: File)
internal data class MangaMaskDebugReport(
    val analysis: MangaMaskDebugAnalyzer.Analysis,
    val boxDetection: MangaBubbleDetectionDebugEngine.Output? = null,
    val detectorGuidedMasks: DetectorGuidedBubbleMaskExtractor.Result? = null,
    val detectorGuidedMemberAssociations: List<BubbleMaskAssociator.Association> = emptyList(),
    val detectorGuidedExcludedMemberIndices: Set<Int> = emptySet(),
    val detectorGuidedFreeTextMemberIndices: Set<Int> = emptySet(),
    val detectorGuidedRegroupedGroups: List<BubbleModelRegrouper.Group> = emptyList(),
    val modelSegmentation: MangaBubbleSegmentationDebugEngine.Output? = null,
    val modelAssociations: List<BubbleMaskAssociator.Association> = emptyList(),
    val modelMemberAssociations: List<BubbleMaskAssociator.Association> = emptyList(),
    val modelRegroupedGroups: List<BubbleModelRegrouper.Group> = emptyList(),
    val delayedMaskInput: MangaDelayedMaskDebugSessionManager.Input? = null,
)

private suspend inline fun <T> optionalModel(name: String, run: () -> T?): T? {
    return try {
        run()
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (error: Exception) {
        Timber.w(error, "Manga %s inference failed", name)
        null
    } catch (error: LinkageError) {
        Timber.w(error, "Manga %s runtime unavailable", name)
        null
    }
}

private fun Detection.bounds() = IntRect(floor(left).toInt(), floor(top).toInt(), ceil(right).toInt(), ceil(bottom).toInt())

internal suspend fun dumpMangaMaskDebugSet(context: Context, bitmap: Bitmap, quads: List<DBPostprocessor.Quad>,
    bubbles: List<Bubble>, probabilityTextMask: BooleanArray, bubbleClusterGap: Int, cropPaddingPx: Int,
    analyzeFrame: Boolean, createDelayedSession: Boolean, useDetectorGuidedPatches: Boolean,
    runBoxDetector: Boolean, runLegacySegmentation: Boolean): MangaMaskDebugReport? {
    if (!analyzeFrame) return null
    val w = bitmap.width
    val h = bitmap.height
    val source = IntArray(w * h)
    bitmap.getPixels(source, 0, w, 0, 0, w, h)
    val polygons = quads.map { q -> MangaMaskDebugAnalyzer.Polygon(listOf(q.p0, q.p1, q.p2, q.p3).map {
        MangaMaskDebugAnalyzer.Point(it.x, it.y)
    }) }
    val analysis = MangaMaskDebugAnalyzer.analyze(w, h, source, probabilityTextMask, polygons, emptyList())
    val noModel = MangaMaskDebugReport(analysis)
    if (!(useDetectorGuidedPatches && runBoxDetector) &&
        !(runLegacySegmentation && !useDetectorGuidedPatches && createDelayedSession)) return noModel

    val regions = polygons.map { it.bounds }
    val singles = regions.map { BubbleMaskAssociator.OcrGroup(it, listOf(it)) }
    fun session(groups: List<BubbleModelRegrouper.Group>, masks: List<InstanceMask>,
        quality: List<BubbleShapeMaskQuality>): MangaDelayedMaskDebugSessionManager.Input? {
        if (!createDelayedSession) return null
        return MangaDelayedMaskDebugSessionManager.Input(width = w, height = h, sourceArgb = source,
            candidateTextMask = analysis.textEraseMask, memberBounds = regions, modelGroups = groups,
            modelMasks = masks, modelMaskQualities = quality)
    }
    if (useDetectorGuidedPatches) {
        val boxes = optionalModel("box detector") { MangaBubbleDetectionDebugEngine.runIfInstalled(context, bitmap) } ?: return noModel
        Timber.i("Manga boxes=%s text=%s timings(ms) setup=%d prepare=%d infer=%d decode=%d total=%d",
            boxes.detections, boxes.textDetections, boxes.sessionPrepareMs, boxes.preprocessMs, boxes.inferenceMs,
            boxes.postprocessMs, boxes.totalMs)
        val mask = DetectorGuidedBubbleMaskExtractor.extract(w, h, source, polygons, boxes.detections)
        val matching = BubbleMaskAssociator.associate(w, h, mask.detections, mask.instanceMasks, singles)
        val assignments = MangaBubbleTextAssignmentRefiner.refine(regions, boxes.detections, boxes.textDetections, mask.memberDetectionIndices)
        val groups = BubbleModelRegrouper.regroupByModelAssignments(w, h, regions, mask.detections.map { it.bounds() },
            assignments.assignments, cropPaddingPx, bubbleClusterGap, assignments.excludedMemberIndices, assignments.freeTextMemberIndices)
        val decisions = mask.decisions.associateBy { it.detectionIndex }
        val quality = mask.instanceMasks.indices.map { decisions[it]?.shapeMaskQuality ?: BubbleShapeMaskQuality.REJECTED }
        Timber.i("Manga detector masks accepted=%d/%d timing(us)=%s", mask.acceptedCount, mask.decisions.size, mask.timing)
        for (decision in mask.decisions) Timber.i("Manga region=%s", decision)
        Timber.i("Manga text assignments=%s", assignments)
        for (association in matching) Timber.i("Manga guided member=%s", association)
        for (group in groups) Timber.i("Manga guided group=%s", group)
        return noModel.copy(boxDetection = boxes, detectorGuidedMasks = mask, detectorGuidedMemberAssociations = matching,
            detectorGuidedExcludedMemberIndices = assignments.excludedMemberIndices,
            detectorGuidedFreeTextMemberIndices = assignments.freeTextMemberIndices, detectorGuidedRegroupedGroups = groups,
            delayedMaskInput = session(groups, mask.instanceMasks, quality))
    }

    val model = optionalModel("segmentation") { MangaBubbleSegmentationDebugEngine.runIfInstalled(context, bitmap) } ?: return noModel
    val clusters = bubbles.map { BubbleMaskAssociator.OcrGroup(it.contentRect, it.memberIndices.mapNotNull(regions::getOrNull)) }
    val association = BubbleMaskAssociator.associate(w, h, model.detections, model.instanceMasks, clusters)
    val members = BubbleMaskAssociator.associate(w, h, model.detections, model.instanceMasks, singles)
    val groups = BubbleModelRegrouper.regroup(w, h, regions, model.detections.map { it.bounds() }, members, cropPaddingPx, bubbleClusterGap)
    Timber.i("Manga segmentation detections=%s timing(ms) setup=%d prepare=%d tensor=%d infer=%d read=%d decode=%d total=%d",
        model.detections, model.sessionPrepareMs, model.preprocessMs, model.inputTensorMs, model.inferenceMs, model.outputReadMs,
        model.postprocessMs, model.totalMs)
    for (match in association) Timber.i("Manga bubble association=%s", match)
    for (match in members) Timber.i("Manga member association=%s", match)
    for (group in groups) Timber.i("Manga segmentation group=%s", group)
    return noModel.copy(modelSegmentation = model, modelAssociations = association, modelMemberAssociations = members,
        modelRegroupedGroups = groups, delayedMaskInput = session(groups, model.instanceMasks,
            List(model.instanceMasks.size) { BubbleShapeMaskQuality.TRUSTED }))
}

internal fun formatMangaMaskDiagnostics(diagnostics: List<MangaMaskDebugAnalyzer.BubbleDiagnostic>) =
    diagnostics.withIndex().joinToString(" | ") { (i, d) ->
        val r = d.roi
        val state = if (d.accepted) "accepted" else "rejected"
        "#$i $state reason=" + d.reason + " attempts=" + d.attempts + " roi=" + r.left + "," + r.top + "," +
            r.right + "," + r.bottom + " pixels=" + d.regionPixels
    }
