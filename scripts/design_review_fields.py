"""Read the frontmatter fields of a design review.

``read_field`` is a flat reader: it takes one plain word on one line and says when it
cannot read a field. ``find_field`` takes any YAML spelling, and is strict about a block
that does not load. ``.github/scripts/check_design_review_gate.py`` decides what each
answer means.
"""

from __future__ import annotations

import re
from contextlib import suppress
from typing import NamedTuple

import yaml

from scripts.hook_utilities.frontmatter_block import split_frontmatter

# An unindented frontmatter line that the flat reader understands
_PLAIN_KEY_RE = re.compile(r"([\w .-]+?)\s*:")

# The tags, anchors and comments that can stand before a value
_MARKS_RE = re.compile(r"(?:\s|#.*|[!&]\S*)*")
_WORD_RE = re.compile(r"[^\W_]\w*")


class FieldText(NamedTuple):
    """What a field says. Both parts are in upper case and empty when it is absent.

    ``words`` holds each name in a tag or an anchor, because YAML reads ``!BLOCKED`` as a
    tag. It also holds the first word of each value, and of each key and value in a list
    or a mapping. In a block that does not load as a YAML mapping, it can hold each word
    of the block, even when the field is absent. ``text`` is the value as the gate shows
    it, on one line.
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


def _words(text: str) -> list[str]:
    return [word.rstrip("_").upper() for word in _WORD_RE.findall(text)]


def _names(source: str) -> list[str]:
    """Find the tags and anchors that stand before a value.

    Returns:
        Each word in their names, in upper case.
    """
    marks = _MARKS_RE.match(source)
    return _words(re.sub(r"#.*", "", marks[0])) if marks else []


def _one_line(text: str) -> str:
    """Make a value safe to print.

    Returns:
        The value in upper case, on one line, with an escape for each character that
        cannot be printed.
    """
    return "".join(
        char if char.isprintable() else char.encode("unicode_escape").decode()
        for char in " ".join(text.split()).upper()
    )


def _compose(raw: str) -> yaml.MappingNode | None:
    """Parse the block into nodes, so an unknown tag or a wrong date cannot stop the load.

    Returns:
        The mapping, or ``None`` when the block is not valid YAML or not a mapping.
    """
    mapping = None
    with suppress(yaml.YAMLError, RecursionError, ValueError):
        root = yaml.compose(raw, Loader=yaml.SafeLoader)
        if isinstance(root, yaml.MappingNode):
            yaml.SafeLoader("").flatten_mapping(root)  # apply each merge key
            mapping = root
    return mapping


def _read_node(raw: str, node: yaml.Node) -> FieldText:
    """Read a value and, for a list or a mapping, each part of it.

    Returns:
        The words of all parts, and the value as one line of text.
    """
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
            words += _words(item.value)[:1]
        elif isinstance(item, yaml.MappingNode):
            queue += [part for pair in item.value for part in pair]
        else:
            queue += item.value
    source = raw[node.start_mark.index : node.end_mark.index]
    return FieldText(
        tuple(words), _one_line(node.value if isinstance(node, yaml.ScalarNode) else source)
    )


def _read_unloadable(content: str, raw: str, name: str) -> FieldText | None:
    """Read a field of a block that does not load as a YAML mapping.

    Nobody can tell there which word belongs to which field. So one plain word is
    trusted only when each key of the block is plain too. Otherwise each word of the block
    counts, if the name of the field occurs anywhere in the block.

    Returns:
        What the field says, or ``None`` when an escape can hide a word.
    """
    key = re.compile(rf"{name}\s*:", re.IGNORECASE)
    if sum(1 for line in raw.splitlines() if key.match(line)) == 1:
        plain = read_field(content, name)
        if plain:
            return FieldText(tuple(_words(plain)), plain)
    if "\\" in raw:
        return None
    if name not in raw.lower():
        return FieldText()
    text = _MARKS_RE.sub("", parse_yaml_frontmatter(content).get(name, ""), count=1)
    return FieldText(tuple(_words(raw)), _one_line(text) if _words(text) else "")


def find_field(content: str, name: str) -> FieldText | None:
    """Find a frontmatter field in any spelling, with its key in any letter case.

    In valid YAML the last of two equal keys wins. Keys that differ in letter case, such
    as ``status`` and ``Status``, all count.

    Returns:
        What the field says, or ``None`` when its value cannot be read.
    """
    raw = split_frontmatter(content).raw
    root = _compose(raw)
    if root is None:
        return _read_unloadable(content, raw, name)
    found = {
        key.value: _read_node(raw, value)
        for key, value in root.value
        if isinstance(key, yaml.ScalarNode) and key.value.strip().lower() == name
    }
    words = tuple(word for field in found.values() for word in field.words)
    return FieldText(words, " ".join(field.text for field in found.values()).strip())
