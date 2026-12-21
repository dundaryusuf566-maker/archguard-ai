"""Local scan telemetry. Only allowlisted aggregate data leaves the vault."""
from i18n import tr
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys
import threading
import time

import archguard

WINDOW = 86400
MAX_SCANS = 100
# 13.0.5: every alarm the panel can show has one concrete next step. docs/Olay-Kilavuzu.md has the detail.
ALERT_ACTIONS = {
    "quota_near": tr("Yeni canlı işi ertele; kalan bütçeyi 'python quota.py status' ile izle."),
    "quota_stop": tr('Canlı işler durdu. Pencere yenilenene kadar yalnızca yerel tarama yap.'),
    "quota_unknown": tr('Sayaç okunamadı; dış işlem başlatma. Sayacı ve automation.json dosyasını onar (Olay-Kilavuzu §3).'),
    "empty": tr('Son 24 saatte tarama yok. Hattın ve zamanlanmış görevin çalıştığını kontrol et.'),
    "failure": tr('Son tarama hata verdi. Denetim kaydındaki nedeni oku; geçiciyse kendiliğinden yeniden denenir (Olay-Kilavuzu §1).'),
    "slow": tr("Tarama ortancanın iki katından yavaş. 'python tools/load_profile.py' ile hedeflerle karşılaştır."),
    "memory_unknown": tr("Bellek ölçülemiyor. Ölçüm için 'python tools/project.py perf' kur."),
    "memory": tr("Bellek 1 GiB'ı aştı. Çalışma alanını böl veya işçi sayısını düşür."),
    "repeated": tr('Son beş taramanın ikisi hata verdi. Yeni iş ekleme; kök nedeni bul (Olay-Kilavuzu §1).'),
    "interrupted": tr("Yarım kalan tarama var. Bir sonraki tarama aynı commit ile yeniden başlar; dış yazma yapılmışsa 'python ops_queue.py status' ile kontrol et."),
    "open": tr('Devre açık: art arda geçici hata. Bekleme süresi dolunca tek deneme yapılır (Olay-Kilavuzu §1).'),
    "half-open": tr('Devre deneme durumunda. Sıradaki tarama başarılı olursa normale döner.'),
}


def next_steps(alerts):
    """The action for each alarm, in order. An alarm without a written action is a defect."""
    return [dict(alert=name, action=ALERT_ACTIONS[name]) for name in alerts]


@contextmanager
def measure(metrics):
    """Collect timing even when the analyzer raises. Memory sampling is optional."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / ".ci-bin/perf"))
    try:
        import psutil
    except ImportError:
        psutil = None
    finally:
        sys.path.pop(0)
    done = threading.Event()
    peak = None

    def sample():
        nonlocal peak
        try:
            current = psutil.Process()
            while True:
                size = current.memory_info().rss
                for proc in current.children(recursive=True):
                    try:
                        size += proc.memory_info().rss
                    except psutil.Error:
                        continue
                peak = max(peak or 0, size)
                if done.wait(.1):
                    return
        except (psutil.Error, OSError):
            peak = None

    if psutil:
        thread = threading.Thread(target=sample, daemon=True)
        thread.start()
    start, cpu = time.perf_counter(), time.process_time()
    try:
        yield
    finally:
        metrics.update(ms=round((time.perf_counter()-start)*1000, 2),
                       cpu=round((time.process_time()-cpu)*1000, 2))
        done.set()
        if psutil:
            thread.join()
        metrics["rss"] = round(peak/1048576, 1) if peak is not None else None


def budget(file, now):
    try:
        def number(name, field):
            path = file(name)
            obj = json.loads(path.read_bytes(), object_pairs_hook=archguard.unique_keys)
            value = obj[field]
            if type(value) is not int or not 0 <= value < 2**53:
                raise ValueError()
            return value, int(path.stat().st_mtime)

        limit, _ = number("automation.json", "requestLimit")
        used, stamp = number("automation-state.json", "requests")
        if not limit or not 0 <= now-stamp < WINDOW:
            raise ValueError()
    except (OSError, KeyError, TypeError, ValueError):
        return {"state": "unknown"}
    left = max(0, (3*limit-1)//4-used)
    state = "stop" if not left else "near" if 10*used >= 7*limit else "ok"
    return dict(state=state, used=used, limit=limit, remaining=left, at=stamp)


def summarize(events, now, quota):
    rows = []
    for e in events:
        if e["at"] <= now-WINDOW or e["at"] > now or "metrics" not in e:
            continue
        m = e["metrics"]
        rows.append(dict(at=e["at"], outcome=m["outcome"], ms=m["ms"], cpu=m["cpu"],
                         rss=m["rss"], hits=m.get("hits", 0), misses=m.get("misses", 0),
                         retries=max(0, m.get("attempts", 1)-1), repairs=m.get("repairs", 0),
                         restarted=m.get("restarted", False), probe=m.get("probe", False)))
    rows = rows[-MAX_SCANS:]
    ok = [r for r in rows if r["outcome"] != "error"]
    durations = sorted(r["ms"] for r in ok)
    hits = sum(r["hits"] for r in ok)
    lookups = hits + sum(r["misses"] for r in ok)
    alerts = []
    if quota["state"] in ("near", "stop", "unknown"):
        alerts.append("quota_" + quota["state"])
    if not rows:
        alerts.append("empty")
    elif rows[-1]["outcome"] == "error":
        alerts.append("failure")
    elif len(ok) >= 4 and ok[-1]["ms"] >= max(1000, 2 * median([r["ms"] for r in ok[-11:-1]])):
        alerts.append("slow")
    if rows and rows[-1]["rss"] is None:
        alerts.append("memory_unknown")
    elif rows and rows[-1]["rss"] >= 1024:
        alerts.append("memory")
    if len(rows) >= 3 and sum(r["outcome"] == "error" for r in rows[-5:]) >= 2:
        alerts.append("repeated")
    return dict(at=now, scans=len(rows), errors=len(rows)-len(ok),
                flagged=sum(r["outcome"] == "finding" for r in ok),
                p95=durations[ceil(.95*len(ok))-1] if ok else None,
                peak=max((r["rss"] for r in rows if r["rss"] is not None), default=None),
                cache=round(100*hits/lookups, 1) if lookups else None,
                alerts=alerts, quota=quota, rows=rows)


def timestamp(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%d.%m.%Y · %H:%M:%S UTC")
