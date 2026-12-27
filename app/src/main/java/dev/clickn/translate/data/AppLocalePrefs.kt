package dev.clickn.translate.data

import android.content.Context
import android.content.ContextWrapper
import android.content.SharedPreferences
import android.content.res.Configuration
import android.content.res.Resources
import android.os.LocaleList
import android.view.View
import java.util.Locale

object AppLocalePrefs {
    private val field = UiPreferenceField.LANGUAGE

    fun read(context: Context): String = field.prefs(context).getString(field.key, null).orEmpty()

    fun write(context: Context, tag: String) {
        UiPreferenceTransfer.write(context, field, tag.trim())
    }

    private fun languageList(base: Context, tag: String): LocaleList =
        if (tag.isBlank()) (base.applicationContext ?: base).resources.configuration.locales
        else LocaleList.forLanguageTags(tag)

    private fun withLocales(base: Context, configuration: Configuration, languages: LocaleList,
                            updateDefault: Boolean = true): Context {
        if (languages.isEmpty) return base
        val primary = languages[0]
        if (updateDefault && Locale.getDefault() != primary) Locale.setDefault(primary)
        return base.createConfigurationContext(Configuration(configuration).also { it.setLocales(languages) })
    }

    fun wrap(base: Context): Context =
        withLocales(base, base.resources.configuration, languageList(base, read(base)))

    /** Keep the Activity in the wrapper chain for launchers and dependency injection. */
    fun uiContext(base: Context): Context = object : ContextWrapper(base) {
        private val localized = wrap(base)
        override fun getResources() = localized.resources
        override fun getAssets() = localized.assets
        override fun getTheme() = localized.theme
    }

    // A worker can render progress in the user's language without changing
    // process-wide formatting for other threads.
    fun live(base: Context, updateDefault: Boolean = true): Context = object : ContextWrapper(base) {
        private var lastConfig: Configuration? = null
        private var lastTag: String? = null
        private var lastLanguages: LocaleList? = null
        private var localized: Resources = base.resources

        @Synchronized override fun getResources(): Resources {
            val tag = read(base)
            val config = base.resources.configuration
            val languages = languageList(base, tag)
            if (tag != lastTag || config != lastConfig || languages != lastLanguages) {
                localized = withLocales(base, config, languages, updateDefault).resources
                lastConfig = Configuration(config)
                lastTag = tag
                lastLanguages = languages
            }
            return localized
        }
        override fun getAssets() = resources.assets
    }

    fun observe(context: Context, onChange: () -> Unit): () -> Unit {
        val store = field.prefs(context)
        val listener = SharedPreferences.OnSharedPreferenceChangeListener { _, name ->
            if (name == null || name == field.key) onChange()
        }
        store.registerOnSharedPreferenceChangeListener(listener)
        return { store.unregisterOnSharedPreferenceChangeListener(listener) }
    }

    fun observe(view: View, refresh: () -> Unit) {
        var lastSeen = read(view.context)
        val update = Runnable {
            if (view.isAttachedToWindow) {
                val chosen = read(view.context)
                if (chosen != lastSeen) {
                    lastSeen = chosen
                    refresh()
                }
            }
        }
        val subscription = object : View.OnAttachStateChangeListener {
            var unsubscribe: (() -> Unit)? = null

            override fun onViewAttachedToWindow(v: View) {
                if (unsubscribe == null) unsubscribe = observe(v.context) { v.post(update) }
                update.run()
            }

            override fun onViewDetachedFromWindow(v: View) {
                unsubscribe?.invoke()
                unsubscribe = null
                v.removeCallbacks(update)
            }
        }
        view.addOnAttachStateChangeListener(subscription)
        if (!view.isAttachedToWindow) return
        subscription.onViewAttachedToWindow(view)
    }
}
