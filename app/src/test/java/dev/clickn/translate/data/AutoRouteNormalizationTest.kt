package dev.clickn.translate.data

import org.junit.Assert.*
import org.junit.Test

class AutoRouteNormalizationTest {
    @Test fun malformedOrUndeterminedTagsCannotBecomePersistedRoutes() {
        val route = AutoOcrRoute(OcrEngineKind.ML_KIT_LATIN)
        val settings = AutoOcrSettings(mapOf("-invalid" to route, "und" to route, " EN_us " to route, "auto" to route))
        assertEquals(mapOf("en" to route), settings.normalized().routes)
    }
}
