"""Offline, script-free health report for a single authorized snapshot."""
from i18n import language, tr
from observability import timestamp

MESSAGES = {
    "open": tr('Geçici hatalar nedeniyle taramalar duraklatıldı.'),
    "half-open": tr('Bekleme süresi doldu. Sonraki tarama tek denemeyle çalışacak.'),
    "interrupted": tr('Yarım kalmış işlem var. Sonraki yetkili tarama güncel kaynaklardan başlayacak.'),
    "quota_unknown": tr('Güncel yerel sayaç yok. Kota kullanımı bilinmiyor.'),
    "quota_stop": tr('Bir sonraki istek %75 sınırına ulaşır veya aşar. Yerel bütçe kapalı.'),
    "quota_near": tr('Yerel istek kullanımı %70’e ulaştı. Yeni işleri planlamadan önce bütçeyi kontrol edin.'),
    "empty": tr('Son 24 saatte ölçülmüş tarama yok.'),
    "failure": tr('Son tarama tamamlanamadı. Depoları ve çalışma alanı ayarlarını kontrol edin.'),
    "repeated": tr('Son taramalarda en az iki işlem hatası var. Denetim kayıtlarını inceleyin.'),
    "slow": tr('Son tarama önceki başarılı taramaların ortanca süresinin en az iki katına çıktı.'),
    "memory": tr('Son taramada örneklenen bellek 1 GiB sınırına ulaştı.'),
    "memory_unknown": tr('Bellek ölçümü yok. Yerel perf kurulumunu kontrol edin.'),
}
LABEL = {"clean": tr("Temiz"), "finding": tr("Bulgu"), "error": tr('İşlem hatası')}


def val(n, unit=""):
    return "—" if n is None else f"{n:g}".replace(".", ",") + unit


