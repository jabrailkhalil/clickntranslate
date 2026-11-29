package dev.clickn.translate.ocr

import android.content.Context
import dev.clickn.translate.download.ModelFileDownloader
import java.io.File
import java.io.IOException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import timber.log.Timber

/** Verified local copy of the bundled RT-DETR model for ONNX Runtime. */
internal object BubbleDetectionModelProvider {
    const val MODEL_FILE_NAME = "detector-v4-s_int8.onnx"
    const val BUNDLED_ASSET_PATH = "models/bubble_detection/$MODEL_FILE_NAME"
    const val MODEL_SOURCE_URL = "https://huggingface.co/ogkalu/comic-text-and-bubble-detector"
    const val MODEL_LICENSE = "Apache-2.0"
    const val EXPECTED_BYTES = 11_120_765L
    const val EXPECTED_SHA256 = "5FE9E4F576E49D4E7E8B0E029D6D3CDC252ABD4694113E1CAE120E62C931EA79"

    private data class Verified(val path: File, val modified: Long)
    private var verified: Verified? = null

    @Synchronized
    fun prepare(context: Context): File? {
        val dir = File(context.noBackupFilesDir, "bundled_models/bubble_detection")
        val target = File(dir, MODEL_FILE_NAME)
        val cached = Verified(target, target.lastModified())
        if (target.isFile && target.length() == EXPECTED_BYTES && verified == cached) return target
        verified = null
        return try {
            if (validateModelFile(target) != null) {
                dir.mkdirs()
                val staging = File.createTempFile("bubble-", ".onnx.tmp", dir)
                try {
                    context.assets.open(BUNDLED_ASSET_PATH).use { input ->
                        staging.outputStream().use { output -> input.copyTo(output) }
                    }
                    validateModelFile(staging)?.let { throw IOException(it) }
                    // The previous model remains available if allocation, copying or validation fails.
                    Files.move(staging.toPath(), target.toPath(),
                        StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
                } finally {
                    if (staging.exists() && !staging.delete()) Timber.w("Could not remove %s", staging)
                }
            }
            verified = Verified(target, target.lastModified())
            target
        } catch (failure: Exception) {
            Timber.w(failure, "Cannot prepare bundled bubble detector")
            null
        }
    }

    internal fun validateModelFile(file: File): String? {
        if (!file.isFile) return "missing"
        val bytes = file.length()
        if (bytes != EXPECTED_BYTES) return "size mismatch: $bytes bytes"
        return try {
            val hash = ModelFileDownloader.sha256(file)
            if (hash.equals(EXPECTED_SHA256, ignoreCase = true)) null else "SHA-256 mismatch: $hash"
        } catch (failure: Exception) {
            "unreadable: ${failure.message}"
        }
    }
}
