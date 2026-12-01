# Gate 1: answer-span labelling (LongMemEval knowledge-update)

Source: base paper App. E, p. 14: "qwen2:7b is asked once per annotated turn to copy, verbatim
and in at most eight words, the span that answered the question at that time." The instruction
sentence below is the paper's wording. Output cap 32 tokens (App. F, p. 15). No JSON schema.

Placeholders: QUESTION, QUESTION_DATE, TURN_DATE, TURN.

<!-- TEMPLATE START -->
```text
Question (asked on <<QUESTION_DATE>>): <<QUESTION>>

Message the user wrote on <<TURN_DATE>>:
<<TURN>>

Copy, verbatim and in at most eight words, the span that answered the question at that time. Reply with the span only.
```
<!-- TEMPLATE END -->
