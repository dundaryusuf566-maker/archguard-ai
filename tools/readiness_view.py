"""Self-contained Turkish overview of a local readiness run."""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import language, tr
from html import escape

LABELS = {
    "build.go": tr("Go analiz motoru"), "build.java": tr('Java tarayıcısı'), "build.jira": tr('Jira arayüzü'),
    "fixture.go": "Go", "fixture.java": "Java", "fixture.rust": "Rust", "fixture.python": "Python",
    "fixture.typescript": "TypeScript", "fixture.csharp": "C#", "migration": tr('Toplu yama doğrulaması'),
    "source-hygiene": tr('Kaynak dosyası taraması'), "recovery": tr('İzolasyon ve kurtarma'),
    "load": tr("Sentetik Git deposu"), "regression": tr("Regresyon paketi"),
}


def fmt(n):
    return f"{n:,}".replace(",", ".") if isinstance(n, int) else "—"


def render(report):
    rows = report["checks"]
    metrics = {r["name"]: r.get("metrics", {}) for r in rows}
    passed = report["status"] == "PASSED"
    regression = metrics.get("regression", {})
    load = metrics.get("load", {})
    total = regression.get("python", 0) + regression.get("node", 0)
    cards = [
        (tr("Kontroller"), f"{sum(r['status']=='passed' for r in rows)} / {len(rows)}"),
        (tr("Regresyon testi"), fmt(total) if total else "—"),
        (tr('Sentetik servis'), fmt(load.get("services"))),
        (tr('Kaynak dosyası'), fmt(load.get("files"))),
    ]
    head = "".join(f"<article><small>{label}</small><b>{value}</b></article>" for label, value in cards)

    def row(r):
        name, data = r["name"], r.get("metrics", {})
        ok = r["status"] == "passed"
        if not ok:
            detail = tr("Kontrol tamamlanamadı · {0}", r.get("reason", ""))
        elif name.startswith("build."):
            detail = tr("{0} bayt", fmt(data["artifactBytes"]))
        elif name.startswith("fixture."):
            detail = tr('Önce {0} → Sonra {1}', data['before'], data['after'])
        elif name == "source-hygiene":
            detail = tr('{0} dosya · bilinen kalıplar', fmt(data['files']))
        elif name == "regression":
            detail = tr("{0} Python · {1} Node.js · {2} atlanan", data['python'], data['node'], data['skipped'])
        elif name == "load":
            detail = tr('{0} bağlantı · {1} erişilebilir servis', fmt(data['edges']), fmt(data['reachable']))
        elif name == "migration":
            detail = tr('{0} dil · tek Git yaması', data['languages'])
        else:
            detail = tr('Ortam değişkeni, zaman aşımı, bozuk önbellek')
        seconds = f"{r['seconds']:.2f}"
        return (f"<tr><th>{escape(LABELS.get(name,name))}</th><td>{escape(detail)}</td>"
                f"<td>{tr('{0} sn', seconds)}</td><td><span class={'ok' if ok else 'bad'}>"
                f"{tr('Geçti') if ok else tr('Engellendi')}</span></td></tr>")

    def table(title, group):
        return (f"<section><h2>{title}</h2><table><tbody>" +
                "".join(row(r) for r in group) + "</tbody></table></section>")

    body = table(tr('Derleme ve çalışma zamanı'), [r for r in rows if r["name"].startswith("fixture.")])
    body += table(tr('Ürün ve dayanıklılık'), [r for r in rows if not r["name"].startswith("fixture.")])
    return """<!doctype html><html lang="LANG"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>ArchGuard AI · TITLE</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f5fb;color:#182541;font:15px/1.5 system-ui,sans-serif}
header{background:#152243;color:white;padding:32px 0 60px}main,header>div{max-width:1000px;margin:auto;padding:0 22px}
h1{font-size:clamp(26px,4vw,38px);letter-spacing:-1px;margin:18px 0 4px}header p{margin:0;color:#c2cde5}
.brand{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
strong{letter-spacing:.6px}span{padding:5px 10px;border-radius:8px;font-weight:650;font-size:13px;white-space:nowrap}
.ok{background:#d2f8ea;color:#056449}.bad{background:#ffe0e6;color:#a2283b}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:-32px}
section,article{background:white;border:1px solid #dee4ef;border-radius:16px;padding:19px 22px;break-inside:avoid}
small{color:#586883;font-size:13px}b{display:block;font-size:26px;color:#4c3aba}
section{margin-top:18px}h2{font-size:18px;margin:0 0 10px}
table{border-collapse:collapse;width:100%;text-align:left}th,td{padding:11px 0;border-top:1px solid #e7ebf4}
th{width:32%;font-weight:600}td{color:#465777}td:last-child{text-align:right}
aside{margin:18px 0 36px;border-left:4px solid #7464e7;padding:6px 18px;color:#475973}
@media(max-width:680px){.grid{grid-template-columns:1fr 1fr}article,section{padding:14px}
tr{display:grid;grid-template-columns:1fr auto;border-top:1px solid #e7ebf4;padding:9px 0;gap:4px}
th,td{width:auto;border:none;padding:0}td:nth-child(2){grid-row:2;grid-column:1/-1;font-size:13px}
td:nth-child(3){grid-row:3;font-size:12px}td:last-child{grid-area:1/2}}
</style><body><header><div><div class="brand"><strong>ArchGuard AI · 11.0</strong>""".replace(
        "LANG", language()).replace("TITLE", tr("Üretim hazırlığı")) + (
        f'<span class="ok">{tr("Yerel kontroller geçti")}</span>' if passed else
        f'<span class="bad">{tr("Eksik veya başarısız kontrol")}</span>') + f"""</div>
<h1>{tr('Üretim hazırlığı')}</h1><p>{tr('Yerel test ortamı · {0} eşzamanlı işçi sınırı', report['workers'])}</p></div></header>
<main><div class="grid">{head}</div>{body}
<aside><b style="font-size:15px">{tr('Ölçüm kapsamı')}</b>
{tr('Python AST taraması {0} ms · Grafik ve etki sıralaması {1} ms. Bu süreler test verisi üretimini içermez. Altı dilde aynı parasal değer yerel örnek bağımlılıklarla kontrol edilir. Sonuçlar canlı trafiği, kurumsal müşteri kodunu veya hizmet kullanılabilirliğini ölçmez.', fmt(load.get('scanMs')), fmt(load.get('graphMs')))}</aside></main></body></html>"""
