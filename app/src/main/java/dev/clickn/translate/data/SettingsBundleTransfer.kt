package dev.clickn.translate.data

import dev.clickn.translate.glossary.GlossaryTermEntity
import dev.clickn.translate.glossary.normalizeGlossaryTerm
import dev.clickn.translate.util.readChunk
import java.io.File
import java.io.FilterInputStream
import java.io.InputStream
import java.io.OutputStream
import java.io.PushbackInputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject

@Serializable
data class SettingsBundleFont(
    val fileName: String,
    val displayName: String,
    val byteCount: Long,
)

data class SettingsBundlePreview(
    val settings: Settings?,
    val presets: List<TranslationPreset>,
    val fonts: List<SettingsBundleFont>,
    val glossaryTerms: List<GlossaryTermEntity>,
    val legacyPresetOnly: Boolean,
    val formatVersion: Int = 0,
    val skippedSettingFields: List<String> = emptyList(),
    val protectedLocalFieldCount: Int = 0,
    val appliedSettingFields: Set<String>? = null,
    val uiPreferences: PortableUiPreferences? = null,
)

data class SettingsBundleExportResult(
    val presetCount: Int,
    val fontCount: Int,
    val glossaryTermCount: Int = 0,
)

data class SettingsBundleMergeResult(
    val settings: Settings,
    val presetResult: TranslationPresetImportResult,
)

data class SettingsBundleImportResult(
    val settings: Settings,
    val importedPresetCount: Int,
    val overwrittenPresetNames: List<String>,
    val importedFontCount: Int,
    val importedGlossaryTermCount: Int = 0,
    val legacyPresetOnly: Boolean,
    val skippedSettingFieldCount: Int = 0,
)

