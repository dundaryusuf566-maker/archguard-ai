"""Developer review packet for one ArchGuard report (stage 11.7).

From a report written with ``--json-out`` this builds:

* a short summary that separates new violations from existing debt, names the
  affected services, the highest risk and a recommended review order, and keeps
  missing-data warnings visible (11.7.1)
* evidence for every finding: repository, pinned commit, relative path, line and
  rule version; source text is shown only when it is readable inside the
  repository, and a line that no longer exists is marked as belonging to an
  older revision (11.7.2)
* reviewer feedback (false alarm, expected exception, real issue) with a reason
  and a review date. Feedback never changes a rule; it is summarised for the rule
  owner instead (11.7.4)
* an accessible offline HTML page and a short Markdown summary (11.7.5)

    python review.py lab-local/payment.json --repo . --catalog examples/services.json --html-out lab-local/Review.html
    python review.py feedback add --store lab-local/feedback.jsonl --finding A-1234567890 --verdict false-alarm \\
        --reason "..." --reviewer ayse --review-by 2027-03-01
    python review.py feedback bind --store lab-local/feedback.jsonl CUSTOMER ORG   (then ARCHGUARD_SESSION, no --reviewer)
"""
from i18n import language, tr
import argparse
import hashlib
import html
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import identity

VERDICTS = {"false-alarm": tr('Yanlış alarm'), "expected-exception": tr('Beklenen istisna'), "true-issue": tr('Gerçek hata')}
STATUS = {"new": ("▲", tr('YENİ')), "existing": ("●", tr('MEVCUT BORÇ')), "unknown": ("◆", tr("TEMEL YOK"))}
SEVERITY = {"critical": 4, "error": 3, "high": 3, "warning": 2, "info": 1}
RISK = {"P1": 3, "P2": 2, "P3": 1}
MAX_REVIEW_DAYS = 180
EXCERPT = 200
today = date.today  # replaced in tests


def short_hash(*parts):
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:10]


# --------------------------------------------------------------------------- evidence

class Source:
    """Read files at a pinned commit; never outside the repository."""

    def __init__(self, repo=None, commit=None, excerpts=True):
        self.repo = Path(repo).resolve() if repo else None
        self.excerpts = excerpts
        self.commit = None
        self.cache = {}
        if self.repo is not None:
            try:
                self.commit = self.git("rev-parse", "--verify", (commit or "HEAD") + "^{commit}").strip()
            except (OSError, ValueError):
                self.commit = None

    def git(self, *args):
        result = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, timeout=60)
        if result.returncode:
            raise ValueError(result.stderr.decode("utf-8", "replace").strip() or "git")
        return result.stdout.decode("utf-8", "replace")

    def relative(self, file):
        path = Path(file)
        if self.repo is None:
            return path.as_posix(), not path.is_absolute()
        absolute = path if path.is_absolute() else (self.repo / path)
        try:
            return absolute.resolve().relative_to(self.repo).as_posix(), True
        except ValueError:
            return path.name, False

    def lines(self, path):
        if path not in self.cache:
            text = None
            if self.commit:
                try:
                    text = self.git("show", f"{self.commit}:{path}")
                except ValueError:
                    text = None
            elif self.repo is not None and (self.repo / path).is_file():
                text = (self.repo / path).read_text(encoding="utf-8", errors="replace")
            self.cache[path] = None if text is None else text.splitlines()
        return self.cache[path]

    def evidence(self, site, role):
        path, inside = self.relative(site.get("file", ""))
        item = {"role": role, "service": site.get("service"), "repository": site.get("repository"),
                "commit": self.commit, "file": path, "line": site.get("line")}
        if not inside:
            item.update(state="hidden", note=tr('Kaynak deponun dışında; içerik gösterilmiyor'))
            return item
        rows = self.lines(path)
        line = site.get("line")
        if rows is None:
            item.update(state="missing", note=tr('Dosya bu sürümde bulunamadı; bulgu eski bir sürüme ait olabilir')
                        if self.commit else tr('Kaynak okunamadı'))
        elif not isinstance(line, int) or not 1 <= line <= len(rows):
            item.update(state="stale", note=tr('Satır bu sürümde yok; bulgu eski bir sürüme ait'))
        else:
            item["state"] = "ok"
            if self.excerpts:
                item["excerpt"] = rows[line - 1].strip()[:EXCERPT]
        return item


# --------------------------------------------------------------------------- feedback

