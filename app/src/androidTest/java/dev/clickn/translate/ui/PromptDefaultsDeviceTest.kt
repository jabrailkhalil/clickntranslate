package dev.clickn.translate.ui

import android.content.res.Configuration
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.Settings
import java.util.Locale
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class PromptDefaultsDeviceTest {
    @Test fun previousDefaultsMigrateOnceWithoutReplacingCustomOrConcurrentEdits() = runBlocking {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val known = localizedPromptDefaults(context)
        val legacy = context.resources.getStringArray(R.array.legacy_translation_prompts)
        assertEquals(4, legacy.toSet().size)
        for (locale in listOf("en", "de", "es", "fr", "ru", "zh-CN")) {
            val config = Configuration(context.resources.configuration).apply { setLocale(Locale.forLanguageTag(locale)) }
            val current = context.createConfigurationContext(config).getString(R.string.default_prompt)
            assertTrue(locale, current in known && current !in legacy)
            assertTrue(locale, current.contains("{source}") && current.contains("{target}") && current.endsWith("\n"))
            for (original in legacy) {
                var stored = Settings(promptTemplate = original)
                var writes = 0
                suspend fun load(concurrent: String? = null) = loadSettingsForScreen(
                    read = { stored },
                    update = { transform ->
                        writes++
                        if (concurrent != null) stored = stored.copy(promptTemplate = concurrent)
                        stored = transform(stored)
                    },
                    currentDefault = current,
                    knownDefaults = { known },
                )
                assertEquals(locale, current, load().promptTemplate)
                assertEquals(locale, current, load().promptTemplate)
                assertEquals(locale, 1, writes)
                val edited = original + "!"
                stored = stored.copy(promptTemplate = edited)
                assertEquals(locale, edited, load().promptTemplate)
                assertEquals(locale, 1, writes)
                stored = stored.copy(promptTemplate = original)
                assertEquals(locale, edited, load(concurrent = edited).promptTemplate)
                assertEquals(locale, edited, stored.promptTemplate)
            }
        }
    }
}
