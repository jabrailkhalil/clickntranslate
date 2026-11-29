// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.translate

import kotlinx.coroutines.flow.toList
import org.junit.Assert.assertEquals
import java.io.File
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AnthropicRequestOptionsWiringTest {
@Test fun fastAndSharedPageRoutesRespectTheSelectedProfile() = kotlinx.coroutines.runBlocking {
        for (family in RemoteLlmFamily.entries) {
            val seen = ArrayList<ResolvedOpenAiRequest>()
            val actions = ArrayList<Pair<RemoteLlmAction, Boolean>>()
            val session = RemoteLlmSession(family, kotlinx.serialization.json.Json, TranslationCache(), { it }, {}) {
                _, request, streaming, trace, emit ->
                seen.add(request)
                actions.add(trace.action to streaming)
                if (trace.action == RemoteLlmAction.PAGE) """{"translations":[{"id":1,"translation":"page result"}]}"""
                else "answer".also { emit?.invoke(it) }
            }
            val prefs = dev.clickn.translate.data.Settings(sourceLang = "es", targetLang = "en", model = "some-model",
                anthropicModel = "some-model", promptTemplate = "from {source} to {target}", apiTimeoutSeconds = 21,
                streamingTranslate = true, retryFailedTranslation = false,
                openAiRequestOptions = dev.clickn.translate.data.OpenAiRequestOptions(topP = .6, maxTokens = 79,
                    temperature = .1, userMessageTemplate = "[{text}]", systemPromptSuffix = ""))
            assertEquals("answer", session.translate("hola", prefs))
            assertEquals("answer", session.translate("hola", prefs))
            assertEquals(listOf("answer"), session.stream("otro", prefs).toList())
            val page = prefs.copy(runtimeTranslationPromptContext = dev.clickn.translate.data.RuntimeTranslationPromptContext(currentPage = listOf("fila")))
            assertTrue(session.shared(page))
            assertEquals(listOf("page result"), session.page(listOf("fila"), page) {})
            assertEquals(listOf(RemoteLlmAction.TEXT to false, RemoteLlmAction.TEXT to true, RemoteLlmAction.PAGE to true), actions)
            assertEquals("[hola]", seen.first().userMessage)
            assertEquals("from es to en", seen.first().systemMessage)
            assertTrue(seen.last().userMessage.contains("translation_items"))
            for (resolved in seen) {
                assertEquals(.1, resolved.temperature, 0.0)
                assertEquals(.6, resolved.topP!!, 0.0)
                assertEquals(79, resolved.maxTokens)
                assertEquals(42, resolved.timeoutSeconds)
            }
            val next = prefs.copy(openAiRequestOptions = prefs.openAiRequestOptions.copy(userMessageTemplate = "other {text}"))
            session.translate("hola", next)
            assertEquals("other hola", seen.last().userMessage)
        }
    }

    @Test
    fun outboundEncodingFlags_doNotEnterOcrDisplayOrTranslationMemory_tableDriven() {
        data class Case(val name: String, val directory: String)

        listOf(
            Case("OCR engines", "src/main/java/dev/clickn/translate/ocr"),
            Case("overlay rendering", "src/main/java/dev/clickn/translate/overlay"),
            Case("capture service", "src/main/java/dev/clickn/translate/service"),
            Case("translation memory and glossary", "src/main/java/dev/clickn/translate/glossary"),
        ).forEach { case ->
            val offenders = sourceDirectory(case.directory)
                .walkTopDown()
                .filter { it.isFile && it.extension == "kt" }
                .filter { file ->
                    val text = file.readText()
                    text.contains("encodeUserTextBase64") ||
                        text.contains("encodeUserTextUnicode")
                }
                .map(File::getPath)
                .toList()

            assertTrue("${case.name}: $offenders", offenders.isEmpty())
        }
    }

    private fun sourceFile(path: String): File = listOf(File(path), File("app", path))
        .firstOrNull(File::isFile)
        ?: error("Source file not found: $path")

    private fun sourceDirectory(path: String): File = listOf(File(path), File("app", path))
        .firstOrNull(File::isDirectory)
        ?: error("Source directory not found: $path")
}
