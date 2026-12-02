# F5: shared field extraction (S3, S4, S4-lookup)

Written by us (F5). One call per ingested turn; its output is shared by S3, S4 and S4-lookup, so those
systems differ only in how the concept part of the key is formed. Sent as one user message with an Ollama
`format` JSON schema (`prefrev.harness.fields.SCHEMA`): every field is required, and holder, aspect, intent,
context, polarity and strength are enums. Output cap 96 tokens.

The value sets are the slot-key parts of the store (`src/prefrev/ontology/prefs.ttl`); no ontology concept
or label is shown. strength maps weak → 0.4, moderate → 0.7, strong → 1.0. Polarity and strength are the
fact's value, not part of the key.

Placeholder: TURN (the turn text).

<!-- TEMPLATE START -->
```text
Read one message that a user wrote to their assistant. Decide whether it states a preference: a like or dislike, a past experience they enjoyed or disliked, or a wish or plan. The preference may be the user's own or that of someone close to them. If it does, fill in the fields.

- is_preference: true or false.
- holder: whose preference it is: self (the user), partner, child, parent, friend or colleague.
- concept_phrase: the words of the message that name the thing the preference is about, copied exactly as written, without words about its aspect or context.
- aspect: what about the thing: general (the thing itself), price, quality, timing (when or how often) or place (where).
- intent: standing (an ongoing taste), past (a past experience) or plan (a wish, intention or purchase).
- context: the situation the preference is limited to: any (no limit), home, work, travel or social (with other people).
- polarity: likes or dislikes.
- strength: weak, moderate or strong.

If is_preference is false, set concept_phrase to "" and the other fields to: holder self, aspect general, intent standing, context any, polarity likes, strength moderate.
Reply with the JSON object only.

Message: <<TURN>>
```
<!-- TEMPLATE END -->
