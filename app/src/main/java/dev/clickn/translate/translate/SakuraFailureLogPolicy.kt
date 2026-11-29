package dev.clickn.translate.translate

internal object SakuraFailureLogPolicy {
    fun groupFailure(
        startIndex: Int,
        expectedLines: Int,
        actualLines: Int,
        outputChars: Int,
        outputPieces: Int,
        effectiveMaxTokens: Int,
        reason: SakuraOutputRejectionReason?,
        stage: SakuraRetryStage,
        retryEnabled: Boolean,
    ): String = "Sakura 翻译失败 阶段=${stage.title()} 原因=${reason.description()} " +
        "段落=${interval(startIndex, expectedLines)} 期望/实际=$expectedLines/$actualLines " +
        "生成Token=$outputPieces/$effectiveMaxTokens 输出字符=$outputChars 失败重试=${toggle(retryEnabled)}"

    fun lineFailures(
        startIndex: Int,
        lineCount: Int,
        rejectedLocalIndexes: List<Int>,
        reasons: Map<Int, SakuraOutputRejectionReason?>,
        stage: SakuraRetryStage,
        retryEnabled: Boolean,
    ): String {
        val rejected = rejectedLocalIndexes.joinToString(",") { offset ->
            "${startIndex.toLong() + offset + 1}:${reasons[offset].description()}"
        }
        return "Sakura 翻译失败 阶段=${stage.title()} 原因=单段结果校验未通过 " +
            "段落=${interval(startIndex, lineCount)} 失败项=$rejected 失败重试=${toggle(retryEnabled)}"
    }

    private fun interval(start: Int, count: Int): String {
        val first = start.coerceAtLeast(0).toLong() + 1
        return if (count <= 1) first.toString() else "$first-${first + count - 1}"
    }

    private fun SakuraRetryStage.title() = when (this) {
        SakuraRetryStage.INITIAL -> "首次整批生成"
        SakuraRetryStage.SALVAGE -> "拆分恢复"
    }

    private fun toggle(enabled: Boolean) = if (enabled) "开启" else "关闭"

    private fun SakuraOutputRejectionReason?.description(): String {
        val label = when (this) {
            null -> return "未知(UNKNOWN)"
            SakuraOutputRejectionReason.EMPTY -> "空输出"
            SakuraOutputRejectionReason.MULTILINE -> "单段返回多行"
            SakuraOutputRejectionReason.TOO_LONG -> "译文异常过长"
            SakuraOutputRejectionReason.LINE_COUNT_MISMATCH -> "返回段数不符"
            SakuraOutputRejectionReason.TOKEN_LIMIT -> "达到输出上限"
            SakuraOutputRejectionReason.PROMPT_ECHO -> "提示词回显"
            SakuraOutputRejectionReason.SOURCE_COPY -> "近似照抄原文"
            SakuraOutputRejectionReason.JAPANESE_RESIDUE -> "日文残留过多"
            SakuraOutputRejectionReason.DEGENERATE_REPETITION -> "异常重复"
        }
        return "$label($name)"
    }
}
