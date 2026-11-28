package dev.clickn.translate.overlay

internal enum class FloatingMenuTourSkipAction { SHOW_CONFIRMATION, RESUME_TOUR, COMPLETE_TOUR, IGNORE }
internal enum class FloatingMenuTourSkipEvent(
    internal val beforeConfirmation: FloatingMenuTourSkipAction,
    internal val inConfirmation: FloatingMenuTourSkipAction,
) {
    REQUEST_SKIP(FloatingMenuTourSkipAction.SHOW_CONFIRMATION, FloatingMenuTourSkipAction.IGNORE),
    CONTINUE_TOUR(FloatingMenuTourSkipAction.IGNORE, FloatingMenuTourSkipAction.RESUME_TOUR),
    CONFIRM_SKIP(FloatingMenuTourSkipAction.IGNORE, FloatingMenuTourSkipAction.COMPLETE_TOUR),
}

internal object FloatingMenuTourSkipPolicy {
    fun action(confirmationVisible: Boolean, event: FloatingMenuTourSkipEvent): FloatingMenuTourSkipAction =
        if (confirmationVisible) event.inConfirmation else event.beforeConfirmation
}
