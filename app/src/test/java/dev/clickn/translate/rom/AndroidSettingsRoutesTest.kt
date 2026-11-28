package dev.clickn.translate.rom

import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Test

class AndroidSettingsRoutesTest {
    @Test fun knownManufacturersAndSubBrandsCanBeRecognizedInEitherSystemField() {
        val cases = mapOf("REDMI" to RomHelper.Brand.XIAOMI, "Xiaomi" to RomHelper.Brand.XIAOMI,
            "Realme" to RomHelper.Brand.OPPO, "OPPO" to RomHelper.Brand.OPPO, "iQoo" to RomHelper.Brand.VIVO,
            "Vivo" to RomHelper.Brand.VIVO, "HONOR" to RomHelper.Brand.HUAWEI, "HUAWEI" to RomHelper.Brand.HUAWEI,
            "Samsung" to RomHelper.Brand.SAMSUNG, "Meizu" to RomHelper.Brand.MEIZU, "OnePlus" to RomHelper.Brand.ONEPLUS)
        cases.forEach { (label, brand) ->
            assertEquals(brand, RomHelper.identify(label, ""))
            assertEquals(brand, RomHelper.identify("Unbranded", label))
        }
        assertEquals(RomHelper.Brand.OTHER, RomHelper.identify("Google", "generic"))
        assertEquals(RomHelper.Brand.ONEPLUS, RomHelper.identify("OnePlus", "OPPO"))
    }

    @Test fun deviceIdentityIsIndependentOfInterfaceLanguage() {
        val old = Locale.getDefault()
        try {
            Locale.setDefault(Locale.forLanguageTag("tr"))
            assertEquals(RomHelper.Brand.XIAOMI, RomHelper.identify("XIAOMI", ""))
            assertEquals(RomHelper.Brand.VIVO, RomHelper.identify("IQOO", ""))
        } finally { Locale.setDefault(old) }
    }
}
