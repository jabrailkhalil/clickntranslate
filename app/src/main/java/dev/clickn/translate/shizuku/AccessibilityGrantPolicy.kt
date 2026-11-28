package dev.clickn.translate.shizuku

private val androidPackage = Regex("[A-Za-z0-9_.]+")
private val androidClass = Regex("[A-Za-z0-9_.$]+")

internal fun withAccessibilityService(existing: String?, packageName: String, className: String): String {
    require(androidPackage.matches(packageName) && androidClass.matches(className))
    val component = "$packageName/$className"
    val alias = if (className.startsWith("$packageName.")) "$packageName/${className.substring(packageName.length)}" else component
    val saved = existing?.trim().orEmpty()
    if (saved.isBlank() || saved == "null") return component
    val fields = saved.splitToSequence(':').filter { it.isNotBlank() }.toMutableList()
    if (fields.none { it == component || it == alias }) fields.add(component)
    return fields.joinToString(":")
}

internal fun accessibilitySettingsCommand(userId: Int, value: String? = null): Array<String> {
    require(userId >= 0)
    val id = userId.toString()
    val key = "enabled_accessibility_services"
    return when (value) {
        null -> arrayOf("settings", "--user", id, "get", "secure", key)
        else -> arrayOf("settings", "--user", id, "put", "secure", key, value)
    }
}
