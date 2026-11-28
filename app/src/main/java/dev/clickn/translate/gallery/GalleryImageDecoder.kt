package dev.clickn.translate.gallery

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.net.Uri
import androidx.exifinterface.media.ExifInterface
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.io.InputStream
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException

data class GalleryDecodedImage(val bitmap: Bitmap, val originalWidth: Int, val originalHeight: Int)

@Singleton
class GalleryImageDecoder @Inject constructor(@ApplicationContext private val context: Context) {
    private companion object {
        const val PREVIEW_DIMENSION = 3072
        const val THUMBNAIL_DIMENSION = 160
    }

    fun decode(item: GalleryTranslationItemEntity, maxDimension: Int = PREVIEW_DIMENSION,
               checkpoint: () -> Unit = {}): GalleryDecodedImage =
        fromSource(item.sourceUri, item.localPath, maxDimension, checkpoint)

    fun decodePreview(sourceUri: String, localPath: String, maxDimension: Int = PREVIEW_DIMENSION): Bitmap? =
        preview(sourceUri, localPath, maxDimension)

    fun decodeThumbnail(sourceUri: String, localPath: String, maxDimension: Int = THUMBNAIL_DIMENSION): Bitmap? =
        preview(sourceUri, localPath, maxDimension)

    private fun preview(uri: String, path: String, limit: Int): Bitmap? = try {
        fromSource(uri, path, limit) {}.bitmap
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (_: Exception) {
        null
    } catch (_: OutOfMemoryError) {
        null
    }

    private fun fromSource(uri: String, path: String, limit: Int, checkpoint: () -> Unit): GalleryDecodedImage {
        require(limit > 0)
        fun stream(): InputStream = if (path.isNotBlank()) File(path).inputStream()
            else requireNotNull(context.contentResolver.openInputStream(Uri.parse(uri))) { "Selected image is no longer accessible." }

        checkpoint()
        val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        stream().use { BitmapFactory.decodeStream(it, null, options) }
        val width = options.outWidth
        val height = options.outHeight
        require(width > 0 && height > 0) { "Unsupported or damaged image." }
        checkpoint()
        val orientation = try {
            stream().use { ExifInterface(it).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL) }
        } catch (_: java.io.IOException) {
            ExifInterface.ORIENTATION_NORMAL
        }
        checkpoint()
        options.inJustDecodeBounds = false
        options.inPreferredConfig = Bitmap.Config.ARGB_8888
        var divisor = 1
        while (maxOf(width, height) / divisor > limit && divisor <= Int.MAX_VALUE / 2) divisor *= 2
        options.inSampleSize = divisor

        var image = stream().use { requireNotNull(BitmapFactory.decodeStream(it, null, options)) { "Unable to decode image." } }
        fun take(next: Bitmap) {
            if (next !== image) {
                image.recycle()
                image = next
            }
        }
        try {
            checkpoint()
            transformFor(orientation)?.let { matrix ->
                take(Bitmap.createBitmap(image, 0, 0, image.width, image.height, matrix, true))
            }
            val longer = maxOf(image.width, image.height)
            if (longer > limit) {
                val ratio = limit.toDouble() / longer
                take(Bitmap.createScaledBitmap(image, maxOf(1, (image.width * ratio).toInt()),
                    maxOf(1, (image.height * ratio).toInt()), true))
            }
            checkpoint()
            val turns = orientation in ExifInterface.ORIENTATION_TRANSPOSE..ExifInterface.ORIENTATION_ROTATE_270
            return GalleryDecodedImage(image, if (turns) height else width, if (turns) width else height)
        } catch (error: Throwable) {
            image.recycle()
            throw error
        }
    }

    private fun transformFor(orientation: Int): Matrix? {
        // EXIF maps the input axes onto one of eight orthogonal coordinate systems.
        val axes = when (orientation) {
            ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> floatArrayOf(-1f, 0f, 0f, 1f)
            ExifInterface.ORIENTATION_ROTATE_180 -> floatArrayOf(-1f, 0f, 0f, -1f)
            ExifInterface.ORIENTATION_FLIP_VERTICAL -> floatArrayOf(1f, 0f, 0f, -1f)
            ExifInterface.ORIENTATION_TRANSPOSE -> floatArrayOf(0f, 1f, 1f, 0f)
            ExifInterface.ORIENTATION_ROTATE_90 -> floatArrayOf(0f, -1f, 1f, 0f)
            ExifInterface.ORIENTATION_TRANSVERSE -> floatArrayOf(0f, -1f, -1f, 0f)
            ExifInterface.ORIENTATION_ROTATE_270 -> floatArrayOf(0f, 1f, -1f, 0f)
            else -> return null
        }
        return Matrix().apply { setValues(floatArrayOf(axes[0], axes[1], 0f, axes[2], axes[3], 0f, 0f, 0f, 1f)) }
    }
}
