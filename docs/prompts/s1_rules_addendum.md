# S1-rules: when two facts are the same memory (ours)

Written by us (F5), not from Mem0. S1-rules sends Mem0's update prompt with this paragraph appended: PROMPT in
`s1_mem0_update_wrapper.md` = `s1_mem0_update.md` + "\n\n" + this template (Mem0's `custom_update_memory_prompt`
replaces the default prompt, so the default is kept and extended). It states in plain words the five parts of
the slot key (holder, concept, aspect, intent, context) without naming any ontology concept.

No placeholders.

<!-- TEMPLATE START -->
```text
When are two facts the same memory? Only when all five of these match:
1. The same person: the user, or the same other person (for example the user's partner, a child, a parent, a friend or a colleague).
2. The same thing: the same item, activity or category. A broader or a narrower thing is a different thing.
3. The same aspect of it: the thing in general, or specifically its price, its quality, its timing or its place.
4. The same kind of statement: an ongoing taste, a past experience, or a wish or plan.
5. The same context: everywhere, or only at home, at work, while travelling, or with other people.
If any of the five differ, the new fact is a different memory: ADD it and leave the old memory unchanged. Use UPDATE or DELETE only on an old memory that is the same memory as the new fact.
```
<!-- TEMPLATE END -->
