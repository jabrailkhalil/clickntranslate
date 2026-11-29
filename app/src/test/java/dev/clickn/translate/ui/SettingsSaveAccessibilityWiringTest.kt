package dev.clickn.translate.ui

import java.io.File
import org.junit.Assert.*
import org.junit.Test

class SettingsSaveAccessibilityWiringTest {
    @Test fun namedSaveStillRequiresDirtyValidLoadedFormAndCommitsBeforeLeaving() {
        val source = File("src/main/java/dev/clickn/translate/ui/SettingsScreen.kt").readText()
        val section = source.substringAfter("floatingActionButton = {").substringBefore(") { inner ->")
        val visible = section.indexOf("if (dirty)")
        val label = section.indexOf("val saveLabel = stringResource(R.string.settings_save_btn)")
        val fab = section.indexOf("ExtendedFloatingActionButton(")
        val guard = section.indexOf("initialSettings == null || !cleartextHostsValidation.isValid || savingEditor")
        val save = section.indexOf("doSave()")
        val leave = section.indexOf("onBack()")
        assertTrue(visible >= 0 && label > visible && fab > label)
        assertTrue(guard > fab && save > guard && leave > save)
        assertTrue(section.contains("Modifier.semantics { contentDescription = saveLabel }"))
        assertTrue(section.contains("Text(saveLabel)"))
        assertTrue(section.contains("Icons.Default.Save, contentDescription = null"))
    }
}
