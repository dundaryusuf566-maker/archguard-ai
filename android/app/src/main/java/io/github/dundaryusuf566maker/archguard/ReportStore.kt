package io.github.dundaryusuf566maker.archguard

import org.json.JSONObject
import java.io.File
import java.io.InputStream
import java.security.MessageDigest

/** A report kept on the phone: its name, when it was opened and a short summary for the list. */
data class SavedReport(
    val id: String,
    val name: String,
    val addedAt: Long,
    val result: String,
    val findings: Int,
    val violations: Int,
)

/**
 * Copies of opened reports in the app's private storage (no other app can read them, and the
 * manifest keeps them out of cloud backups). Nothing is ever sent anywhere: the app has no
 * network permission.
 */
class ReportStore(private val folder: File) {
    init {
        folder.mkdirs()
    }

    fun list(): List<SavedReport> = folder.listFiles { f -> f.name.endsWith(META) }.orEmpty()
        .mapNotNull { meta ->
            try {
                val o = JSONObject(meta.readText())
                SavedReport(
                    id = meta.name.removeSuffix(META),
                    name = o.optString("name"),
                    addedAt = o.optLong("addedAt"),
                    result = o.optString("result"),
                    findings = o.optInt("findings"),
                    violations = o.optInt("violations"),
                )
            } catch (error: Exception) {
                null
            }
        }
        .sortedByDescending { it.addedAt }

    /** Reads at most [ReportParser.MAX_BYTES], checks that it is an ArchGuard report and keeps a copy. */
    fun add(name: String, input: InputStream, now: Long = System.currentTimeMillis()): SavedReport {
        val bytes = readLimited(input)
        val text = bytes.toString(Charsets.UTF_8)
        val report = ReportParser.parse(text)
        val id = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }.take(24)
        File(folder, id + DATA).writeBytes(bytes)
        val saved = SavedReport(
            id = id,
            name = name.ifBlank { "report.json" },
            addedAt = now,
            result = report.result,
            findings = report.findings.size,
            violations = report.architecture?.violations?.size ?: 0,
        )
        File(folder, id + META).writeText(
            JSONObject()
                .put("name", saved.name)
                .put("addedAt", saved.addedAt)
                .put("result", saved.result)
                .put("findings", saved.findings)
                .put("violations", saved.violations)
                .toString(),
        )
        return saved
    }

    fun load(id: String): Report = ReportParser.parse(File(folder, safe(id) + DATA).readText())

    fun delete(id: String) {
        File(folder, safe(id) + DATA).delete()
        File(folder, safe(id) + META).delete()
    }

    private fun safe(id: String): String {
        require(id.matches(Regex("[0-9a-f]{24}"))) { "bad report id" }
        return id
    }

    private fun readLimited(input: InputStream): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buffer = ByteArray(64 * 1024)
        while (true) {
            val n = input.read(buffer)
            if (n < 0) break
            if (out.size() + n > ReportParser.MAX_BYTES) throw ReportFormatException("too large")
            out.write(buffer, 0, n)
        }
        return out.toByteArray()
    }

    private companion object {
        const val DATA = ".json"
        const val META = ".meta"
    }
}
