package dev.clickn.translate.overlay

import dev.clickn.translate.data.FloatingMenu
import dev.clickn.translate.data.MenuItemId

sealed interface FloatingMenuTourTarget {
    data class Action(val id: MenuItemId) : FloatingMenuTourTarget
    data class NextPage(val targetPage: Int, val wrapsToFirstPage: Boolean) : FloatingMenuTourTarget
}

data class FloatingMenuTourPage(val index: Int, val targets: List<FloatingMenuTourTarget>)

sealed interface FloatingMenuTourAdvance {
    data class ShowTarget(val pageIndex: Int, val targetIndex: Int) : FloatingMenuTourAdvance
    data class OpenPage(val pageIndex: Int) : FloatingMenuTourAdvance
    data object Complete : FloatingMenuTourAdvance
}

object FloatingMenuTourPolicy {
    fun pages(menuOrder: List<MenuItemId>, pageSize: Int): List<FloatingMenuTourPage> {
        val capacity = FloatingMenu.coercePageSize(pageSize)
        val needsPageButton = menuOrder.size > capacity
        val groups = menuOrder.chunked(if (needsPageButton) capacity - 1 else capacity)
        return groups.mapIndexed { index, actions ->
            val targets = buildList {
                actions.forEach { add(FloatingMenuTourTarget.Action(it)) }
                if (needsPageButton) {
                    val next = (index + 1) % groups.size
                    add(FloatingMenuTourTarget.NextPage(next, next == 0))
                }
            }
            FloatingMenuTourPage(index, targets)
        }
    }

    fun totalStepCount(menuOrder: List<MenuItemId>, pageSize: Int): Int {
        val actions = menuOrder.size
        val capacity = FloatingMenu.coercePageSize(pageSize)
        val pageButtons = if (actions <= capacity) 0 else 1 + (actions - 1) / (capacity - 1)
        // Step zero introduces the floating button before its menu opens.
        return 1 + actions + pageButtons
    }

    fun absoluteStepIndex(pages: List<FloatingMenuTourPage>, pageIndex: Int, targetIndex: Int): Int {
        require(pageIndex >= 0)
        var step = targetIndex + 1
        for (index in 0 until minOf(pageIndex, pages.size)) step += pages[index].targets.size
        return step
    }

    fun advance(pages: List<FloatingMenuTourPage>, pageIndex: Int, targetIndex: Int): FloatingMenuTourAdvance {
        val targets = pages.getOrNull(pageIndex)?.targets ?: return FloatingMenuTourAdvance.Complete
        val current = targets.getOrNull(targetIndex) ?: return FloatingMenuTourAdvance.Complete
        if (pageIndex == pages.lastIndex && targetIndex == targets.lastIndex) return FloatingMenuTourAdvance.Complete
        return when (current) {
            is FloatingMenuTourTarget.Action -> FloatingMenuTourAdvance.ShowTarget(pageIndex, targetIndex + 1)
            is FloatingMenuTourTarget.NextPage -> FloatingMenuTourAdvance.OpenPage(current.targetPage)
        }
    }
}
