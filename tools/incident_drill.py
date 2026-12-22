"""Controlled repeat of the four incidents in docs/Olay-Kilavuzu.md (13.0.5).

    python tools/incident_drill.py

Each scenario sets up the fault in a temporary folder, checks the first response the guide
promises, and checks the way back. Nothing is sent and no real store is touched. The result goes
to lab-local/incident-drill.json.

    1 Zaman aşımı          hung worker, lease expiry, repeated timeouts open the circuit
    2 Bozuk önbellek       damaged cache files are rescanned and give the same result
    3 Kota belirsizliği    an unread budget stops the external write, the job waits
    4 Yanlış ekip          a wrongly owned service is held back from notifications
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import json
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import observability  # noqa: E402
import ownership  # noqa: E402
import quota  # noqa: E402
import reliability  # noqa: E402
from ops_queue import Queue  # noqa: E402
from tools.load_profile import generate  # noqa: E402
from workspace_analysis import analyze, digest  # noqa: E402

OUT = ROOT / "lab-local" / "incident-drill.json"


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


class StateStore:
    """The part of the vault that reliability.py uses, without encryption."""

    def __init__(self, clock):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE data(kind TEXT, id TEXT, value TEXT, PRIMARY KEY(kind,id))")
        self.clock = clock

    def index(self, kind, item):
        return item

    def read(self, kind, item):
        row = self.db.execute("SELECT value FROM data WHERE kind=? AND id=?", (kind, item)).fetchone()
        return json.loads(row[0]) if row else None

    def write(self, kind, item, value):
        self.db.execute("INSERT OR REPLACE INTO data VALUES(?,?,?)", (kind, item, json.dumps(value)))


def timeout(folder, check):
    clock = Clock()
    queue = Queue(folder / "q1.sqlite", clock=clock)
    plain = queue.enqueue("acme", "pilot", "a" * 40, 3)
    queue.claim("acme", "w1", lease=60)
    clock.now += 61                                   # the worker hung
    again = queue.claim("acme", "w2", lease=60)
    check(tr('süresi dolan iş aynı commit ve politika sürümüyle yeniden başladı'),
          again["id"] == plain and again["commit_id"] == "a" * 40 and again["policy"] == 3,
          tr("deneme {0}", again['attempts']))
    queue.complete(plain, "w2")
    writing = queue.enqueue("acme", "pilot", "b" * 40, 3)
    queue.claim("acme", "w1", lease=60)
    queue.begin_external(writing, "w1")
    clock.now += 61
    blocked = None
    try:
        queue.claim("acme", "w2")
    except Exception as error:  # Busy
        blocked = str(error)
    check(tr('dış yazma sırasında zaman aşımı: iş tekrar edilmedi, kontrol bekliyor'),
          queue.get(writing)["state"] == "needs-reconcile" and blocked, blocked or "")
    queue.reconcile(writing, found=False, by="tatbikat")
    check(tr('kontrol sonrası iş aynı commit ile sıraya döndü'), queue.get(writing)["state"] == "queued")
    queue.close()
    store = StateStore(clock)
    for _ in range(reliability.THRESHOLD):
        reliability.finish(store, reliability.status(store)["failures"], TimeoutError())
    state = reliability.status(store)
    check(tr('art arda zaman aşımı devreyi açtı'), state["circuit"] == "open", tr('{0} sn bekleme', state['retryAfter']))
    try:
        reliability.reserve(store, {})
        paused = False
    except reliability.Paused:
        paused = True
    check(tr('devre açıkken yeni tarama başlamadı'), paused)
    clock.now += reliability.COOLDOWN + 1
    check(tr('bekleme sonrası tek deneme durumuna geçildi'), reliability.status(store)["circuit"] == "half-open")
    reliability.finish(store, 0)
    check(tr('başarılı deneme devreyi kapattı'), reliability.status(store)["circuit"] == "closed")


def cache(folder, check):
    manifest, policy, _ = generate(folder, 20)
    store = folder / "cache"
    store.mkdir()
    first = analyze(manifest, policy, {}, cache_dir=store)
    files = sorted(store.glob("*.json"))
    for path in files:
        path.write_bytes(path.read_bytes()[: len(path.read_bytes()) // 2])  # torn writes
    second = analyze(manifest, policy, {}, cache_dir=store)
    stats = second["workspace"]["cache"]
    check(tr('bozuk önbellek dosyaları kullanılmadı, kaynak yeniden tarandı'),
          stats["misses"] >= 1 and stats["hits"] == 0, tr('{0} dosya bozuldu · {1} yeniden tarama', len(files), stats['misses']))
    check(tr('yeniden taramanın sonucu ilk sonuçla aynı'),
          digest(first["architecture"]) == digest(second["architecture"]))
    third = analyze(manifest, policy, {}, cache_dir=store)
    check(tr('önbellek kendini onardı (sonraki tarama önbellekten)'), third["workspace"]["cache"]["hits"] >= 1)


def budget(folder, check):
    rows = quota.status(folder / "missing.json", now=time.time(),
                        local=dict(source="local", label=tr('Yerel istek bütçesi'), unit=tr('istek'), state="unknown",
                                   reason=tr('sayaç okunamadı')))
    check(tr('okunmamış kaynaklar sıfır değil bilinmiyor'), all(r["state"] == "unknown" for r in rows.values()))
    queue = Queue(folder / "q3.sqlite")
    job = queue.enqueue("acme", "pilot", "c" * 40, 3)
    queue.claim("acme", "w1")
    refused = ""
    try:
        queue.begin_external(job, "w1", gate=lambda: quota.allow(["local", "forge"], rows))
    except quota.QuotaRefused as error:
        refused = str(error)
    check(tr('kota bilinmezken dış yazma başlamadı'), refused and queue.get(job)["external"] == "none", refused[:90])
    queue.fail(job, "w1", tr('kota bilinmiyor'))
    check(tr('iş kaybolmadı, aynı commit ile sırada bekliyor'), queue.get(job)["state"] == "queued")
    queue.close()
    fresh = dict(used=10, limit=100, measuredAt=time.time())
    rows = {name: quota.entry(name, fresh, time.time()) for name in ("forge", "pipelines", "rovo")}
    rows["local"] = dict(rows["forge"], source="local")
    check(tr('kota okununca dış yazmaya izin verildi'), quota.allow(["local", "forge"], rows))
    stale = quota.entry("forge", dict(fresh, measuredAt=time.time() - 3 * 86400), time.time())
    check(tr('eski ölçüm kabul edilmedi'), stale["state"] == "stale", stale.get("reason", ""))


def wrong_team(folder, check):
    report = {"findings": [{"contract": "urn:archguard:PaymentCompleted:v1", "field": "currency", "producers": [],
                            "impact": {"degree": {"billing": 1, "invoice": 2}}}]}
    catalog = {"billing": {"team": "Ödemeler", "criticality": "critical"},       # wrong owner  # i18n: data
               "invoice": {"team": "Faturalama", "criticality": "important"}}
    before = ownership.alert_plan(report, catalog)
    sent = {row["service"]: group["team"] for group in before["teams"] for row in group["services"]}
    check(tr('hatalı katalog: billing uyarısı Ödemeler ekibine gidiyordu'), sent.get("billing") == "Ödemeler")
    held = dict(catalog, billing=dict(catalog["billing"], team=None))  # first response: hold the owner
    during = ownership.alert_plan(report, held)
    sent = {row["service"]: group["team"] for group in during["teams"] for row in group["services"]}
    check(tr('sahiplik askıya alınınca billing hiçbir ekibe gönderilmedi, incelemeye düştü'),
          "billing" not in sent and "billing" in during["unowned"] and sent.get("invoice") == "Faturalama")
    fixed = dict(catalog, billing=dict(catalog["billing"], team="Faturalama"))
    after = ownership.alert_plan(report, fixed)
    groups = {group["team"]: [row["service"] for row in group["services"]] for group in after["teams"]}
    check(tr('katalog düzeltilince iki servis tek Faturalama taslağında'), groups == {"Faturalama": ["billing", "invoice"]})


def alarms(check):
    produced = set(observability.ALERT_ACTIONS)
    sample = observability.summarize([], 1_000, {"state": "unknown"})["alerts"]
    check(tr('her alarmın yazılı bir sonraki adımı var'),
          set(sample) <= produced and {"interrupted", "open", "half-open"} <= produced,
          f"{len(produced)} alarm")


SCENARIOS = ((tr('1 · Zaman aşımı'), timeout), (tr('2 · Bozuk önbellek'), cache), (tr('3 · Kota belirsizliği'), budget),
             (tr('4 · Yanlış ekip bildirimi'), wrong_team))


def run():
    results = []
    for title, scenario in SCENARIOS + ((tr('Alarm eylemleri'), None),):
        print(title)
        checks = []

        def check(name, ok, detail=""):
            checks.append(dict(name=name, passed=bool(ok), detail=detail))
            print(f"  {'✓' if ok else '✗'} {name}" + (f" · {detail}" if detail else ""))

        if scenario is None:
            alarms(check)
        else:
            with tempfile.TemporaryDirectory(prefix="archguard-incident-") as tmp:
                try:
                    scenario(Path(tmp), check)
                except Exception as error:  # noqa: BLE001 - a crash is a failed scenario
                    check(tr('senaryo hatasız tamamlandı'), False, f"{type(error).__name__}: {error}")
        results.append(dict(scenario=title, checks=checks, passed=all(c["passed"] for c in checks)))
    report = dict(version=1, at=int(time.time()), scenarios=results, passed=all(r["passed"] for r in results))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    total = sum(len(r["checks"]) for r in results)
    print(tr('Sonuç · {0}/{1} kontrol · {2}', sum(c['passed'] for r in results for c in r['checks']), total, OUT))
    return report


if __name__ == "__main__":
    sys.exit(0 if run()["passed"] else 1)
