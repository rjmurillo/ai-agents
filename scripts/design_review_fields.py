"""Read the frontmatter fields of a design review.

``read_field`` is a flat reader: it takes one plain word on one line and says when it
cannot read a field. ``find_field`` takes any YAML spelling, and reads the raw text when
the block is not valid YAML. ``.github/scripts/check_design_review_gate.py`` decides what
each answer means.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import yaml

from scripts.hook_utilities.frontmatter_block import split_frontmatter

# An unindented frontmatter line that the flat reader understands
_PLAIN_KEY_RE = re.compile(r"([\w .-]+?)\s*:")


# What can stand between a key and its value: space, comments, tags, anchors, "|" or ">"
_BEFORE_VALUE_RE = re.compile(r"(?:\s|#.*|[!&]\S*|[|>][-+\d]*(?=\s))*")
_TAG_OR_ANCHOR_RE = re.compile(r"(?:^|(?<=\s))[!&]\S*")
_WORD_RE = re.compile(r"[^\W_]\w*")

# A value that plain text cannot show: an alias, or an escape in double quotes
_HIDDEN_RE = re.compile(r"\*[\w-]+\s*(?:#|$)|\"[^\"]*\\")


@dataclass(frozen=True)
class FieldText:
    """What a field says. Both parts are in upper case and empty when it is absent.

    ``words`` holds each tag, each anchor and the first word of each value, because
    YAML reads ``!BLOCKED`` as a tag and ``- BLOCKED`` as a list. ``text`` is the value
    on one line, without its tags and anchors.
    """

    words: tuple[str, ...] = ()
    text: str = ""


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
    if not value and not "".join(lines[index + 1 : index + 2]).startswith((" ", "\t")):
        return ""
    return value.upper() if re.fullmatch(r"\w+", value) else None


def _first_word(text: str) -> list[str]:
    return [word.rstrip("_").upper() for word in _WORD_RE.findall(text)[:1]]


def _names(source: str) -> list[str]:
    """Name the tags and anchors that stand before a value."""
    before = _BEFORE_VALUE_RE.match(source)
    marks = _TAG_OR_ANCHOR_RE.findall(re.sub(r"#.*", "", before[0])) if before else []
    return [name.upper() for mark in marks for name in _WORD_RE.findall(mark)]


def _compose(raw: str) -> yaml.MappingNode | None:
    """Parse the block into nodes, so no tag or date can stop the load.

    Returns:
        The mapping, or ``None`` when the block is not valid YAML or not a mapping.
    """
    try:
        root = yaml.compose(raw, Loader=yaml.SafeLoader)
        if not isinstance(root, yaml.MappingNode):
            return None
        yaml.SafeLoader("").flatten_mapping(root)  # apply each merge key
    except (yaml.YAMLError, RecursionError, ValueError):
        return None
    return root


def _read_node(raw: str, node: yaml.Node) -> FieldText:
    """Read a value and, for a list or a mapping, each value inside it."""
    words: list[str] = []
    seen: set[int] = set()
    queue = [node]
    while queue:
        item = queue.pop(0)
        if id(item) in seen:
            continue
        seen.add(id(item))
        words += _names(raw[item.start_mark.index : item.end_mark.index])
        if isinstance(item, yaml.ScalarNode):
            words += _first_word(item.value)
        elif isinstance(item, yaml.MappingNode):
            queue += [part for pair in item.value for part in pair]
        else:
            queue += item.value
    source = raw[node.start_mark.index : node.end_mark.index]
    text = node.value if isinstance(node, yaml.ScalarNode) else source
    return FieldText(tuple(words), " ".join(text.split()).upper())


def _read_raw(raw: str, name: str) -> FieldText | None:
    """Read each ``<name>:`` in text that is not valid YAML, at any depth.

    Returns:
        The words, or ``None`` when an alias or an escape hides a value.
    """
    key = re.compile(rf"(?:^|[{{,])[ \t]*(?:[?-][ \t]+)*[\"']?{name}[\"']?\s*:", re.I | re.M)
    words: list[str] = []
    text = ""
    for match in key.finditer(raw):
        source = raw[match.end() :]
        words += _names(source)
        before = _BEFORE_VALUE_RE.match(source)
        gap = before[0] if before else ""
        line = source[len(gap) :].partition("\n")[0]
        if "\n" in gap and _PLAIN_KEY_RE.match(line):
            line = ""  # the next key, so this one has no value
        if _HIDDEN_RE.match(line):
            return None
        words += _WORD_RE.findall(line.upper()) if line[:1] in {"[", "{"} else _first_word(line)
        text = read_scalar(line).upper()
    return FieldText(tuple(words), text)


def find_field(content: str, name: str) -> FieldText | None:
    """Find a frontmatter field in any spelling, with its key in any letter case.

    Returns:
        What the field says, or ``None`` when its value cannot be read.
    """
    raw = split_frontmatter(content).raw
    root = _compose(raw)
    if root is None:
        plain = read_field(content, name)
        return FieldText((plain,), plain) if plain else _read_raw(raw, name)
    found = FieldText()
    for key, value in root.value:
        if isinstance(key, yaml.ScalarNode) and key.value.strip().lower() == name:
            found = _read_node(raw, value)
    return found
