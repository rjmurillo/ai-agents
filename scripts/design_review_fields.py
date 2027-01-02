"""Read the frontmatter fields of a design review.

``read_field`` is a flat reader: it takes one plain word on one line and says when it
cannot read a field. ``read_yaml_field`` reads the same field with PyYAML.
``.github/scripts/check_design_review_gate.py`` decides what each answer means.
"""

from __future__ import annotations

import re
from typing import Any

import yaml

from scripts.hook_utilities.frontmatter_block import parse_frontmatter, split_frontmatter

# An unindented frontmatter line that the flat reader understands
_PLAIN_KEY_RE = re.compile(r"([\w .-]+?)\s*:")


class _TextLoader(yaml.SafeLoader):  # type: ignore[misc]  # yaml is untyped here
    """Load each scalar as its text, whatever its tag says.

    So an unknown tag or an impossible date elsewhere in the block cannot stop the
    load. Only the merge key ``<<`` keeps its meaning.
    """

    yaml_implicit_resolvers = {"<": yaml.SafeLoader.yaml_implicit_resolvers["<"]}
    yaml_constructors: dict[str, Any] = {}
    yaml_multi_constructors: dict[str, Any] = {}

    def construct_scalar(self, node: yaml.ScalarNode) -> str | None:
        """Return the text, or ``None`` for a tag or an anchor alone, such as ``!BLOCKED``."""
        has_source = node.start_mark.index != node.end_mark.index
        if not node.value and node.style is None and has_source:
            return None
        text: str = super().construct_scalar(node)
        return text


def read_scalar(raw: str) -> str:
    """Read the text of one YAML value without its quotes or trailing comment.

    Text after a closing quote is ignored, so it cannot hide the verdict. A quote
    without an end stays in the value. In a plain value, a ``#`` starts a
    comment only at the start or after a space: ``a#b`` stays whole.

    Returns:
        The value without the spaces around it or inside its quotes.
    """
    value = raw.strip()
    quote = value[:1]
    if quote in {'"', "'"}:
        inner, closing, _ = value[1:].partition(quote)
        if closing:
            return inner.strip()
    return re.split(r"(?:^|\s)#", value, maxsplit=1)[0].strip()


def parse_yaml_frontmatter(content: str) -> dict[str, str]:
    """Extract key-value pairs from YAML frontmatter with a flat parser.

    The block comes from ``scripts/hook_utilities/frontmatter_block.py`` and only
    its raw text is read here, so a block that is not valid YAML still has values.
    ``read_scalar`` drops the quotes and the comment: with them,
    ``"NEEDS_CHANGES"`` matched no blocking verdict and passed.
    """
    block = split_frontmatter(content)
    if not block.found:
        return {}
    result: dict[str, str] = {}
    for line in block.raw.splitlines():
        if ":" in line and not line.startswith(" ") and not line.startswith("-"):
            key, _, value = line.partition(":")
            result[key.strip()] = read_scalar(value)
    return result


def _plain_keys(lines: list[str]) -> list[str] | None:
    """Name the key of each line, with ``""`` for a line that continues another.

    Returns:
        One key for each line, or ``None`` when a key needs a real YAML parser.
    """
    if lines and lines[0][0] in " \t":
        return None
    keys: list[str] = []
    for line in lines:
        key = _PLAIN_KEY_RE.match(line)
        if line[0] in " \t-":
            keys.append("")
        elif key is None:
            return None
        else:
            keys.append(key.group(1))
    return keys


def read_field(content: str, name: str) -> str | None:
    """Read one frontmatter field, or tell that it needs a real YAML parser.

    This reader accepts only ``<name>: <one word>`` on one line, with optional quotes
    or a comment. Tags, anchors, escapes, a value on the next
    line, a repeated key, a quoted key and an indented block are valid YAML that it
    cannot read.

    Returns:
        The value in upper case, ``""`` when none is set, or ``None`` when this
        reader cannot read it.
    """
    block = split_frontmatter(content)
    if not block.found:
        return ""
    lines = [
        line
        for line in block.raw.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    keys = _plain_keys(lines)
    if keys is None or keys.count(name) > 1:
        return None
    if name not in keys:
        return ""
    index = keys.index(name)
    value = read_scalar(lines[index].partition(":")[2])
    if not value and not "".join(lines[index + 1 : index + 2]).startswith((" ", "\t", "-")):
        return ""
    return value.upper() if re.fullmatch(r"\w+", value) else None


def read_yaml_field(content: str, name: str) -> str | None:
    """Read one frontmatter field with PyYAML.

    Returns:
        The text in upper case, ``""`` when the field is absent, or ``None`` when the
        block does not load or the field is not a scalar with a value.
    """
    block = parse_frontmatter(content, yaml, loader=_TextLoader)
    value = (block.metadata or {}).get(name, "") if block.ok else None
    return value.strip().upper() if isinstance(value, str) else None
