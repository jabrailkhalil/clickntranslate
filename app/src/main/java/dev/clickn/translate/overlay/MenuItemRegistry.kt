package dev.clickn.translate.overlay

import androidx.annotation.DrawableRes
import androidx.annotation.StringRes
import dev.clickn.translate.R
import dev.clickn.translate.data.FloatingMenu
import dev.clickn.translate.data.FloatingSkill
import dev.clickn.translate.data.MenuItemId

data class MenuItem(
    @DrawableRes val iconRes: Int,
    @DrawableRes val bgRes: Int,
    @StringRes val labelRes: Int,
    val onTap: () -> Unit,
)

object MenuItemRegistry {
    data class Callbacks(
        val onSwitchToLoop: () -> Unit,
        val onRegion: () -> Unit,
        val onLanguagePair: () -> Unit,
        val onOpenMain: () -> Unit,
        val onOpenSettings: () -> Unit,
        val onPresetSwitch: () -> Unit,
        val onSwitchToFullScreen: () -> Unit,
        val onSwitchToWordSelect: () -> Unit,
        val onSwitchToInputTranslate: () -> Unit,
    )

    internal enum class Action(
        @DrawableRes val icon: Int,
        @StringRes val label: Int,
        val callback: (Callbacks) -> (() -> Unit),
        val skill: FloatingSkill? = null,
    ) {
        REGION(R.drawable.ic_menu_region, R.string.menu_pick_region, Callbacks::onRegion),
        LANGUAGE(R.drawable.ic_menu_language_pair, R.string.menu_language_pair, Callbacks::onLanguagePair),
        PRESET(R.drawable.ic_menu_preset, R.string.menu_preset_switch, Callbacks::onPresetSwitch),
        SETTINGS(R.drawable.ic_menu_settings, R.string.menu_open_settings, Callbacks::onOpenSettings),
        HOME(R.drawable.ic_menu_home, R.string.menu_open_main, Callbacks::onOpenMain),
        LOOP(R.drawable.ic_menu_loop, R.string.menu_loop_translate, Callbacks::onSwitchToLoop, FloatingSkill.LOOP),
        FULL_SCREEN(R.drawable.ic_menu_full_screen, R.string.menu_full_screen_skill,
            Callbacks::onSwitchToFullScreen, FloatingSkill.FULL_SCREEN),
        WORD_SELECT(R.drawable.ic_menu_word_select, R.string.menu_word_select,
            Callbacks::onSwitchToWordSelect, FloatingSkill.WORD_SELECT),
        INPUT(R.drawable.ic_menu_input_translate, R.string.menu_input_translate,
            Callbacks::onSwitchToInputTranslate, FloatingSkill.INPUT_TRANSLATE),
    }

    // A mode slot switches away from the active mode, even in an order with only one such slot.
    internal fun action(id: MenuItemId, current: FloatingSkill): Action = when (id) {
        MenuItemId.REGION -> Action.REGION
        MenuItemId.LANGUAGE_PAIR -> Action.LANGUAGE
        MenuItemId.PRESET_SWITCH -> Action.PRESET
        MenuItemId.SETTINGS -> Action.SETTINGS
        MenuItemId.HOME -> Action.HOME
        MenuItemId.LOOP -> if (current == FloatingSkill.LOOP) Action.FULL_SCREEN else Action.LOOP
        MenuItemId.INPUT_TRANSLATE_SKILL -> if (current == FloatingSkill.INPUT_TRANSLATE) Action.WORD_SELECT else Action.INPUT
        MenuItemId.FULL_SCREEN_SKILL -> when (current) {
            FloatingSkill.FULL_SCREEN, FloatingSkill.LOOP -> Action.WORD_SELECT
            FloatingSkill.WORD_SELECT, FloatingSkill.INPUT_TRANSLATE -> Action.FULL_SCREEN
        }
    }

    fun targetSkill(id: MenuItemId, currentSkill: FloatingSkill): FloatingSkill? = action(id, currentSkill).skill

    fun build(ids: List<MenuItemId>, currentSkill: FloatingSkill, callbacks: Callbacks): List<MenuItem> =
        ids.map { id ->
            val resolved = action(id, currentSkill)
            MenuItem(resolved.icon, R.drawable.bg_arc_menu_item, resolved.label, resolved.callback(callbacks))
        }

    fun buildNextPageItem(onTap: () -> Unit): MenuItem =
        MenuItem(R.drawable.ic_menu_next_page, R.drawable.bg_arc_menu_item, R.string.menu_next_page, onTap)

    fun paginate(
        items: List<MenuItem>,
        pageSize: Int = FloatingMenu.DEFAULT_PAGE_SIZE,
        onNextPage: (Int) -> Unit,
    ): List<List<MenuItem>> {
        val capacity = FloatingMenu.coercePageSize(pageSize)
        if (items.size <= capacity) return listOf(items)

        val groups = items.chunked(capacity - 1)
        return groups.mapIndexed { page, buttons ->
            val next = (page + 1) % groups.size
            buttons + buildNextPageItem { onNextPage(next) }
        }
    }
}
