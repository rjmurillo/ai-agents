"""Independent rule-count comparisons for branch and merged-tree ratchets."""

from scripts.ci.count_ratchet import EXIT_CONFIG, EXIT_OK, EXIT_REGRESSION

RuleCounts = dict[str, int]
Count = int | RuleCounts


def compare_rule_counts(
    label: str, current: RuleCounts, ceiling: RuleCounts, source: str
) -> tuple[int, str]:
    """Compare each rule independently, so reductions cannot pay for new debt."""
    if current.keys() != ceiling.keys():
        missing = sorted(ceiling.keys() - current.keys())
        added = sorted(current.keys() - ceiling.keys())
        return (
            EXIT_CONFIG,
            f"{label}: rule IDs disagree with {source}. Missing: {missing[:20]}; "
            f"added: {added[:20]}.",
        )
    growth = sorted(rule for rule in current if current[rule] > ceiling[rule])
    if growth:
        details = ", ".join(f"{rule}: {current[rule]} > {ceiling[rule]}" for rule in growth[:20])
        return (
            EXIT_REGRESSION,
            f"{label}: REGRESSION. {len(growth)} rules increased against {source}. {details}",
        )
    return (
        EXIT_OK,
        f"{label}: OK. {sum(current.values())} findings across {len(current)} rules "
        f"(ceiling {sum(ceiling.values())} at {source}).",
    )
