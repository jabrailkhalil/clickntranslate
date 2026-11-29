package dev.clickn.translate.llm

/** A localized model-availability error that the translation UI can present to the user. */
class LlmModelNotReadyException(message: String) : Exception(message)
