package dev.clickn.translate.capture

import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.os.Build
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** Reader for the packed little-endian rows emitted by Android's screencap command. */
internal object ShizukuRawScreencapDecoder {
    private const val PREFIX = 3 * Int.SIZE_BYTES
    private const val EXTENDED = PREFIX + Int.SIZE_BYTES

    internal enum class BitmapEncoding(val bytesPerPixel: Int) {
        ARGB_8888_DIRECT(4), RGB_565_DIRECT(2), RGB_888_TO_ARGB_8888(3),
    }

    internal data class HeaderProbe(
        val width: Int, val height: Int, val pixelFormat: Int, val pixelByteCount: Int,
    )

    internal data class FrameSpec(
        val width: Int, val height: Int, val pixelFormat: Int, val colorspace: Int,
        val headerBytes: Int, val bytesPerPixel: Int, val bitmapEncoding: BitmapEncoding,
    ) {
        val pixelByteCount: Int get() = width * height * bytesPerPixel
    }

    private fun encoding(format: Int) = when (format) {
        PixelFormat.RGB_565 -> BitmapEncoding.RGB_565_DIRECT
        PixelFormat.RGB_888 -> BitmapEncoding.RGB_888_TO_ARGB_8888
        PixelFormat.RGBX_8888, PixelFormat.RGBA_8888 -> BitmapEncoding.ARGB_8888_DIRECT
        else -> null
    }

    fun probeHeader(prefix: ByteArray): HeaderProbe? {
        if (prefix.size < PREFIX) return null
        val header = ByteBuffer.wrap(prefix).order(ByteOrder.LITTLE_ENDIAN)
        val width = header.int
        val height = header.int
        val format = header.int
        val layout = encoding(format) ?: return null
        if (width !in 1..10_000 || height !in 1..10_000) return null
        val pixels = width.toLong() * height
        if (pixels > 25_000_000) return null
        return HeaderProbe(width, height, format, (pixels * layout.bytesPerPixel).toInt())
    }

    fun parse(bytes: ByteArray): FrameSpec? {
        val header = probeHeader(bytes) ?: return null
        val headerLength = when (bytes.size - header.pixelByteCount) {
            PREFIX -> PREFIX
            in EXTENDED..Int.MAX_VALUE -> EXTENDED // Some devices append a trailer.
            else -> return null
        }
        val colorSpace = if (headerLength == EXTENDED) {
            ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).getInt(PREFIX)
        } else 0
        val layout = encoding(header.pixelFormat) ?: return null
        return FrameSpec(header.width, header.height, header.pixelFormat, colorSpace,
            headerLength, layout.bytesPerPixel, layout)
    }

    fun decode(bytes: ByteArray): Bitmap? {
        val frame = parse(bytes) ?: return null
        val config = if (frame.pixelFormat == PixelFormat.RGB_565) Bitmap.Config.RGB_565 else Bitmap.Config.ARGB_8888
        val bitmap = Bitmap.createBitmap(frame.width, frame.height, config)
        if (frame.pixelFormat == PixelFormat.RGBX_8888) bitmap.setHasAlpha(false)

        // Android can return the unused X byte as alpha from getPixel even on an opaque bitmap.
        // Only copy byte-for-byte when the frame and bitmap really have the same pixel layout.
        val sameLayout = frame.pixelFormat == PixelFormat.RGBA_8888 || frame.pixelFormat == PixelFormat.RGB_565
        // Older Bitmap JNI can release the slice's offset pointer instead of the
        // original array. On Android 8 this aborts the process even for a 1x2 frame.
        // Reuse the bounded row conversion there, without copying a whole screen.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && sameLayout &&
            bitmap.rowBytes == frame.width * frame.bytesPerPixel) {
            bitmap.copyPixelsFromBuffer(ByteBuffer.wrap(bytes, frame.headerBytes, frame.pixelByteCount).slice())
        } else {
            copyPackedRows(bytes, frame, bitmap)
        }
        return bitmap
    }

    /** The frame excludes row padding. Convert in strips so a full-screen copy of ARGB pixels is unnecessary. */
    private fun copyPackedRows(bytes: ByteArray, frame: FrameSpec, bitmap: Bitmap) {
        val stripHeight = minOf(32, frame.height)
        val colors = IntArray(stripHeight * frame.width)
        var offset = frame.headerBytes
        for (top in 0 until frame.height step stripHeight) {
            val rows = minOf(stripHeight, frame.height - top)
            for (i in 0 until rows * frame.width) {
                val first = bytes[offset].toInt() and 255
                val second = bytes[offset + 1].toInt() and 255
                colors[i] = if (frame.pixelFormat == PixelFormat.RGB_565) {
                    val packed = first or (second shl 8)
                    val red = packed ushr 11
                    val green = (packed ushr 5) and 63
                    val blue = packed and 31
                    (255 shl 24) or (((red shl 3) or (red ushr 2)) shl 16) or
                        (((green shl 2) or (green ushr 4)) shl 8) or ((blue shl 3) or (blue ushr 2))
                } else {
                    val blue = bytes[offset + 2].toInt() and 255
                    val alpha = if (frame.pixelFormat == PixelFormat.RGBA_8888) bytes[offset + 3].toInt() and 255 else 255
                    (alpha shl 24) or (first shl 16) or (second shl 8) or blue
                }
                offset += frame.bytesPerPixel
            }
            bitmap.setPixels(colors, 0, frame.width, 0, top, frame.width, rows)
        }
    }
}
