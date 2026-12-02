# F5/F6: shared field extraction, revision 1 (S3, S4, S4-lookup)

Revision 1 of our pipeline, made on dev (F6 item 4; notebook 2026-12-02). Revision 0 is `f5_fields.md`,
used by the F5 pilot run. Changes from revision 0, nothing else:

- a one-line definition of every field value; illustrative wordings come from the train pools only;
- 6 fixed examples: `random.Random(7).sample` of 6 train statements sorted by sid
  (`prefrev.harness.fields.examples_text`), each answered with its gold labels. A test checks that the
  examples below equal that draw. Nothing from dev or test.

Call details as in revision 0: one user message, Ollama `format` JSON schema
(`prefrev.harness.fields.SCHEMA`), output cap 96 tokens; strength maps weak → 0.4, moderate → 0.7,
strong → 1.0. The S1 and S2 prompts are unchanged.

Placeholder: TURN (the turn text).

<!-- TEMPLATE START -->
```text
Read one message that a user wrote to their assistant. Decide whether it states a preference: a like or dislike, a past experience they enjoyed or disliked, or a wish or plan. The preference may be the user's own or that of someone close to them. If it does, fill in the fields.

- is_preference: true or false.
  - true: the message says what someone likes, dislikes, enjoyed, was let down by, wants or plans.
  - false: small talk, thanks, questions or requests with no preference.
- holder: whose preference it is.
  - self: the user who wrote the message.
  - partner: the user's romantic partner, e.g. wife or husband.
  - child: the user's child, e.g. son or daughter.
  - parent: the user's parent, e.g. mom or dad.
  - friend: a friend of the user, e.g. a best friend or buddy.
  - colleague: someone the user works with, e.g. a coworker.
- concept_phrase: the words of the message that name the thing the preference is about, copied exactly as written, without words about its aspect or context.
- aspect: what about the thing the preference concerns.
  - general: the thing itself.
  - price: what it costs, e.g. the cost of it.
  - quality: how good or high-end it is.
  - timing: a time of day or week when it happens, e.g. late at night or early in the morning.
  - place: where to get or do it, e.g. the venues for it.
- intent: what kind of preference it is.
  - standing: an ongoing taste, true in general.
  - past: how one past experience of it went.
  - plan: an intention or wish about the future, e.g. wanting more or less of it.
- context: the situation the preference is limited to.
  - any: no situation is named.
  - home: at home.
  - work: at work.
  - travel: on trips or while travelling.
  - social: with other people, e.g. with friends or at parties.
- polarity: the direction of the preference.
  - likes: positive: likes, enjoys, wants more of, enjoyed it.
  - dislikes: negative: dislikes, avoids, wants less of, was let down by it.
- strength: how strongly it is stated.
  - weak: hedged, e.g. kind of or somewhat.
  - moderate: plain, e.g. really or genuinely.
  - strong: emphatic, e.g. absolutely or totally.

If is_preference is false, set concept_phrase to "" and the other fields to: holder self, aspect general, intent standing, context any, polarity likes, strength moderate.

Examples:

Message: Never mind, I figured it out.
JSON: {"is_preference": false, "holder": "self", "concept_phrase": "", "aspect": "general", "intent": "standing", "context": "any", "polarity": "likes", "strength": "moderate"}

Message: Honestly, I genuinely hate family gatherings on trips.
JSON: {"is_preference": true, "holder": "self", "concept_phrase": "family gatherings", "aspect": "general", "intent": "standing", "context": "travel", "polarity": "dislikes", "strength": "moderate"}

Message: I'm absolutely planning to get into mountain getaways at work soon.
JSON: {"is_preference": true, "holder": "self", "concept_phrase": "mountain getaways", "aspect": "general", "intent": "plan", "context": "work", "polarity": "likes", "strength": "strong"}

Message: Thanks, that's helpful.
JSON: {"is_preference": false, "holder": "self", "concept_phrase": "", "aspect": "general", "intent": "standing", "context": "any", "polarity": "likes", "strength": "moderate"}

Message: You should know that I kind of love textbooks.
JSON: {"is_preference": true, "holder": "self", "concept_phrase": "textbooks", "aspect": "general", "intent": "standing", "context": "any", "polarity": "likes", "strength": "weak"}

Message: Honestly, my son really enjoys jazz tunes when at home.
JSON: {"is_preference": true, "holder": "child", "concept_phrase": "jazz tunes", "aspect": "general", "intent": "standing", "context": "home", "polarity": "likes", "strength": "moderate"}

Reply with the JSON object only.

Message: <<TURN>>
```
<!-- TEMPLATE END -->