def load_feedback(path):
    if not path or not Path(path).exists():
        return []
    return [json.loads(row) for row in Path(path).read_text(encoding="utf-8").splitlines() if row.strip()]


def add_feedback(path, finding, verdict, reason, reviewer, review_by, policy=None, auth=None):
    if verdict not in VERDICTS:
        raise ValueError(tr('Karar ') + ", ".join(VERDICTS) + tr(' olmalı'))
    if not reason or not reason.strip() or not reviewer or not reviewer.strip():
        raise ValueError(tr('Gerekçe ve inceleyen gerekli'))
    due = date.fromisoformat(review_by)
    if not today() <= due <= today() + timedelta(days=MAX_REVIEW_DAYS):
        raise ValueError(tr('Gözden geçirme tarihi bugünden itibaren en fazla {0} gün sonrası olmalı', MAX_REVIEW_DAYS))
    entry = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "finding": finding,
             "verdict": verdict, "reason": reason.strip(), "reviewer": reviewer.strip(), "reviewBy": review_by}
    if policy:
        entry["policy"] = policy
    if auth:
        entry["auth"] = auth
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as log:
        log.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    return entry


def binding_path(store):
    """A feedback log is bound to an organization by a file beside it: feedback.jsonl.identity.json."""
    store = Path(store)
    return store.with_name(store.name + "." + identity.BINDING)


# --------------------------------------------------------------------------- packet

def violation_key(v):
    return v["rule"], v["consumer"], v["provider"], v.get("kind", "event"), v.get("topic", "")


