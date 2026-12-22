"""Separate, dated quota sources (13.0.3).

Four budgets limit live work, and each is measured somewhere else:

    local      ArchGuard's own request budget (automation.json + automation-state.json)
    forge      Forge invocation reservation on the Atlassian site
    pipelines  Bitbucket build minutes
    rovo       Rovo credits

Only "local" is measured by this tool. The other three are copied by a person from the vendor's
page into lab-local/quota.json, with the time they were read (template:
examples/quota.example.json). A source that was never read, or was read too long ago, is
"bilinmiyor" - never zero. A live job names the sources it uses and starts only if every one of
them is known, fresh and below 75% of its limit.

    python quota.py status [--needs forge,rovo]
"""
from i18n import tr
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import observability

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "lab-local" / "quota.json"
SOURCES = {
    "local": dict(label=tr('Yerel istek bütçesi'), maxAge=86400, unit=tr('istek')),
    "forge": dict(label=tr('Forge çağrı rezervasyonu'), maxAge=86400, unit=tr('çağrı')),
    "pipelines": dict(label=tr('Bitbucket derleme dakikaları'), maxAge=7 * 86400, unit=tr('dakika')),
    "rovo": dict(label=tr('Rovo kredileri'), maxAge=86400, unit=tr('kredi')),
}
STATE_TEXT = {"ok": tr('uygun'), "near": tr('sınıra yakın'), "stop": tr('durdu'), "stale": tr('eski ölçüm'), "unknown": tr('bilinmiyor')}
STOP_AT = 0.75
NEAR_AT = 0.70


class QuotaRefused(RuntimeError):
    pass


def parse_time(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        return datetime.fromisoformat(value).timestamp()
    raise ValueError(tr('measuredAt eksik'))


def entry(name, data, now):
    spec = SOURCES[name]
    base = dict(source=name, label=spec["label"], unit=spec["unit"])
    try:
        used, limit = data["used"], data["limit"]
        if not all(type(v) in (int, float) and v >= 0 for v in (used, limit)) or not limit:
            raise ValueError(tr('used/limit sayı olmalı'))
        at = parse_time(data["measuredAt"])
    except (KeyError, TypeError, ValueError) as error:
        return dict(base, state="unknown", reason=tr('ölçülmedi ({0})', error) if data else tr('ölçülmedi'))
    age = now - at
    if age < 0:
        return dict(base, state="unknown", reason=tr('ölçüm zamanı gelecekte'))
    out = dict(base, used=used, limit=limit, measuredAt=int(at), by=data.get("by"))
    if age > spec["maxAge"]:
        return dict(out, state="stale", reason=tr('{0} saat önce okundu', int(age // 3600)))
    share = used / limit
    state = "stop" if share >= STOP_AT else "near" if share >= NEAR_AT else "ok"
    return dict(out, state=state, share=round(100 * share, 1))


def local_entry(now):
    value = observability.budget(lambda name: ROOT / "lab-local" / name, now)
    spec = SOURCES["local"]
    base = dict(source="local", label=spec["label"], unit=spec["unit"])
    if value["state"] == "unknown":
        return dict(base, state="unknown", reason=tr('automation.json veya güncel sayaç yok'))
    state = {"ok": "ok", "near": "near", "stop": "stop"}[value["state"]]
    return dict(base, state=state, used=value["used"], limit=value["limit"], measuredAt=value["at"],
                share=round(100 * value["used"] / value["limit"], 1))


def status(path=FILE, now=None, local=None):
    now = time.time() if now is None else now
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).is_file() else {}
    except (OSError, ValueError):
        data = {}
    rows = {"local": local if local is not None else local_entry(now)}
    for name in ("forge", "pipelines", "rovo"):
        rows[name] = entry(name, data.get(name) or {}, now)
    return rows


def allow(needs, rows):
    """Raise QuotaRefused unless every needed source is known, fresh and below the stop line."""
    problems = []
    for name in needs:
        if name not in SOURCES:
            raise ValueError(tr('Bilinmeyen kota kaynağı: {0}', name))
        row = rows[name]
        if row["state"] not in ("ok", "near"):
            problems.append(f"{row['label']}: {STATE_TEXT[row['state']]}" + (f" ({row['reason']})" if row.get("reason") else ""))
    if problems:
        raise QuotaRefused(tr('Canlı iş başlatılmadı · ') + "; ".join(problems))
    return True


def show(row):
    if row["state"] == "unknown":
        return tr('{0} · bilinmiyor · {1}', row['label'], row['reason'])
    text = f"{row['label']} · {row['used']}/{row['limit']} {row['unit']}"
    if "share" in row:
        text += f" (%{row['share']})"
    text += " · " + STATE_TEXT[row["state"]]
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["measuredAt"]))
    return text + tr(' · ölçüm {0}', when) + (f" · {row['reason']}" if row.get("reason") else "")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["status"])
    parser.add_argument("--needs", default="", help=tr('Virgülle ayrılmış kaynaklar: local,forge,pipelines,rovo'))
    parser.add_argument("--file", type=Path, default=FILE)
    args = parser.parse_args(argv)
    rows = status(args.file)
    for row in rows.values():
        print("  " + show(row))
    needs = [n for n in args.needs.split(",") if n]
    if not needs:
        return 0
    try:
        allow(needs, rows)
        print(tr('Sonuç · ') + ", ".join(needs) + tr(' için canlı iş başlatılabilir'))
        return 0
    except QuotaRefused as error:
        print(tr('Sonuç · ') + str(error))
        return 1
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
