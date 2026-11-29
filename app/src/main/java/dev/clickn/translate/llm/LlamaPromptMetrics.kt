package dev.clickn.translate.llm

/**
 * JNI contract of the active llama context. Call while the owning engine session is held.
 * Capacity methods describe the loaded context; the tokenizer methods use its vocabulary.
 */
internal object LlamaPromptMetrics {
    external fun contextSizeTokens(): Int
    external fun batchSizeTokens(): Int
    external fun sequenceCapacity(): Int
    external fun systemPromptTokens(): Int

    external fun countTextTokens(text: String): Int
    external fun countUserPromptTokens(prompt: String): Int

    /** The batch shares its common prefix. Its size can be smaller than the sum of its prompts. */
    external fun effectiveUserPromptBatchTokens(prompts: Array<String>): Int
}