def build(report, *, repo=None, commit=None, catalog=None, feedback=(), excerpts=True):
    source = Source(repo, commit or report.get("head"), excerpts)
    catalog = catalog or {}
    architecture = report.get("architecture") or {}
    after = architecture.get("after", {})
    policy = after.get("policy")
    findings = []

    def team(service):
        return catalog.get(service, {}).get("team")

    for item in report.get("findings", []):
        decision = item.get("decision") or report.get("decision") or {}
        impact = item.get("impact", {})
        chain = [{"service": s, "degree": 1, "path": [hit["service"] for hit in item.get("producers", [])][:1] + [s],
                  "team": team(s)} for s in impact.get("direct", [])]
        origin = [hit["service"] for hit in item.get("producers", [])][:1]
        chain += [{"service": s, "degree": len(p), "path": origin + p, "team": team(s)}
                  for s, p in sorted(impact.get("potential", {}).items(), key=lambda kv: (len(kv[1]), kv[0]))]
        change = item.get("change", "")
        import schema_compat
        shown = schema_compat.label(change) + (f" ({item['detail']})" if item.get("detail") else "") if change else ""
        title = item.get("field") and f"{item.get('field')} · {shown}" or shown
        evidence = ([source.evidence(s, tr('yayıncı')) for s in item.get("producers", [])]
                    + [source.evidence(s, tr('tüketici')) for s in item.get("consumers", [])]
                    + [source.evidence(edge["subscriber"], tr('olası etki ({0})', edge['subscriber'].get('service')))
                       for edge in impact.get("edges", []) if edge.get("subscriber", {}).get("service")
                       not in impact.get("direct", [])])
        findings.append({
            "id": "C-" + short_hash(item["contract"], item.get("path"), item.get("field"), change),
            "type": "contract", "status": "new", "title": f"{item['contract']} · {title}",
            "rule": item.get("rule"), "ruleId": decision.get("id"), "severity": item.get("risk", "high"),
            "rationale": f"{decision.get('id', tr('Karar'))} §{decision.get('section', '?')} · {decision.get('check', '')}".strip(),
            "ruleVersion": {"source": decision.get("source"), "digest": decision.get("sha256")},
            "services": sorted({c["service"] for c in chain}), "impact": chain, "evidence": evidence,
            "repair": (item.get("repair") or {}).get("manual") or (
                tr('{0} alanını geri yükleyin ve zorunlu tutun veya yeni sürüm yayımlayın.', item.get('field'))
                if item.get("field") else None)})

    introduced = architecture.get("introduced")
    new_keys = {violation_key(v) for v in introduced} if introduced is not None else None
    for v in after.get("violations", []):
        key = violation_key(v)
        status = "unknown" if new_keys is None else ("new" if key in new_keys else "existing")
        evidence = []
        for proof in v.get("evidence", []):
            for role, site in ((tr('çağıran'), proof.get("caller")), (tr("abone"), proof.get("subscriber")),
                               (tr('yayıncı'), proof.get("publisher"))):
                if site:
                    evidence.append(source.evidence(site, role))
        findings.append({
            "id": "A-" + short_hash(*key), "type": "architecture", "status": status,
            "title": f"{v['consumer']} → {v['provider']} · {v.get('kind', 'event')} · {v.get('topic', '')}",
            "rule": v["rule"], "ruleId": v.get("ruleId"), "severity": v.get("severity", "error"),
            "rationale": v.get("rationale"), "owner": v.get("owner"), "adr": v.get("adr"),
            "ruleVersion": {k: policy[k] for k in ("id", "version", "digest") if policy and k in policy}
            or {"note": tr('Sürümsüz eski politika biçimi')},
            "path": v.get("path"), "services": [v["consumer"]],
            "impact": [{"service": v["consumer"], "degree": 1, "path": v.get("path"), "team": team(v["consumer"])}],
            "evidence": evidence})

    resolved = architecture.get("resolved", [])
    history = defaultdict(list)
    for entry in feedback:
        history[entry["finding"]].append(entry)
    for finding in findings:
        notes = history.get(finding["id"], [])
        if notes:
            latest = notes[-1]
            finding["feedback"] = dict(latest, label=VERDICTS[latest["verdict"]], count=len(notes),
                                       due=date.fromisoformat(latest["reviewBy"]) <= today())
        criticality = max((int(catalog.get(s, {}).get("criticality") == "critical") for s in finding["services"]),
                          default=0)
        finding["rank"] = (0 if finding["status"] == "new" else 1, -int(finding["type"] == "contract"),
                           -SEVERITY.get(finding["severity"], 2), -criticality, finding["title"])
    findings.sort(key=lambda f: f["rank"])
    for number, finding in enumerate(findings, start=1):
        finding["order"] = number
        finding.pop("rank")

    alerts = report.get("alerts") or {}
    risks = [group.get("risk") for group in alerts.get("teams", []) if group.get("risk")]
    affected = sorted({s for f in findings if f["status"] != "existing" for s in f["services"]})
    warnings = []
    coverage = after.get("coverage")
    if coverage and after.get("compliance") == "partial":
        warnings.append(tr('Kapsam eksik: {0} çözümlenemeyen bağlantı, {1} yayıncısı bulunamayan konu. Tam uyum doğrulanamadı.', coverage['unresolved'], coverage['unpublishedTopics']))
    for gap in (coverage or {}).get("criticalGaps", []):
        warnings.append(tr('Kritik serviste çözümlenemeyen bağlantı: {0} · {1}:{2}', gap['service'], gap.get('file'), gap.get('line')))
    if new_keys is None and after.get("violations"):
        warnings.append(tr('Temel sürümle karşılaştırma yok; ihlallerin yeni mi eski mi olduğu bilinmiyor. PR modunda (archguard.py pr) çalıştırın.'))
    review = report.get("review") or {}
    if review.get("uncatalogued"):
        warnings.append(tr('Katalogda eksik servis: ') + ", ".join(review["uncatalogued"]))
    if review.get("unassessed"):
        warnings.append(tr('Ekip etkisi belirlenemeyen değişiklik: ') + ", ".join(review["unassessed"]))
    if source.commit is None:
        warnings.append(tr('Sabit commit belirlenemedi; kanıt satırları çalışma kopyasına göredir.'))
    stale = sum(1 for f in findings for e in f["evidence"] if e.get("state") in ("stale", "missing"))
    if stale:
        warnings.append(tr('{0} kanıt satırı bu sürümde bulunamadı; eski sürüme ait olabilir.', stale))
    due = [f["id"] for f in findings if f.get("feedback", {}).get("due")]
    if due:
        warnings.append(tr('Gözden geçirme tarihi gelen geri bildirim: ') + ", ".join(due))

    rule_input = Counter((f.get("ruleId") or f["rule"], f["feedback"]["verdict"]) for f in findings
                         if f.get("feedback") and f["feedback"]["verdict"] != "true-issue")
    summary = {
        "result": report.get("result"), "commit": source.commit,
        "newViolations": sum(f["status"] == "new" and f["type"] == "architecture" for f in findings),
        "existingDebt": architecture.get("existing", sum(f["status"] == "existing" for f in findings)),
        "resolved": len(resolved), "contractFindings": sum(f["type"] == "contract" for f in findings),
        "affectedServices": affected,
        "highestRisk": max(risks, key=RISK.get) if risks else (
            max((f["severity"] for f in findings if f["status"] != "existing"), key=lambda s: SEVERITY.get(s, 0),
                default=None)),
        "order": [f["id"] for f in findings if f["status"] != "existing"][:10],
        "policy": policy, "warnings": warnings,
        "ruleOwnerInput": [{"rule": rule, "verdict": verdict, "label": VERDICTS[verdict], "count": count,
                            "note": tr('Tek tek geri bildirimler kuralı değiştirmez. Değişiklik için politika taslağı hazırlayıp onaya sunun (policy.py store draft).')}
                           for (rule, verdict), count in sorted(rule_input.items())]}
    return {"version": 1, "summary": summary, "findings": findings, "resolved": resolved}


