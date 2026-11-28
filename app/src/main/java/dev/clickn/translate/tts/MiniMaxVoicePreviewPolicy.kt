package dev.clickn.translate.tts

import java.util.Locale

/** The provider supplies Chinese language names for system voices and tags for some private voices. */
private class Preview(val tag: String, val providerLabel: String, val line: String)
private val samples = listOf(
    Preview("zh", "中文 (普通话)", "现在来听听这段译文的朗读效果。"),
    Preview("yue", "中文 (粤语)", "聽吓呢把聲點樣讀呢段譯文。"),
    Preview("en", "英文", "Listen to how this voice reads your translation."),
    Preview("ja", "日文", "この声で訳文を読み上げます。"),
    Preview("ko", "韩文", "이 목소리로 번역문을 읽어 드립니다."),
    Preview("es", "西班牙文", "Así sonará tu traducción con esta voz."),
    Preview("fr", "法文", "Écoutez votre traduction lue par cette voix."),
    Preview("de", "德文", "So klingt die Übersetzung mit dieser Stimme."),
    Preview("pt", "葡萄牙文", "Ouça a tradução lida com esta voz."),
    Preview("ru", "俄文", "Вот как прозвучит перевод этим голосом."),
    Preview("it", "意大利文", "Ascolta la traduzione letta con questa voce."),
    Preview("tr", "土耳其文", "Çevirinin bu sesle nasıl okunduğunu dinleyin."),
    Preview("uk", "乌克兰文", "Ось як звучатиме переклад цим голосом."),
    Preview("vi", "越南文", "Hãy nghe giọng này đọc bản dịch."),
    Preview("id", "印尼文", "Dengarkan terjemahan yang dibacakan dengan suara ini."),
    Preview("th", "泰文", "ลองฟังเสียงนี้อ่านคำแปล"),
    Preview("ar", "阿拉伯文", "هكذا ستسمع الترجمة بهذا الصوت."),
    Preview("nl", "荷兰文", "Zo klinkt je vertaling met deze stem."),
    Preview("pl", "波兰文", "Posłuchaj, jak ten głos czyta tłumaczenie."),
    Preview("ro", "罗马尼亚文", "Ascultă traducerea citită cu această voce."),
    Preview("el", "希腊文", "Ακούστε τη μετάφραση με αυτή τη φωνή."),
    Preview("cs", "捷克文", "Poslechněte si překlad přečtený tímto hlasem."),
    Preview("fi", "芬兰文", "Kuuntele, miltä käännös kuulostaa tällä äänellä."),
    Preview("hi", "印地文", "सुनिए, इस आवाज़ में अनुवाद कैसा लगता है।"),
)
private val byLabel = samples.associateBy { it.providerLabel }
private val byLanguage = samples.associateBy { it.tag }

private fun languageSample(tag: String): Preview? {
    val locale = Locale.forLanguageTag(tag.trim().replace('_', '-'))
    val cantonese = locale.language == "zh" && (locale.country == "HK" || locale.country == "MO")
    return byLanguage[if (cantonese) "yue" else locale.language]
}

internal fun miniMaxVoicePreviewText(language: String, fallbackLanguageTag: String): String {
    val name = language.trim()
    val sample = byLabel[name] ?: languageSample(name) ?: languageSample(fallbackLanguageTag) ?: byLanguage.getValue("en")
    return sample.line
}
