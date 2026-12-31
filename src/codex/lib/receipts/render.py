"""Turn stamps into text. No output here repeats tool output."""

from __future__ import annotations

import re

from .model import Receipt, Stamp, Verdict

MAX_CLAIM_CHARS = 80
_TOOL_NAME = re.compile(r"[A-Za-z0-9_.-]{1,48}")
_ORDER = {Verdict.CONTRADICTED: 0, Verdict.PROVEN: 1, Verdict.NO_RECEIPT: 2}


def _claim_text(stamp: Stamp) -> str:
    start = stamp.claim.text[: 4 * MAX_CLAIM_CHARS]
    text = " ".join("".join(c if c.isprintable() else " " for c in start).split())
    return text if len(text) <= MAX_CLAIM_CHARS else text[: MAX_CLAIM_CHARS - 3] + "..."


def _receipt_text(receipt: Receipt | None) -> str:
    if receipt is None:
        return "no call"
    tool = receipt.tool if _TOOL_NAME.fullmatch(receipt.tool) else "tool"
    return f"call {receipt.number} ({tool})"


def _line(stamp: Stamp) -> str:
    return (
        f'{stamp.verdict}: {stamp.claim.kind}, "{_claim_text(stamp)}", '
        f"{_receipt_text(stamp.receipt)}: {stamp.why}"
    )


def stamp_lines(stamps: list[Stamp]) -> list[str]:
    """Write each stamp as text.

    Returns:
        One line for each stamp, in reading order.
    """
    return [_line(stamp) for stamp in stamps]


def advisory_message(stamps: list[Stamp]) -> str:
    """Write the message for the user.

    Returns:
        A title and the settled stamps, or an empty string when no call settles a claim.
    """
    settled = [stamp for stamp in stamps if stamp.verdict is not Verdict.NO_RECEIPT]
    if not settled:
        return ""
    settled.sort(key=lambda stamp: _ORDER[stamp.verdict])
    wrong = sum(stamp.verdict is Verdict.CONTRADICTED for stamp in settled)
    title = f"Receipts for your last reply: {len(settled) - wrong} proven, {wrong} contradicted."
    return "\n".join([title, *(f"- {_line(stamp)}" for stamp in settled)])
