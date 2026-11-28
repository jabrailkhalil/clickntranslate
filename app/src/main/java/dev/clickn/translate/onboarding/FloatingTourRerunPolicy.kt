package dev.clickn.translate.onboarding

internal data class FloatingTourRerunDecision(val resetCompletion: Boolean, val notifyRunningService: Boolean)

internal object FloatingTourRerunPolicy {
    private val clearTutorial = FloatingTourRerunDecision(true, false)
    private val restartTutorial = FloatingTourRerunDecision(false, true)
    private val keepTutorial = FloatingTourRerunDecision(false, false)

    fun onHelpOpened(): FloatingTourRerunDecision = clearTutorial

    fun onOnboardingExit(openedFromHelp: Boolean, completed: Boolean, captureServiceRunning: Boolean): FloatingTourRerunDecision {
        if (completed && captureServiceRunning && openedFromHelp) return restartTutorial
        return keepTutorial
    }
}
