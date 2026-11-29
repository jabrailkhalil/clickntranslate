// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MiniMaxVoiceManagerUiAuditTest {

    @Test
    fun miniMaxVoiceField_exposesSearchCloneDesignPreviewUseAndDeleteActions() {
        val settingsSource = sourceText("src/main/java/dev/clickn/translate/ui/SettingsScreen.kt")
        val managerSource = sourceText(
            "src/main/java/dev/clickn/translate/ui/MiniMaxVoiceManagerDialog.kt"
        )
        val viewModelSource = sourceText(
            "src/main/java/dev/clickn/translate/ui/SettingsViewModel.kt"
        )
        val httpTtsSource = sourceText(
            "src/main/java/dev/clickn/translate/tts/HttpTtsEngine.kt"
        )


        val voiceSurfaces = listOf(
            "usePlatformDefaultWidth = false", "TopAppBar(", "SecondaryTabRow(", "stickyHeader(key = \"account-title\")",
            "stickyHeader(key = \"system-title\")", "BringIntoViewRequester()", "requester.bringIntoView()",
            "drawRoundRect(", "SettingHelpTooltip(", "ActivityResultContracts.OpenDocument()",
            "settings_tts_minimax_voice_use_message", "settings_tts_minimax_voice_delete_message",
            "settings_tts_minimax_create_confirm_message", "settings_tts_minimax_voice_preview_cost_hint",
        )
        voiceSurfaces.forEach { assertTrue(it, managerSource.contains(it)) }
        assertTrue("Confirmation uses the common app dialog", managerSource.contains("CatalystAlertDialog("))
        assertEquals("Both audio-processing options use the shared switch", 2, Regex("SwitchRow\\(").findAll(managerSource).count())
        assertTrue("Tabs stay above the padded content", managerSource.indexOf("SecondaryTabRow(") <
            managerSource.indexOf(".padding(horizontal = 20.dp, vertical = 8.dp)"))
        assertTrue("The platform takes care of the keyboard", !managerSource.contains(".imePadding()"))
        assertTrue("Settings opens the voice manager", settingsSource.contains("MiniMaxVoiceField("))
        assertTrue(
            "SettingsScreen must pass account voice loading",
            settingsSource.contains("onLoadMiniMaxManagedVoices = viewModel::loadMiniMaxManagedVoices"),
        )
        assertTrue(
            "SettingsScreen must wire the MiniMax description generator",
            settingsSource.contains("onGenerateMiniMaxVoiceDescription = { draft ->"),
        )
        data class PlaybackCase(val name: String, val source: String, val marker: String)
        listOf(
            PlaybackCase(
                "Settings wires trial playback",
                settingsSource,
                "onPlayMiniMaxTrialAudio = { audioHex ->",
            ),
            PlaybackCase(
                "ViewModel decodes returned hex",
                viewModelSource,
                "decodeMiniMaxTrialAudio(audioHex)",
            ),
            PlaybackCase(
                "ViewModel uses local HTTP audio playback",
                viewModelSource,
                "httpTtsEngine.playAudio(",
            ),
            PlaybackCase(
                "Player reuses the coordinated MediaPlayer path",
                httpTtsSource,
                "play(payload, generation, token, gainDb)",
            ),
        ).forEach { case ->
            assertTrue(case.name, case.source.contains(case.marker))
        }
    }

    @Test
    fun miniMaxVoiceManagerStrings_areLocalized() {
        val requiredKeys = listOf(
            "settings_tts_minimax_voice_search",
            "settings_tts_minimax_voice_tab_search",
            "settings_tts_minimax_voice_tab_clone",
            "settings_tts_minimax_voice_tab_design",
            "settings_tts_minimax_voice_search_placeholder",
            "settings_tts_minimax_voice_preview",
            "settings_tts_minimax_voice_use",
            "settings_tts_minimax_voice_use_title",
            "settings_tts_minimax_voice_use_message",
            "settings_tts_minimax_voice_created",
            "settings_tts_minimax_voice_created_no_trial",
            "settings_tts_minimax_create_confirm_title",
            "settings_tts_minimax_create_confirm_message",
            "settings_tts_minimax_voice_preview_cost_hint",
            "settings_tts_minimax_clone_source_hint",
            "settings_tts_minimax_clone_prompt_hint",
            "settings_tts_minimax_design_preview_hint",
            "settings_tts_minimax_design_ai_generate",
            "settings_tts_minimax_design_ai_generating",
            "settings_tts_minimax_design_ai_hint",
            "settings_tts_minimax_design_ai_error",
            "settings_tts_minimax_design_trial_play",
            "settings_tts_minimax_design_trial_hint",
            "settings_tts_minimax_design_trial_error",
            "settings_tts_minimax_voice_delete_message",
            "settings_tts_minimax_error_retry_later",
            "settings_tts_minimax_error_request_timeout",
            "settings_tts_minimax_error_rate_limit",
            "settings_tts_minimax_error_api_key",
            "settings_tts_minimax_error_balance",
            "settings_tts_minimax_error_input_sensitive",
            "settings_tts_minimax_error_output_sensitive",
            "settings_tts_minimax_error_token_limit",
            "settings_tts_minimax_error_connection_limit",
            "settings_tts_minimax_error_invalid_characters",
            "settings_tts_minimax_error_asr_similarity",
            "settings_tts_minimax_error_prompt_similarity",
            "settings_tts_minimax_error_parameters",
            "settings_tts_minimax_error_clone_sample_or_voice_id",
            "settings_tts_minimax_error_voice_duration",
            "settings_tts_minimax_error_cloning_disabled",
            "settings_tts_minimax_error_duplicate_voice_id",
            "settings_tts_minimax_error_voice_id_access",
            "settings_tts_minimax_error_burst_rate",
            "settings_tts_minimax_error_plan_limit",
            "settings_tts_minimax_error_unknown",
            "settings_tts_minimax_error_unknown_detail",
        )
        listOf(
            "src/main/res/values/strings.xml",
            "src/main/res/values-zh-rCN/strings.xml",
        ).forEach { path ->
            val strings = stringResources(sourceFile(path))
            requiredKeys.forEach { key ->
                assertTrue("$path missing $key", strings[key].orEmpty().isNotBlank())
            }
        }
    }

    @Test
    fun voiceCreatedSnackbarText_isBriefAndDoesNotClaimActivationIsRequired() {
        data class Case(val resourcePath: String, val expected: String, val previousLength: Int)

        listOf(
            Case(
                "src/main/res/values/strings.xml",
                "Your new voice is selected. It will appear in the account list after the first successful speech synthesis.",
                119,
            ),
            Case(
                "src/main/res/values-zh-rCN/strings.xml",
                "音色创建成功，已设为当前音色；首次成功朗读后会同步到账号音色。",
                31,
            ),
        ).forEach { case ->
            val actual = stringResources(sourceFile(case.resourcePath))
                .getValue("settings_tts_minimax_voice_created")
            assertEquals(case.resourcePath, case.expected, actual)
            assertTrue("Snackbar text grew in ${case.resourcePath}", actual.length <= case.previousLength)
            listOf("%1\$s", "activate", "激活", "朗读测试").forEach { obsoleteText ->
                assertTrue(
                    "${case.resourcePath} must not contain $obsoleteText",
                    !actual.contains(obsoleteText, ignoreCase = true),
                )
            }
        }
    }

    private fun stringResources(file: File): Map<String, String> {
        val document = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file)
        val nodes = document.getElementsByTagName("string")
        return buildMap {
            repeat(nodes.length) { index ->
                val node = nodes.item(index)
                put(node.attributes.getNamedItem("name").nodeValue, node.textContent)
            }
        }
    }

    private fun sourceFile(path: String): File =
        listOf(File(path), File("app", path)).firstOrNull { it.isFile }
            ?: error("Source file not found: $path")

    private fun sourceText(path: String): String =
        sourceFile(path).readText().replace("\r\n", "\n")
}
