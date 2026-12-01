"""Load prompt templates from docs/prompts/*.md, so the committed doc is the prompt that runs."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parents[2] / "docs" / "prompts"
_BLOCK = re.compile(r"<!-- TEMPLATE START -->\s*```text\n(.*?)\n```\s*<!-- TEMPLATE END -->", re.S)
_PLACEHOLDER = re.compile(r"<<([A-Z_]+)>>")


@lru_cache(maxsize=None)
def load(name: str, prompt_dir: Path = PROMPT_DIR) -> str:
    text = (prompt_dir / f"{name}.md").read_text()
    blocks = _BLOCK.findall(text)
    if len(blocks) != 1:
        raise ValueError(f"{name}.md must hold exactly one template block, found {len(blocks)}")
    return blocks[0]


def render(name: str, **values: str) -> str:
    template = load(name)
    needed = set(_PLACEHOLDER.findall(template))
    if needed != set(values):
        raise ValueError(f"{name}: placeholders {sorted(needed)} but got {sorted(values)}")
    # single pass, so a value that itself contains "<<X>>" is never substituted again
    return _PLACEHOLDER.sub(lambda m: values[m.group(1)], template)
