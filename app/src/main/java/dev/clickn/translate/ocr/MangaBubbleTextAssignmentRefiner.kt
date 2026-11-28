package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.MangaBubbleDetectionPostprocessor.Detection
import dev.clickn.translate.ocr.MangaBubbleDetectionPostprocessor.Kind
import dev.clickn.translate.ocr.MangaTextEvidenceMatcher.MemberAction

internal object MangaBubbleTextAssignmentRefiner {
    data class Result(
        val assignments: List<Int?>,
        val excludedMemberIndices: Set<Int>,
        val freeTextMemberIndices: Set<Int>,
        val ambiguousFreeTextMemberIndices: Set<Int>,
        val conflictingTextKindMemberIndices: Set<Int>,
    )

    fun refine(
        memberBounds: List<IntRect>,
        bubbleDetections: List<Detection>,
        textDetections: List<Detection>,
        modelByMember: List<Int?>,
    ): Result {
        val decisions = MangaTextEvidenceMatcher.classifyMembers(memberBounds, bubbleDetections, textDetections, modelByMember)
        val speechByModel = arrayOfNulls<List<Detection>>(bubbleDetections.size)
        val rejected = linkedSetOf<Int>()
        val free = linkedSetOf<Int>()
        val ambiguous = linkedSetOf<Int>()
        val conflicts = linkedSetOf<Int>()
        val assignments = decisions.map { decision ->
            val i = decision.memberIndex
            val model = modelByMember[i]?.takeIf { it in bubbleDetections.indices }
            when (decision.action) {
                MemberAction.KEEP_FREE_TEXT -> free.add(i)
                MemberAction.KEEP_AMBIGUOUS_INSIDE_BUBBLE -> ambiguous.add(i)
                MemberAction.KEEP_KIND_CONFLICT -> conflicts.add(i)
                MemberAction.KEEP -> Unit
            }
            if (model == null) return@map null
            val text = speechByModel[model] ?: run {
                val box = bubbleDetections[model]
                textDetections.filter { it.kind == Kind.TEXT_BUBBLE &&
                    minOf(it.right, box.right) > maxOf(it.left, box.left) &&
                    minOf(it.bottom, box.bottom) > maxOf(it.top, box.top)
                }.also { speechByModel[model] = it }
            }
            if (text.isNotEmpty() && text.none { MangaTextEvidenceMatcher.supports(memberBounds[i], it) }) {
                rejected.add(i)
                null
            } else model
        }
        return Result(assignments, rejected, free, ambiguous, conflicts)
    }
}
