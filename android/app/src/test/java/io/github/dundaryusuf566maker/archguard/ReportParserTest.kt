package io.github.dundaryusuf566maker.archguard

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File

/** The bundled samples are real archguard.py reports (python tools/project.py demo, ARCHGUARD_LANG=en). */
class ReportParserTest {
    private fun sample(name: String) = ReportParser.parse(File("src/main/assets/samples/$name").readText())

    @Test
    fun contractSample() {
        val report = sample("payment-contract.json")
        assertEquals("FAILED", report.result)
        assertFalse(report.passed)
        assertEquals("ADR-017", report.decision)
        assertEquals(1, report.findings.size)
        val finding = report.findings[0]
        assertEquals("currency", finding.field)
        assertEquals("removed", finding.change)
        assertEquals(listOf("billing"), finding.direct)
        // Nearest first, then by name.
        assertEquals(listOf("billing", "invoice", "reporting", "ledger", "notifications"), finding.degrees.keys.toList())
        assertEquals(4, finding.degrees["notifications"])
        assertEquals("examples/consumers/billing/invoice-handler.ts:4", finding.consumers[0].place)
        assertEquals(100.0, report.architecture!!.score!!, 0.0)
        assertEquals("P1", report.highestRisk)
        assertEquals(listOf("P1", "P2", "P3", "P3"), report.teams.map { it.risk })
        assertEquals(5, report.affectedServices.size)
    }

    @Test
    fun architectureSample() {
        val report = sample("architecture-cycle.json")
        val architecture = report.architecture!!
        assertEquals(40.0, architecture.score!!, 0.0)
        assertEquals(4, architecture.violations.size)
        val cycle = architecture.violations.first { it.rule == "cycle" }
        assertTrue(cycle.path.size >= 2)
        assertEquals("examples/multilang/ts/billing/index.ts:10", architecture.violations[0].evidence[0].place)
        assertTrue(report.findings.isEmpty())
    }

    @Test
    fun minimalAndMissingParts() {
        val report = ReportParser.parse("""{"result": "PASSED"}""")
        assertTrue(report.passed)
        assertNull(report.architecture)
        assertNull(report.highestRisk)
        assertTrue(report.teams.isEmpty())
    }

    @Test
    fun refusesOtherFiles() {
        for (text in listOf("not json", "[]", """{"name": "package.json"}""")) {
            try {
                ReportParser.parse(text)
                fail("accepted: $text")
            } catch (expected: ReportFormatException) {
            }
        }
    }
}
