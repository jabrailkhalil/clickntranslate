package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect

internal object BubbleModelRegrouper {
    enum class Source { MODEL, LEGACY_FALLBACK }

    data class Group(
        val source: Source,
        val modelBubbleIndex: Int?,
        val cropBounds: IntRect,
        val contentBounds: IntRect,
        val memberIndices: List<Int>,
    )

    fun regroup(
        width: Int,
        height: Int,
        memberBounds: List<IntRect>,
        modelBounds: List<IntRect>,
        associations: List<BubbleMaskAssociator.Association>,
        fallbackPadding: Int,
        fallbackGap: Int,
    ): List<Group> {
        val assignments = arrayOfNulls<Int>(memberBounds.size)
        val seen = BooleanArray(memberBounds.size)
        for (association in associations) {
            val member = association.ocrGroupIndex
            require(member in seen.indices && !seen[member])
            seen[member] = true
            assignments[member] = association.modelBubbleIndex
        }
        return regroupByModelAssignments(
            width, height, memberBounds, modelBounds, assignments.asList(), fallbackPadding, fallbackGap,
        )
    }

    fun regroupByModelAssignments(
        width: Int,
        height: Int,
        memberBounds: List<IntRect>,
        modelBounds: List<IntRect>,
        modelByMember: List<Int?>,
        fallbackPadding: Int,
        fallbackGap: Int,
        excludedMemberIndices: Set<Int> = emptySet(),
        standaloneMemberIndices: Set<Int> = emptySet(),
    ): List<Group> {
        require(width > 0 && height > 0 && memberBounds.size == modelByMember.size)
        require(excludedMemberIndices.all { it in memberBounds.indices })
        require(standaloneMemberIndices.all { it in memberBounds.indices && it !in excludedMemberIndices })

        val byModel = linkedMapOf<Int, MutableList<Int>>()
        val unassigned = ArrayList<Int>()
        val standalone = ArrayList<Int>()
        for (member in memberBounds.indices) {
            if (member in excludedMemberIndices) continue
            val model = modelByMember[member]
            val bounds = model?.let(modelBounds::getOrNull)
            if (bounds != null && bounds.intersectsImage(width, height)) {
                byModel.getOrPut(model) { ArrayList() }.add(member)
            } else if (member in standaloneMemberIndices) {
                standalone.add(member)
            } else {
                unassigned.add(member)
            }
        }

        val groups = ArrayList<Group>()
        for ((model, members) in byModel) {
            var left = Int.MAX_VALUE
            var top = Int.MAX_VALUE
            var right = Int.MIN_VALUE
            var bottom = Int.MIN_VALUE
            for (member in members) {
                val rect = memberBounds[member]
                left = minOf(left, rect.left)
                top = minOf(top, rect.top)
                right = maxOf(right, rect.right)
                bottom = maxOf(bottom, rect.bottom)
            }
            val content = IntRect(left, top, right, bottom).clipped(width, height)
            val box = modelBounds[model]
            val crop = IntRect(
                minOf(left, box.left), minOf(top, box.top), maxOf(right, box.right), maxOf(bottom, box.bottom),
            ).clipped(width, height)
            groups.add(Group(Source.MODEL, model, crop, content, members))
        }

        fun appendFallback(members: List<Int>) {
            if (members.isEmpty()) return
            val boxes = members.map(memberBounds::get)
            for (bubble in BubbleClusterer.cluster(boxes, width, height, fallbackPadding, fallbackGap)) {
                groups.add(Group(
                    Source.LEGACY_FALLBACK, null, bubble.rect, bubble.contentRect,
                    bubble.memberIndices.map(members::get),
                ))
            }
        }
        appendFallback(unassigned)
        appendFallback(standalone)
        groups.sortWith(compareBy({ it.contentBounds.top }, { it.contentBounds.left }))
        return groups
    }

    private fun IntRect.intersectsImage(width: Int, height: Int): Boolean =
        maxOf(left, 0) < minOf(right, width) && maxOf(top, 0) < minOf(bottom, height)

    private fun IntRect.clipped(width: Int, height: Int) = IntRect(
        left.coerceIn(0, width), top.coerceIn(0, height),
        right.coerceIn(0, width), bottom.coerceIn(0, height),
    )
}
