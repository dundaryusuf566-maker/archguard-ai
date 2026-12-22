package io.github.dundaryusuf566maker.archguard

import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.isSystemInDarkTheme
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.InputStream
import java.text.DateFormat
import java.util.Date

private enum class Section(val label: Int) {
    OVERVIEW(R.string.section_overview),
    FINDINGS(R.string.section_findings),
    ARCHITECTURE(R.string.section_architecture),
    TEAMS(R.string.section_teams),
    COVERAGE(R.string.section_coverage),
}

/** Bundled reports, first one opened after loading (Tur 7: the English storefront demo leads). */
private val SAMPLES = listOf("samples/storefront.json", "samples/payment-contract.json", "samples/contract-changes.json",
    "samples/architecture-cycle.json", "samples/dynamic-topics.json")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ViewerApp(
    store: ReportStore,
    incoming: MutableState<Uri?>,
    displayName: (Uri) -> String,
    openStream: (Uri) -> InputStream?,
    openAsset: (String) -> InputStream,
) {
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }
    val context = LocalContext.current
    var saved by remember { mutableStateOf(store.list()) }
    var openId by rememberSaveable { mutableStateOf<String?>(null) }
    var report by remember { mutableStateOf<Report?>(null) }
    var deleting by remember { mutableStateOf<SavedReport?>(null) }

    fun show(id: String) {
        scope.launch {
            val loaded = try {
                withContext(Dispatchers.IO) { store.load(id) }
            } catch (error: Exception) {
                null
            }
            if (loaded == null) {
                snackbar.showSnackbar(context.getString(R.string.error_unreadable))
                openId = null
            } else {
                report = loaded
                openId = id
            }
        }
    }

    fun importReport(name: String, open: () -> InputStream?) {
        scope.launch {
            val message = try {
                val added = withContext(Dispatchers.IO) {
                    val stream = open() ?: throw ReportFormatException("no stream")
                    stream.use { store.add(name, it) }
                }
                saved = store.list()
                show(added.id)
                null
            } catch (error: ReportFormatException) {
                if (error.message == "too large") R.string.error_too_large else R.string.error_not_report
            } catch (error: Exception) {
                R.string.error_unreadable
            }
            if (message != null) snackbar.showSnackbar(context.getString(message))
        }
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) importReport(displayName(uri)) { openStream(uri) }
    }

    LaunchedEffect(incoming.value) {
        val uri = incoming.value
        if (uri != null) {
            incoming.value = null
            importReport(displayName(uri)) { openStream(uri) }
        }
    }
    LaunchedEffect(openId) {
        val id = openId
        if (id != null && report == null) show(id)
    }

    val current = report
    val currentId = openId
    val entry = saved.firstOrNull { it.id == currentId }
    if (currentId != null && current != null && entry != null) {
        BackHandler { openId = null; report = null }
        ReportScreen(entry, current, snackbar, onBack = { openId = null; report = null })
    } else {
        HomeScreen(
            reports = saved,
            snackbar = snackbar,
            onOpen = { picker.launch(arrayOf("application/json", "text/plain", "application/octet-stream")) },
            onSamples = {
                // One after another, the first sample last so it is the newest in the list, then open it.
                scope.launch {
                    val added = withContext(Dispatchers.IO) {
                        val now = System.currentTimeMillis()
                        SAMPLES.reversed().mapIndexedNotNull { index, name ->
                            try {
                                openAsset(name).use { store.add(name.substringAfter('/'), it, now + index) }
                            } catch (error: Exception) {
                                null
                            }
                        }
                    }
                    saved = store.list()
                    val first = added.lastOrNull()
                    if (first == null) snackbar.showSnackbar(context.getString(R.string.error_unreadable)) else show(first.id)
                }
            },
            onSelect = { show(it.id) },
            onDelete = { deleting = it },
        )
    }

    deleting?.let { target ->
        AlertDialog(
            onDismissRequest = { deleting = null },
            title = { Text(stringResource(R.string.delete_title)) },
            text = { Text(stringResource(R.string.delete_text, target.name)) },
            confirmButton = {
                TextButton(onClick = {
                    store.delete(target.id)
                    saved = store.list()
                    deleting = null
                }) { Text(stringResource(R.string.delete_confirm)) }
            },
            dismissButton = { TextButton(onClick = { deleting = null }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun HomeScreen(
    reports: List<SavedReport>,
    snackbar: SnackbarHostState,
    onOpen: () -> Unit,
    onSamples: () -> Unit,
    onSelect: (SavedReport) -> Unit,
    onDelete: (SavedReport) -> Unit,
) {
    Scaffold(
        topBar = {
            TopAppBar(title = {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        painterResource(R.drawable.ic_shield),
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(28.dp),
                    )
                    Spacer(Modifier.width(10.dp))
                    Text(stringResource(R.string.app_name), fontWeight = FontWeight.SemiBold)
                }
            })
        },
        snackbarHost = { SnackbarHost(snackbar) },
    ) { padding ->
        LazyColumn(
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.padding(padding).fillMaxSize(),
        ) {
            item {
                Card(
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
                    shape = RoundedCornerShape(20.dp),
                ) {
                    Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(
                            stringResource(R.string.home_title),
                            style = MaterialTheme.typography.headlineSmall,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.semantics { heading() },
                        )
                        Text(stringResource(R.string.home_text), style = MaterialTheme.typography.bodyMedium)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = onOpen) {
                                Icon(painterResource(R.drawable.ic_open), contentDescription = null)
                                Spacer(Modifier.width(8.dp))
                                Text(stringResource(R.string.open_report))
                            }
                            OutlinedButton(onClick = onSamples) { Text(stringResource(R.string.open_samples)) }
                        }
                    }
                }
            }
            item {
                Text(
                    stringResource(R.string.saved_reports),
                    style = MaterialTheme.typography.titleMedium,
                    modifier = Modifier.padding(top = 8.dp).semantics { heading() },
                )
            }
            if (reports.isEmpty()) {
                item {
                    Text(
                        stringResource(R.string.no_reports),
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            items(reports, key = { it.id }) { entry ->
                SavedReportCard(entry, onSelect = { onSelect(entry) }, onDelete = { onDelete(entry) })
            }
            item {
                Text(
                    stringResource(R.string.privacy_note),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 12.dp),
                )
            }
        }
    }
}

@Composable
private fun SavedReportCard(entry: SavedReport, onSelect: () -> Unit, onDelete: () -> Unit) {
    val resources = LocalContext.current.resources
    Card(onClick = onSelect, shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.padding(start = 16.dp, top = 12.dp, bottom = 12.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(entry.name, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    ResultBadge(entry.result)
                    Text(
                        resources.getQuantityString(R.plurals.findings, entry.findings, entry.findings) + " · " +
                            resources.getQuantityString(R.plurals.violations, entry.violations, entry.violations),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Text(
                    DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(Date(entry.addedAt)),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            IconButton(onClick = onDelete) {
                Icon(painterResource(R.drawable.ic_delete), contentDescription = stringResource(R.string.delete_label, entry.name))
            }
        }
    }
}

@Composable
private fun ResultBadge(result: String) {
    val passed = result.equals("PASSED", ignoreCase = true)
    val text = stringResource(if (passed) R.string.result_passed else if (result.equals("FAILED", true)) R.string.result_failed else R.string.result_unknown)
    Surface(
        color = if (passed) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.errorContainer,
        contentColor = if (passed) MaterialTheme.colorScheme.onSecondary else MaterialTheme.colorScheme.onErrorContainer,
        shape = RoundedCornerShape(50),
    ) {
        Text(text, style = MaterialTheme.typography.labelMedium, modifier = Modifier.padding(horizontal = 10.dp, vertical = 3.dp))
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ReportScreen(entry: SavedReport, report: Report, snackbar: SnackbarHostState, onBack: () -> Unit) {
    var section by rememberSaveable { mutableStateOf(Section.OVERVIEW) }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(entry.name, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(painterResource(R.drawable.ic_back), contentDescription = stringResource(R.string.back))
                    }
                },
            )
        },
        snackbarHost = { SnackbarHost(snackbar) },
    ) { padding ->
        LazyColumn(
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.padding(padding).fillMaxSize(),
        ) {
            item { Hero(report) }
            item {
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(Section.entries.toList()) { s ->
                        FilterChip(selected = section == s, onClick = { section = s }, label = { Text(stringResource(s.label)) })
                    }
                }
            }
            when (section) {
                Section.OVERVIEW -> item { Overview(report) }
                Section.FINDINGS ->
                    if (report.findings.isEmpty()) item { Empty(R.string.no_findings) }
                    else items(report.findings) { FindingCard(it) }
                Section.ARCHITECTURE -> {
                    val architecture = report.architecture
                    if (architecture == null) item { Empty(R.string.no_architecture) }
                    else {
                        item { ArchitectureSummary(architecture) }
                        items(architecture.violations) { ViolationCard(it) }
                        if (architecture.links.isNotEmpty()) {
                            item { Heading(stringResource(R.string.links_title, architecture.links.size)) }
                            items(architecture.links) { LinkCard(it) }
                        }
                    }
                }
                Section.COVERAGE -> {
                    val architecture = report.architecture
                    if (architecture == null) item { Empty(R.string.no_architecture) }
                    else {
                        item { CoverageSummary(architecture, report.external.size) }
                        if (architecture.unresolved.isNotEmpty()) {
                            item { Heading(stringResource(R.string.unresolved_title)) }
                            items(architecture.unresolved) { UnresolvedCard(it) }
                        }
                        if (architecture.topicsWithoutPublisher.isNotEmpty()) {
                            item { Heading(stringResource(R.string.topics_title)) }
                            item { TopicList(architecture.topicsWithoutPublisher) }
                        }
                        if (report.external.isNotEmpty()) {
                            item { Heading(stringResource(R.string.external_title)) }
                            items(report.external) { ExternalCard(it) }
                        }
                    }
                }
                Section.TEAMS ->
                    if (report.teams.isEmpty()) item { Empty(R.string.no_teams) }
                    else items(report.teams) { TeamCard(it) }
            }
        }
    }
}

@Composable
private fun Hero(report: Report) {
    val resources = LocalContext.current.resources
    val failed = !report.passed
    Card(
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(
            containerColor = if (failed) MaterialTheme.colorScheme.errorContainer else MaterialTheme.colorScheme.primaryContainer,
        ),
    ) {
        Column(Modifier.padding(20.dp).fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            ResultBadge(report.result)
            val headline = when {
                report.findings.isNotEmpty() ->
                    resources.getQuantityString(R.plurals.headline_findings, report.findings.size, report.findings.size)
                (report.architecture?.violations?.size ?: 0) > 0 -> {
                    val n = report.architecture!!.violations.size
                    resources.getQuantityString(R.plurals.headline_violations, n, n)
                }
                else -> stringResource(R.string.headline_clean)
            }
            Text(headline, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold,
                modifier = Modifier.semantics { heading() })
            report.highestRisk?.let {
                Text(stringResource(R.string.highest_risk, it), style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}

@Composable
private fun Overview(report: Report) {
    val architecture = report.architecture
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Metric(stringResource(R.string.metric_findings), report.findings.size.toString(), Modifier.weight(1f))
            Metric(
                stringResource(R.string.metric_score),
                architecture?.score?.let { "%.0f".format(it) } ?: "—",
                Modifier.weight(1f),
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Metric(stringResource(R.string.metric_affected), report.affectedServices.size.toString(), Modifier.weight(1f))
            Metric(stringResource(R.string.metric_violations), (architecture?.violations?.size ?: 0).toString(), Modifier.weight(1f))
        }
        if (architecture != null && (architecture.unresolvedReferences + architecture.unresolvedTopics + architecture.unparsedFiles) > 0) {
            WarningCard(
                stringResource(
                    R.string.coverage_warning,
                    architecture.unresolvedReferences,
                    architecture.unresolvedTopics,
                    architecture.unparsedFiles,
                ),
            )
        }
        DetailCard(
            listOfNotNull(
                report.decision?.let { stringResource(R.string.detail_decision) to it },
                report.policy?.let { stringResource(R.string.detail_policy) to it },
                if (report.affectedServices.isNotEmpty())
                    stringResource(R.string.detail_affected) to report.affectedServices.joinToString(", ") else null,
                if (report.repositories.isNotEmpty())
                    stringResource(R.string.detail_repositories) to report.repositories.joinToString(", ") else null,
            ),
        )
    }
}

@Composable
private fun Metric(label: String, value: String, modifier: Modifier = Modifier) {
    Card(shape = RoundedCornerShape(16.dp), modifier = modifier.clearAndSetSemantics { contentDescription = "$label: $value" }) {
        Column(Modifier.padding(16.dp)) {
            Text(label, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(value, style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.SemiBold)
        }
    }
}

@Composable
private fun WarningCard(text: String) {
    val color = if (isSystemInDarkTheme()) WarningDark else WarningLight
    Card(shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.Top) {
            Box(Modifier.size(width = 4.dp, height = 40.dp)) { Surface(color = color, modifier = Modifier.fillMaxSize()) {} }
            Spacer(Modifier.width(12.dp))
            Text(text, style = MaterialTheme.typography.bodyMedium)
        }
    }
}

@Composable
private fun DetailCard(rows: List<Pair<String, String>>) {
    if (rows.isEmpty()) return
    Card(shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            rows.forEachIndexed { i, (label, value) ->
                if (i > 0) HorizontalDivider(color = MaterialTheme.colorScheme.outline)
                Text(label, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(value, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}

@Composable
private fun FindingCard(finding: Finding) {
    Card(shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(
                stringResource(R.string.finding_title, finding.field, changeLabel(finding.change)),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.semantics { heading() },
            )
            Code(finding.contract)
            if (finding.detail.isNotEmpty()) Code(finding.detail)
            finding.breaks.forEach { side ->
                Text(
                    stringResource(if (side == "replay") R.string.breaks_replay else R.string.breaks_consumers),
                    style = MaterialTheme.typography.labelLarge,
                    color = if (finding.blocking) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            if (!finding.blocking) {
                Text(stringResource(R.string.finding_not_blocking, finding.mode), style = MaterialTheme.typography.bodyMedium)
            }
            if (finding.rule.isNotEmpty()) Text(stringResource(R.string.finding_rule, finding.rule), style = MaterialTheme.typography.bodyMedium)
            if (finding.advice.isNotEmpty()) Text(stringResource(R.string.finding_advice, finding.advice), style = MaterialTheme.typography.bodyMedium)
            if (finding.direct.isNotEmpty()) {
                Text(stringResource(R.string.finding_direct, finding.direct.joinToString(", ")), style = MaterialTheme.typography.bodyMedium)
            }
            if (finding.degrees.isNotEmpty()) {
                Text(stringResource(R.string.finding_path), style = MaterialTheme.typography.labelLarge)
                finding.degrees.forEach { (service, degree) ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(stringResource(R.string.degree, degree), style = MaterialTheme.typography.labelMedium,
                            color = if (degree == 1) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.widthIn(min = 72.dp).padding(end = 8.dp))
                        Text(service, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
            val evidence = finding.consumers + finding.producers
            if (evidence.isNotEmpty()) {
                Text(stringResource(R.string.evidence), style = MaterialTheme.typography.labelLarge)
                evidence.forEach { Code("${it.service} · ${it.place}") }
            }
        }
    }
}

@Composable
private fun ArchitectureSummary(architecture: Architecture) {
    Card(shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.metric_score), style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            val score = architecture.score
            Text(score?.let { "%.0f / 100".format(it) } ?: "—", style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.SemiBold)
            if (score != null) {
                LinearProgressIndicator(
                    progress = { (score / 100.0).toFloat().coerceIn(0f, 1f) },
                    modifier = Modifier.fillMaxWidth().height(8.dp),
                )
            }
            Text(
                stringResource(R.string.architecture_counts, architecture.dependencies, architecture.noncompliant),
                style = MaterialTheme.typography.bodyMedium,
            )
            architecture.coverage?.let {
                Text(stringResource(R.string.coverage, "%.0f".format(it)), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun ViolationCard(violation: Violation) {
    Card(shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(ruleLabel(violation.rule), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.error)
            Text(
                (violation.path.ifEmpty { listOf(violation.consumer, violation.provider) }).joinToString(" → "),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            if (violation.kind.isNotEmpty() || violation.target.isNotEmpty()) {
                Code(listOf(violation.kind, topicLabel(violation.target)).filter { it.isNotEmpty() }.joinToString(" · "))
            }
            EvidenceList(violation.evidence)
        }
    }
}

@Composable
private fun TeamCard(team: TeamAlert) {
    val warning = if (isSystemInDarkTheme()) WarningDark else WarningLight
    val color = when (team.risk) {
        "P1" -> MaterialTheme.colorScheme.error
        "P2" -> warning
        else -> MaterialTheme.colorScheme.primary
    }
    Card(shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(team.team, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f))
                Text("${team.risk} · ${team.priority} / 100", style = MaterialTheme.typography.labelLarge, color = color)
            }
            LinearProgressIndicator(
                progress = { (team.priority / 100f).coerceIn(0f, 1f) },
                color = color,
                modifier = Modifier.fillMaxWidth().height(6.dp),
            )
            team.services.forEach { s ->
                Text(
                    stringResource(R.string.team_service, s.service, s.score, criticalityLabel(s.criticality)),
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
    }
}

@Composable
private fun Code(text: String) {
    Surface(color = MaterialTheme.colorScheme.surfaceVariant, shape = RoundedCornerShape(8.dp)) {
        Text(text, style = MaterialTheme.typography.bodySmall, fontFamily = FontFamily.Monospace,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp))
    }
}

@Composable
private fun Empty(text: Int) {
    Text(stringResource(text), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(8.dp))
}

@Composable
private fun Heading(text: String) {
    Text(text, style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(top = 8.dp).semantics { heading() })
}

/** Evidence lines: the code line, the configuration line that made the link, or publisher and subscriber of an event. */
@Composable
private fun EvidenceList(evidence: List<Evidence>) {
    evidence.take(6).forEach { line ->
        Row(verticalAlignment = Alignment.Top, modifier = Modifier.fillMaxWidth()) {
            Text(
                stringResource(
                    when (line.role) {
                        EvidenceRole.CODE -> R.string.evidence_code
                        EvidenceRole.CONFIG -> R.string.evidence_config
                        EvidenceRole.PUBLISHER -> R.string.evidence_publisher
                        EvidenceRole.SUBSCRIBER -> R.string.evidence_subscriber
                    },
                ),
                style = MaterialTheme.typography.labelMedium,
                color = if (line.role == EvidenceRole.CONFIG) MaterialTheme.colorScheme.secondary
                else MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.width(96.dp),
            )
            Column(Modifier.weight(1f)) {
                Text(line.location.place, style = MaterialTheme.typography.bodySmall, fontFamily = FontFamily.Monospace)
                line.resolvedBy?.let {
                    Text(stringResource(R.string.resolved_by, resolvedLabel(it)), style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
    if (evidence.size > 6) {
        Text(stringResource(R.string.more_evidence, evidence.size - 6), style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun LinkCard(link: Link) {
    Card(shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("${link.consumer} → ${link.provider}", style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                Text(
                    if (link.rules.isEmpty()) stringResource(R.string.link_ok)
                    else link.rules.map { ruleLabel(it) }.joinToString(", "),
                    style = MaterialTheme.typography.labelMedium,
                    color = if (link.rules.isEmpty()) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.error,
                )
            }
            Code(listOf(link.kind, topicLabel(link.target)).filter { it.isNotEmpty() }.joinToString(" · "))
            EvidenceList(link.evidence)
        }
    }
}

@Composable
private fun CoverageSummary(architecture: Architecture, external: Int) = Column {
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Metric(stringResource(R.string.metric_unresolved), architecture.unresolved.size.toString(), Modifier.weight(1f))
        Metric(stringResource(R.string.metric_topics), architecture.topicsWithoutPublisher.size.toString(), Modifier.weight(1f))
        Metric(stringResource(R.string.metric_external), external.toString(), Modifier.weight(1f))
    }
    if (architecture.unresolved.isEmpty() && architecture.topicsWithoutPublisher.isEmpty()) {
        Text(stringResource(R.string.coverage_complete), style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier.padding(top = 12.dp))
    } else {
        Text(stringResource(R.string.coverage_explain), style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 12.dp))
    }
}

@Composable
private fun UnresolvedCard(item: Unresolved) {
    Card(shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(reasonLabel(item.reason), style = MaterialTheme.typography.labelLarge,
                color = if (isSystemInDarkTheme()) WarningDark else WarningLight)
            Text(
                stringResource(R.string.unresolved_line, item.service, kindLabel(item.kind, item.role)),
                style = MaterialTheme.typography.bodyMedium,
            )
            item.target?.let { Code(it) }
            Text(item.location.place, style = MaterialTheme.typography.bodySmall, fontFamily = FontFamily.Monospace)
        }
    }
}

@Composable
private fun TopicList(topics: List<String>) {
    Card(shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(stringResource(R.string.topics_explain), style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            topics.forEach { Code(topicLabel(it)) }
        }
    }
}

@Composable
private fun ExternalCard(item: External) {
    Card(shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("${item.service} → ${item.host}", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            if (item.variable.isNotEmpty()) Code(item.variable)
            EvidenceList(listOfNotNull(Evidence(EvidenceRole.CODE, item.code), item.config?.let { Evidence(EvidenceRole.CONFIG, it) }))
        }
    }
}

/** Broker identities as text a person reads: rabbitmq:["exchange","key"], sqs:orders, nats:a.b; Kafka topics
 * and other targets unchanged. */
@Composable
private fun topicLabel(target: String): String {
    val broker = BROKERS.firstOrNull { target.startsWith(it.first) }
    if (broker != null) return stringResource(broker.second, target.removePrefix(broker.first))
    if (!target.startsWith("rabbitmq:")) return target
    val parts = Regex("\"((?:[^\"\\\\]|\\\\.)*)\"").findAll(target.removePrefix("rabbitmq:")).map { it.groupValues[1] }.toList()
    if (parts.size != 2) return target
    return if (parts[0].isEmpty()) stringResource(R.string.rabbit_queue, parts[1])
    else stringResource(R.string.rabbit_exchange, parts[0], parts[1])
}

private val BROKERS = listOf(
    "sqs:" to R.string.broker_sqs, "sns:" to R.string.broker_sns, "kinesis:" to R.string.broker_kinesis,
    "pubsub-subscription:" to R.string.broker_pubsub_subscription, "pubsub:" to R.string.broker_pubsub,
    "nats:" to R.string.broker_nats, "eventhubs:" to R.string.broker_eventhubs, "servicebus:" to R.string.broker_servicebus,
)

@Composable
private fun resolvedLabel(how: String): String = when (how) {
    "literal" -> stringResource(R.string.resolved_literal)
    "constant" -> stringResource(R.string.resolved_constant)
    "configuration" -> stringResource(R.string.resolved_configuration)
    "default" -> stringResource(R.string.resolved_default)
    "spring-property" -> stringResource(R.string.resolved_spring)
    else -> how
}

@Composable
private fun reasonLabel(reason: String): String = when (reason) {
    "dynamic-topic" -> stringResource(R.string.reason_dynamic)
    "config-value-missing" -> stringResource(R.string.reason_missing)
    "config-value-unreadable" -> stringResource(R.string.reason_unreadable)
    "ambiguous-constant" -> stringResource(R.string.reason_ambiguous)
    else -> stringResource(R.string.reason_other, reason)
}

@Composable
private fun kindLabel(kind: String, role: String?): String = when {
    kind == "event" && role == "publish" -> stringResource(R.string.kind_publish)
    kind == "event" -> stringResource(R.string.kind_subscribe)
    kind == "config" -> stringResource(R.string.kind_config)
    else -> kind
}

@Composable
private fun changeLabel(change: String): String = when (change) {
    "removed", "deleted", "remove" -> stringResource(R.string.change_removed)
    "optional" -> stringResource(R.string.change_optional)
    "type-change" -> stringResource(R.string.change_type)
    "rename" -> stringResource(R.string.change_rename)
    "now-required" -> stringResource(R.string.change_now_required)
    "optional-add" -> stringResource(R.string.change_optional_add)
    "type-changed" -> stringResource(R.string.change_type)
    "type-narrowed" -> stringResource(R.string.change_type_narrowed)
    "type-widened" -> stringResource(R.string.change_type_widened)
    "required-added" -> stringResource(R.string.change_now_required)
    "nullable-added" -> stringResource(R.string.change_nullable_added)
    "nullable-removed" -> stringResource(R.string.change_nullable_removed)
    "enum-narrowed" -> stringResource(R.string.change_enum_narrowed)
    "enum-widened" -> stringResource(R.string.change_enum_widened)
    "constraint-tightened" -> stringResource(R.string.change_constraint_tightened)
    "constraint-loosened" -> stringResource(R.string.change_constraint_loosened)
    "property-removed", "field-removed" -> stringResource(R.string.change_removed)
    "property-added" -> stringResource(R.string.change_property_added)
    "closed" -> stringResource(R.string.change_closed)
    "opened" -> stringResource(R.string.change_opened)
    "field-number-changed" -> stringResource(R.string.change_number_changed)
    "number-reused" -> stringResource(R.string.change_number_reused)
    "field-renamed" -> stringResource(R.string.change_rename)
    "unverified" -> stringResource(R.string.change_unverified)
    "variant-added" -> stringResource(R.string.change_variant_added)
    "variant-removed" -> stringResource(R.string.change_variant_removed)
    else -> change
}

@Composable
private fun ruleLabel(rule: String): String = when (rule) {
    "layer" -> stringResource(R.string.rule_layer)
    "cycle" -> stringResource(R.string.rule_cycle)
    "forbidden" -> stringResource(R.string.rule_forbidden)
    "unmapped" -> stringResource(R.string.rule_unmapped)
    else -> rule
}

@Composable
private fun criticalityLabel(value: String): String = when (value) {
    "critical" -> stringResource(R.string.criticality_critical)
    "important" -> stringResource(R.string.criticality_important)
    "standard" -> stringResource(R.string.criticality_standard)
    else -> value.ifEmpty { "—" }
}
