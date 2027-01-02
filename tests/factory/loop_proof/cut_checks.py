"""A made-up gateway credential, and the check that no part of it is in a text."""

from tests.factory.factory_helpers import check_equal

CREDENTIAL = "NOT-A-REAL-VALUE-ABCDEFGHIJKL"


def check_no_part_of_the_credential(text: str) -> None:
    parts = {CREDENTIAL[start : start + 5] for start in range(len(CREDENTIAL) - 4)}
    check_equal({part for part in parts if part in text}, set())
