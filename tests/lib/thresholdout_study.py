"""Shared loader for the ADR-087 Thresholdout study modules (#7685).

The study lives beside its analysis file, outside the importable packages.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

ANALYSIS = Path(__file__).resolve().parents[2] / ".project-toolkit" / "analysis"
# The entry stays, because the study's worker processes copy this path. It goes
# last, so it cannot hide another module.
sys.path.append(str(ANALYSIS))
sim = importlib.import_module("thresholdout_7685.sim")
study = importlib.import_module("thresholdout_7685.study")
summary = importlib.import_module("thresholdout_7685.summary")

NOISY = 5 / 24
CEILING = 0.05
USABLE = 0.5
