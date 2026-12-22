"""Scan queue with per-organization ordering and safe recovery (13.0.2).

One SQLite file holds every job. Jobs of the same organization run one at a time, in the order
they were queued; different organizations do not wait for each other. A job is pinned at queue
time to the commit and policy version it must analyze, so a restart never picks up newer code or
a newer policy by accident.

A running job holds a lease. When the lease runs out (the worker died or hung), the job goes back
to the queue with the same commit and policy version - unless it had started an external write
(a PR comment, a Jira card). If that write's outcome is not known, the job is never retried by
itself: it waits as "needs-reconcile" until someone checks whether the write happened.

    python ops_queue.py status [--db lab-local/ops/queue.sqlite]
    python ops_queue.py reconcile JOB --found|--not-found --by NAME
"""
from i18n import tr
import argparse
import json
import secrets
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT / "lab-local" / "ops" / "queue.sqlite"
LEASE = 300
MAX_ATTEMPTS = 3
STATES = ("queued", "running", "done", "failed", "needs-reconcile")
EXTERNAL = ("none", "started", "unknown", "done")


class Busy(Exception):
    """Another job of this organization is running."""


class Queue:
    def __init__(self, path=DEFAULT, clock=time.time):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.db = sqlite3.connect(path, timeout=15, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, seq INTEGER NOT NULL, org TEXT NOT NULL, repo TEXT NOT NULL,
            commit_id TEXT NOT NULL, policy INTEGER, state TEXT NOT NULL, worker TEXT, lease REAL,
            attempts INTEGER NOT NULL DEFAULT 0, external TEXT NOT NULL DEFAULT 'none',
            note TEXT, created REAL NOT NULL, updated REAL NOT NULL)""")
        self.db.execute("CREATE TABLE IF NOT EXISTS history(job TEXT, at REAL, event TEXT, detail TEXT)")

    def close(self):
        self.db.close()

    # -- helpers
    def _tx(self):
        self.db.execute("BEGIN IMMEDIATE")

    def _event(self, job, event, detail=""):
        self.db.execute("INSERT INTO history VALUES(?,?,?,?)", (job, self.clock(), event, detail))

    def _set(self, job, **fields):
        fields["updated"] = self.clock()
        names = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE jobs SET {names} WHERE id=?", (*fields.values(), job))

    def get(self, job):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        if row is None:
            raise KeyError(tr('İş bulunamadı: {0}', job))
        names = [c[0] for c in self.db.execute("SELECT * FROM jobs LIMIT 0").description]
        return dict(zip(names, row))

    def jobs(self, org=None):
        rows = self.db.execute("SELECT id FROM jobs" + (" WHERE org=?" if org else "") + " ORDER BY seq",
                               (org,) if org else ()).fetchall()
        return [self.get(job) for job, in rows]

    def history(self, job):
        return [dict(at=at, event=e, detail=d) for at, e, d in
                self.db.execute("SELECT at, event, detail FROM history WHERE job=? ORDER BY rowid", (job,))]

    # -- operations
    def enqueue(self, org, repo, commit, policy):
        """Queue a scan pinned to one commit and policy version. A waiting duplicate is reused."""
        if not (isinstance(commit, str) and len(commit) >= 7):
            raise ValueError(tr('Commit kimliği gerekli'))
        self._tx()
        try:
            same = self.db.execute("""SELECT id FROM jobs WHERE org=? AND repo=? AND commit_id=? AND
                                      policy IS ? AND state IN ('queued','running')""",
                                   (org, repo, commit, policy)).fetchone()
            if same:
                self.db.execute("COMMIT")
                return same[0]
            job = secrets.token_hex(8)
            seq = self.db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM jobs").fetchone()[0]
            now = self.clock()
            self.db.execute("INSERT INTO jobs(id,seq,org,repo,commit_id,policy,state,created,updated) "
                            "VALUES(?,?,?,?,?,?,'queued',?,?)", (job, seq, org, repo, commit, policy, now, now))
            self._event(job, "queued", tr("{0} · politika {1}", commit[:12], policy))
            self.db.execute("COMMIT")
            return job
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def expire(self):
        """Handle running jobs whose lease ran out. Returns {job: new state}."""
        now, changed = self.clock(), {}
        for job, external, attempts in self.db.execute(
                "SELECT id, external, attempts FROM jobs WHERE state='running' AND lease<?", (now,)).fetchall():
            if external in ("started", "unknown"):
                # The write may have happened. Repeating it could post twice.
                self._set(job, state="needs-reconcile", worker=None, lease=None, external="unknown",
                          note=tr('süre doldu; dış yazmanın sonucu bilinmiyor'))
                state = "needs-reconcile"
            elif attempts >= MAX_ATTEMPTS:
                self._set(job, state="failed", worker=None, lease=None, note=tr('{0} denemede bitmedi', attempts))
                state = "failed"
            else:
                self._set(job, state="queued", worker=None, lease=None, note=tr('süre doldu; aynı commit ile yeniden'))
                state = "queued"
            self._event(job, "expired", state)
            changed[job] = state
        return changed

    def claim(self, org, worker, lease=LEASE):
        """Take the oldest waiting job of ``org``. Raises Busy while one of its jobs runs or waits for a check."""
        self._tx()
        try:
            self.expire()
            blocking = self.db.execute("""SELECT id, state FROM jobs WHERE org=? AND
                                          state IN ('running','needs-reconcile') ORDER BY seq LIMIT 1""",
                                       (org,)).fetchone()
            if blocking:
                self.db.execute("COMMIT")
                raise Busy(tr('{0}: {1} işi {2}', org, blocking[0], blocking[1]))
            row = self.db.execute("SELECT id, attempts FROM jobs WHERE org=? AND state='queued' "
                                  "ORDER BY seq LIMIT 1", (org,)).fetchone()
            if row is None:
                self.db.execute("COMMIT")
                return None
            job, attempts = row
            self._set(job, state="running", worker=worker, lease=self.clock() + lease, attempts=attempts + 1)
            self._event(job, "claimed", worker)
            self.db.execute("COMMIT")
            return self.get(job)
        except Busy:
            raise
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def _owned(self, job, worker):
        current = self.get(job)
        if current["state"] != "running" or current["worker"] != worker or current["lease"] < self.clock():
            raise PermissionError(tr('{0} artık bu işçide değil ({1})', job, current['state']))
        return current

    def begin_external(self, job, worker, gate=None):
        """Call right before an external write. ``gate`` (e.g. quota.allow) may refuse it."""
        self._tx()
        try:
            self._owned(job, worker)
            if gate is not None:
                gate()
            self._set(job, external="started")
            self._event(job, "external-started")
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def end_external(self, job, worker, known=True):
        self._tx()
        try:
            self._owned(job, worker)
            self._set(job, external="done" if known else "unknown")
            self._event(job, "external-done" if known else "external-unknown")
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def complete(self, job, worker):
        self._tx()
        try:
            current = self._owned(job, worker)
            if current["external"] == "unknown":
                self._set(job, state="needs-reconcile", worker=None, lease=None,
                          note=tr('dış yazmanın sonucu bilinmiyor'))
                self._event(job, "needs-reconcile")
            else:
                self._set(job, state="done", worker=None, lease=None)
                self._event(job, "done")
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def fail(self, job, worker, reason):
        self._tx()
        try:
            current = self._owned(job, worker)
            if current["external"] in ("started", "unknown"):
                self._set(job, state="needs-reconcile", worker=None, lease=None, external="unknown", note=reason)
            else:
                retry = current["attempts"] < MAX_ATTEMPTS
                self._set(job, state="queued" if retry else "failed", worker=None, lease=None, note=reason)
            self._event(job, "failed", reason)
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def reconcile(self, job, found, by):
        """Someone checked the external system. Found: the write happened, the job is done.
        Not found: the job may run again, still pinned to its commit and policy version."""
        if not by:
            raise ValueError(tr('Kontrol eden kişi gerekli'))
        self._tx()
        try:
            current = self.get(job)
            if current["state"] != "needs-reconcile":
                raise ValueError(tr('{0} kontrol beklemiyor ({1})', job, current['state']))
            if found:
                self._set(job, state="done", external="done", note=tr('yazma bulundu · {0}', by))
            else:
                self._set(job, state="queued", external="none", note=tr('yazma bulunamadı · {0}', by))
            self._event(job, "reconciled", f"{tr('bulundu') if found else tr('bulunamadı')} · {by}")
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def mark_restored(self):
        """After a restore from backup nothing that was in flight may write again by itself."""
        self._tx()
        try:
            changed = []
            for job, external in self.db.execute(
                    "SELECT id, external FROM jobs WHERE state='running'").fetchall():
                if external in ("started", "unknown"):
                    self._set(job, state="needs-reconcile", worker=None, lease=None, external="unknown",
                              note=tr('yedekten geri yüklendi; dış yazma kontrol edilmeli'))
                else:
                    self._set(job, state="queued", worker=None, lease=None, note=tr('yedekten geri yüklendi'))
                self._event(job, "restored")
                changed.append(job)
            self.db.execute("COMMIT")
            return changed
        except BaseException:
            self.db.execute("ROLLBACK")
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--db", type=Path, default=DEFAULT)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    fix = sub.add_parser("reconcile")
    fix.add_argument("job")
    choice = fix.add_mutually_exclusive_group(required=True)
    choice.add_argument("--found", action="store_true")
    choice.add_argument("--not-found", action="store_true")
    fix.add_argument("--by", required=True)
    args = parser.parse_args(argv)
    queue = Queue(args.db)
    try:
        if args.command == "reconcile":
            queue.reconcile(args.job, args.found, args.by)
        queue._tx()
        queue.expire()
        queue.db.execute("COMMIT")
        rows = queue.jobs()
        for row in rows:
            print(tr('  {0} · {1} · {2} · {3} · politika {4} · {5} · dış yazma {6}', row['id'], row['org'], row['repo'], row['commit_id'][:12], row['policy'], row['state'], row['external'])
                  + (f" · {row['note']}" if row["note"] else ""))
        waiting = sum(r["state"] == "needs-reconcile" for r in rows)
        print(tr('Sonuç · {0} iş · kontrol bekleyen {1}', len(rows), waiting))
        return 1 if waiting else 0
    except (ValueError, KeyError) as error:
        print(error, file=sys.stderr)
        return 2
    finally:
        queue.close()


if __name__ == "__main__":
    sys.exit(main())
