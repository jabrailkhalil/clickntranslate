package dev.clickn.translate.ui

import dev.clickn.translate.appcontext.SelectableApp

internal enum class GlossaryScopeMode { GLOBAL, CURRENT_APP, SELECTED_APP }

internal data class GlossaryScopeSelection(
    val mode: GlossaryScopeMode,
    val selectedApp: SelectableApp? = null,
)

internal object GlossaryScopePolicy {
    fun initialSelection(
        scopePackage: String,
        appLabel: String,
        currentApp: SelectableApp?,
    ): GlossaryScopeSelection {
        val mode = when {
            scopePackage.isBlank() -> GlossaryScopeMode.GLOBAL
            currentApp?.packageName == scopePackage -> GlossaryScopeMode.CURRENT_APP
            else -> GlossaryScopeMode.SELECTED_APP
        }
        val savedApp = if (mode == GlossaryScopeMode.SELECTED_APP) {
            SelectableApp(scopePackage, appLabel.ifBlank { scopePackage })
        } else null
        return GlossaryScopeSelection(mode, savedApp)
    }

    fun scopedApp(
        mode: GlossaryScopeMode,
        currentApp: SelectableApp?,
        selectedApp: SelectableApp?,
    ): SelectableApp? = when (mode) {
        GlossaryScopeMode.CURRENT_APP -> currentApp
        GlossaryScopeMode.SELECTED_APP -> selectedApp
        GlossaryScopeMode.GLOBAL -> null
    }

    fun isValid(
        mode: GlossaryScopeMode,
        currentApp: SelectableApp?,
        selectedApp: SelectableApp?,
    ): Boolean = mode == GlossaryScopeMode.GLOBAL || scopedApp(mode, currentApp, selectedApp) != null
}
