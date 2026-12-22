package io.github.dundaryusuf566maker.archguard

import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

/** Where a link or a field use was found in the source code. */
data class Location(val service: String, val file: String, val line: Int?) {
    val place: String get() = if (line != null && line > 0) "$file:$line" else file
}

/** One contract change (a JSON report's "findings" entry). */
data class Finding(
    val contract: String,
    val field: String,
    val change: String,
    val rule: String,
    val risk: String,
    val producers: List<Location>,
    val consumers: List<Location>,
    val direct: List<String>,
    /** Every reachable service and its distance (1 = reads the field directly). */
    val degrees: Map<String, Int>,
    /** "string → integer", "maxLength 40 → 20", "possible rename: city → town" (schema_compat). */
    val detail: String = "",
    /** Which side the change breaks: "consumers" (existing readers), "replay" (old events). */
    val breaks: List<String> = emptyList(),
    /** The compatibility mode that judged it (FULL, FORWARD, BACKWARD, NONE). */
    val mode: String = "",
    /** False when the mode lets the change through; it is still reported. */
    val blocking: Boolean = true,
    /** What to do about it (repair.manual). */
    val advice: String = "",
)

/** One line of evidence for a link: who the line belongs to and, for an event topic, how its name was resolved. */
data class Evidence(
    val role: EvidenceRole,
    val location: Location,
    /** literal, constant, configuration, default, spring-property (broker_links), or null. */
    val resolvedBy: String? = null,
)

enum class EvidenceRole { CODE, CONFIG, PUBLISHER, SUBSCRIBER }

/** A link that breaks an architecture rule. */
data class Violation(
    val rule: String,
    val consumer: String,
    val provider: String,
    val kind: String,
    val target: String,
    val path: List<String>,
    val evidence: List<Evidence>,
)

/** A link between two services (compliant or not). */
data class Link(
    val consumer: String,
    val provider: String,
    val kind: String,
    val target: String,
    val rules: List<String>,
    val evidence: List<Evidence>,
)

/** A reference ArchGuard could not resolve: a topic or address variable without a usable value. */
data class Unresolved(
    val service: String,
    val location: Location,
    val kind: String,
    val role: String?,
    val target: String?,
    val reason: String,
)

/** A deployment value that points outside the services: a database, a cache, a third-party daemon. */
data class External(val service: String, val variable: String, val host: String, val code: Location, val config: Location?)

data class Architecture(
    val score: Double?,
    val dependencies: Int,
    val noncompliant: Int,
    val coverage: Double?,
    val unresolvedReferences: Int,
    val unresolvedTopics: Int,
    val unparsedFiles: Int,
    val violations: List<Violation>,
    val links: List<Link> = emptyList(),
    val unresolved: List<Unresolved> = emptyList(),
    val topicsWithoutPublisher: List<String> = emptyList(),
)

data class ServiceScore(val service: String, val score: Int, val degree: Int?, val criticality: String)

data class TeamAlert(val team: String, val risk: String, val priority: Int, val services: List<ServiceScore>)

/** The parts of an ArchGuard JSON report (archguard.py --json-out) that the viewer shows. Read-only. */
data class Report(
    val result: String,
    val decision: String?,
    val policy: String?,
    val findings: List<Finding>,
    val architecture: Architecture?,
    val teams: List<TeamAlert>,
    val repositories: List<String>,
    val external: List<External> = emptyList(),
) {
    val passed: Boolean get() = result.equals("PASSED", ignoreCase = true)

    /** Highest review priority among the teams (P1 is the most urgent), or null. */
    val highestRisk: String? get() = teams.map { it.risk }.filter { it.isNotEmpty() }.minOrNull()

    val affectedServices: List<String>
        get() = findings.flatMap { it.degrees.keys + it.direct }.distinct().sorted()
}

class ReportFormatException(message: String) : Exception(message)

object ReportParser {
    /** Reports bigger than this are refused, so a wrong file cannot exhaust the phone's memory. */
    const val MAX_BYTES = 20 * 1024 * 1024

    fun parse(text: String): Report {
        val root = try {
            JSONObject(text)
        } catch (error: JSONException) {
            throw ReportFormatException("not JSON")
        }
        if (!root.has("result") && !root.has("findings") && !root.has("architecture")) {
            throw ReportFormatException("not an ArchGuard report")
        }
        val after = root.optJSONObject("architecture")?.optJSONObject("after")
        return Report(
            result = root.optString("result", "UNKNOWN"),
            decision = root.optJSONObject("decision")?.optString("id")?.takeIf { it.isNotEmpty() },
            policy = root.optJSONObject("policy")?.optString("id")?.takeIf { it.isNotEmpty() },
            findings = objects(root.optJSONArray("findings")).map(::finding),
            architecture = after?.let(::architecture),
            teams = objects(root.optJSONObject("alerts")?.optJSONArray("teams")).map(::team)
                .sortedWith(compareBy<TeamAlert> { it.risk }.thenByDescending { it.priority }),
            repositories = objects(root.optJSONObject("workspace")?.optJSONArray("repositories"))
                .map { it.optString("name", it.optString("id")) }.filter { it.isNotEmpty() },
            external = objects(root.optJSONObject("configLinks")?.optJSONArray("external")).map {
                External(
                    service = it.optString("service"),
                    variable = it.optString("target"),
                    host = it.optString("host"),
                    code = location(it),
                    config = it.optJSONObject("config")?.let(::location),
                )
            },
        )
    }

