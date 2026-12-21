"""Offline comparison of ArchGuard workload metrics."""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import language, tr
from html import escape


def fmt(value, digits=0):
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def render(report):
    a = report["measurements"]
    p = report["profile"]
    big = report["large"]
    passed = report["status"] == "PASSED"
    sections = []
    names = {"serial": tr('Tek işçi'), "parallel": tr('{0} işçi', p['workers'])}
    for key, title, unit in (("wallMs", tr('Geçen süre'), "ms"), ("cpuMs", tr('CPU süresi'), "ms"),
                             ("peakRssMiB", tr("Tepe bellek"), "MiB")):
        maximum = max(a[k][key] for k in names) or 1
        bars = []
        for k, name in names.items():
            n = a[k][key]
            bars.append(f'<div class="bar"><span>{name}</span><div><i class="{k}" style="width:{100*n/maximum:.2f}%">'
                        f'</i></div><b>{fmt(n,1)} {unit}</b></div>')
        sections.append(f"<article><h3>{title}</h3>{''.join(bars)}</article>")
    sample_rows = "".join(f"<tr><td>{i}</td><td>{row['workers']}</td><td>{fmt(row['wallMs'],1)}</td>"
                          f"<td>{fmt(row['cpuMs'],1)}</td><td>{fmt(row['peakRssMiB'],1)}</td></tr>"
                          for i, row in enumerate(report["runs"], 1))
    thresholds, deltas = [], []
    for name, label in {"large": "Python", **names}.items():
        limits = report["limits"][name]
        thresholds.append(f"<tr><td>{label}</td><td>{fmt(limits['wallMs'])}</td><td>{fmt(limits['cpuMs'])}</td>"
                          f"<td>{fmt(limits['peakRssMiB'])}</td></tr>")
        if report["baseline"]:
            def change(metric):
                original = report["baseline"][name][metric]
                if not original:
                    return "—"
                pct = 100 * (a[name][metric] / original - 1)
                return ("+" if pct > 0 else "") + fmt(pct, 1) + "%"
            deltas.append(f"<tr><td>{label}</td><td>{change('wallMs')}</td><td>{change('cpuMs')}</td>"
                          f"<td>{change('peakRssMiB')}</td></tr>")
    differences = (f"<h3>{tr('Referans ölçüme göre değişim')}</h3><table><tr><th>{tr('Yük')}</th><th>{tr('Süre')}</th>"
                   f"<th>CPU</th><th>{tr('Bellek')}</th></tr>" + "".join(deltas) +
                   f"</table><p>{tr('Negatif değer, ölçülen kaynağın daha az kullanıldığını gösterir.')}</p>") if deltas else ""
    reasons = " · ".join(map(escape, report["reasons"]))
    matched = tr('Raporlar aynı') if "reportMismatch" not in report["reasons"] else tr('Sonuçlar farklı')
    comparison = (tr('Referansa göre izin verilen artış %{0}.', fmt(report['limits']['regressionPct']))
                  if report["baseline"] else tr('Bu çalışmada önceki bir rapor referans alınmadı.'))
    return """<!doctype html><html lang="LANG"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>ArchGuard AI · TITLE</title>
<style>
*{box-sizing:border-box}body{background:#f2f5fa;color:#15233e;font:15px/1.55 system-ui;margin:0}
header{background:#14213e;color:white}main,header div{max-width:990px;margin:auto;padding:26px 22px}
header div{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px}
h1,h2,h3,p{margin:0}h1{font-size:clamp(26px,5vw,36px);letter-spacing:-.04em}
header small{color:#bbc9e4}header strong{background:#d3f8e9;color:#08624a;padding:6px 14px;border-radius:7px}
header strong.bad{color:#9d1633;background:#ffdfeb}
section{padding:23px;background:white;border-radius:18px;border:1px solid #dfe5f1;margin-bottom:18px;break-inside:avoid}
h2{font-size:19px}h3{font-size:15px;margin-bottom:10px}
p,small,span{color:#526681}p{margin:7px 0}article{border-top:1px solid #e1e8f1;padding-top:12px;margin-top:16px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:18px 0}
.grid div{border-radius:10px;padding:14px;background:#f1f3fc}.grid b{display:block;font-size:22px}
.bar{display:grid;grid-template-columns:70px 1fr 125px;align-items:center;margin:6px 0;gap:10px}
.bar b{text-align:right;font-variant-numeric:tabular-nums}.bar div,i{display:block;height:14px;border-radius:6px}
.bar div{background:#f1f3fc}i{background:#6151cf}i.parallel{background:#008579}
table{border-collapse:collapse;width:100%;font-size:14px;text-align:right}td,th{padding:8px;border-bottom:1px solid #ebeff6}
td:first-child,th:first-child{text-align:left}summary{cursor:pointer;font-weight:bold;padding:12px 0}
@media(max-width:620px){.grid{grid-template-columns:1fr 1fr}section{padding:15px}.bar{grid-template-columns:55px 1fr 105px;font-size:13px}
main{padding:14px}table{font-size:11px}th,td{padding:5px 2px}}
</style><body><header><div><aside><small>ArchGuard AI · 11.1</small><h1>TITLE</h1></aside>""".replace(
        "LANG", language()).replace("TITLE", tr("Ölçek testi")) + (
        f'<strong>{tr("Kontroller geçti")}</strong>' if passed else
        f'<strong class="bad">{tr("Eşik veya eşitlik hatası")}</strong>') + f"""
</div></header><main><section><h2>{tr('Python · {0} servis', fmt(big['services']))}</h2>
<p>{tr('Sentetik Git ağacında {0} dosya ve {1} bağımlılık. Veri üretimi ve temizlik hariç.', fmt(big['files']), fmt(big['edges']))}</p>
<div class="grid"><div><small>{tr('Toplam')}</small><b>{tr('{0} sn', fmt(big['wallMs']/1000,2))}</b></div>
<div><small>{tr('AST taraması')}</small><b>{fmt(big['scanMs'])} ms</b></div>
<div><small>{tr('Grafik ve etki')}</small><b>{fmt(big['graphMs'])} ms</b></div>
<div><small>{tr('Tepe bellek')}</small><b>{fmt(big['peakRssMiB'],1)} MiB</b></div></div>
<p>{tr('CPU süresi {0} ms · Erişilebilir servis sayısı {1}', fmt(big['cpuMs']), fmt(big['reachable']))}</p></section>
<section><h2>{tr('Altı dil · {0} servis', fmt(p['mixed']))}</h2><p>{tr('Go, TypeScript, Python, Java, C# ve Rust içeren aynı Git sürümü. Her çalışma düzeni {0} kez ölçüldü. {1}.', p['repeats'], matched)}</p>
<p><b>{tr('Seri süre / paralel süre · {0}×', fmt(report['speedup'],2))}</b></p>{''.join(sections)}
<details><summary>{tr('Tüm ölçümler')}</summary><table><tr><th>{tr('Tur')}</th><th>{tr('İşçi')}</th><th>{tr('Süre (ms)')}</th><th>CPU (ms)</th><th>MiB</th></tr>
{sample_rows}</table></details></section><section><h2>{tr('Performans eşikleri')}</h2><p>{comparison} {reasons}</p>
{differences}<h3>{tr('Mutlak üst sınırlar')}</h3>
<table><tr><th>{tr('Yük')}</th><th>{tr('Süre (ms)')}</th><th>CPU (ms)</th><th>MiB</th></tr>{''.join(thresholds)}</table>
<p>{tr('Süreler için medyan, bellek için gözlenen en yüksek toplam RSS kullanılır. CPU ve bellek örneklerinde kısa ömürlü alt süreçler atlanabilir. Paylaşılan bellek birden çok kez sayılabilir.')}</p></section></main></body></html>"""
