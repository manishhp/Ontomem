# Prompts

Each file holds one prompt template between the lines `<!-- TEMPLATE START -->` and
`<!-- TEMPLATE END -->` inside a ```text fence. Code loads the template from here
(`prefrev.prompts.load`), so this file is the prompt that runs. Placeholders look like `<<NAME>>`.
The whole template is sent as one user message.

Rule (CLAUDE.md, Gate 1 instructions): after the first real run, prompts are not changed to
pass a gate. A change that fixes clear unfaithfulness to the paper is logged in `notebook.md`
with its reason, and the first run's results are kept.
