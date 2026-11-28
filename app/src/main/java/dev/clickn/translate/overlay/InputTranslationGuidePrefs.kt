package dev.clickn.translate.overlay

import android.content.Context
import android.content.SharedPreferences
import androidx.core.content.edit

internal class GuideCompletion(private val storageName: String) {
    val completedKey = "completed_v1"
    fun preferences(context: Context): SharedPreferences =
        context.getSharedPreferences(storageName, Context.MODE_PRIVATE)
    fun isComplete(context: Context): Boolean = preferences(context).getBoolean(completedKey, false)
    fun update(context: Context, complete: Boolean) {
        preferences(context).edit {
            if (complete) putBoolean(completedKey, true) else remove(completedKey)
        }
    }
}

object InputTranslationGuidePrefs {
    private val guide = GuideCompletion("input_translation_guide")
    fun markCompleted(context: Context) = guide.update(context, true)
    fun shouldShow(context: Context) = !guide.isComplete(context)
}
