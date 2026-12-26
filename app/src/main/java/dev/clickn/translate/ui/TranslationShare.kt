package dev.clickn.translate.ui

import android.content.ClipData
import android.content.Context
import android.content.Intent
import android.widget.Toast
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.FileProvider
import dev.clickn.translate.AppBrand
import dev.clickn.translate.R
import java.io.File
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

// Leave headroom for the chooser and other data in a Binder transaction.
internal const val MAX_INLINE_TEXT_CHARS = 256 * 1024

@Composable
internal fun shareTranslationAction(text: String): () -> Unit {
    val context = LocalContext.current
    val scope = rememberCoroutineScope { Dispatchers.Main.immediate }
    return {
        scope.launch {
            try {
                val send = Intent(Intent.ACTION_SEND).apply { type = "text/plain" }
                if (text.length <= MAX_INLINE_TEXT_CHARS) {
                    send.putExtra(Intent.EXTRA_TEXT, text)
                } else {
                    withContext(Dispatchers.IO) { attachTranslation(context, send, text) }
                }
                context.startActivity(Intent.createChooser(send, null))
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                Toast.makeText(context, R.string.mobile_share_failed, Toast.LENGTH_SHORT).show()
            }
        }
    }
}

private fun attachTranslation(context: Context, send: Intent, text: String) {
    val directory = File(context.cacheDir, "log_exports/translations")
    check(directory.isDirectory || directory.mkdirs())
    val expiresBefore = System.currentTimeMillis() - 24 * 60 * 60 * 1000L
    directory.listFiles()?.forEach { file ->
        if (file.isFile && file.name.startsWith("translation-") && file.extension == "txt" &&
            file.lastModified() in 1L until expiresBefore) file.delete()
    }
    val output = File.createTempFile("translation-", ".txt", directory)
    try {
        output.writeText(text)
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.logfileprovider", output)
        send.putExtra(Intent.EXTRA_STREAM, uri)
        send.clipData = ClipData.newRawUri(AppBrand.DISPLAY_NAME, uri)
        send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    } catch (error: Exception) {
        output.delete()
        throw error
    }
}
