package dev.clickn.translate.ocr

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Rect
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.data.*
import dev.clickn.translate.network.HttpBodyLogPolicy
import java.io.File
import java.nio.file.Files
import java.util.Base64
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.*
import okhttp3.FormBody
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class RemoteScreenOcrIntegrationTest {
    private val app = InstrumentationRegistry.getInstrumentation().targetContext

    private suspend fun runIsolated(reply: (Request) -> String, scene: suspend (OkHttpClient, SettingsRepository) -> Unit) {
        val folder = Files.createTempDirectory(app.cacheDir.toPath(), "screen-ocr-").toFile()
        val store = SettingsStorage(File(folder, "isolated.preferences_pb"))
        val credentials = object : SettingsSecretCipher {
            override fun encrypt(plainText: String) = error("Credentials are supplied with each request")
            override fun decrypt(cipherText: String) = error("No credentials are stored")
        }
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            assertEquals(HttpBodyLogPolicy.METADATA_ONLY, request.tag(HttpBodyLogPolicy::class.java))
            Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body(reply(request).toResponseBody()).build()
        }.build()
        try { scene(client, SettingsRepository(app, credentials, store.dataStore)) }
        finally {
            store.closeAndJoin()
            client.connectionPool.evictAll()
            client.dispatcher.executorService.shutdownNow()
            folder.deleteRecursively()
        }
    }

    private fun requestJson(request: Request): JsonObject {
        val sink = Buffer()
        requireNotNull(request.body).writeTo(sink)
        return Json.parseToJsonElement(sink.readUtf8()).jsonObject
    }

    @Test fun lanEnginesSendOneLosslessImageAndKeepTheArabicMarksAndBounds() = runBlocking<Unit> {
        val image = Bitmap.createBitmap(133, 61, Bitmap.Config.ARGB_8888)
        image.eraseColor(0xff171329.toInt())
        image.setPixel(12,15,0xff78e21c.toInt())
        val sample = "رَأَيْتُ مَلَكًا"
        var calls = 0
        try {
            runIsolated({ req ->
                val data = requestJson(req)
                val umi = req.url.host == "umi.invalid"
                assertEquals("/proxy/api/ocr",req.url.encodedPath)
                assertEquals("x+y",req.url.queryParameter("key"))
                val bytes = Base64.getDecoder().decode(data.getValue(if (umi) "base64" else "image").jsonPrimitive.content)
                val received = BitmapFactory.decodeByteArray(bytes,0,bytes.size)
                try { assertTrue("lost PNG pixels",image.sameAs(received)) } finally { received.recycle() }
                calls++
                if (umi) {
                    assertEquals("none",data.getValue("options").jsonObject.getValue("tbpu.parser").jsonPrimitive.content)
                    """{"code":100,"data":[{"text":"$sample","box":[[10,8],[49,8],[49,26],[10,26]],"score":0.94}]}"""
                } else """{"error":null,"vertical":true,"results":[{"text":"$sample","box":[{"x":10,"y":8},{"x":49,"y":26}]}]}"""
            }) { client, repo ->
                val umi = UmiOcrEngine(app,client,Json,repo)
                val luna = LunaOcrEngine(app,client,Json,repo)
                val settings = Settings(sourceLang = "ar",umiOcrBaseUrl = "https://umi.invalid/proxy?key=x%2By",
                    lunaOcrBaseUrl = "https://luna.invalid/proxy/?key=x%2By")
                val a = umi.recognize(image,OcrEngineKind.UMI_OCR,settings).single()
                val b = luna.recognize(image,OcrEngineKind.LUNA_OCR,settings).single()
                assertEquals(sample,a.text)
                assertEquals(sample,b.text)
                assertEquals(Rect(10,8,49,26),a.boundingBox)
                assertEquals(a.boundingBox,b.boundingBox)
                assertEquals(0.94f,a.confidence,0.0001f)
                assertEquals(TextOrientation.VERTICAL_RTL,b.layoutOrientation)
                assertEquals(2,calls)
            }
        } finally { image.recycle() }
    }

    @Test fun baiduScopesTokensAndMapsDownsizedCoordinatesBackToTheCapture() = runBlocking<Unit> {
        val image = Bitmap.createBitmap(8192,64,Bitmap.Config.ARGB_8888)
        val issuances = mutableListOf<String>()
        val submitted = mutableListOf<String>()
        var rejectOnce = false
        try {
            runIsolated({ req ->
                if (req.url.encodedPath == "/oauth/2.0/token") {
                    val account = requireNotNull(req.url.queryParameter("client_id"))
                    val secret = requireNotNull(req.url.queryParameter("client_secret"))
                    val token = account + "-" + secret + "-" + issuances.size
                    issuances.add(token)
                    """{"access_token":"$token","expires_in":3600}"""
                } else {
                    assertEquals("/rest/2.0/ocr/v1/general",req.url.encodedPath)
                    val form = req.body as FormBody
                    val index = (0 until form.size).first { form.name(it) == "image" }
                    val bytes = Base64.getDecoder().decode(form.value(index))
                    val size = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                    BitmapFactory.decodeByteArray(bytes,0,bytes.size,size)
                    assertEquals(4096,size.outWidth)
                    assertEquals(32,size.outHeight)
                    submitted.add(requireNotNull(req.url.queryParameter("access_token")))
                    if (rejectOnce) {
                        rejectOnce = false
                        """{"error_code":110,"error_msg":"expired in fixture"}"""
                    } else """{"words_result":[{"words":"First","location":{"left":100,"top":2,"width":10,"height":3}},{"words":"Last"}]}"""
                }
            }) { client, repo ->
                val engine = BaiduOcrEngine(app,client,Json,repo)
                val first = Settings(baiduOcrApiKey="A",baiduOcrSecretKey="X",baiduOcrEndpoint=BaiduOcrEndpoint.GENERAL)
                val next = first.copy(baiduOcrSecretKey="Y")
                for (profile in listOf(first,first,next)) {
                    val lines = engine.recognize(image,OcrEngineKind.BAIDU,profile)
                    assertEquals(Rect(200,4,220,10),lines.first().boundingBox)
                    assertEquals(Rect(0,32,8192,64),lines.last().boundingBox)
                }
                rejectOnce = true
                engine.recognize(image,OcrEngineKind.BAIDU,next)
                engine.close()
                engine.recognize(image,OcrEngineKind.BAIDU,next)
                assertEquals(listOf("A-X-0","A-Y-1","A-Y-2","A-Y-3"),issuances)
                assertEquals(listOf("A-X-0","A-X-0","A-Y-1","A-Y-1","A-Y-2","A-Y-3"),submitted)
            }
        } finally { image.recycle() }
    }

    @Test fun tencentUsesTheChosenSignedEndpointAndExposesTheReturnedTextBounds() = runBlocking<Unit> {
        val source = Bitmap.createBitmap(120,50,Bitmap.Config.ARGB_8888)
        try {
            runIsolated({ req ->
                assertEquals("ocr.tencentcloudapi.com",req.url.host)
                assertEquals("RecognizeAgent",req.header("X-TC-Action"))
                assertTrue(req.header("Authorization").orEmpty().contains("Credential=qa-id/"))
                val content = requestJson(req)
                assertFalse(content.containsKey("LanguageType"))
                assertTrue(content.getValue("ImageBase64").jsonPrimitive.content.isNotBlank())
                """{"Response":{"Response":[{"Language":"ar","TextDetections":[{"DetectedText":"مَلَك","ItemPolygon":{"X":21,"Y":5,"Width":18,"Height":21}}]}]}}"""
            }) { client,repo ->
                val engine = TencentOcrEngine(app,client,Json,repo,LogRepository())
                val profile = Settings(tencentSecretId="qa-id",tencentSecretKey="qa-secret",tencentOcrEndpoint=TencentOcrEndpoint.RECOGNIZE_AGENT)
                val line = engine.recognize(source,OcrEngineKind.TENCENT,profile).single()
                assertEquals("مَلَك",line.text)
                assertEquals("ar",line.recognizedLanguage)
                assertEquals(Rect(21,5,39,26),line.boundingBox)
            }
        } finally { source.recycle() }
    }
}
