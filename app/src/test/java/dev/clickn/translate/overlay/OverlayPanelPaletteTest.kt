package dev.clickn.translate.overlay
import dev.clickn.translate.data.OverlayTheme
import dev.clickn.translate.data.Settings
import org.junit.Assert.*
import org.junit.Test

class OverlayPanelPaletteTest {
    @Test fun layersKeepSourceAlphaAndLightDirection() {
        assertEquals(0x7f0c1824, panelShade(0x7f14283c, true))
        assertEquals(0x7f727e8a, panelShade(0x7f14283c, false))
        assertEquals(0x00112233, panelAlpha(0x7f112233, -5))
        assertEquals(0xff112233.toInt(), panelAlpha(0x7f112233, 300))
    }
    @Test fun customPickerUsesAppForegroundWhenNoBorderIsSet() {
        val settings = Settings().copy(overlayTheme = OverlayTheme.CUSTOM, customFgColor = 0xff203040.toInt(), customBorderColor = 0)
        val palette = overlayColors(settings)
        assertEquals(settings.customFgColor, palette.accent)
        assertEquals(0xb0203040.toInt(), palette.muted)
        assertEquals(settings.customBgColor, palette.background)
    }
}
