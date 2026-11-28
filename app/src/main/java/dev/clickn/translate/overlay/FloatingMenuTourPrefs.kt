package dev.clickn.translate.overlay

import android.content.Context
import android.content.SharedPreferences

object FloatingMenuTourPrefs {
    private val guide = GuideCompletion("floating_menu_tour")
    fun isCompleted(context: Context) = guide.isComplete(context)
    fun shouldShow(context: Context) = !isCompleted(context)
    fun markCompleted(context: Context) = guide.update(context, true)
    fun reset(context: Context) = guide.update(context, false)

    fun observeCompletion(context: Context, onChanged: (Boolean) -> Unit): () -> Unit {
        val prefs = guide.preferences(context.applicationContext)
        val listener = SharedPreferences.OnSharedPreferenceChangeListener { store, key ->
            if (key == null || key == guide.completedKey) onChanged(store.getBoolean(guide.completedKey, false))
        }
        prefs.registerOnSharedPreferenceChangeListener(listener)
        try {
            onChanged(prefs.getBoolean(guide.completedKey, false))
        } catch (error: Throwable) {
            prefs.unregisterOnSharedPreferenceChangeListener(listener)
            throw error
        }
        return { prefs.unregisterOnSharedPreferenceChangeListener(listener) }
    }
}
