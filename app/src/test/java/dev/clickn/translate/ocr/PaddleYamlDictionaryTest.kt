// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ocr

import org.junit.Assert.assertEquals
import org.junit.Test

class PaddleYamlDictionaryTest {

    @Test
    fun parsePaddleYamlCharacterDict_handlesOfficialAndBoundaryCases() {
        data class Case(
            val name: String,
            val yaml: String,
            val expected: List<String>,
        )

        val cases = listOf(
            Case(
                name = "official indented dictionary",
                yaml = """
                    Global:
                      model_name: PP-OCRv5_mobile_rec
                      character_dict:
                      - 　
                      - 一
                      - 乙
                      use_space_char: true
                """.trimIndent(),
                expected = listOf("　", "一", "乙"),
            ),
            Case(
                name = "quoted and escaped entries",
                yaml = """
                    character_dict:
                    - 'A'
                    - "B"
                    - '\n'
                    next_field: value
                """.trimIndent(),
                expected = listOf("A", "B", "\n"),
            ),
            Case(
                name = "official Arabic apostrophe keeps one CTC dictionary character",
                yaml = "character_dict:\n  - '!'\n  - '\"'\n  - ''''\n  - ا\n",
                expected = listOf("!", "\"", "'", "ا"),
            ),
            Case(
                name = "missing dictionary",
                yaml = "Global:\n  model_name: PP-OCRv5_mobile_rec",
                expected = emptyList(),
            ),
        )

        cases.forEach { case ->
            assertEquals(
                case.name,
                case.expected,
                parsePaddleYamlCharacterDict(case.yaml.lines()),
            )
        }
    }
    @Test fun dictionaryKeepsLiteralEscapesSymbolsAndIdsUpToTheNextMapping() {
        val yaml = listOf("PostProcess:", " character_dict:", "  # two distinct vocabulary symbols",
            "  - '\\\\n'", "  - '\\n'", "  - ' '", "  - 　 ", "  - 'a''b'", "  - \u0651",
            "  use_space_char: true", "  - unrelated")
        assertEquals(listOf("\\n", "\n", " ", "　", "a'b", "\u0651"),
            parsePaddleYamlCharacterDict(yaml))
    }
}