# --------------------------------------------------------------------------- output

def markdown(packet, limit=8):
    s = packet["summary"]
    out = [tr('**ArchGuard inceleme** · {0} · commit `{1}`', s['result'] or '?', (s['commit'] or tr('bilinmiyor'))[:12]),
           tr('Yeni ihlal **{0}** · Sözleşme bulgusu **{1}** · Mevcut borç {2} · Kapanan {3} · En yüksek risk **{4}**', s['newViolations'], s['contractFindings'], s['existingDebt'], s['resolved'], s['highestRisk'] or '—'),
           tr('Etkilenen servisler: ') + (", ".join(s["affectedServices"]) or "—")]
    for warning in s["warnings"]:
        out.append(f"> ⚠ {warning}")
    for finding in [f for f in packet["findings"] if f["status"] != "existing"][:limit]:
        icon, label = STATUS[finding["status"]]
        first = next((e for e in finding["evidence"] if e.get("state") == "ok"), finding["evidence"][0]
                     if finding["evidence"] else {})
        where = f"`{first.get('file')}:{first.get('line')}`" if first else ""
        out.append(f"{finding['order']}. {icon} {label} · {finding.get('ruleId') or finding['rule']} · "
                   f"{finding['title']} {where} · `{finding['id']}`")
    rest = len([f for f in packet["findings"] if f["status"] != "existing"]) - limit
    if rest > 0:
        out.append(tr('… {0} bulgu daha HTML raporunda.', rest))
    return "\n".join(out) + "\n"


CSS = """*{box-sizing:border-box}body{font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;color:#102740;background:#fff}
main{max-width:1100px;margin:0 auto;padding:24px}a.skip{position:absolute;left:-999px}a.skip:focus{left:12px;top:12px;background:#fff;padding:8px;z-index:9}
:focus-visible{outline:3px solid #285EAB;outline-offset:2px}h1{font-size:1.6rem;margin:.2em 0}h2{font-size:1.2rem;margin-top:1.6em}
.cards{display:flex;flex-wrap:wrap;gap:12px}.card{flex:1 1 160px;border:1px solid #D5E1E8;border-radius:8px;padding:12px}
.card b{display:block;font-size:1.5rem}.warn{border-left:4px solid #B5552B;background:#FFF5EF;padding:10px 14px;margin:8px 0}
.filters{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}.filters button{font:inherit;padding:6px 12px;border:1px solid #415A70;border-radius:6px;background:#fff;cursor:pointer}
.filters button[aria-pressed=true]{background:#102740;color:#fff}details{border:1px solid #D5E1E8;border-radius:8px;margin:10px 0;padding:0 14px}
summary{cursor:pointer;padding:12px 0;font-weight:600;overflow-wrap:anywhere}.badge{display:inline-block;font-size:.8rem;font-weight:700;padding:2px 8px;border-radius:4px;border:1px solid currentColor;margin-right:6px}
.new{color:#9B1C1C}.existing{color:#415A70}.unknown{color:#6A458E}table{border-collapse:collapse;width:100%;font-size:.9rem}
th,td{border-bottom:1px solid #EFF5F8;padding:6px;text-align:left;vertical-align:top;overflow-wrap:anywhere}code,pre{font-family:ui-monospace,Consolas,monospace;overflow-wrap:anywhere;white-space:pre-wrap}
th,.nowrap{white-space:nowrap}.state-ok{color:#006E68}.state-stale,.state-missing{color:#9B1C1C}.state-hidden{color:#415A70}
@media (max-width:640px){main{padding:12px}table,thead,tbody,tr,th,td{display:block}th{display:none}td{border:0;padding:2px 0}td::before{content:attr(data-label) ": ";font-weight:600;color:#415A70}tr{border-bottom:1px solid #D5E1E8;padding:6px 0}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
@media (prefers-color-scheme:dark){body{color:#e7ebf5;background:#0b1020}.card,details{border-color:#2a3550}
.warn{background:#2b1a12;border-color:#e08a5a}.filters button{background:#121a2e;color:inherit;border-color:#5b6b85}
.filters button[aria-pressed=true]{background:#8b80ff;color:#0b1020}th,td{border-color:#1c2540}a.skip:focus{background:#121a2e}
.new{color:#ff8fa5}.existing,.state-hidden{color:#9aa6bd}.unknown{color:#c7a6ff}.state-ok{color:#4fd8b9}
.state-stale,.state-missing{color:#ff8fa5}td::before{color:#9aa6bd}:focus-visible{outline-color:#8b80ff}}
@media print{.filters,a.skip{display:none}details{break-inside:avoid}}"""