object SettingsBundleTransfer {
    const val DEFAULT_FILE_NAME = "clickntranslate-settings.zip"
    const val MIME_TYPE = "application/zip"
    const val MAX_FONT_COUNT = 32
    const val MAX_TOTAL_FONT_BYTES = 200L * 1024 * 1024
    const val MAX_GLOSSARY_TERM_COUNT = 5000
    private const val manifestName = "manifest.json"
    private const val manifestLimit = 2 * 1024 * 1024
    private const val formatId = "clickntranslate.settings"
    private const val supportedVersion = 3
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true }

    // These fields are the cross-version ZIP wire format. V1 stored the settings directly.
    @Serializable private data class Header(
        val format: String,
        val version: Int,
        val minimumReaderVersion: Int = 1,
        val settings: JsonObject,
        val fonts: List<SettingsBundleFont>,
        val glossaryTerms: List<GlossaryTermEntity> = emptyList(),
        val uiPreferences: PortableUiPreferences? = null,
    )

    private fun publicFields(settings: Settings): Settings =
        SettingsFieldPolicy.decodePortable(SettingsFieldPolicy.encodePortable(settings)).settings

    fun portableSettings(settings: Settings): Settings {
        val base = Settings()
        val shareableProfiles = settings.translationPresets.map { profile ->
            TranslationPresetCatalog.fromSettings(profile.id, profile.name, profile.shortName,
                publicFields(profile.applyPayloadTo(base)))
        }
        val profiles = TranslationPresetTransfer.planImport(emptyList(), shareableProfiles).importedPresets
        val layout = resolveTranslationOutputSettings(settings.translationOutputFollowRecognition,
            settings.translationOutputLayout, settings.translationOutputDirection)
        return publicFields(settings.copy(
            overlayFonts = OverlayFontPolicy.upsertImportedFont(settings.overlayFonts,
                settings.overlayFontFileName, settings.overlayFontDisplayName),
            translationPresets = profiles,
            activeTranslationPresetId = profiles.find { it.id == settings.activeTranslationPresetId }?.id.orEmpty(),
            translationOutputDirection = layout.direction,
            translationOutputLayout = layout.layout,
            translationOutputFollowRecognition = layout.followRecognition,
        ))
    }

    fun portableGlossaryTerms(terms: List<GlossaryTermEntity>): List<GlossaryTermEntity> {
        require(terms.size <= MAX_GLOSSARY_TERM_COUNT) { "Settings package has too many glossary terms." }
        return terms.map { row ->
            val source = row.sourceTerm.trim()
            val target = row.targetTerm.trim()
            require(source.isNotEmpty() && row.sourceTerm.length <= 200) { "Glossary source term has an invalid length." }
            require(target.isNotEmpty() && row.targetTerm.length <= 500) { "Glossary target term has an invalid length." }
            require(row.scopePackage.length <= 255 && row.appLabel.length <= 200) { "Glossary application scope is invalid." }
            row.copy(id = 0, sourceTerm = source, targetTerm = target,
                normalizedSourceTerm = normalizeGlossaryTerm(source, row.caseSensitive),
                sourceLang = row.sourceLang.trim(), targetLang = row.targetLang.trim(),
                scopePackage = row.scopePackage.trim(), appLabel = row.appLabel.trim())
        }
    }

    fun mergeImportedSettings(
        current: Settings, imported: Settings, availableFonts: List<OverlayFontEntry>, fields: Set<String>? = null,
    ): SettingsBundleMergeResult {
        val chosen = fields ?: SettingsFieldPolicy.portableFieldNames
        val source = portableSettings(imported)
        val profiles = TranslationPresetTransfer.mergeImportedPresets(current.translationPresets, source.translationPresets)
        val selected = source.translationPresets.find { it.id == source.activeTranslationPresetId }
        val linked = if (selected != null && "activeTranslationPresetId" in chosen) {
            val key = selected.name.trim().lowercase(java.util.Locale.ROOT)
            profiles.presets.find { it.name.trim().lowercase(java.util.Locale.ROOT) == key }?.id
        } else null
        val active = linked ?: TranslationPresetCatalog.find(profiles.presets, current.activeTranslationPresetId)?.id.orEmpty()
        val files = OverlayFontPolicy.normalizeImportedFonts(availableFonts).associateBy(OverlayFontEntry::fileName)
        val latestFont = files[source.overlayFontFileName]
        val selectFont = "overlayFontFileName" in chosen
        val merged = SettingsFieldPolicy.applyPortable(current, source, chosen).copy(
            translationPresets = profiles.presets, activeTranslationPresetId = active,
            overlayFonts = OverlayFontPolicy.normalizeImportedFonts(current.overlayFonts + source.overlayFonts.mapNotNull { files[it.fileName] }),
            overlayFontFileName = if (selectFont) latestFont?.fileName.orEmpty() else current.overlayFontFileName,
            overlayFontDisplayName = if (selectFont) latestFont?.displayName.orEmpty() else current.overlayFontDisplayName,
        )
        return SettingsBundleMergeResult(merged, profiles)
    }

    fun write(output: OutputStream, settings: Settings, glossaryTerms: List<GlossaryTermEntity> = emptyList(),
              uiPreferences: PortableUiPreferences? = null, resolveFontFile: (String) -> File?): SettingsBundleExportResult =
        write(output, settings, glossaryTerms, uiPreferences, resolveFontFile) {}

    internal fun write(output: OutputStream, settings: Settings, glossaryTerms: List<GlossaryTermEntity>,
                       uiPreferences: PortableUiPreferences? = null, resolveFontFile: (String) -> File?,
                       checkpoint: () -> Unit): SettingsBundleExportResult {
        checkpoint()
        uiPreferences?.validate()
        val shared = portableSettings(settings)
        val glossary = portableGlossaryTerms(glossaryTerms)
        require(shared.overlayFonts.size <= MAX_FONT_COUNT) { "Settings export exceeds the $MAX_FONT_COUNT font limit." }
        val files = shared.overlayFonts.associate { entry ->
            val path = requireNotNull(resolveFontFile(entry.fileName)?.takeIf { it.isFile }) {
                "Font file is missing: ${entry.displayName}"
            }
            val size = path.length()
            require(size in 1..OverlayFontPolicy.MAX_FONT_BYTES) { "Font file has an invalid size: ${entry.displayName}" }
            SettingsBundleFont(entry.fileName, entry.displayName, size) to path
        }
        require(files.keys.sumOf(SettingsBundleFont::byteCount) <= MAX_TOTAL_FONT_BYTES) { "Settings export fonts exceed 200 MiB." }
        val header = Header(formatId, supportedVersion, supportedVersion, JsonObject(mapOf(
            "values" to SettingsFieldPolicy.encodePortable(shared))), files.keys.toList(), glossary, uiPreferences)
        val manifest = json.encodeToString(Header.serializer(), header).toByteArray(Charsets.UTF_8)
        require(manifest.size <= manifestLimit) { "Settings package manifest is too large." }
        checkpoint()
        ZipOutputStream(output.buffered()).use { zip ->
            fun entry(name: String, body: () -> Unit) {
                zip.putNextEntry(ZipEntry(name).apply { time = 0L })
                body()
                zip.closeEntry()
            }
            entry(manifestName) { zip.write(manifest) }
            val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
            for ((font, path) in files) entry("fonts/${font.fileName}") {
                path.inputStream().use { input ->
                    var remaining = font.byteCount
                    while (true) {
                        checkpoint()
                        val count = input.readChunk(buffer)
                        if (count < 0) break
                        remaining -= count
                        require(remaining >= 0) { "Font file changed during settings export." }
                        zip.write(buffer, 0, count)
                    }
                    require(remaining == 0L) { "Font file changed during settings export." }
                }
            }
        }
        checkpoint()
        return SettingsBundleExportResult(shared.translationPresets.size, files.size, glossary.size)
    }
