"""Prepare bounded fleet-gateway hub queries from the private T3 capture."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

if TYPE_CHECKING:
    from scripts.factory.router_types import Capture, HubCall

from scripts.factory.router_capture import ROUTES
from scripts.factory.router_report import LIVE_SINCE, hub_window

# Return only window IDs and aggregate metrics. Keep native IDs in parameters.
QUERY = """
WITH windows AS (
    SELECT tupleElement(w, 1) AS window_id,
           tupleElement(w, 2) AS native,
           tupleElement(w, 3) AS proxy_provider,
           parseDateTime64BestEffort(tupleElement(w, 4), 6, 'UTC') AS start_at,
           parseDateTime64BestEffort(tupleElement(w, 5), 6, 'UTC') AS finish_at
    FROM (
        SELECT arrayJoin(arrayZip(
            {ids:Array(UInt32)}, {sessions:Array(String)}, {providers:Array(String)},
            {starts:Array(String)}, {ends:Array(String)}
        )) AS w
    )
)
SELECT window_id, count() AS requests, uniqExact(file) AS files,
       sum(input_tokens), sum(output_tokens), sum(cache_read_tokens),
       sum(cache_write_tokens), sum(reasoning_tokens), countIf(is_error != 0),
       groupUniqArray(32)(model), groupUniqArray(24)(effort)
FROM hub.requests h INNER JOIN windows w
  ON h.session_id = w.native AND h.provider = w.proxy_provider
WHERE h.session_id IN {sessions:Array(String)} AND account != ''
  AND ts >= {lo:DateTime64(6, 'UTC')} AND ts < {hi:DateTime64(6, 'UTC')}
  AND ts >= start_at AND ts < finish_at
GROUP BY window_id ORDER BY window_id LIMIT 250
"""

BATCH_SIZE = 160


def hub_queries(capture: Capture) -> list[HubCall]:
    """Batch eligible native session and attempt windows.

    Returns:
        Gateway query calls with aligned window IDs and parameter arrays.
    """
    windows = [
        (index, attempt)
        for index, attempt in enumerate(capture["attempts"])
        if hub_window(attempt, capture["before"])
    ]
    batches: list[HubCall] = []
    for offset in range(0, len(windows), BATCH_SIZE):
        batch = windows[offset : offset + BATCH_SIZE]
        starts = [cast("str", attempt["started"]) for _, attempt in batch]
        ends = [cast("str", attempt["ended"]) for _, attempt in batch]
        batches.append(
            {
                "query": QUERY,
                "params": {
                    "ids": [index for index, _ in batch],
                    "sessions": [cast("str", attempt["session"]) for _, attempt in batch],
                    "providers": [ROUTES[attempt["provider"]] for _, attempt in batch],
                    "starts": starts,
                    "ends": ends,
                    "lo": max(min(starts), LIVE_SINCE).replace("T", " ").removesuffix("Z"),
                    "hi": max(ends).replace("T", " ").removesuffix("Z"),
                },
            }
        )
    return batches


def main() -> None:
    """Print one gateway call per line for the private export."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    capture = cast("Capture", json.loads(args.capture.read_text(encoding="utf-8")))
    for call in hub_queries(capture):
        print(json.dumps(call))


if __name__ == "__main__":
    main()