SCRIPT = """const buttons=[...document.querySelectorAll('.filters button')];const items=[...document.querySelectorAll('[data-status]')];
const live=document.getElementById('shown');function apply(value){buttons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.filter===value)));
let n=0;items.forEach(el=>{const s=el.dataset.status;const show=value==='all'||(value==='active'?s!=='existing':s===value);el.hidden=!show;if(show)n++;});const forms=SHOWN.split('||');live.textContent=(n===1?forms[0]:forms[forms.length-1]).replace('{0}',n);}
buttons.forEach(b=>b.addEventListener('click',()=>apply(b.dataset.filter)));apply('active');"""


def render_html(packet):
    e = html.escape
    s = packet["summary"]
    states = {"ok": tr('doğrulandı'), "stale": tr('eski sürüm'), "missing": tr('dosya yok'), "hidden": tr("gizli")}

    def evidence_rows(finding):
        rows = []
        for ev in finding["evidence"]:
            state = ev.get("state", "ok")
            text = f"<code>{e(ev['excerpt'])}</code>" if ev.get("excerpt") else e(ev.get("note", ""))
            rows.append(tr("<tr><td data-label='Rol'>{0}</td><td data-label='Depo'>{1}</td><td data-label='Commit'><code>{2}</code></td><td data-label='Konum'><code>{3}:{4}</code></td><td data-label='Durum' class='state-{5} nowrap'>{6}</td><td data-label='Satır'>{7}</td></tr>", e(ev['role']), e(ev.get('repository') or '—'), e((ev.get('commit') or tr('bilinmiyor'))[:12]), e(str(ev.get('file'))), e(str(ev.get('line'))), e(state), e(states.get(state, state)), text))
        return "".join(rows) or f"<tr><td colspan='6'>{tr('Kanıt yok')}</td></tr>"

    def chain(finding):
        rows = []
        for c in finding["impact"]:
            degree = tr('Doğrudan') if c["degree"] == 1 else tr('Olası {0}. derece', c['degree'])
            path = " → ".join(c.get("path") or [c["service"]])
            rows.append(f"<li>{degree} · <span>{e(path)}</span> · {tr('ekip: {0}', e(c.get('team') or tr('bilinmiyor')))}</li>")
        return "".join(rows)

    cards = "".join(f"<div class='card'><b>{e(str(v))}</b>{e(k)}</div>" for k, v in (
        (tr('Yeni ihlal'), s["newViolations"]), (tr("Sözleşme bulgusu"), s["contractFindings"]),
        (tr('Mevcut borç'), s["existingDebt"]), (tr('Kapanan'), s["resolved"]),
        (tr("Etkilenen servis"), len(s["affectedServices"])), (tr("En yüksek risk"), s["highestRisk"] or "—")))
    warnings = "".join(f"<p class='warn' role='note'><strong>{tr('Uyarı:')}</strong> {e(w)}</p>" for w in s["warnings"]) \
        or f"<p>{tr('Eksik veri uyarısı yok.')}</p>"
    items = []
    for f in packet["findings"]:
        icon, label = STATUS[f["status"]]
        feedback = ""
        if f.get("feedback"):
            fb = f["feedback"]
            feedback = (f"<p><strong>{tr('Geri bildirim:')}</strong> {e(fb['label'])} · {e(fb['reviewer'])} · "
                        f"{e(fb['reason'])} · {tr('gözden geçirme {0}', e(fb['reviewBy']))}"
                        f"{tr(' (tarihi geldi)') if fb['due'] else ''}</p>")
        version = f["ruleVersion"]
        items.append(
            tr("<details data-status='{0}'{1}><summary><span class='badge {2}' aria-label='{3}'>{4} {5}</span>{6}. {7} · {8}</summary><p>Kimlik <code>{9}</code> · önem {10}{11}{12}</p><p>Kural sürümü: <code>{13}</code></p><h3>Etki zinciri</h3><ul>{14}</ul>", e(f['status']), '' if f['status'] == 'existing' else ' open' if f['order'] <= 3 else '', e(f['status']), e(label), icon, e(label), f['order'], e(f.get('ruleId') or f['rule'] or ''), e(f['title']), e(f['id']), e(str(f['severity'])), tr(' · gerekçe: ') + e(f['rationale']) if f.get('rationale') else '', ' · ADR ' + e(f['adr']) if f.get('adr') else '', e(json.dumps(version, ensure_ascii=False)), chain(f))
            + (tr('<p><strong>Önerilen düzeltme:</strong> {0}</p>', e(f['repair'])) if f.get("repair") else "")
            + feedback
            + tr('<h3>Kanıt</h3><table><thead><tr><th>Rol</th><th>Depo</th><th>Commit</th><th>Konum</th><th>Durum</th><th>Satır</th></tr></thead><tbody>{0}</tbody></table></details>', evidence_rows(f)))
    owner = "".join(f"<li>{e(x['rule'])} · {e(x['label'])} · {x['count']} · {e(x['note'])}</li>"
                    for x in s["ruleOwnerInput"]) or f"<li>{tr('Yok')}</li>"
    commit = e((s['commit'] or tr('bilinmiyor'))[:12])
    policy = tr(' · politika {0} {1}', e(s['policy']['id']), e(s['policy']['digest'][:19])) if s.get('policy') else ''
    script = SCRIPT.replace("SHOWN", json.dumps(tr("{0} bulgu gösteriliyor"), ensure_ascii=False))
    return f"""<!DOCTYPE html><html lang="{language()}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light dark">
<title>{tr('ArchGuard inceleme')}</title><style>{CSS}</style></head>
<body><a class="skip" href="#bulgular">{tr('Bulgulara geç')}</a><main>
<header><h1>{tr('ArchGuard inceleme')}</h1><p>{tr('Sonuç {0} · commit {1}', e(str(s['result'])), f'<code>{commit}</code>')}
{policy}</p></header>
<section aria-labelledby="ozet"><h2 id="ozet">{tr('Özet')}</h2><div class="cards">{cards}</div>
<p>{tr('Etkilenen servisler: {0}', e(', '.join(s['affectedServices']) or '—'))}</p></section>
<section aria-labelledby="uyari"><h2 id="uyari">{tr('Eksik veri uyarıları')}</h2>{warnings}</section>
<section aria-labelledby="bulgular-baslik" id="bulgular"><h2 id="bulgular-baslik">{tr('Önerilen inceleme sırası')}</h2>
<div class="filters" role="group" aria-label="{tr('Bulgu filtresi')}">
<button type="button" data-filter="active" aria-pressed="true">{tr('Yeni ve temelsiz')}</button>
<button type="button" data-filter="new" aria-pressed="false">{tr('Yalnızca yeni')}</button>
<button type="button" data-filter="existing" aria-pressed="false">{tr('Mevcut borç')}</button>
<button type="button" data-filter="all" aria-pressed="false">{tr('Tümü')}</button></div>
<p id="shown" aria-live="polite"></p>{''.join(items) or f"<p>{tr('Bulgu yok.')}</p>"}</section>
<section aria-labelledby="sahip"><h2 id="sahip">{tr('Kural sahibine geri bildirim özeti')}</h2><ul>{owner}</ul></section>
</main><script>{script}</script></body></html>"""


