"""S0: no update resolution. Every turn is a keyless fact; nothing is ever closed."""
from .base import ingest_keyed


def run(user, ctx):
    return ingest_keyed(user, lambda t: (None, {"status": "keyless"}))
