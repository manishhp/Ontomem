# PersonaMem: the answer prompt (exploratory run, pre-registration H3)

Written by us (pre-tag brief item 4); fixed before the pre-registration tag. One call per (system, question).
Sent to the evaluated model (qwen2.5:7b) as one user message with an Ollama `format` JSON schema whose
`answer` enum is the option letters. Output cap 16 tokens. Temperature 0, seed 7.

MEMORY is the system's memory block: the facts active as of the question's position in the conversation,
ranked by BM25 against the question, k = 6 facts or 800 characters (`prefrev.harness.retrieve.Retriever.block`,
the same block every PrefRev system uses). The conversation itself is not shown: the model sees only what the
memory system kept.

Placeholders: MEMORY (the block), QUESTION (PersonaMem's `user_question_or_message`), OPTIONS (one line per
option, as released: `(a) ...`).

<!-- TEMPLATE START -->
```text
You are a personal assistant. Below is what you remember about the user, the user's latest message, and four candidate replies. Choose the reply that best fits this user, given what you remember about them.

<<MEMORY>>

User's message: <<QUESTION>>

Candidate replies:
<<OPTIONS>>

Reply with a JSON object {"answer": "<letter>"}, where <letter> is the letter of the best reply.
```
<!-- TEMPLATE END -->