# --------------------------------------------------------------------------- command line

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:2] == ["feedback", "bind"]:
        parser = argparse.ArgumentParser(prog="review.py feedback bind")
        parser.add_argument("--store", type=Path, required=True)
        parser.add_argument("customer")
        parser.add_argument("org")
        parser.add_argument("--replace", action="store_true",
                            help=tr('Yayıncı anahtarı değişti: ARCHGUARD_PREVIOUS_ISSUER_KEY eski, ARCHGUARD_ISSUER_KEY yeni'))
        args = parser.parse_args(argv[2:])
        seed = os.environ.pop("ARCHGUARD_ISSUER_KEY", None)
        previous = os.environ.pop("ARCHGUARD_PREVIOUS_ISSUER_KEY", None)
        try:
            if args.replace:
                data = identity.rebind(binding_path(args.store), identity.Issuer(previous).public,
                                       identity.Issuer(seed).public)
            else:
                data = identity.bind(binding_path(args.store), identity.Issuer(seed).public, args.customer, args.org)
        except (ValueError, PermissionError, ImportError) as error:
            print(tr('Hata: {0}', error or tr('python tools/project.py security çalıştırın')), file=sys.stderr)
            return 2
        print(tr('Geri bildirim kaydı {0}/{1} kuruluşuna bağlı. Bundan sonra geri bildirim ARCHGUARD_SESSION ister; --reviewer kullanılmaz.', data['customer'], data['org']))
        return 0
    if argv[:2] == ["feedback", "add"]:
        parser = argparse.ArgumentParser(prog="review.py feedback add")
        parser.add_argument("--store", type=Path, required=True)
        parser.add_argument("--finding", required=True)
        parser.add_argument("--verdict", choices=sorted(VERDICTS), required=True)
        parser.add_argument("--reason", required=True)
        parser.add_argument("--reviewer", help=tr('Yalnızca bir kuruluşa bağlanmamış kayıt için'))
        parser.add_argument("--review-by", required=True, help="YYYY-AA-GG")
        parser.add_argument("--policy", help=tr('Politika özeti (isteğe bağlı)'))
        args = parser.parse_args(argv[2:])
        session = os.environ.pop("ARCHGUARD_SESSION", None)
        try:
            reviewer, auth = args.reviewer, None
            if identity.read_binding(binding_path(args.store)) is not None:
                if args.reviewer:
                    raise ValueError(tr('Kayıt bir kuruluşa bağlı: inceleyen oturumdan alınır, --reviewer kullanılmaz'))
                who = identity.authorize(binding_path(args.store), session, "review.feedback")
                reviewer, auth = who.user, dict(auth="session", session=who.session, role=who.role)
            elif args.reviewer:
                print(tr('Uyarı: geri bildirim kaydı bir kuruluşa bağlı değil; inceleyen adı doğrulanmıyor.'),
                      file=sys.stderr)
            entry = add_feedback(args.store, args.finding, args.verdict, args.reason, reviewer,
                                 args.review_by, args.policy, auth)
        except identity.Denied as error:
            print(tr('Erişim reddedildi: {0}', error), file=sys.stderr)
            return 2
        except ImportError:
            print(tr('Kimlik doğrulaması için python tools/project.py security çalıştırın.'), file=sys.stderr)
            return 2
        except ValueError as error:
            print(tr('Hata: {0}', error), file=sys.stderr)
            return 2
        print(tr('Kaydedildi · {0} · {1} · gözden geçirme {2}', entry['finding'], VERDICTS[entry['verdict']], entry['reviewBy']))
        return 0
    parser = argparse.ArgumentParser(description=tr('ArchGuard raporundan geliştirici inceleme paketi üret'))
    parser.add_argument("report", type=Path)
    parser.add_argument("--repo", type=Path, help=tr('Kanıt satırları için Git deposu'))
    parser.add_argument("--commit", help=tr('Kanıtın sabitleneceği commit (PR raporunda head kullanılır)'))
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--feedback", type=Path, help=tr('Geri bildirim kaydı (JSONL)'))
    parser.add_argument("--no-excerpts", action="store_true", help=tr('Kaynak satırlarını pakete koyma'))
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--html-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args(argv)
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        catalog = None
        if args.catalog:
            from ownership import load_catalog
            catalog = load_catalog(args.catalog)
        packet = build(report, repo=args.repo, commit=args.commit, catalog=catalog,
                       feedback=load_feedback(args.feedback), excerpts=not args.no_excerpts)
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as error:
        print(tr('Hata: {0}', error), file=sys.stderr)
        return 2
    text = markdown(packet)
    sys.stdout.write(text)
    for path, data in ((args.json_out, json.dumps(packet, ensure_ascii=False, indent=1) + "\n"),
                       (args.markdown_out, text), (args.html_out, render_html(packet) if args.html_out else None)):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
