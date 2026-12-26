package dev.clickn.translate.ocr

import dev.clickn.translate.data.PaddleModelVersion
import java.io.File
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class PaddleSelectiveRemovalTest {
    @get:Rule val folders = TemporaryFolder()

    @Test fun eachVersionOnlyRemovesItsOwnPackAndCanBeRemovedTwice() {
        for (selected in PaddleModelVersion.entries) {
            val root = folders.newFolder()
            val legacy = listOf("keys.txt", "keys.txt.tmp", PaddleModelInstaller.FILE_DET, PaddleModelInstaller.FILE_REC)
                .map { File(root, it).apply { writeText("mobile") } }
            val cache = File(root, "unrelated").apply { writeText("preserve") }
            val installed = PaddleModelVersion.entries.associateWith {
                File(root, PaddleModelInstaller.modelDirectoryName(it)).apply { mkdir() }
                    .resolve("weights").apply { writeText(it.name) }
            }
            repeat(2) { PaddleModelInstaller.removeInstalledVersion(root, selected) }
            assertFalse(checkNotNull(installed.getValue(selected).parentFile).exists())
            for ((version, file) in installed.filterKeys { it != selected }) assertEquals(version.name, file.readText())
            assertEquals("preserve", cache.readText())
            for (file in legacy) assertEquals(selected != PaddleModelVersion.V5_MOBILE, file.exists())
        }
    }
}
