package dev.clickn.translate.llm

import android.content.ContextWrapper
import android.os.Build
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.SettingsSecretCipher
import dev.clickn.translate.data.SettingsStorage
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.download.ModelFileDownloader
import dev.clickn.translate.translate.HyMt2Translator
import dev.clickn.translate.translate.RoutingTranslator
import dev.clickn.translate.translate.SakuraGalTranslator
import dev.clickn.translate.translate.TranslationCache
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import java.io.File
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LocalLlmDeviceCapabilityIntegrationTest {
    @Test
    fun unsupportedDeviceKeepsTheLocalRouteAndReportsWhyItCannotDecode() = runBlocking<Unit> {
        assumeTrue(Build.VERSION.SDK_INT < 33 || Build.SUPPORTED_64_BIT_ABIS.firstOrNull() != "arm64-v8a")
        val app = InstrumentationRegistry.getInstrumentation().targetContext
        assertEquals("dev.clickn.translate.debug", app.packageName)
        val root = File(app.cacheDir, "local-model-capability")
        check(root.isDirectory || root.mkdirs())
        val context = object : ContextWrapper(app) { override fun getFilesDir() = root }
        val storage = SettingsStorage(File(root, "fixture.preferences_pb"))
        val cipher = object : SettingsSecretCipher {
            override fun encrypt(plainText: String): String = error("No account required")
            override fun decrypt(cipherText: String): String = error("No account required")
        }
        val client = OkHttpClient.Builder().addInterceptor { error("Offline request attempted a download") }.build()
        try {
            val repo = SettingsRepository(context, cipher, storage.dataStore)
            val installer = LlmModelInstaller(context, ModelFileDownloader(client), repo)
            val holder = LlamaEngineHolder(context, installer, LocalLlmDeviceCapability())
            assertFalse(holder.isDeviceCapable())
            val logs = LogRepository()
            val stats = RuntimePerformanceDiagnostics(logs)
            val engines = mapOf(
                TranslatorEngine.LOCAL_HY_MT2 to HyMt2Translator(holder, TranslationCache(), stats),
                TranslatorEngine.LOCAL_SAKURA to SakuraGalTranslator(holder, TranslationCache(), stats, logs),
            )
            for ((engine, translator) in engines) {
                val request = Settings(sourceLang = "ja", targetLang = "zh-CN", translatorEngine = engine,
                    disableTranslationCache = true)
                assertEquals(engine, RoutingTranslator.routedEngine(request, holder.isDeviceCapable()))
                val failure = runCatching { translator.translate("明日、駅で会いましょう。", request) }.exceptionOrNull()
                assertTrue(failure is LlmModelNotReadyException)
                assertEquals(app.getString(R.string.err_llm_device_unsupported), failure?.message)
                val connection = translator.testConnection(request)
                assertFalse(connection.success)
                assertEquals(failure?.message, connection.message)
                assertNull(holder.currentKind)
            }
        } finally {
            storage.closeAndJoin()
            client.connectionPool.evictAll()
            client.dispatcher.executorService.shutdown()
        }
    }
}