    private fun finding(o: JSONObject): Finding {
        val impact = o.optJSONObject("impact")
        val degrees = linkedMapOf<String, Int>()
        impact?.optJSONObject("degree")?.let { d -> d.keys().forEach { degrees[it] = d.optInt(it) } }
        return Finding(
            contract = o.optString("contract"),
            field = o.optString("field"),
            change = o.optString("change"),
            rule = o.optString("rule"),
            risk = o.optString("risk"),
            producers = objects(o.optJSONArray("producers")).map(::location),
            consumers = objects(o.optJSONArray("consumers")).map(::location),
            direct = strings(impact?.optJSONArray("direct")),
            degrees = degrees.toList().sortedWith(compareBy({ it.second }, { it.first })).toMap(),
            detail = o.optString("detail"),
            breaks = strings(o.optJSONArray("breaks")),
            mode = o.optString("mode"),
            blocking = if (o.has("blocking")) o.optBoolean("blocking", true) else true,
            advice = o.optJSONObject("repair")?.optString("manual").orEmpty(),
        )
    }

    private fun architecture(o: JSONObject): Architecture = Architecture(
        score = if (o.has("score") && !o.isNull("score")) o.optDouble("score") else null,
        dependencies = o.optInt("dependencies"),
        noncompliant = o.optInt("noncompliant"),
        coverage = o.optJSONObject("coverage")?.let { if (it.has("ratio")) it.optDouble("ratio") else null },
        unresolvedReferences = o.optJSONArray("unresolvedReferences")?.length() ?: 0,
        unresolvedTopics = o.optJSONArray("unresolvedTopics")?.length() ?: 0,
        unparsedFiles = o.optJSONObject("coverage")?.optInt("unparsedFiles") ?: 0,
        violations = objects(o.optJSONArray("violations")).map { v ->
            Violation(
                rule = v.optString("rule"),
                consumer = v.optString("consumer"),
                provider = v.optString("provider"),
                kind = v.optString("kind"),
                target = v.optString("topic", v.optString("target")),
                path = strings(v.optJSONArray("path")),
                evidence = evidence(v.optJSONArray("evidence")),
            )
        },
        links = objects(o.optJSONArray("edges")).map { e ->
            Link(
                consumer = e.optString("consumer"),
                provider = e.optString("provider"),
                kind = e.optString("kind"),
                target = e.optString("target"),
                rules = strings(e.optJSONArray("rules")),
                evidence = evidence(e.optJSONArray("evidence")),
            )
        }.sortedWith(compareBy({ it.rules.isEmpty() }, { it.consumer }, { it.provider })),
        unresolved = objects(o.optJSONArray("unresolvedReferences")).map {
            Unresolved(
                service = it.optString("service"),
                location = location(it),
                kind = it.optString("kind"),
                role = it.optString("role").takeIf { r -> r.isNotEmpty() && r != "null" },
                target = it.optString("target").takeIf { t -> t.isNotEmpty() },
                reason = it.optString("reason", "unresolved"),
            )
        },
        topicsWithoutPublisher = strings(o.optJSONArray("unresolvedTopics")),
    )

    /** The evidence lines of a link: code and configuration (config_links), or publisher and subscriber (events). */
    private fun evidence(array: JSONArray?): List<Evidence> = objects(array).flatMap { e ->
        val out = mutableListOf<Evidence>()
        e.optJSONObject("caller")?.let { out += Evidence(EvidenceRole.CODE, location(it)) }
        e.optJSONObject("config")?.let { out += Evidence(EvidenceRole.CONFIG, location(it)) }
        e.optJSONObject("publisher")?.let {
            out += Evidence(EvidenceRole.PUBLISHER, location(it), it.optString("resolvedBy").takeIf { r -> r.isNotEmpty() })
        }
        e.optJSONObject("subscriber")?.let {
            out += Evidence(EvidenceRole.SUBSCRIBER, location(it), it.optString("resolvedBy").takeIf { r -> r.isNotEmpty() })
        }
        if (out.isEmpty() && e.has("file")) out += Evidence(EvidenceRole.CODE, location(e))
        out
    }.distinct()

    private fun team(o: JSONObject): TeamAlert = TeamAlert(
        team = o.optString("team"),
        risk = o.optString("risk"),
        priority = o.optInt("priority"),
        services = objects(o.optJSONArray("services")).map {
            ServiceScore(
                service = it.optString("service"),
                score = it.optInt("score"),
                degree = if (it.has("degree")) it.optInt("degree") else null,
                criticality = it.optString("criticality"),
            )
        }.sortedByDescending { it.score },
    )

    private fun location(o: JSONObject) = Location(
        service = o.optString("service"),
        file = o.optString("file"),
        line = if (o.has("line")) o.optInt("line") else null,
    )

    private fun objects(array: JSONArray?): List<JSONObject> =
        if (array == null) emptyList() else (0 until array.length()).mapNotNull { array.optJSONObject(it) }

    private fun strings(array: JSONArray?): List<String> =
        if (array == null) emptyList() else (0 until array.length()).map { array.optString(it) }.filter { it.isNotEmpty() }
}
