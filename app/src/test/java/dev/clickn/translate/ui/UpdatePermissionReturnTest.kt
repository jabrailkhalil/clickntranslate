package dev.clickn.translate.ui

import dev.clickn.translate.update.ReleaseApk
import org.junit.Assert.*
import org.junit.Test

class UpdatePermissionReturnTest {
    @Test fun unknownSourcesReturnCanInstallOnlyTheFileTheUserSelected() {
        val first = ReleaseApk("v1.8.3","ClicknTranslate-1.8.3-arm64.apk",23,"a".repeat(64))
        assertFalse(isRequestedInstall(null,first))
        assertFalse(isRequestedInstall("",first))
        assertTrue(isRequestedInstall(first.sha256,first))
        assertFalse(isRequestedInstall(first.sha256,first.copy(sha256 = "b".repeat(64))))
    }
}
