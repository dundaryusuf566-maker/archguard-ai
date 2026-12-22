package io.github.dundaryusuf566maker.archguard

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.ByteArrayInputStream
import java.io.File

class ReportStoreTest {
    @get:Rule
    val temp = TemporaryFolder()

    @Test
    fun keepsListsAndRemovesCopies() {
        val store = ReportStore(temp.newFolder("reports"))
        val bytes = File("src/main/assets/samples/architecture-cycle.json").readBytes()
        val first = store.add("mixed.json", ByteArrayInputStream(bytes), now = 1)
        val second = store.add("ok.json", ByteArrayInputStream("""{"result":"PASSED"}""".toByteArray()), now = 2)
        assertEquals(listOf("ok.json", "mixed.json"), store.list().map { it.name })
        assertEquals(4, first.violations)
        assertEquals(40.0, store.load(first.id).architecture!!.score!!, 0.0)
        // The same file opened twice is kept once.
        store.add("mixed again.json", ByteArrayInputStream(bytes), now = 3)
        assertEquals(2, store.list().size)
        store.delete(second.id)
        assertEquals(listOf(first.id), store.list().map { it.id })
    }

    @Test
    fun refusesWrongFilesAndIds() {
        val store = ReportStore(temp.newFolder("reports"))
        try {
            store.add("x.json", ByteArrayInputStream("""{"name":"x"}""".toByteArray()))
            fail("accepted a file that is not a report")
        } catch (expected: ReportFormatException) {
        }
        val big = ByteArray(ReportParser.MAX_BYTES + 1) { ' '.code.toByte() }
        try {
            store.add("big.json", ByteArrayInputStream(big))
            fail("accepted a file over the limit")
        } catch (expected: ReportFormatException) {
            assertEquals("too large", expected.message)
        }
        try {
            store.load("../../secret")
            fail("accepted a path as an id")
        } catch (expected: IllegalArgumentException) {
        }
        assertTrue(store.list().isEmpty())
    }
}
