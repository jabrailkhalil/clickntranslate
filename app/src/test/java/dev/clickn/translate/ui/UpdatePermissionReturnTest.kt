package dev.clickn.translate.ui

import dev.clickn.translate.update.ReleaseApk
import dev.clickn.translate.update.UpdateViewModel.State
import org.junit.Assert.*
import org.junit.Test

class UpdatePermissionReturnTest {
    private val apk = ReleaseApk("v1.8.4", "ClicknTranslate-1.8.4-arm64.apk", 23, "b".repeat(64))

    @Test fun restoredTransferMustReopenTheReadyDialogBeforeInstallerVerification() {
        var visible: State = State.Idle
        val ready = State.Ready(apk)
        var verified = 0
        fun consume(transfer: State) = handleInstallPermissionReturn(apk.sha256, visible, transfer,
            showReady = { visible = transfer },
            install = {
                assertEquals(ready, visible)
                assertEquals(apk, it)
                verified++
            })
        assertFalse(consume(State.Downloading(apk, 0)))
        assertEquals(0, verified)
        assertSame(State.Idle, visible)
        assertTrue(consume(ready))
        assertEquals(1, verified)
    }

    @Test fun missingOrReplacedPackageNeverStartsInstallerOnPermissionReturn() {
        val other = apk.copy(sha256 = "d".repeat(64))
        fun refuse(state: State, transfer: State?) {
            assertTrue(handleInstallPermissionReturn(apk.sha256, state, transfer,
                showReady = { fail("unexpected dialog") }, install = { fail("unexpected install") }))
        }
        refuse(State.Idle, null)
        refuse(State.Idle, State.Failed("missing"))
        refuse(State.Idle, State.Downloading(other, 50))
        refuse(State.Idle, State.Ready(other))
        refuse(State.Ready(other), State.Ready(apk))
        refuse(State.Failed("cancelled"), State.Ready(apk))
    }

    @Test fun visibleOfferContinuesWithoutStartingAnotherLookup() {
        var calls = 0
        assertTrue(handleInstallPermissionReturn(apk.sha256, State.Ready(apk), State.Ready(apk),
            showReady = { fail("dialog already open") }, install = { assertEquals(apk, it); calls++ }))
        assertEquals(1, calls)
    }

    @Test fun unknownSourcesReturnCanInstallOnlyTheFileTheUserSelected() {
        val first = ReleaseApk("v1.8.3","ClicknTranslate-1.8.3-arm64.apk",23,"a".repeat(64))
        assertFalse(isRequestedInstall(null,first))
        assertFalse(isRequestedInstall("",first))
        assertTrue(isRequestedInstall(first.sha256,first))
        assertFalse(isRequestedInstall(first.sha256,first.copy(sha256 = "b".repeat(64))))
    }
}
