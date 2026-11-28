"""Exit codes and error types of the plugin eval path (ADR-057 Amendment 2026-11-28)."""

from __future__ import annotations

from _skillopt_patching import SkillOptError

EXIT_LOGIC = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
EXIT_AUTH = 4


class ExternalError(SkillOptError):
    """An external dependency failed or a spend ceiling would break. Exit 3."""

    exit_code = EXIT_EXTERNAL


class AuthError(SkillOptError):
    """The host reported an authentication failure. Exit 4."""

    exit_code = EXIT_AUTH


class LogicError(SkillOptError):
    """A trust or gate check failed. Exit 1."""

    exit_code = EXIT_LOGIC