def render(data, demo=False):
    rows, q = data["rows"], data["quota"]
    cards = [(tr("Tarama"), data["scans"], tr("{0} mimari bulgulu", data["flagged"])),
             (tr('İşlem hatası'), data["errors"], tr("Tamamlanamayan taramalar")),
             (tr('P95 süre'), val(data["p95"], " ms"), tr("Tamamlanan taramalar")),
             (tr("Bellek zirvesi"), val(data["peak"], " MiB"), tr('Örneklenen süreç ağacı')),
             (tr('Önbellek isabeti'), val(data["cache"], "%"), tr('Kalıcı önbellek'))]
    tiles = "".join(f"<article>{label}<strong>{v}</strong><small>{note}</small></article>"
                    for label, v, note in cards)
    alerts = "".join(f"<li>{MESSAGES[a]}</li>" for a in data["alerts"])
    danger = any(a in data["alerts"] for a in ("failure", "quota_stop", "repeated", "open"))
    recovery = ""
    if "recovery" in data:
        state = data["recovery"]
        phase = {"open": tr("Beklemede"), "half-open": tr("Tek deneme"), "closed": tr("Hazır")}[state["circuit"]]
        recovery = f"""<article><h2>{tr("Tarama durumu · {0}", phase)}</h2>
        {tr('Kalan bekleme {0} sn · Yeniden deneme {1} · Yenilenen önbellek kaydı {2} · Kesinti sonrası başlangıç {3}', state["retryAfter"], sum(r["retries"] for r in rows), sum(r["repairs"] for r in rows), sum(r["restarted"] for r in rows))}</article>"""
    status = tr('Müdahale gerekli') if danger else tr('Kontrol gerekli') if alerts else tr("Normal")
    budget = f"<h2>{tr('Kullanım bilinmiyor')}</h2>"
    if q["state"] != "unknown":
        pct = 100*q["used"]/q["limit"]
        budget = f"""<h2>%{val(round(pct,2))} <small> · {tr('{0} / {1} istek', q['used'], q['limit'])}</small></h2>
        <div class="meter"><div style="width:{min(100,pct)}%"></div></div>
        <div class="axis"><span>0</span><b>{tr('%75 durdurma sınırı')}</b><span>%100</span></div>
        <p>{tr('Sınıra ulaşmadan {0} istek daha ayrılabilir.', q['remaining'])}</p><small>{timestamp(q['at'])}</small>"""
    top = max([1]+[r["ms"] for r in rows])
    bars, table = "", ""
    for i, r in enumerate(rows, 1):
        key = r["outcome"]
        label = LABEL[key]
        title = f"{i} · {label} · {val(r['ms'])} ms"
        bars += f'<div title="{title}" class="{key}" style="height:{max(3,100*r["ms"]/top)}%"></div>'
        table = f"""<tr><td>{i:02}</td><td>{timestamp(r['at'])}</td><td><span class="{key}">{label}</span></td>
        <td>{val(r['ms'])}</td><td>{val(r['cpu'])}</td><td>{val(r['rss'])}</td>
        <td>{r['hits']} / {r['misses']}</td></tr>""" + table
    mode = tr('DEMO · ÖRNEK KOTA VE KONTROLLÜ HATA') if demo else tr("YEREL · ANLIK RAPOR")
    return f"""<!doctype html><html lang="{language()}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{tr('ArchGuard AI · Sistem sağlığı')}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f3f6fa;color:#172c42;font:15px/1.55 'Segoe UI',sans-serif}}
main,header div{{width:min(1180px,94%);margin:auto}}header{{background:#11293f;color:white;padding:28px 0 36px}}
header b{{color:#64e4cd;letter-spacing:1.6px}}header small{{color:#cedae6}}h1{{margin:12px 0 4px;font-size:34px}}
h2{{font-size:19px;margin:0 0 12px}}section,.tiles{{display:grid;gap:14px;margin:18px 0}}
.tiles{{grid-template-columns:repeat(auto-fit,minmax(185px,1fr))}}section{{grid-template-columns:1.65fr 1fr}}
article{{background:white;border:1px solid #dce4eb;border-radius:14px;padding:20px;min-width:0}}
strong{{display:block;font-size:25px;letter-spacing:-.6px;margin:5px 0}}small,.axis,footer{{color:#546880;font-size:13px}}
aside{{margin-top:20px;background:#fff;border-left:5px solid {'#ce425b' if danger else '#e5a42c' if alerts else '#0a907b'};padding:14px 22px}}
ul{{margin:4px 0;padding-left:18px}}.meter{{height:12px;background:#edf1f6;position:relative;border-radius:4px;margin-top:25px}}
.meter div{{background:#3174cc;height:100%;border-radius:4px}}.meter:after{{content:"";position:absolute;left:75%;top:-5px;height:22px;border-left:3px solid #b33049}}
.axis{{display:flex;justify-content:space-between;margin:8px 0}}.plot{{display:flex;align-items:end;gap:min(0.4%,5px);height:158px;border-bottom:1px solid #cddbe8;background:repeating-linear-gradient(#edf2f6 0 1px,transparent 1px 39px)}}
.plot div{{flex:1;max-width:140px;border-radius:5px 5px 0 0}}.error{{background:#ca425c}}.clean{{background:#0b8876}}.finding{{background:#3876c9}}
span[class]{{display:inline-block;color:white;padding:2px 10px;border-radius:6px;font-size:13px;white-space:nowrap}}
table{{width:100%;border-collapse:collapse;white-space:nowrap;font-variant-numeric:tabular-nums}}td,th{{text-align:right;padding:11px;border-bottom:1px solid #e4ebf2}}td:nth-child(-n+3),th:nth-child(-n+3){{text-align:left}}
details{{overflow:auto}}summary{{font-size:18px;font-weight:600;cursor:pointer;margin-bottom:10px}}footer{{margin:20px 0 36px}}
@media(max-width:760px){{section{{grid-template-columns:1fr}}.tiles{{grid-template-columns:1fr 1fr}}strong{{font-size:20px}}article{{padding:13px}}}}
</style><header><div><b>ARCHGUARD AI</b>　 <small>{mode}</small><h1>{tr('Sistem sağlığı')}</h1>
<small>{tr('Son 24 saat · En fazla 100 tarama · {0}', timestamp(data['at']))}</small></div></header>
<main><aside><b>{status}</b><ul>{alerts}</ul></aside><div class="tiles">{tiles}</div>
<section><article><h2>{tr('Tarama süreleri')} <small> · ms</small></h2>
<div class="plot">{bars or tr('Ölçüm yok')}</div><div class="axis"><span>{tr('En eski')}</span><span>{tr('En yeni')}</span></div>
<span class="clean">{tr('Temiz')}</span> <span class="finding">{tr('Bulgu')}</span> <span class="error">{tr('İşlem hatası')}</span></article>
<article><h2>{tr('Yerel istek bütçesi')}</h2>{budget}<p><small>{tr('Atlassian fatura veya kota verisi içermez.')}</small></p></article></section>
{recovery}<article><details open><summary>{tr('Tarama geçmişi')}</summary><table><thead><tr><th>#</th><th>{tr('Bitiş')}</th><th>{tr('Sonuç')}</th>
<th>{tr('Süre (ms)')}</th><th>CPU (ms)</th><th>RSS (MiB)</th><th>{tr('İsabet / Kaçırma')}</th></tr></thead><tbody>{table}</tbody></table></details></article>
<footer>{tr('CPU yalnızca ana Python sürecini kapsar. Bellek örneklemesi kısa işlemleri kaçırabilir. Mimari bulgular işlem hatası sayılmaz.')}</footer></main></html>"""