fun readPreview(input: InputStream): SettingsBundlePreview = open(input, null)

    fun read(input: InputStream, onFont: (SettingsBundleFont, InputStream) -> Unit): SettingsBundlePreview =
        open(input, onFont)

    internal fun read(input: InputStream, checkpoint: () -> Unit,
                      onFont: (SettingsBundleFont, InputStream) -> Unit): SettingsBundlePreview {
        val checked = object : FilterInputStream(input) {
            override fun read(): Int { checkpoint(); return super.read().also { checkpoint() } }
            override fun read(bytes: ByteArray, offset: Int, length: Int): Int {
                checkpoint()
                return super.read(bytes, offset, length).also { checkpoint() }
            }
        }
        return open(checked, onFont)
    }

    private fun open(input: InputStream, reader: ((SettingsBundleFont, InputStream) -> Unit)?): SettingsBundlePreview {
        val stream = PushbackInputStream(input, 2)
        val first = stream.read()
        val second = if (first == 'P'.code) stream.read() else -1
        if (second >= 0) stream.unread(second)
        if (first >= 0) stream.unread(first)
        if (first != 'P'.code || second != 'K'.code) {
            val profiles = TranslationPresetTransfer.decodeEncrypted(TranslationPresetTransfer.readUtf8Limited(stream))
            return SettingsBundlePreview(null, profiles, emptyList(), emptyList(), legacyPresetOnly = true)
        }
        return ZipInputStream(stream.buffered()).use { zip ->
            val entry = zip.nextEntry ?: error("Settings package is empty.")
            require(entry.name == manifestName && !entry.isDirectory) { "Settings package manifest must be the first entry." }
            val content = readBoundedTransferText(zip, manifestLimit, "Settings package manifest is too large.")
            val header = try { json.decodeFromString(Header.serializer(), content) }
            catch (e: IllegalArgumentException) { throw IllegalArgumentException("Invalid settings package manifest.", e) }
            val snapshot = inspect(header)
            if (reader != null) {
                val pending = snapshot.fonts.associateBy { "fonts/${it.fileName}" }.toMutableMap()
                val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
                while (true) {
                    val next = zip.nextEntry ?: break
                    if (next.isDirectory) {
                        require(zip.read() < 0) { "A settings package directory contains data." }
                        continue
                    }
                    val font = requireNotNull(pending.remove(next.name)) { "Unexpected or duplicate settings package entry: ${next.name}" }
                    val source = FontEntryReader(zip, font.byteCount)
                    reader(font, source)
                    while (source.readChunk(buffer) >= 0) Unit
                    require(source.remaining == 0L) { "Font entry size does not match manifest: ${font.displayName}" }
                }
                require(pending.isEmpty()) { "Settings package is missing one or more font files." }
            }
            snapshot
        }
    }

    private fun inspect(header: Header): SettingsBundlePreview {
        require(header.format == formatId) { "Unsupported settings package format." }
        require(header.version in 1..supportedVersion) { "Unsupported settings package version: ${header.version}." }
        require(header.minimumReaderVersion <= supportedVersion) { "Settings package requires reader version ${header.minimumReaderVersion}." }
        require(header.version >= 3 || header.uiPreferences == null) { "Interface preferences require a V3 settings package." }
        header.uiPreferences?.validate()
        require(header.fonts.size <= MAX_FONT_COUNT) { "Settings package has too many fonts." }
        var bytes = 0L
        val names = HashSet<String>()
        for (entry in header.fonts) {
            require(names.add(entry.fileName)) { "Settings package contains duplicate fonts." }
            require(entry.fileName == OverlayFontPolicy.normalizeStoredFileName(entry.fileName)) { "Settings package contains an invalid font name." }
            require(entry.byteCount in 1..OverlayFontPolicy.MAX_FONT_BYTES) { "Settings package contains an invalid font size." }
            bytes += entry.byteCount
        }
        require(bytes <= MAX_TOTAL_FONT_BYTES) { "Settings package fonts are too large." }
        val glossary = portableGlossaryTerms(header.glossaryTerms)
        val values = if (header.version == 1) header.settings else requireNotNull(header.settings["values"] as? JsonObject) {
            "Invalid V2 settings payload."
        }
        val fields = SettingsFieldPolicy.decodePortable(values)
        return SettingsBundlePreview(fields.settings, fields.settings.translationPresets, header.fonts, glossary,
            legacyPresetOnly = false, formatVersion = header.version, skippedSettingFields = fields.skippedFields,
            protectedLocalFieldCount = SettingsFieldPolicy.protectedFieldNames.size, appliedSettingFields = fields.appliedFields,
            uiPreferences = header.uiPreferences)
    }

    // Only the archive reader owns the ZIP. Consumers may close or partially read an individual font.
    private class FontEntryReader(private val zip: InputStream, declared: Long) : InputStream() {
        var remaining = declared
            private set
        override fun read(): Int = zip.read().also { if (it >= 0) consumed(1) }
        override fun read(bytes: ByteArray, offset: Int, length: Int): Int =
            zip.read(bytes, offset, length).also { if (it > 0) consumed(it) }
        private fun consumed(count: Int) {
            remaining -= count
            require(remaining >= 0) { "Font entry exceeds its declared size." }
        }
    }
}
