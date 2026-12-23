"""Reproducible sampling for offline evaluation statistics."""

import random


def sample_stream(seed: int) -> random.Random:
    """Start a local stream for resampling. Never use it for security decisions.

    Returns:
        An independent generator that reproduces the registered trial sequence.
    """
    return random.Random(seed)
