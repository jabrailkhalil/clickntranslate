package dev.clickn.translate.di

import android.content.Context
import androidx.room.Room
import androidx.room.RoomDatabase
import dagger.Binds
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import dev.clickn.translate.BuildConfig
import dev.clickn.translate.data.AndroidKeystoreSettingsSecretCipher
import dev.clickn.translate.data.SettingsSecretCipher
import dev.clickn.translate.gallery.GalleryTranslationDao
import dev.clickn.translate.gallery.GalleryTranslationDatabase
import dev.clickn.translate.glossary.TranslationGlossaryDao
import dev.clickn.translate.glossary.TranslationGlossaryDatabase
import dev.clickn.translate.network.DebugHttpWireLoggingInterceptor
import dev.clickn.translate.network.NetworkPerformanceEventListener
import dev.clickn.translate.network.ScreenWakeConnections
import dev.clickn.translate.ocr.OcrEngine
import dev.clickn.translate.ocr.RoutingOcrEngine
import dev.clickn.translate.translate.GoogleMlKitDownloadedLanguageProvider
import dev.clickn.translate.translate.GoogleMlKitTranslationClientFactory
import dev.clickn.translate.translate.MlKitDownloadedLanguageProvider
import dev.clickn.translate.translate.MlKitLanguageModelDeleter
import dev.clickn.translate.translate.MlKitTranslationClientFactory
import dev.clickn.translate.translate.RoutingTranslator
import dev.clickn.translate.translate.TranslationCache
import dev.clickn.translate.translate.TranslationMemoryDao
import dev.clickn.translate.translate.TranslationMemoryDatabase
import dev.clickn.translate.translate.Translator
import dev.clickn.translate.tts.RoutingTtsEngine
import dev.clickn.translate.tts.TtsEngine
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import java.util.concurrent.TimeUnit.SECONDS
import javax.inject.Singleton
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient

@Module
@InstallIn(SingletonComponent::class)
object AppModule {
    private inline fun <reified D : RoomDatabase> open(context: Context, name: String): D =
        Room.databaseBuilder(context, D::class.java, name).build()

    @Provides @Singleton
    fun provideTranslationMemoryDatabase(@ApplicationContext context: Context): TranslationMemoryDatabase =
        open(context, "translation-memory.db")

    @Provides @Singleton
    fun provideGalleryTranslationDatabase(@ApplicationContext context: Context): GalleryTranslationDatabase =
        open(context, "gallery-translation.db")

    @Provides @Singleton
    fun provideTranslationGlossaryDatabase(@ApplicationContext context: Context): TranslationGlossaryDatabase =
        open(context, "translation-glossary.db")

    @Provides fun provideGalleryTranslationDao(database: GalleryTranslationDatabase): GalleryTranslationDao =
        database.galleryTranslationDao()
    @Provides fun provideTranslationMemoryDao(database: TranslationMemoryDatabase): TranslationMemoryDao =
        database.translationMemoryDao()
    @Provides fun provideTranslationGlossaryDao(database: TranslationGlossaryDatabase): TranslationGlossaryDao =
        database.glossaryDao()

    @Provides @Singleton fun provideJson(): Json = Json {
        coerceInputValues = true
        ignoreUnknownKeys = true
        explicitNulls = false
        encodeDefaults = true
    }

    @Provides @Singleton fun provideTranslationCache(): TranslationCache = TranslationCache(256)

    @Provides @Singleton
    fun provideOkHttp(
        privateCleartextInterceptor: PrivateCleartextInterceptor,
        performanceDiagnostics: RuntimePerformanceDiagnostics,
        connections: ScreenWakeConnections,
    ): OkHttpClient = OkHttpClient.Builder().apply {
        connectTimeout(15, SECONDS)
        writeTimeout(60, SECONDS)
        readTimeout(60, SECONDS)
        eventListenerFactory(NetworkPerformanceEventListener.Factory(performanceDiagnostics))
        // Check before resolving the original destination and again before each redirected exchange.
        addInterceptor(privateCleartextInterceptor)
        addNetworkInterceptor(privateCleartextInterceptor)
        if (BuildConfig.DEBUG) {
            addInterceptor(DebugHttpWireLoggingInterceptor())
        }
    }.build().also { connections.attach(it.connectionPool) }
}

@Module
@InstallIn(SingletonComponent::class)
abstract class EngineBindings {
    @Binds @Singleton abstract fun bindSettingsSecretCipher(impl: AndroidKeystoreSettingsSecretCipher): SettingsSecretCipher
    @Binds @Singleton abstract fun bindOcrEngine(impl: RoutingOcrEngine): OcrEngine
    @Binds @Singleton abstract fun bindTtsEngine(impl: RoutingTtsEngine): TtsEngine
    @Binds @Singleton abstract fun bindTranslator(impl: RoutingTranslator): Translator

    @Binds abstract fun bindMlKitLanguageModelDeleter(impl: GoogleMlKitDownloadedLanguageProvider): MlKitLanguageModelDeleter
    @Binds abstract fun bindMlKitDownloadedLanguageProvider(impl: GoogleMlKitDownloadedLanguageProvider): MlKitDownloadedLanguageProvider
    @Binds abstract fun bindMlKitTranslationClientFactory(impl: GoogleMlKitTranslationClientFactory): MlKitTranslationClientFactory
}
