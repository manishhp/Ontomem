# S1: Mem0 update message wrapper

Source: Mem0 (mem0ai/mem0) release v1.0.11, commit `144627c4ce5bc4db6acac17cbd158065f2b27a8d`, file `mem0/configs/prompts.py`
(https://github.com/mem0ai/mem0/blob/144627c4ce5bc4db6acac17cbd158065f2b27a8d/mem0/configs/prompts.py). Licence: Apache License 2.0; © Mem0 authors; a copy of the licence at that commit is `LICENSE-mem0.txt` in this folder. Copied
verbatim; the only edits are named below. v1.0.11 is the last 1.x release; its `Memory.add` (`mem0/memory/main.py`)
runs the extract → search (limit=5) → update path with ADD / UPDATE / DELETE / NONE that the base paper's
"Mem0-shaped" updater describes (App. B, p. 12). Mem0 2.x replaced that path with an ADD-only additive prompt.

The f-string returned by `get_update_memory_messages(retrieved_old_memory_dict, response_content,
custom_update_memory_prompt)`, sent as the only (user) message, Ollama `format: "json"`.

Edits: the f-string fields become placeholders; `{{`/`}}` are written as `{`/`}`; whitespace is kept.

Placeholders: PROMPT (`s1_mem0_update.md`, or that plus `s1_rules_addendum.md` for S1-rules); MEMORY_PART
(`s1_mem0_memory_part.md` or `s1_mem0_memory_empty.md`); NEW_FACTS (Python `str()` of the list of extracted fact
strings, as Mem0 formats it).

<!-- TEMPLATE START -->
```text
<<PROMPT>>

    <<MEMORY_PART>>

    The new retrieved facts are mentioned in the triple backticks. You have to analyze the new retrieved facts and determine whether these facts should be added, updated, or deleted in the memory.

    ```
    <<NEW_FACTS>>
    ```

    You must return your response in the following JSON structure only:

    {
        "memory" : [
            {
                "id" : "<ID of the memory>",                # Use existing ID for updates/deletes, or new ID for additions
                "text" : "<Content of the memory>",         # Content of the memory
                "event" : "<Operation to be performed>",    # Must be "ADD", "UPDATE", "DELETE", or "NONE"
                "old_memory" : "<Old memory content>"       # Required only if the event is "UPDATE"
            },
            ...
        ]
    }

    Follow the instruction mentioned below:
    - Do not return anything from the custom few shot prompts provided above.
    - If the current memory is empty, then you have to add the new retrieved facts to the memory.
    - You should return the updated memory in only JSON format as shown below. The memory key should be the same if no changes are made.
    - If there is an addition, generate a new key and add the new memory corresponding to it.
    - If there is a deletion, the memory key-value pair should be removed from the memory.
    - If there is an update, the ID key should remain the same and only the value needs to be updated.

    Do not return anything except the JSON format.
    
```
<!-- TEMPLATE END -->
