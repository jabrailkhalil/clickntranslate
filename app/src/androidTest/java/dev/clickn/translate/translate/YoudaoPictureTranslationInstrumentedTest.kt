package dev.clickn.translate.translate

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Rect
import android.util.Base64
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.data.Settings
import java.net.URLDecoder
import java.security.MessageDigest
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class YoudaoPictureTranslationInstrumentedTest {
    @Test
    fun signsTheActualJpegAndKeepsValidRegionsBesideMalformedOnes() = runBlocking {
        val settings = Settings(sourceLang = "en-US", targetLang = "zh-Hant-TW", youdaoAppKey = " app ", youdaoAppSecret = " demo ")
        val input = Bitmap.createBitmap(120, 80, Bitmap.Config.ARGB_8888)
        input.eraseColor(android.graphics.Color.WHITE)
        var calls = 0
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            val form = Buffer().also { request.body!!.writeTo(it) }.readUtf8().split('&').associate { field ->
                field.substringBefore('=') to URLDecoder.decode(field.substringAfter('='), "UTF-8")
            }
            val picture = form.getValue("q")
            val compact = picture.take(10) + picture.length + picture.takeLast(10)
            val signed = "app" + compact + form.getValue("salt") + form.getValue("curtime") + "demo"
            val expected = MessageDigest.getInstance("SHA-256").digest(signed.toByteArray()).joinToString("") {
                (it.toInt() and 255).toString(16).padStart(2, '0')
            }
            assertEquals(expected, form.getValue("sign"))
            assertEquals("app", form.getValue("appKey"))
            assertTrue(request.body!!.isOneShot())
            val imageBytes = Base64.decode(picture, Base64.NO_WRAP)
            val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeByteArray(imageBytes, 0, imageBytes.size, options)
            assertEquals("image/jpeg", options.outMimeType)
            val reply = if (++calls == 1) {
                assertEquals("en", form.getValue("from"))
                assertEquals("zh-CHT", form.getValue("to"))
                assertEquals(120, options.outWidth)
                assertEquals(80, options.outHeight)
                """{"errorCode":0,"lanFrom":"en","resRegions":[null,{"context":"first","tranContent":"one","boundingBox":"-3,8,13,20"},9,{"context":"second","tranContent":"two","boundingBox":"110,75,900,50"}]}"""
            } else {
                assertEquals(2, options.outWidth)
                assertEquals(2, options.outHeight)
                """{"errorCode":"411"}"""
            }
            Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body(reply.toResponseBody("application/json".toMediaType())).build()
        }.build()
        try {
            val context = InstrumentationRegistry.getInstrumentation().targetContext
            val translator = YoudaoPicTransTranslator(context, client, Json)
            val regions = translator.ocrAndTranslate(input, settings)
            assertEquals(listOf("one", "two"), regions.map { it.second })
            assertEquals(listOf("first", "second"), regions.map { it.first.text })
            assertEquals(listOf(Rect(0, 8, 10, 28), Rect(110, 75, 120, 80)), regions.map { it.first.boundingBox })
            assertTrue(regions.all { it.first.recognizedLanguage == "en" })
            assertFalse(input.isRecycled)
            assertTrue(translator.testConnection(settings).success)
            assertEquals(2, calls)
        } finally {
            input.recycle()
            client.dispatcher.executorService.shutdownNow()
            client.connectionPool.evictAll()
        }
    }
}
