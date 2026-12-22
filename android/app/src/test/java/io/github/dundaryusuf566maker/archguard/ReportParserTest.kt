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
        assertEquals("examples/multilang/ts/billing/index.ts:10", architecture.violations[0].evidence[0].location.place)
        assertTrue(report.findings.isEmpty())
    }

    @Test
    fun dynamicTopicsSample() {
        val report = sample("dynamic-topics.json")
        val architecture = report.architecture!!
        // A layer violation made by configuration: the code line and the Compose line that sets LEDGER_URL.
        val violation = architecture.violations.single()
        assertEquals("billing" to "ledger", violation.consumer to violation.provider)
        assertEquals(listOf(EvidenceRole.CODE, EvidenceRole.CONFIG), violation.evidence.map { it.role })
        assertEquals("deploy/compose.yaml:6", violation.evidence[1].location.place)
        // Kafka through a constant and an environment variable; RabbitMQ through exchange and routing key.
        val kafka = architecture.links.single { it.kind == "event" && it.target == "orders" }
        assertEquals(listOf("constant", "configuration"), kafka.evidence.map { it.resolvedBy })
        assertTrue(architecture.links.any { it.target == "rabbitmq:[\"shop\",\"paid\"]" })
        // What could not be resolved, with the reason and the expression; a cache outside the services.
        assertEquals(listOf("config-value-missing", "dynamic-topic"), architecture.unresolved.map { it.reason })
        assertEquals("topic_for(order)", architecture.unresolved[1].target)
        assertEquals(listOf("rabbitmq:[\"\",\"dispatch\"]"), architecture.topicsWithoutPublisher)
        assertEquals("cache", report.external.single().host)
        assertEquals("deploy/compose.yaml:7", report.external.single().config!!.place)
    }

    @Test
    fun contractChangesSample() {
        val report = sample("contract-changes.json")
        assertEquals(listOf("enum-narrowed", "type-changed", "required-added"), report.findings.map { it.change })
        val currency = report.findings.first()
        assertEquals(listOf("replay"), currency.breaks)
        assertEquals("FULL", currency.mode)
        assertTrue(currency.blocking)
        assertTrue(currency.advice.isNotEmpty())
        assertEquals(listOf("billing"), currency.consumers.map { it.service })
        val id = report.findings[1]
        assertEquals("string \u2192 integer", id.detail)
        assertEquals(listOf("consumers", "replay"), id.breaks)
    }

    @Test
    fun storefrontSample() {
        // Tur 7: the English storefront demo (archguard scan --base main), four languages on one Kafka topic.
        val report = sample("storefront.json")
        assertFalse(report.passed)
        assertEquals(listOf("enum-narrowed", "optional", "type-changed"), report.findings.map { it.change })
        val amount = report.findings.single { it.field == "totalAmount" }
        assertEquals("number \u2192 string", amount.detail)
        assertEquals(listOf("billing", "loyalty"), amount.consumers.map { it.service })
        assertEquals("services/loyalty/src/main/kotlin/storefront/loyalty/LoyaltyListener.kt:11", amount.consumers[1].place)
        val postal = report.findings.single { it.change == "optional" }
        assertEquals("shippingAddress.postalCode", postal.field)
        assertEquals(listOf("Finance", "Fulfillment", "Growth"), report.teams.map { it.team })
    }

    @Test
    fun olderReportsDefaultToBlocking() {
        val report = ReportParser.parse("""{"result": "FAILED", "findings": [{"contract": "c", "field": "f", "change": "removed"}]}""")
        val finding = report.findings.single()
        assertTrue(finding.blocking)
        assertTrue(finding.breaks.isEmpty())
        assertEquals("", finding.detail)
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
