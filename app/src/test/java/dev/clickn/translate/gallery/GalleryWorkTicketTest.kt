package dev.clickn.translate.gallery

import androidx.work.Data
import org.junit.Assert.*
import org.junit.Test

class GalleryWorkTicketTest {
    @Test fun keepsOrderedItemVersionsAcrossWorkerRestarts() {
        val items = listOf(GalleryRetryItem("b", 71), GalleryRetryItem("a", 14))
        val retry = GalleryRetrySelection(GalleryTaskStatus.PARTIAL, 18, items)
        val ticket = GalleryWorkTicket.read(GalleryWorkTicket("abc", retry).toData())!!
        assertEquals("abc", ticket.taskId)
        assertEquals(retry, ticket.retry)
        assertNull(GalleryWorkTicket.read(GalleryWorkTicket("abc").toData())!!.retry)
    }

    @Test fun refusesOverlappingMissingOrUnownedRetryRowsBeforeResettingAnything() {
        fun data(ids: Array<String>, versions: LongArray, status: String): Data = Data.Builder()
            .putString("task_id", "abc").putStringArray("retry_item_ids", Array(ids.size) { ids[it] })
            .putLongArray("retry_item_versions", versions).putString("retry_task_status", status).build()
        assertNull(GalleryWorkTicket.read(data(arrayOf("first","first"),longArrayOf(1,2),"FAILED")))
        assertNull(GalleryWorkTicket.read(data(arrayOf(" "),longArrayOf(1),"FAILED")))
        assertNull(GalleryWorkTicket.read(data(arrayOf("first"),longArrayOf(),"FAILED")))
        assertNull(GalleryWorkTicket.read(data(arrayOf("first"),longArrayOf(1),"RUNNING")))
    }
}
