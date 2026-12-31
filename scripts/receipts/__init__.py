"""Check the claims in a final reply against the session's own tool results.

The engine reads one transcript, finds claims in one reply, and gives each
claim a stamp: ``proven``, ``contradicted``, or ``no receipt``. A receipt is a
completed tool call. The agent's own words never prove a claim. REQ-050 holds
the contract.

Standard library only: hooks and skill scripts import this package under a bare
``python3``. The package reads no file except the transcript handle it gets,
opens no network connection, and writes nothing.
"""

from .budget import Budget, BudgetExceededError
from .engine import judge_turn, last_reply_turn
from .model import KINDS, Claim, Receipt, Session, Stamp, ToolCall, Turn, Values, Verdict
from .readers import TranscriptError, read_session
from .render import advisory_message, stamp_lines

__all__ = [
    "KINDS",
    "Budget",
    "BudgetExceededError",
    "Claim",
    "Receipt",
    "Session",
    "Stamp",
    "ToolCall",
    "TranscriptError",
    "Turn",
    "Values",
    "Verdict",
    "advisory_message",
    "judge_turn",
    "last_reply_turn",
    "read_session",
    "stamp_lines",
]
