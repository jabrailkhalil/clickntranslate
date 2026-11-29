package dev.clickn.translate.translate

object InputTranslationAppPolicy {
    fun isBlocked(packageName: String?): Boolean = packageName == "com.tencent.mm"
}
