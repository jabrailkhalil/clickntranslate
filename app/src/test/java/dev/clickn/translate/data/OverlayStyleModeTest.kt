// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Test

class OverlayStyleModeTest {

    @Test
    fun manualModesAndResolvedAdaptiveBlocksReuseTheInput() {
        val fixed = Settings(overlayStyleMode = OverlayStyleMode.FIXED, overlayTextSizeSp = 27)
        val floating = fixed.copy(overlayStyleMode = OverlayStyleMode.ADAPTIVE, renderMode = RenderMode.FLOATING_WINDOW)
        val adaptive = Settings(overlayStyleMode = OverlayStyleMode.ADAPTIVE, overlayAvoidCollision = false)
        for (settings in listOf(fixed, floating, adaptive)) {
            assertSame(settings, settings.effectiveOverlayRenderSettings())
        }
    }

    @Test
    fun eachAdaptiveOverrideIsAppliedIndividuallyAndOnlyOnce() {
        val expected = Settings(
            targetLang = "fr",
            renderMode = RenderMode.BLOCKS,
            overlayStyleMode = OverlayStyleMode.ADAPTIVE,
            overlayTextSizeSp = 14,
            overlayTextStyle = OverlayTextStyle(),
            overlayAlpha = 1f,
            overlayTheme = OverlayTheme.CLASSIC_DARK,
            overlayPlacement = OverlayPlacement.OVERLAP,
            overlayOffsetX = 0,
            overlayOffsetY = 0,
            overlayAllowWrap = true,
            overlayAvoidCollision = false,
        )
        val inputs = listOf(
            expected.copy(overlayTextSizeSp = 21),
            expected.copy(overlayTextStyle = OverlayTextStyle(italic = true)),
            expected.copy(overlayAlpha = 0.6f),
            expected.copy(overlayTheme = OverlayTheme.PAPER_LIGHT),
            expected.copy(overlayPlacement = OverlayPlacement.ABOVE),
            expected.copy(overlayOffsetX = 9),
            expected.copy(overlayOffsetY = -7),
            expected.copy(overlayAllowWrap = false),
            expected.copy(overlayAvoidCollision = true),
        )
        for (settings in inputs) {
            val result = settings.effectiveOverlayRenderSettings()
            assertEquals(expected, result)
            assertSame(result, result.effectiveOverlayRenderSettings())
        }
    }

    @Test
    fun adaptiveAndManualLayoutPolicies_tableDriven_followBlockDisplayMode() {
        data class Case(
            val mode: OverlayStyleMode,
            val renderMode: RenderMode,
            val adaptiveActive: Boolean,
            val manualLayoutEnabled: Boolean,
        )

        val cases = listOf(
            Case(OverlayStyleMode.FIXED, RenderMode.BLOCKS, false, true),
            Case(OverlayStyleMode.FIXED, RenderMode.FLOATING_WINDOW, false, true),
            Case(OverlayStyleMode.ADAPTIVE, RenderMode.BLOCKS, true, false),
            Case(OverlayStyleMode.ADAPTIVE, RenderMode.FLOATING_WINDOW, false, true),
        )

        cases.forEach { case ->
            val label = "${case.mode} + ${case.renderMode}"
            assertEquals(
                label,
                case.adaptiveActive,
                adaptiveOverlayActive(case.mode, case.renderMode),
            )
            assertEquals(
                label,
                case.manualLayoutEnabled,
                manualOverlayLayoutControlsEnabled(case.mode, case.renderMode),
            )
        }
    }

    @Test
    fun defaults_preserveExistingFixedStyleBehavior() {
        assertEquals(OverlayStyleMode.FIXED, Settings().overlayStyleMode)
        assertEquals(OverlayStyleMode.FIXED, TranslationPreset(id = "id", name = "name").overlayStyleMode)
    }

    @Test
    fun effectiveOverlayRenderSettings_tableDriven_onlyLocksAdaptiveBlockLayout() {
        data class Case(
            val name: String,
            val source: Settings,
            val expectedPlacement: OverlayPlacement,
            val expectedOffsetX: Int,
            val expectedOffsetY: Int,
            val expectedWrap: Boolean,
            val expectedAvoidCollision: Boolean,
            val expectedTheme: OverlayTheme,
        )

        val customized = Settings(
            overlayStyleMode = OverlayStyleMode.ADAPTIVE,
            overlayPlacement = OverlayPlacement.BELOW,
            overlayOffsetX = 38,
            overlayOffsetY = -21,
            overlayAllowWrap = false,
            overlayAvoidCollision = true,
            overlayTheme = OverlayTheme.PAPER_LIGHT,
        )
        val cases = listOf(
            Case(
                name = "adaptive blocks use exact overlay layout",
                source = customized.copy(renderMode = RenderMode.BLOCKS),
                expectedPlacement = OverlayPlacement.OVERLAP,
                expectedOffsetX = 0,
                expectedOffsetY = 0,
                expectedWrap = true,
                expectedAvoidCollision = false,
                expectedTheme = OverlayTheme.CLASSIC_DARK,
            ),
            Case(
                name = "floating window keeps user style and layout",
                source = customized.copy(renderMode = RenderMode.FLOATING_WINDOW),
                expectedPlacement = OverlayPlacement.BELOW,
                expectedOffsetX = 38,
                expectedOffsetY = -21,
                expectedWrap = false,
                expectedAvoidCollision = true,
                expectedTheme = OverlayTheme.PAPER_LIGHT,
            ),
            Case(
                name = "fixed blocks keep user style and layout",
                source = customized.copy(
                    overlayStyleMode = OverlayStyleMode.FIXED,
                    renderMode = RenderMode.BLOCKS,
                ),
                expectedPlacement = OverlayPlacement.BELOW,
                expectedOffsetX = 38,
                expectedOffsetY = -21,
                expectedWrap = false,
                expectedAvoidCollision = true,
                expectedTheme = OverlayTheme.PAPER_LIGHT,
            ),
        )

        cases.forEach { case ->
            val actual = case.source.effectiveOverlayRenderSettings()
            assertEquals(case.name, case.expectedPlacement, actual.overlayPlacement)
            assertEquals(case.name, case.expectedOffsetX, actual.overlayOffsetX)
            assertEquals(case.name, case.expectedOffsetY, actual.overlayOffsetY)
            assertEquals(case.name, case.expectedWrap, actual.overlayAllowWrap)
            assertEquals(case.name, case.expectedAvoidCollision, actual.overlayAvoidCollision)
            assertEquals(case.name, case.expectedTheme, actual.overlayTheme)
        }
    }
}
