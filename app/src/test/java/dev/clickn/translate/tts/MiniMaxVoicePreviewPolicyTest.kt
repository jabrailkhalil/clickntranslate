// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.tts

import org.junit.Assert.assertEquals
import org.junit.Test

class MiniMaxVoicePreviewPolicyTest {

    @Test
    fun previewText_tableDriven_usesEverySystemVoiceLanguage() {
        data class Case(val language: String, val expected: String)

        val cases = listOf(
            Case("中文 (普通话)", "现在来听听这段译文的朗读效果。"),
            Case("中文 (粤语)", "聽吓呢把聲點樣讀呢段譯文。"),
            Case("英文", "Listen to how this voice reads your translation."),
            Case("日文", "この声で訳文を読み上げます。"),
            Case("韩文", "이 목소리로 번역문을 읽어 드립니다."),
            Case("西班牙文", "Así sonará tu traducción con esta voz."),
            Case("法文", "Écoutez votre traduction lue par cette voix."),
            Case("德文", "So klingt die Übersetzung mit dieser Stimme."),
            Case("葡萄牙文", "Ouça a tradução lida com esta voz."),
            Case("俄文", "Вот как прозвучит перевод этим голосом."),
            Case("意大利文", "Ascolta la traduzione letta con questa voce."),
            Case("土耳其文", "Çevirinin bu sesle nasıl okunduğunu dinleyin."),
            Case("乌克兰文", "Ось як звучатиме переклад цим голосом."),
            Case("越南文", "Hãy nghe giọng này đọc bản dịch."),
            Case("印尼文", "Dengarkan terjemahan yang dibacakan dengan suara ini."),
            Case("泰文", "ลองฟังเสียงนี้อ่านคำแปล"),
            Case("阿拉伯文", "هكذا ستسمع الترجمة بهذا الصوت."),
            Case("荷兰文", "Zo klinkt je vertaling met deze stem."),
            Case("波兰文", "Posłuchaj, jak ten głos czyta tłumaczenie."),
            Case("罗马尼亚文", "Ascultă traducerea citită cu această voce."),
            Case("希腊文", "Ακούστε τη μετάφραση με αυτή τη φωνή."),
            Case("捷克文", "Poslechněte si překlad přečtený tímto hlasem."),
            Case("芬兰文", "Kuuntele, miltä käännös kuulostaa tällä äänellä."),
            Case("印地文", "सुनिए, इस आवाज़ में अनुवाद कैसा लगता है।"),
        )

        cases.forEach { case ->
            assertEquals(case.language, case.expected, miniMaxVoicePreviewText(case.language, "en"))
        }
        assertEquals("every language must have its own phrase", cases.size, cases.map { it.expected }.toSet().size)
    }

    @Test
    fun previewText_tableDriven_fallsBackToConfiguredLanguageForAccountVoices() {
        data class Case(val language: String, val fallback: String, val expected: String)

        listOf(
            Case("yue-HK", "fr", "聽吓呢把聲點樣讀呢段譯文。"),
            Case("unknown", "zh-Hant-HK", "聽吓呢把聲點樣讀呢段譯文。"),
            Case("", "ja-JP", "この声で訳文を読み上げます。"),
            Case("unknown", "zh-HK", "聽吓呢把聲點樣讀呢段譯文。"),
            Case("  ", "pt_BR", "Ouça a tradução lida com esta voz."),
            Case("unknown", "auto", "Listen to how this voice reads your translation."),
        ).forEach { case ->
            assertEquals(
                "${case.language}/${case.fallback}",
                case.expected,
                miniMaxVoicePreviewText(case.language, case.fallback),
            )
        }
    }
}
