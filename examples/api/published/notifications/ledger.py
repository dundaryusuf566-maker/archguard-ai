import httpx


def status():
    return httpx.get("https://ledger.test/entries/42")
