"""Bounded retries for local scans only. The caller holds the vault write lock."""
from contextvars import ContextVar
import math
import secrets
import subprocess
import time

command_timeout = ContextVar("command_timeout", default=None)
DELAYS = (.15, .45)
THRESHOLD = 3
COOLDOWN = 60


class Paused(Exception):
    def __init__(self, seconds):
        self.seconds = seconds


def transient(exc):
    if isinstance(exc, ValueError) and exc.__cause__ is not None:
        exc = exc.__cause__
    return isinstance(exc, (TimeoutError, BlockingIOError, InterruptedError,
                            ConnectionError, subprocess.TimeoutExpired))


def status(vault):
    state = vault.read("recovery", "scan") or {}
    remaining = max(0, math.ceil(state.get("until", 0) - vault.clock()))
    phase = "open" if remaining else "half-open" if state.get("until") else "closed"
    return dict(circuit=phase, retryAfter=remaining, failures=state.get("failures", 0),
                interrupted=bool(state.get("pending")))


def reserve(vault, metrics):
    state = status(vault)
    if state["retryAfter"]:
        raise Paused(state["retryAfter"])
    item = secrets.token_hex(16)
    metrics.update(restarted=state["interrupted"], attempts=0, repairs=0,
                   probe=state["circuit"] == "half-open")
    # Only the intent survives process termination. No partial report is committed.
    vault.write("recovery", "scan", dict(pending=item, failures=state["failures"],
                                       until=vault.clock() if metrics["probe"] else 0))
    vault.db.commit()
    vault.db.execute("BEGIN IMMEDIATE")
    # Another authorized worker may have won the lock between transactions.
    if (vault.read("recovery", "scan") or {}).get("pending") != item:
        raise Paused(1)
    return item, state["failures"]


def run(vault, item, metrics):
    delays = () if metrics["probe"] else DELAYS
    token = command_timeout.set(120)
    try:
        for attempt in range(len(delays)+1):
            metrics["attempts"] += 1
            metrics["repairs"] = 0
            vault.db.execute("SAVEPOINT analysis")
            try:
                result = vault.dispatch("scan", item, metrics=metrics)
            except Exception as exc:
                vault.db.execute("ROLLBACK TO analysis")
                vault.db.execute("RELEASE analysis")
                if not transient(exc) or attempt == len(delays):
                    raise
                time.sleep(delays[attempt])
            else:
                vault.db.execute("RELEASE analysis")
                return result
    finally:
        command_timeout.reset(token)


def finish(vault, failures, exc=None):
    if exc is not None and transient(exc):
        failures += 1
        until = vault.clock() + COOLDOWN if failures >= THRESHOLD else 0
        vault.write("recovery", "scan", dict(failures=failures, until=until))
    else:
        vault.db.execute("DELETE FROM data WHERE kind='recovery' AND id=?",
                         (vault.index("recovery", "scan"),))


class ScanCache:
    def __init__(self, vault, metrics):
        self.vault = vault
        self.metrics = metrics

    def read(self, kind, key):
        from cryptography.exceptions import InvalidTag
        if kind != "cache":
            raise PermissionError()
        try:
            return self.vault.read(kind, key)
        except (InvalidTag, ValueError, TypeError):
            # A miss forces a fresh source scan. Replacement is transactional.
            self.metrics["repairs"] += 1
            return None

    def write(self, kind, key, value):
        if kind != "cache":
            raise PermissionError()
        self.vault.write(kind, key, value)
