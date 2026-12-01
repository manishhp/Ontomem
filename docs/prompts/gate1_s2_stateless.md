# Gate 1: S2 stateless key assignment

Source: base paper App. E, p. 14: "For each turn the model returns an entity, attribute, and value
and is instructed to reuse the same wording when a property recurs; the normalized (entity,
attribute) pair becomes the key for the sentence carrying that value." No verbatim prompt is
published (card §6); this one is built from that description. Output cap 32 tokens (App. F,
p. 15). No JSON schema or `format` constraint.

Placeholder: TURN (one user turn).

<!-- TEMPLATE START -->
```text
Read the user's message below and extract the property it states.
Return a JSON object {"entity": "...", "attribute": "...", "value": "..."}: the entity the property is about, the attribute, and the value exactly as written in the message. If the message states no property, return null.
Reuse the same wording for the entity and the attribute when a property recurs.
Return only the JSON.

Message: <<TURN>>
```
<!-- TEMPLATE END -->
