package dev.clickn.translate.translate

internal object MlKitSourceModelPolicy {
    fun deletableSource(sourceTag: String, targetTag: String, downloaded: Set<String>): String? {
        if (downloaded.isEmpty()) return null
        return try {
            val candidate = MlKitLanguagePolicy.resolveConfiguredSource(sourceTag)
            val destination = MlKitLanguagePolicy.resolveTarget(targetTag)
            candidate.takeIf { it in downloaded && it != "en" && it != destination }
        } catch (_: TranslationException) {
            null
        }
    }
}
