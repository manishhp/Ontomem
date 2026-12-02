# Prompts

Each file holds one prompt template between the lines `<!-- TEMPLATE START -->` and
`<!-- TEMPLATE END -->` inside a ```text fence. Code loads the template from here
(`prefrev.prompts.load`), so this file is the prompt that runs. Placeholders look like `<<NAME>>`.
The whole template is sent as one user message.

Rule (CLAUDE.md, Gate 1 instructions): after the first real run, prompts are not changed to
pass a gate. A change that fixes clear unfaithfulness to the paper is logged in `notebook.md`
with its reason, and the first run's results are kept.

## F5 prompts (systems S0–S4)

| file | system | source |
| --- | --- | --- |
| `f5_fields.md` | S3, S4, S4-lookup (one shared call) | ours |
| `f5_s4_choose.md` | S4 concept chooser | ours |
| `s1_mem0_extract.md`, `s1_mem0_update.md`, `s1_mem0_update_wrapper.md`, `s1_mem0_memory_part.md`, `s1_mem0_memory_empty.md` | S1, S1-rules | Mem0 v1.0.11 (Apache-2.0, `LICENSE-mem0.txt`), verbatim except the named placeholders |
| `s1_rules_addendum.md` | S1-rules | ours |
| `gate1_s2_*.md` (strict), `gate1_s2_*_v2.md` (eager) | S2 | Gate 1, unchanged |

`tests/test_harness.py` checks that the Mem0 files load and render. Their match with Mem0's source was checked
once when they were copied, by parsing (not executing) `mem0/configs/prompts.py` at that commit: every template
equals the source's string, or f-string with the placeholders put back.
