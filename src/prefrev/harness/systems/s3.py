"""S3: flat typed fields (holder, aspect, intent, context) plus the normalised concept phrase. No ontology."""
from .base import ingest_keyed, s3_key


def run(user, ctx):
    def key(t):
        f = ctx.fields[t["sid"]]
        k = s3_key(f)
        return k, {"status": "key" if k else ("no_key" if f.status in ("ok", "gold") else f.status), "fields": f.as_dict()}
    return ingest_keyed(user, key)
