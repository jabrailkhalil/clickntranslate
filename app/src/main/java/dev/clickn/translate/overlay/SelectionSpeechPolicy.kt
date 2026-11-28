package dev.clickn.translate.overlay

internal fun selectedTextForSpeech(text: CharSequence, selectionStart: Int, selectionEnd: Int): String? {
    if (selectionStart < 0 || selectionEnd < 0 || selectionStart == selectionEnd) return null
    var first = minOf(selectionStart, selectionEnd, text.length)
    var last = minOf(maxOf(selectionStart, selectionEnd), text.length)
    while (first < last && text[first].isWhitespace()) first++
    while (last > first && text[last - 1].isWhitespace()) last--
    return if (first == last) null else text.subSequence(first, last).toString()
}
