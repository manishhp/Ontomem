# S1: Mem0 current-memory block (non-empty)

Source: Mem0 (mem0ai/mem0) release v1.0.11, commit `144627c4ce5bc4db6acac17cbd158065f2b27a8d`, file `mem0/configs/prompts.py`
(https://github.com/mem0ai/mem0/blob/144627c4ce5bc4db6acac17cbd158065f2b27a8d/mem0/configs/prompts.py). Licence: Apache License 2.0; © Mem0 authors; a copy of the licence at that commit is `LICENSE-mem0.txt` in this folder. Copied
verbatim; the only edits are named below. v1.0.11 is the last 1.x release; its `Memory.add` (`mem0/memory/main.py`)
runs the extract → search (limit=5) → update path with ADD / UPDATE / DELETE / NONE that the base paper's
"Mem0-shaped" updater describes (App. B, p. 12). Mem0 2.x replaced that path with an ADD-only additive prompt.

`current_memory_part` when `retrieved_old_memory_dict` is non-empty (inside `get_update_memory_messages`).

Edits: `{retrieved_old_memory_dict}` becomes MEMORY: Python `str()` of the list of `{'id': '<n>', 'text': ...}`
dicts, ids renumbered "0", "1", ... as Mem0's `temp_uuid_mapping` does.

Placeholder: MEMORY.

<!-- TEMPLATE START -->
```text

    Below is the current content of my memory which I have collected till now. You have to update it in the following format only:

    ```
    <<MEMORY>>
    ```

    
```
<!-- TEMPLATE END -->
