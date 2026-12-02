# F5: S4 concept chooser

Written by us (F5). One call per turn that the shared field extraction (`f5_fields.md`) marks as a preference
with a non-empty concept phrase. Sent as one user message with an Ollama `format` JSON schema whose
`concept` enum is the shortlist's ids plus `NONE`. Output cap 16 tokens. NONE → the S3 key (phrase).

**Shortlist** (`prefrev.harness.systems.s4.shortlist`): 10 unique concepts out of every concept in the
scheme, interleaving two rankings, embedding first:
- nomic-embed-text cosine between `search_query: <phrase>` and `search_document: <label>` for each prefLabel
  and altLabel; a concept scores its best label (nomic's documented task prefixes);
- BM25 (rank-bm25 Okapi) over each concept's labels as one document; only hits with a positive score.

Each line shows the id (the concept's local name), its prefLabel, its altLabels and its broader concepts'
prefLabels, so the model can tell a concept from a narrower one.

Placeholders: TURN (the turn text), PHRASE (the extracted concept phrase), CONCEPTS (one line per shortlisted
concept: `- <id>: <prefLabel> (also: <altLabels>) [under: <broader prefLabels>]`; the parts in parentheses
and brackets are left out when empty).

<!-- TEMPLATE START -->
```text
A user's message states a preference about the thing named by the phrase below. Choose the concept from the list that names that thing.
Choose the most specific concept that fits: if a concept and a narrower concept both fit, choose the narrower one. If no concept in the list fits, answer NONE.

Message: <<TURN>>
Phrase: <<PHRASE>>

Concepts:
<<CONCEPTS>>

Reply with a JSON object {"concept": "<id>"}, where <id> is one of the ids in the list, or NONE.
```
<!-- TEMPLATE END -->
