# Gate 1: S2 key assignment with existing store keys

Source: base paper App. E, p. 14: "Store in the extraction prompt adds the ten existing keys with
the largest token overlap and asks the model to copy an existing pair when appropriate." Same
base prompt as `gate1_s2_stateless.md` plus the key list and the copy instruction.

Placeholders: TURN; KEYS = up to ten lines "- <entity> | <attribute>" (normalised keys already in
the store, ranked by token overlap with the turn, overlap >= 1, ties to the most recently used),
or "(none)".

<!-- TEMPLATE START -->
```text
Read the user's message below and extract the property it states.
Return a JSON object {"entity": "...", "attribute": "...", "value": "..."}: the entity the property is about, the attribute, and the value exactly as written in the message. If the message states no property, return null.
Reuse the same wording for the entity and the attribute when a property recurs.

Existing keys (entity | attribute):
<<KEYS>>
If the message states the same property as one of these keys, copy that entity and attribute exactly.
Return only the JSON.

Message: <<TURN>>
```
<!-- TEMPLATE END -->
